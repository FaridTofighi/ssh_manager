"""Stage Store-local SSH routes in the Host editor. Verification reads inventory only."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, replace
from uuid import uuid4
import re
import sqlite3

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from ... import linked_ssh
from ...linked_route_guard import unsupported as has_link_marker
from ...host_utils import with_user
from ...tasks import CancelToken
from ...secure_store import SecureStoreError
from ...inventory import route_save
from ...inventory.backend import has_store
from ...inventory.linked_routes import FIELD, GUARD, RouteError, RouteGraph, with_links
from ...inventory.manager import entry_options
from ...inventory.store import InventoryError
from ...inventory.route_fields import guarded, valid_ids
from ...config import HostEntry
from ..i18n import _
from ..tasks import run_task
from ..theme.tokens import Space
from ..widgets.forms import wrapped_label
from ..widgets.icon_button import set_accessible_name
from .base import is_accept
from .settings_page_details import action_row, add_action


_ROUTE_OPTIONS = {"proxyjump", "proxy_jump", "jump_host", "proxycommand", "proxy_command"}


def _route_key(key):
    return str(key).strip().lower() in _ROUTE_OPTIONS


def visible_extra(host, key):
    return not (str(key).lower() in {"proxycommand", "proxy_command"} and host.options[key] == GUARD)


def _permitted(row):
    permissions = row.metadata.get("permissions", {})
    return (isinstance(permissions, dict) and permissions.get("can_view", True)
            and permissions.get("can_connect", True))


class RouteDraft:
    """Keep manual input and selected IDs independent until the host draft is built."""

    def __init__(self, win, original):
        self.win = win
        self.manager = getattr(win, "manager", None)
        self.available = has_store(self.manager)
        self.original = original
        self.expected = None
        self._indexed = None
        self.graph = None
        raw = original.metadata.get(FIELD)
        self.ids = list(raw) if isinstance(raw, list) and all(isinstance(i, str) for i in raw) else []
        marked = has_link_marker(original)
        self.needs_repair = marked and not (
            valid_ids(raw) and guarded(original.protocol, original.options))
        self.mode = ("linked" if marked else
                     "manual" if any(_route_key(k) for k in original.options) else "direct")

    def current(self):
        if (self.manager is not getattr(self.win, "manager", None) or not self.available
                or getattr(self.win, "closing", False)):
            raise RouteError(_("The inventory changed. Reopen the Host editor."))
        current = route_save.capture_hosts(self.manager)
        if self.expected is None:
            self.expected = current
        if current.connection is not self.expected.connection:
            raise RouteError(_("The inventory changed. Reopen the Host editor."))
        return current

    def stage(self, host):
        if host.protocol != "ssh":
            # A confirmed protocol change drops links on Save. Switching back restores the staged IDs.
            return with_links(host, []) if FIELD in host.metadata else host
        if not self.available and (self.mode == "linked" or FIELD in host.metadata):
            raise RouteError(_("Linked jump hosts require a Store inventory."))
        if self.mode == "manual":
            return with_links(host, []) if FIELD in host.metadata else host
        if self.mode == "linked" and self.needs_repair:
            raise RouteError(_("The linked route is invalid. Change the route before saving."))
        if self.mode == "linked" and not self.ids:
            raise RouteError(_("Add a jump host or choose another route mode."))
        # Raw manual values remain in their controls when another mode is selected.
        host = replace(host, options={k: v for k, v in host.options.items() if not _route_key(k)})
        return with_links(host, self.ids if self.mode == "linked" else [])

    def resolve(self, host, current):
        if current is not self._indexed:
            self.graph = RouteGraph(
                HostEntry(row.alias, entry_options(row.hostname, row.port, row.user, row.options),
                          row.metadata, id=row.id, protocol=row.protocol) for row in current.rows.values())
            self._indexed = current
        hops = self.graph.resolve(host)
        for hop in hops:
            row = current.rows[hop.id]
            if not _permitted(row) or row != self.expected.rows.get(hop.id):
                raise RouteError(_("A jump host changed or is unavailable. Reopen the Host editor."))
        return hops

    def label(self, identity, current):
        row = current.rows.get(identity) if current else None
        if row is None or not _permitted(row) or row != self.expected.rows.get(identity):
            return _("Unavailable jump host")
        return row.alias


def _visible(widget, visible):
    widget.set_no_show_all(not visible)
    if visible:
        widget.show_all()
    else:
        widget.hide()


def _endpoint(host, username):
    address = host.option("hostname", "host") or host.alias
    if ":" in address and not address.startswith("["):
        address = f"[{address}]"
    return (f"{username}@" if username else "") + f"{address}:{host.option('port') or '22'}"


def manual_preview(dialog):
    dest = dialog.alias_entry.get_text().strip() or _("Destination")
    parts = ["Ophion"]
    if dialog.route_controls.state.mode == "manual":
        value = dialog.proxy_entry.get_text().strip()
        if value:
            for target in value.split(","):
                safe = re.fullmatch(r"(?:[\w.+-]+@)?(?:[\w.-]+|\[[0-9a-fA-F:.%]+\])(?::[0-9]+)?", target)
                parts.append(_("Manual jump: {host}").format(host=target) if safe else _("Manual jump"))
        elif any(_route_key(line.partition("=")[0]) for line in dialog._extras_text().splitlines()):
            parts.append(_("Manual SSH route"))
    return " → ".join([*parts, _("Destination: {host}").format(host=dest)])


@dataclass(frozen=True, repr=False)
class _Preview:
    destination: HostEntry
    hops: tuple[HostEntry, ...]
    bindings: tuple[str | None, ...]


def _plan(controls, current, draft_id, host=None):
    dialog, state = controls.dialog, controls.state
    if getattr(controls, "manual_conflict", False):
        raise RouteError(_("Choose Manual configuration to use the edited manual route."))
    if (state.original.id and current.rows.get(state.original.id) != state.expected.rows.get(state.original.id)):
        raise RouteError(_("The destination changed. Reopen the Host editor."))
    if host is None:
        host = dialog.build_host("", "")
    if host is None:
        raise RouteError(_("Enter a destination name to verify the route."))
    hops = state.resolve(host, current)
    creds = state.win.creds
    resolved, bindings = [], []
    try:
        for hop in hops:
            cred = creds.credential_for_host(hop)
            binding = creds.credential_store.binding_for_host(hop.id)
            if binding != (cred.id if cred else None):
                raise RouteError(_("A jump host credential is unavailable."))
            bindings.append(binding)
            resolved.append(with_user(hop, cred.username) if cred and cred.username else hop)
        for entry in (*hops, host):
            if entry.metadata.get("default_session_profile_id"):
                profile = creds.profile_for_host(entry)
                if profile is None or profile.env_vars:
                    raise RouteError(_("The route uses an unavailable or unsupported session profile."))
        selected = dialog.selected_credential_id()
        if selected:
            credential = creds.credential_store.get(selected)
            if credential is None or (credential.username and credential.username != host.option("user")):
                raise RouteError(_("The selected destination credential changed. Review Authentication."))
        bindings.append(selected)
    except (SecureStoreError, InventoryError, sqlite3.Error):
        raise RouteError(_("The route credential metadata is unavailable.")) from None
    # Only the detached transport proposal gets the temporary ID. All credential
    # lookups and the persistence path use the real host or the staged selection.
    destination = replace(host, id=host.id or draft_id)
    try:
        linked_ssh.validate_explicit(destination, resolved)
    except linked_ssh.LinkedSSHError as error:
        raise RouteError(str(error)) from None
    except ValueError:
        raise RouteError(_("Invalid SSH option in the linked route.")) from None
    return _Preview(destination, tuple(resolved), tuple(bindings))


def verify_local(controls):
    controls.invalidate_verification()
    token = CancelToken()
    controls.verification = token
    draft_id = uuid4().hex
    creds = controls.state.win.creds
    registry = creds.credential_store
    try:
        plan = deepcopy(_plan(controls, controls.state.current(), draft_id))
    except RouteError as error:
        controls.local_status.set_text(str(error))
        return
    controls.local_status.set_text(_("Checking local OpenSSH configuration…"))

    def check():
        # The worker owns and removes the unstarted lease even after cancellation.
        with linked_ssh.prepare(plan.destination, plan.hops, cancelled=token.is_set):
            pass

    def finish(error=None):
        if controls.closed or controls.verification is not token or token.is_set():
            return
        try:
            if (controls.state.win.creds is not creds or creds.credential_store is not registry
                    or controls.dialog.selected_protocol() != "ssh" or controls.state.mode != "linked"
                    or _plan(controls, controls.state.current(), draft_id) != plan):
                raise RouteError(_("The route changed. Verify the current draft."))
        except RouteError as changed:
            controls.local_status.set_text(str(changed))
            return
        if error is None:
            message = _("Local OpenSSH configuration verified for this draft.")
        elif isinstance(error, linked_ssh.LinkedSSHError):
            message = _("Local OpenSSH configuration rejected: {reason}").format(reason=str(error))
        else:
            message = _("Local OpenSSH configuration could not be verified.")
        controls.local_status.set_text(message)

    run_task(check, name="verify-linked-editor", on_result=lambda _value: finish(), on_error=finish,
             cancel=token, daemon=False)


class RouteControls:
    def __init__(self, dialog, section, labels):
        self.dialog = dialog
        self.state = RouteDraft(dialog.get_transient_for(), dialog._draft_original)
        self.combo = Gtk.ComboBoxText()
        for key, label in (("direct", _("Direct connection")), ("linked", _("Select from Inventory")),
                           ("manual", _("Manual configuration"))):
            if key != "linked" or self.state.available:
                self.combo.append(key, label)
        self.mode_row = section.add(_("_Route"), self.combo, label_group=labels,
                                    help_text=_("Saved manual SSH options apply in Manual configuration."))
        self.combo.set_active_id(self.state.mode)
        self.manual_row = section.add(_("_Jump host"), dialog.proxy_entry, label_group=labels,
                                      help_text=_("ProxyJump target (-J). Use SSH options for ProxyCommand."))
        self.panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=Space.XS)
        self.list = Gtk.ListBox()
        self.list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        set_accessible_name(self.list, _("Ordered jump hosts"))
        self.panel.pack_start(self.list, False, False, 0)
        actions = action_row()
        self.buttons = {}
        for key, label in (("add", _("Add hop…")), ("replace", _("Change host…")), ("up", _("Move up")),
                           ("down", _("Move down")), ("remove", _("Remove")), ("reveal", _("Reveal in Inventory")),
                           ("verify", _("Verify local SSH configuration"))):
            button = Gtk.Button.new_with_label(label)
            button.connect("clicked", lambda _b, key=key: self.act(key))
            self.buttons[key] = button
            add_action(actions, button)
        self.panel.pack_start(actions, False, False, 0)
        self.details = wrapped_label(chars=16)
        self.panel.pack_start(self.details, False, False, 0)
        self.local_status = wrapped_label(chars=16)
        self.panel.pack_start(self.local_status, False, False, 0)
        self.verification = None
        self.invalidate_verification()
        section.add_widget(self.panel)
        self.summary = wrapped_label(chars=16)
        section.add_widget(self.summary)
        self.current_rows = None
        self.chain = ()
        self.ready = False
        self.closed = False
        dialog.connect("destroy", self.stop)
        self.combo.connect("changed", self.changed)
        self.list.connect("row-selected", lambda *_: self.sensitivity())
        self.loaded = False

    def stop(self, *_args):
        self.closed = True
        if self.verification is not None:
            self.verification.cancel()

    def invalidate_verification(self, *_args):
        if self.verification is not None:
            self.verification.cancel()
        self.verification = None
        self.local_status.set_text(_("Local OpenSSH configuration unverified."))

    def sync(self):
        self.invalidate_verification()
        ssh = self.dialog.selected_protocol() == "ssh"
        _visible(self.mode_row.label.get_parent(), ssh)
        _visible(self.manual_row.label.get_parent(), not ssh or self.state.mode == "manual")
        _visible(self.panel, ssh and self.state.mode == "linked")
        _visible(self.summary, ssh)
        self.combo.set_sensitive(self.dialog._can_edit)
        if self.ready:
            if self.panel.get_visible() and not self.loaded:
                self.refresh()
            else:
                self.update_preview()

    def start(self):
        self.ready = True
        dialog = self.dialog
        self.last_manual = self.manual_values()
        if self.state.mode == "direct" and self.last_manual:
            self.combo.set_active_id("manual")
        for widget in (dialog.alias_entry, dialog.hostname_entry, dialog.user_entry, dialog.port_entry,
                       dialog.proxy_entry, dialog.identity_entry, dialog.extras_view.get_buffer(), dialog._profile_combo,
                       dialog._credential_combo):
            widget.connect("changed", self.field_changed)
        dialog.forward_agent_check.connect("toggled", self.field_changed)
        for widget in (dialog.tags_entry, dialog.environment_entry.combo, dialog.owner_entry,
                       dialog.service_entry, dialog.notes_entry.get_buffer(), dialog._pw_secret.entry):
            widget.connect("changed", self.invalidate_verification)
        for button in (dialog._perm_view_check, dialog._perm_edit_check, dialog._perm_connect_check,
                       dialog._pw_host_radio):
            button.connect("toggled", self.invalidate_verification)
        self.sync()

    def manual_values(self):
        return tuple(line for line in self.dialog._extras_text().splitlines()
                     if _route_key(line.partition("=")[0])) + tuple(filter(None, (self.dialog.proxy_entry.get_text(),)))

    def field_changed(self, *_args):
        if self.closed:
            return
        self.invalidate_verification()
        values = self.manual_values()
        if values != self.last_manual:
            self.last_manual = values
            if values and self.state.mode == "direct":
                self.combo.set_active_id("manual")
            elif self.state.mode == "linked":
                self.manual_conflict = bool(values)
        self.update_preview()

    def update_preview(self):
        if self.dialog.selected_protocol() != "ssh":
            return
        if self.state.mode != "linked":
            self.summary.set_text(manual_preview(self.dialog))
        elif self.current_rows is not None:
            try:
                self.summary.set_text(self.preview(self.current_rows))
            except RouteError as error:
                self.chain = ()
                self.summary.set_text(str(error))
            self.selection_details()

    def changed(self, combo):
        self.state.mode = combo.get_active_id() or "direct"
        self.loaded = False
        self.manual_conflict = False
        self.state.needs_repair = False
        self.sync()

    def index(self):
        row = self.list.get_selected_row()
        return row.get_index() if row is not None else -1

    def sensitivity(self):
        index = self.index()
        edit = self.dialog._can_edit
        count = len(self.state.ids)
        for key, button in self.buttons.items():
            enabled = (key in ("add", "verify") or 0 <= index < count)
            if key == "up":
                enabled = index > 0
            elif key == "down":
                enabled = 0 <= index < count - 1
            button.set_sensitive(enabled and (edit or key in ("verify", "reveal")))
        self.combo.set_sensitive(edit)
        self.selection_details()

    def selection_details(self):
        index = self.index()
        if not 0 <= index < len(self.state.ids) or self.current_rows is None:
            self.details.set_text("")
            return
        identity = self.state.ids[index]
        host = next((h for h in self.chain if h.id == identity), None)
        if host is None:
            # A selected host can be inspected before the destination has a name.
            try:
                probe = with_links(HostEntry("selection.invalid"), [identity])
                host = self.state.resolve(probe, self.current_rows)[-1]
            except RouteError:
                self.details.set_text(_("Selected jump host unavailable or unverified."))
                return
        creds = self.state.win.creds
        try:
            credential = creds.credential_for_host(host)
        except SecureStoreError:
            self.details.set_text(_("Selected jump host credential metadata is unavailable."))
            return
        user = (credential.username if credential else "") or host.option("user") or ""
        auth = _("SSH identity file") if host.option("identityfile") else _("OpenSSH authentication")
        if credential:
            auth = (_("Host-specific credential") if credential.private else
                    _("Credential: {name}").format(name=credential.name))
        row = self.current_rows.rows[identity]
        try:
            path = " / ".join(self.state.manager.store.group_path(row.group_id))
        except (InventoryError, sqlite3.Error):
            path = ""
        environment = host.metadata.get("environment")
        values = [_("Selected Inventory host: {name}").format(name=host.alias), _endpoint(host, user), auth, path]
        if isinstance(environment, str) and environment:
            values.append(_("Environment: {name}").format(name=environment))
        self.details.set_text(" · ".join(filter(None, values)))

    def preview(self, current):
        plan = _plan(self, current, uuid4().hex)
        self.chain = plan.hops
        parts = ["Ophion"]
        for hop in self.chain:
            label = _("Linked: {name} ({address})") if hop.id in self.state.ids else _("Inherited: {name} ({address})")
            parts.append(label.format(name=hop.alias, address=_endpoint(hop, hop.option("user") or "")))
        parts.append(_("Destination: {name}").format(name=plan.destination.alias))
        return _("Inventory path: {path}").format(path=" → ".join(parts))

    def refresh(self, select=None):
        current = None
        try:
            current = self.state.current()
            description = self.preview(current)
        except RouteError as error:
            self.chain = ()
            description = str(error)
        self.current_rows = current
        if select is None:
            select = self.index()
        for row in self.list.get_children():
            row.destroy()
        for i, identity in enumerate(self.state.ids):
            self.list.add(wrapped_label(f"{i + 1}. {self.state.label(identity, current)}", chars=16))
        self.list.show_all()
        if self.state.ids:
            self.list.select_row(self.list.get_row_at_index(max(0, min(select, len(self.state.ids) - 1))))
        self.sensitivity()
        self.summary.set_text(description)
        self.loaded = True

    def act(self, key):
        index = self.index()
        ids = self.state.ids
        try:
            if self.closed or self.state.mode != "linked" or self.dialog.selected_protocol() != "ssh":
                return
            if key == "verify":
                self.refresh()
                verify_local(self)
                return
            if not self.dialog._can_edit and key != "reveal":
                return
            if key != "add" and not 0 <= index < len(ids):
                return
            current = self.state.current()
            if key in ("add", "replace", "reveal"):
                from . import linked_picker

                if key == "reveal":
                    row = current.rows.get(ids[index])
                    if (row is None or not _permitted(row) or row != self.state.expected.rows.get(row.id)
                            or not linked_picker.reveal(self.state.win, row.id)):
                        raise RouteError(_("This jump host is no longer available."))
                    return
                previous = tuple(ids)
                blocked = set(ids)
                if not self.dialog._draft_for_copy:
                    blocked.add(self.state.original.id)
                chosen = linked_picker.choose(self.dialog, self.state.win, exclude_ids=tuple(blocked))
                if (chosen is None or self.closed or self.dialog.selected_protocol() != "ssh"
                        or self.state.mode != "linked"):
                    return
                latest = self.state.current()
                row = latest.rows.get(chosen)
                if (chosen in blocked or tuple(ids) != previous or self.index() != index or row is None or not _permitted(row)
                        or row != current.rows.get(chosen) or row != self.state.expected.rows.get(chosen)):
                    raise RouteError(_("The selected jump host changed. Select a current host."))
                # A picker result is an ID, never authority for a route. Verify the whole candidate
                # chain even when the Add form does not have a destination name yet.
                proposed = list(ids)
                if key == "add":
                    proposed.append(chosen)
                else:
                    proposed[index] = chosen
                probe = HostEntry("selection.invalid", id="" if self.dialog._draft_for_copy else self.state.original.id)
                self.state.resolve(with_links(probe, proposed), latest)
                ids[:] = proposed
                if key == "add":
                    index = len(ids) - 1
            elif key == "remove":
                ids.pop(index)
            else:
                target = index + (1 if key == "down" else -1)
                if not 0 <= target < len(ids):
                    return
                ids[index], ids[target] = ids[target], ids[index]
                index = target
            self.state.needs_repair = False
            self.invalidate_verification()
            self.refresh(index)
        except RouteError as error:
            self.summary.set_text(str(error))


def validate(dialog):
    state = dialog.route_controls.state
    if dialog.selected_protocol() != "ssh" or state.mode != "linked":
        return True
    controls = dialog.route_controls
    controls.current_rows = None
    try:
        controls.current_rows = state.current()
        description = controls.preview(controls.current_rows)
    except RouteError as error:
        controls.chain = ()
        controls.invalidate_verification()
        controls.selection_details()
        controls.summary.set_text(str(error))
        return False
    controls.selection_details()
    controls.summary.set_text(description)
    return True


def _state(dialog):
    state = getattr(dialog, "_edit_route_state", None)
    if not isinstance(state, RouteDraft):
        state = getattr(getattr(dialog, "route_controls", None), "state", None)
    return state if isinstance(state, RouteDraft) else None


def persist(win, dialog, parent, child, host):
    """Save a detached draft once. The Add destination flow may choose its group last."""
    state = _state(dialog)
    manager = win.manager
    original = getattr(dialog, "_edit_source", None)
    if state is not None and manager is not state.manager:
        return False, _("The inventory changed. Reopen the Host editor.")
    if has_store(manager) and (original is not None or FIELD in host.metadata or getattr(dialog, "_route_target", None) is not None):
        if state is None:
            return False, _("The route has no Inventory editing context.")
        try:
            if FIELD in host.metadata and not getattr(dialog, "_save_in_editor", False) and not win.creds.check_secrets_policy(host):
                return False, _("The host was not saved under the current secrets policy.")
            controls = getattr(dialog, "route_controls", None)
            if FIELD in host.metadata and isinstance(controls, RouteControls):
                _plan(controls, state.current(), uuid4().hex, host)
            target = getattr(dialog, "_route_target", None)
            if target is None:
                if state.expected is None:
                    raise RouteError(_("Verify the linked route before saving."))
                target = route_save.capture(manager, parent, child, expected_hops=state.expected)
            source = getattr(dialog, "_route_copy_source", None)
            if source is not None:
                return route_save.save(manager, target, host, source=source)
            return route_save.save(manager, target, host)
        except RouteError as error:
            return False, str(error)
    if original is not None and not dialog._draft_for_copy:
        return manager.update_host(parent, child, original.alias, host)
    return manager.add_host(parent, child, host)


def save_form(actions, dialog, parent, child, original=None, *, for_copy=False):
    """Retain the real form through checked-write failures and support replaced run_host_dialog ports."""
    state = _state(dialog)
    if state is None:
        # A replacement dialog can implement the established host/credential/choice result port.
        state = RouteDraft(actions.win, original or HostEntry(""))
    dialog._edit_route_state = state
    dialog._edit_source = original
    dialog._draft_for_copy = for_copy or getattr(dialog, "_draft_for_copy", False) is True
    dialog._route_target = None
    dialog._route_copy_source = None
    dialog._saved_host_message = None
    dialog._save_in_editor = True
    if has_store(actions.win.manager):
        try:
            if original is not None:
                captured = route_save.capture(actions.win.manager, parent, child, original,
                                              expected_hops=state.expected)
                state.expected = captured.expected
                if dialog._draft_for_copy:
                    dialog._route_copy_source = captured
                else:
                    dialog._route_target = captured
            if getattr(dialog, "_route_target", None) is None:
                dialog._route_target = route_save.capture(actions.win.manager, parent, child,
                                                          expected_hops=state.expected)
                state.expected = dialog._route_target.expected
        except RouteError as error:
            actions.log_event(str(error), False)
            dialog.destroy()
            return None, None, None, ""
    host, credential, choice = actions.run_host_dialog(dialog, parent, child)
    if host is None:
        return None, None, None, ""
    message = getattr(dialog, "_saved_host_message", None)
    if message is None:
        if not actions.win.creds.check_secrets_policy(host):
            return None, None, None, ""
        ok, message = persist(actions.win, dialog, parent, child, host)
        if not ok:
            actions.log_event(message, False)
            return None, None, None, ""
    return host, credential, choice, message


def run(actions, dialog, parent, child):
    try:
        while is_accept(dialog.run()):
            try:
                host = dialog.build_host(parent, child)
            except RouteError as error:
                dialog.layout.set_error(str(error))
                continue
            if host is None:
                continue
            if getattr(dialog, "_save_in_editor", False) is True:
                if not actions.win.creds.check_secrets_policy(host):
                    continue
                ok, message = persist(actions.win, dialog, parent, child, host)
                if not ok:
                    dialog.layout.set_error(message)
                    actions.log_event(message, False)
                    continue
                dialog._saved_host_message = message
            return host, dialog.selected_credential_id(), dialog.password_choice()
        return None, None, None
    finally:
        dialog.destroy()
