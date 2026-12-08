"""Settings → Environments: define the environments (name, colour, badge, protection, aliases) and the safety
toggles (docs/environments.md).

The page edits a *copy* of the settings. Nothing is applied until the Settings dialog is accepted:
:meth:`EnvironmentsPage.values` returns the new settings (or ``None`` when nothing changed) and
:attr:`EnvironmentsPage.changes` the host rewrites the user asked for (rename "Also update hosts now", delete
"Move those hosts to"). ``AppDialogs`` applies both. Cancel discards everything.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk, Pango  # type: ignore  # noqa: E402

from ...environment_hosts import Change, HostKey, HostValue, canonical, counts, rewrite, unlisted  # noqa: E402
from ...environments import (  # noqa: E402
    DEFAULT_ENVIRONMENTS,
    MAX_ENVIRONMENTS,
    PALETTE,
    Environment,
    EnvironmentRegistry,
    EnvironmentSettings,
    badge_text,
    edit_error,
    fold,
    move,
    name_error,
    parse_environment,
    remove,
    rename,
)
from ..i18n import _, ngettext  # noqa: E402
from ..tasks import run_task  # noqa: E402
from ..theme.tokens import environment_style  # noqa: E402
from ..widgets.icon_button import set_accessible_name  # noqa: E402
from ..widgets.forms import FormSection, entry, wrapped_label  # noqa: E402
from .base import BaseDialog, DialogSize, is_accept  # noqa: E402
from ..widgets.settings_forms import SettingsSection  # noqa: E402
from .settings_page_details import (  # noqa: E402
    action_row, add_action, wrap_action, environment_name, environment_list, register_environment_reset,
)

PAGE_ID = "environments"
SAFETY_LABELS: Tuple[Tuple[str, str], ...] = (
    ("mark_tabs", _("Mark session _tabs of protected environments")),
    ("header_chip", _("Show the environment in the session _header")),
    ("terminal_strip", _("Coloured _strip on top of protected terminals")),
    ("confirm_broadcast", _("Confirm before _broadcasting to protected sessions")),
    ("confirm_multirun", _("Confirm before _Run Command on protected hosts")),
    ("confirm_connect", _("Confirm before _connecting to protected hosts")),
)


def _escape(text: str) -> str:
    return GLib.markup_escape_text(text)


def dot_markup(color: str) -> str:
    return f'<span foreground="{color}">●</span>'


def badge_markup(env: Environment, color: str, dark: bool = False) -> str:
    style = environment_style(color, dark)
    return (f'<span background="{style.badge_bg}" foreground="{style.badge_fg}" weight="bold">'
            f" {_escape(badge_text(env))} </span>")


def _is_dark() -> bool:
    try:
        from ..theme.loader import get_theme_manager

        return bool(get_theme_manager().is_dark)
    except Exception:  # no theme manager
        return False


def _rgba(color: str) -> Gdk.RGBA:
    rgba = Gdk.RGBA()
    rgba.parse(color or PALETTE[3])
    return rgba


def _hex(rgba: Gdk.RGBA) -> str:
    return "#{:02X}{:02X}{:02X}".format(*(int(c * 255 + 0.5) for c in (rgba.red, rgba.green, rgba.blue)))


# ---------------------------------------------------------------------------------------------- add / edit
class EnvironmentEditDialog(BaseDialog):
    """Add or edit one environment (name with live validation, colour, badge, protected, aliases)."""

    def __init__(self, parent: Optional[Gtk.Window], settings: EnvironmentSettings,
                 env: Optional[Environment] = None, host_count: int = 0) -> None:
        BaseDialog.__init__(self, parent, _("Edit Environment") if env else _("Add Environment"),
                            size=DialogSize.SMALL, resizable=False)
        self._settings = settings
        self._original = env
        section = FormSection()
        self.name_entry = entry(env.name if env else "", _("Production"))
        self.name_entry.set_max_length(32)
        self.name_row = section.add(_("_Name"), self.name_entry)
        self.automatic_check = Gtk.CheckButton.new_with_mnemonic(_("_Automatic colour"))
        self.automatic_check.set_active(not (env and env.color))
        self.color_button = Gtk.ColorButton.new_with_rgba(_rgba(env.color if env and env.color else PALETTE[3]))
        self.color_button.set_halign(Gtk.Align.START)
        self.color_button.set_sensitive(not self.automatic_check.get_active())
        self.automatic_check.connect("toggled", lambda b: self.color_button.set_sensitive(not b.get_active()))
        colors = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        colors.pack_start(self.color_button, False, False, 0)
        colors.pack_start(self.automatic_check, False, False, 0)
        section.add(_("Co_lour"), colors)
        self.badge_entry = entry(env.badge if env else "", _("PROD"))
        self.badge_entry.set_max_length(4)
        self.badge_entry.set_width_chars(6)
        self.badge_entry.set_hexpand(False)
        section.add(_("_Badge"), self.badge_entry, help_text=_("Up to 4 letters; empty uses the name."))
        self.protected_check = Gtk.CheckButton.new_with_mnemonic(_("_Protected — production-like"))
        self.protected_check.set_active(bool(env and env.protected))
        section.add(_("Safety"), self.protected_check, help_text=_("Protected classification; connection and command protections are not yet enforced."))
        self.aliases_entry = entry(", ".join(env.aliases) if env else "", _("prod, live"))
        section.add(_("Al_iases"), self.aliases_entry,
                    help_text=_("Other spellings in existing hosts that map here (comma-separated)."))
        self.update_hosts_check = Gtk.CheckButton.new_with_mnemonic(
            ngettext("Also _update {n} host", "Also _update {n} hosts", host_count).format(n=host_count))
        self.update_hosts_check.set_no_show_all(env is None or host_count == 0)
        self.update_hosts_check.set_sensitive(False)
        section.add_widget(self.update_hosts_check)
        self.add_body(section)
        self.add_cancel()
        self.add_primary(_("_Save") if env else _("_Add"))
        self.set_initial_focus(self.name_entry)
        self.name_entry.connect("changed", lambda *_a: self._validate())
        self.aliases_entry.connect("changed", lambda *_a: self._validate())
        self.set_response_validator(lambda _response: self._validate(show=True))
        self._validate()

    def error(self) -> Optional[str]:
        """Why the current input cannot be saved (``None`` when it can)."""

        name = self.name_entry.get_text()
        problem = name_error(name)
        if problem:
            return problem
        own = fold(self._original.name) if self._original else None
        for other in self._settings.items:
            if fold(other.name) == own:
                continue
            if fold(name) in other.keys():
                return _("“{name}” is already used by {other}.").format(name=name.strip(), other=other.name)
        if self._original is None and len(self._settings.items) >= MAX_ENVIRONMENTS:
            return _("At most {n} environments can be defined.").format(n=MAX_ENVIRONMENTS)
        problem = edit_error(self._settings, self.environment(), self._original)
        return _(problem) if problem else None

    def _validate(self, show: bool = False) -> bool:
        problem = self.error()
        if self.primary_button is not None:
            self.primary_button.set_sensitive(problem is None)
        self.name_row.set_error(problem if (show or self.name_entry.get_text()) else None)
        renamed = self._original is not None and fold(self.name_entry.get_text()) != fold(self._original.name)
        self.update_hosts_check.set_sensitive(renamed)
        return problem is None

    def environment(self) -> Environment:
        aliases = tuple(dict.fromkeys(a.strip() for a in self.aliases_entry.get_text().split(",") if a.strip()))
        color = "" if self.automatic_check.get_active() else _hex(self.color_button.get_rgba())
        return Environment(self.name_entry.get_text().strip(), color, self.badge_entry.get_text().strip().upper(),
                           self.protected_check.get_active(), aliases)

    def ask(self) -> Optional[Tuple[Environment, bool]]:
        """``(environment, also update hosts)``, or ``None`` when cancelled."""

        self.show_all()
        try:
            if not is_accept(self.run()):
                return None
            return self.environment(), self.update_hosts_check.get_active() and self.update_hosts_check.get_sensitive()
        finally:
            self.destroy()


# -------------------------------------------------------------------------------------------------- remove
class EnvironmentRemoveDialog(BaseDialog):
    """Confirm removing an environment, and choose what happens to its hosts."""

    LEAVE = ""

    def __init__(self, parent: Optional[Gtk.Window], env: Environment, others: Sequence[Environment],
                 host_count: int) -> None:
        BaseDialog.__init__(self, parent, _("Remove Environment"), size=DialogSize.SMALL, resizable=False)
        text = ngettext("“{name}” is used by {n} host.", "“{name}” is used by {n} hosts.", host_count).format(
            name=env.name, n=host_count) if host_count else _("No host uses “{name}”.").format(name=env.name)
        self.add_body(wrapped_label(text))
        self.move_combo = Gtk.ComboBoxText()
        self.move_combo.append(self.LEAVE, _("(leave unlisted)"))
        for other in others:
            self.move_combo.append(other.name, other.name)
        self.move_combo.set_active_id(self.LEAVE)
        if host_count:
            section = FormSection()
            section.add(_("_Move those hosts to"), self.move_combo)
            self.add_body(section)
        self.add_cancel()
        self.add_primary(_("_Remove"), destructive=True)

    def ask(self) -> Optional[str]:
        """The environment to move the hosts to (``""``: leave them), or ``None`` when cancelled."""

        self.show_all()
        try:
            return (self.move_combo.get_active_id() or self.LEAVE) if is_accept(self.run()) else None
        finally:
            self.destroy()


# ---------------------------------------------------------------------------------------------- found in hosts
class FoundInHostsDialog(BaseDialog):
    """Unlisted values found in the hosts: add each as a new environment or as an alias of one."""

    NEW = "\x01new"  # not a valid name (control character); GTK ids cannot hold NUL

    def __init__(self, parent: Optional[Gtk.Window], found: Sequence[Tuple[str, int]],
                 environments: Sequence[Environment]) -> None:
        BaseDialog.__init__(self, parent, _("Environments Found in Hosts"), size=DialogSize.MEDIUM, height=420)
        self.add_body(wrapped_label(_("These values are used by hosts but are not in the list. Tick the ones to "
                                      "add; nothing changes until you confirm.")))
        grid = Gtk.Grid(column_spacing=12, row_spacing=6)
        self.rows: List[Tuple[str, Gtk.CheckButton, Gtk.ComboBoxText]] = []
        for index, (value, count) in enumerate(found):
            check = Gtk.CheckButton()
            text = Gtk.Label(label=value)
            text.set_ellipsize(Pango.EllipsizeMode.END)
            text.set_max_width_chars(18)
            text.set_xalign(0.0)
            check.add(text)
            check.set_tooltip_text(value)
            set_accessible_name(check, value)
            hosts = Gtk.Label(label=ngettext("{n} host", "{n} hosts", count).format(n=count))
            hosts.get_style_context().add_class("dim-label")
            combo = Gtk.ComboBoxText()
            combo.append(self.NEW, _("New environment"))
            for env in environments:
                combo.append(env.name, _("Alias of {name}").format(name=env.name))
            combo.set_active_id(self.NEW)
            set_accessible_name(combo, _("How to add {value}").format(value=value))
            grid.attach(check, 0, index, 1, 1)
            grid.attach(hosts, 1, index, 1, 1)
            grid.attach(combo, 2, index, 1, 1)
            self.rows.append((value, check, combo))
        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_vexpand(True)
        scroller.add(grid)
        self.add_body(scroller, expand=True)
        self.add_cancel()
        self.add_primary(_("_Add"))

    def choices(self) -> List[Tuple[str, Optional[str]]]:
        """``(value, alias of)`` for the ticked rows; ``alias of`` is ``None`` for a new environment."""

        result = []
        for value, check, combo in self.rows:
            if check.get_active():
                target = combo.get_active_id()
                result.append((value, None if target in (None, self.NEW) else target))
        return result

    def ask(self) -> Optional[List[Tuple[str, Optional[str]]]]:
        self.show_all()
        try:
            return self.choices() if is_accept(self.run()) else None
        finally:
            self.destroy()


class MatchDialog(BaseDialog):
    """"Match environments to the list": hosts whose text resolves (case, spaces, alias) but is not the exact name.

    One row per spelling (``old → new``, with its host count), ticked; nothing is written until Settings is
    applied."""

    def __init__(self, parent: Optional[Gtk.Window], changes: Sequence[Change]) -> None:
        BaseDialog.__init__(self, parent, _("Match Environments to the List"), size=DialogSize.MEDIUM, height=420)
        self.add_body(wrapped_label(_("These hosts use another spelling of an environment. Ticked rows are changed to "
                                      "the environment's name when you apply the settings.")))
        groups: Dict[Tuple[str, str], List[Change]] = {}
        for change in changes:
            groups.setdefault((change.old, change.new), []).append(change)
        grid = Gtk.Grid(column_spacing=12, row_spacing=6)
        self.rows: List[Tuple[Gtk.CheckButton, List[Change]]] = []
        for index, ((old, new), items) in enumerate(sorted(groups.items(), key=lambda kv: (kv[0][1], kv[0][0]))):
            check = Gtk.CheckButton()
            text = Gtk.Label(label=f"{old} → {new}")
            text.set_ellipsize(Pango.EllipsizeMode.END)
            text.set_max_width_chars(36)
            text.set_xalign(0.0)
            check.add(text)
            check.set_active(True)
            set_accessible_name(check, _("{old} to {new}").format(old=old, new=new))
            hosts = Gtk.Label(label=ngettext("{n} host", "{n} hosts", len(items)).format(n=len(items)))
            hosts.get_style_context().add_class("dim-label")
            grid.attach(check, 0, index, 1, 1)
            grid.attach(hosts, 1, index, 1, 1)
            self.rows.append((check, items))
        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_vexpand(True)
        scroller.add(grid)
        self.add_body(scroller, expand=True)
        self.add_cancel()
        self.add_primary(_("_Match"))

    def chosen(self) -> List[Change]:
        return [change for check, items in self.rows if check.get_active() for change in items]

    def ask(self) -> Optional[List[Change]]:
        self.show_all()
        try:
            return self.chosen() if is_accept(self.run()) else None
        finally:
            self.destroy()


def add_found(settings: EnvironmentSettings, choices: Sequence[Tuple[str, Optional[str]]]) -> EnvironmentSettings:
    """``settings`` with the chosen values added as environments or aliases (pure; limits respected)."""

    result = settings.copy()
    for value, alias_of in choices:
        registry = EnvironmentRegistry(result)
        if registry.resolve(value) is not None or name_error(value):
            continue
        if alias_of is None:
            if len(result.items) < MAX_ENVIRONMENTS:
                result.items.append(Environment(value.strip()))
            continue
        for index, env in enumerate(result.items):
            if fold(env.name) == fold(alias_of) and len(env.aliases) < 8:
                result.items[index] = replace(env, aliases=env.aliases + (value.strip(),))
    return result


# ------------------------------------------------------------------------------------------------------ page
class EnvironmentsPage:
    """The page's widgets and its working copy of the settings."""

    def __init__(self, layout, registry: EnvironmentRegistry, *, hosts: Sequence[HostValue] = (),
                 parent: Optional[Gtk.Window] = None, after: str = "appearance") -> None:
        self._initial = registry.settings
        self.settings = registry.settings.copy()
        self.changes: Dict[HostKey, Change] = {}
        self._hosts = list(hosts)
        self._counts: Optional[Dict[str, int]] = None
        self._parent = parent
        self._alive = True
        self._dark = _is_dark()
        self.page = layout.new_page(PAGE_ID, _("Environments"),
                                    _("Production, staging … : the environments hosts belong to, and the safety "
                                      "cues for protected ones."))
        if hasattr(layout, "move_page"):
            layout.move_page(PAGE_ID, after)
        self._build()
        register_environment_reset(layout, self.reset)
        self.page.connect("destroy", lambda *_args: setattr(self, "_alive", False))
        self._refresh()
        self._count_hosts()

    def _build(self) -> None:
        section = SettingsSection(_("Environments"))
        self.list = environment_list()
        self.list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.list.get_style_context().add_class("frame")
        self.list.connect("row-activated", lambda *_a: self.edit())
        self.list.connect("row-selected", lambda *_a: self._update_buttons())
        set_accessible_name(self.list, _("Environments"))
        self.empty = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.empty.pack_start(wrapped_label(_("No environments are defined. Hosts keep their environment text, "
                                              "and the environment features are hidden.")), False, False, 0)
        add_defaults = Gtk.Button.new_with_mnemonic(_("Add _defaults"))
        add_defaults.set_halign(Gtk.Align.START)
        add_defaults.connect("clicked", lambda *_a: self.reset(confirm=False))
        self.empty.pack_start(add_defaults, False, False, 0)
        self.empty.set_no_show_all(True)
        section.add_widget(self.list, full_width=True)
        section.add_widget(self.empty, full_width=True)

        buttons = action_row()
        self.add_button = Gtk.Button.new_with_mnemonic(_("_Add…"))
        self.edit_button = Gtk.Button.new_with_mnemonic(_("_Edit…"))
        self.remove_button = Gtk.Button.new_with_mnemonic(_("_Remove…"))
        self.up_button = Gtk.Button.new_from_icon_name("go-up-symbolic", Gtk.IconSize.BUTTON)
        self.down_button = Gtk.Button.new_from_icon_name("go-down-symbolic", Gtk.IconSize.BUTTON)
        set_accessible_name(self.up_button, _("Move up"))
        set_accessible_name(self.down_button, _("Move down"))
        self.up_button.set_tooltip_text(_("Move up"))
        self.down_button.set_tooltip_text(_("Move down"))
        self.add_button.connect("clicked", lambda *_a: self.add())
        self.edit_button.connect("clicked", lambda *_a: self.edit())
        self.remove_button.connect("clicked", lambda *_a: self.remove_selected())
        self.up_button.connect("clicked", lambda *_a: self.move_selected(-1))
        self.down_button.connect("clicked", lambda *_a: self.move_selected(1))
        for button in (self.add_button, self.edit_button, self.remove_button, self.up_button, self.down_button):
            add_action(buttons, button)
        section.add_widget(buttons, full_width=True)

        more = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        more.set_halign(Gtk.Align.START)
        self.found_button = Gtk.Button.new_with_mnemonic(_("Add environments _found in hosts…"))
        self.found_button.connect("clicked", lambda *_a: self.add_found_in_hosts())
        self.reset_button = Gtk.Button.new_with_mnemonic(_("Reset to _defaults"))
        self.reset_button.connect("clicked", lambda *_a: self.reset())
        self.match_button = Gtk.Button.new_with_mnemonic(_("_Match hosts to the list…"))
        self.match_button.connect("clicked", lambda *_a: self.match_hosts())
        more.pack_start(wrap_action(self.found_button), False, False, 0)
        more.pack_start(wrap_action(self.match_button), False, False, 0)
        more.pack_start(wrap_action(self.reset_button), False, False, 0)
        self.page.append(section)
        maintenance = SettingsSection(_("Host values"))
        maintenance.add_widget(more)
        self.page.append(maintenance)

        safety = SettingsSection(_("Safety"), _("These preferences are saved, but protected-session warnings and confirmations are not yet enforced."))
        self.safety_checks: Dict[str, Gtk.CheckButton] = {}
        for name, label in SAFETY_LABELS:
            check = Gtk.CheckButton.new_with_mnemonic(label)
            check.set_active(bool(getattr(self.settings, name)))
            check.connect("toggled", lambda button, key=name: setattr(self.settings, key, button.get_active()))
            safety.add_widget(check)
            self.safety_checks[name] = check
        self.page.append(safety)

    def _registry(self) -> EnvironmentRegistry:
        return EnvironmentRegistry(self.settings)

    def _count_hosts(self) -> None:
        if not self._hosts:
            self._counts = {}
            return
        hosts, registry = list(self._hosts), self._registry()
        run_task(counts, hosts, registry, name="sshm-env-count", on_result=self._counted)

    def _counted(self, result: Dict[str, int]) -> None:
        if not self._alive:
            return
        self._counts = result
        self._refresh()

    def host_count(self, env: Environment) -> int:
        return (self._counts or {}).get(env.name, 0)

    def _row(self, env: Environment, registry: EnvironmentRegistry) -> Gtk.ListBoxRow:
        color = registry.color_of(env)
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        for margin in (box.set_margin_start, box.set_margin_end, box.set_margin_top, box.set_margin_bottom):
            margin(4)
        dot = Gtk.Label()
        dot.set_markup(dot_markup(color))
        name = environment_name(env.name)
        badge = Gtk.Label()
        badge.set_markup(badge_markup(env, color, self._dark))
        box.pack_start(dot, False, False, 0)
        box.pack_start(name, True, True, 0)
        box.pack_start(badge, False, False, 0)
        if env.protected:
            marker = Gtk.Label(label=_("Protected"))
            marker.get_style_context().add_class("dim-label")
            box.pack_start(marker, False, False, 0)
        count = Gtk.Label(label="—" if self._counts is None else
                          ngettext("{n} host", "{n} hosts", self.host_count(env)).format(n=self.host_count(env)))
        count.get_style_context().add_class("dim-label")
        box.pack_end(count, False, False, 0)
        row = Gtk.ListBoxRow()
        row.add(box)
        row.env_name = env.name  # type: ignore[attr-defined]
        set_accessible_name(row, _("{name}, protected").format(name=env.name) if env.protected else env.name)
        return row

    def _refresh(self, select: Optional[str] = None) -> None:
        selected = select or self.selected_name()
        if self._counts is not None:  # after the first count (in a worker), recount for the edited list
            self._counts = counts(self._hosts, self._registry())
        for child in list(self.list.get_children()):
            self.list.remove(child)
        registry = self._registry()
        for env in self.settings.items:
            row = self._row(env, registry)
            self.list.add(row)
            if selected and env.name == selected:
                self.list.select_row(row)
        empty = not self.settings.items
        self.list.set_no_show_all(empty)
        self.list.set_visible(not empty)
        self.empty.set_no_show_all(not empty)
        if empty:
            self.empty.show_all()
        else:
            self.empty.hide()
            self.list.show_all()
        self._update_buttons()

    def selected_name(self) -> Optional[str]:
        row = self.list.get_selected_row()
        return getattr(row, "env_name", None) if row is not None else None

    def _selected(self) -> Optional[Environment]:
        name = self.selected_name()
        return next((env for env in self.settings.items if env.name == name), None)

    def _update_buttons(self) -> None:
        env = self._selected()
        index = self.settings.items.index(env) if env else -1
        self.edit_button.set_sensitive(env is not None)
        self.remove_button.set_sensitive(env is not None)
        self.up_button.set_sensitive(index > 0)
        self.down_button.set_sensitive(0 <= index < len(self.settings.items) - 1)
        self.add_button.set_sensitive(len(self.settings.items) < MAX_ENVIRONMENTS)
        self.found_button.set_sensitive(bool(self._hosts))
        self.match_button.set_sensitive(bool(self._hosts))

    # --------------------------------------------------------------- actions
    def add(self, dialog_factory: Callable[..., EnvironmentEditDialog] = EnvironmentEditDialog) -> None:
        answer = dialog_factory(self._parent, self.settings).ask()
        if answer is None:
            return
        env, _update = answer
        problem = edit_error(self.settings, env)
        if problem:
            self._message(_(problem))
            return
        normalized = parse_environment(env.to_dict())
        if normalized is None:
            return  # validation above reports invalid edits; defensive against a malformed dialog adapter
        self.settings.items.append(normalized)
        self._refresh(select=env.name)

    def edit(self, dialog_factory: Callable[..., EnvironmentEditDialog] = EnvironmentEditDialog) -> None:
        env = self._selected()
        if env is None:
            return
        answer = dialog_factory(self._parent, self.settings, env, self.host_count(env)).ask()
        if answer is None:
            return
        new, update_hosts = answer
        self.apply_edit(env, new, update_hosts)

    def apply_edit(self, old: Environment, new: Environment, update_hosts: bool = False) -> None:
        """Replace ``old`` by ``new``; a rename keeps the old name as an alias (pure on the working copy)."""

        before = self._registry()
        index = self.settings.items.index(old)
        problem = edit_error(self.settings, new, old)
        if problem:
            self._message(_(problem))
            return
        normalized = parse_environment(new.to_dict())
        if normalized is None:
            return  # invalid edits were already reported above
        new = normalized
        candidate = self.settings.copy()
        candidate.items[index] = replace(new, name=old.name)
        if new.name != old.name:
            candidate = rename(candidate, old.name, new.name)
            if update_hosts:
                self._record(rewrite(self._hosts, before, old.name, new.name))
        self.settings = candidate
        self._refresh(select=new.name)

    def remove_selected(self, dialog_factory: Callable[..., EnvironmentRemoveDialog] = EnvironmentRemoveDialog) -> None:
        env = self._selected()
        if env is None:
            return
        others = [e for e in self.settings.items if e.name != env.name]
        target = dialog_factory(self._parent, env, others, self.host_count(env)).ask()
        if target is None:
            return
        self.apply_remove(env, target)

    def apply_remove(self, env: Environment, move_to: str = "") -> None:
        before = self._registry()
        if move_to:
            self._record(rewrite(self._hosts, before, env.name, move_to))
        self.settings = remove(self.settings, env.name)
        self._refresh()

    def move_selected(self, offset: int) -> None:
        name = self.selected_name()
        if name:
            self.settings = move(self.settings, name, offset)
            self._refresh(select=name)

    def reset(self, confirm: bool = True) -> None:
        if confirm and not self._confirm(_("Reset the environments to the defaults?"),
                                         _("Your environments are replaced by Production, Staging and Development. "
                                           "Hosts keep their environment text.")):
            return
        self.changes.clear()  # Reset promises to preserve every host's existing raw Environment.
        self.settings.items = list(DEFAULT_ENVIRONMENTS)
        self._refresh()

    def add_found_in_hosts(self, dialog_factory: Callable[..., FoundInHostsDialog] = FoundInHostsDialog) -> None:
        found = unlisted(self._hosts, self._registry())
        if not found:
            self._message(_("Every environment used by the hosts is in the list."))
            return
        choices = dialog_factory(self._parent, found, list(self.settings.items)).ask()
        if choices:
            self.settings = add_found(self.settings, choices)
            self._refresh()

    def match_hosts(self, dialog_factory: Callable[..., MatchDialog] = MatchDialog) -> None:
        """Offer the canonical names (computed with ``run_task``); the rows chosen are written on Apply."""

        hosts, registry = list(self._hosts), self._registry()
        run_task(canonical, hosts, registry, name="sshm-env-match",
                 on_result=lambda changes: self._matched(changes, dialog_factory))

    def _matched(self, changes: Sequence[Change], dialog_factory: Callable[..., MatchDialog] = MatchDialog) -> None:
        if not self._alive:
            return
        if not changes:
            self._message(_("Every host already uses the exact name of its environment."))
            return
        chosen = dialog_factory(self._parent, changes).ask()
        if chosen:
            self._record(chosen)

    def _record(self, changes: Sequence[Change]) -> None:
        for change in changes:
            previous = self.changes.get(change.key)
            self.changes[change.key] = replace(previous or change, new=change.new)

    def _confirm(self, title: str, text: str) -> bool:
        dialog = Gtk.MessageDialog(transient_for=self._parent, modal=True, message_type=Gtk.MessageType.QUESTION,
                                   buttons=Gtk.ButtonsType.OK_CANCEL, text=title)
        dialog.format_secondary_text(text)
        try:
            return dialog.run() == Gtk.ResponseType.OK
        finally:
            dialog.destroy()

    def _message(self, text: str) -> None:
        dialog = Gtk.MessageDialog(transient_for=self._parent, modal=True, message_type=Gtk.MessageType.INFO,
                                   buttons=Gtk.ButtonsType.OK, text=text)
        try:
            dialog.run()
        finally:
            dialog.destroy()

    # ---------------------------------------------------------------- result
    def values(self) -> Optional[EnvironmentSettings]:
        """The new settings, or ``None`` when nothing changed."""

        return None if self.settings == self._initial else self.settings.copy()

    def host_changes(self) -> List[Change]:
        return [change for change in self.changes.values() if change.old != change.new]


__all__ = ["EnvironmentEditDialog", "EnvironmentRemoveDialog", "EnvironmentsPage", "FoundInHostsDialog", "MatchDialog",
           "PAGE_ID", "add_found"]
