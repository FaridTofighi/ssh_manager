"""Native ad-hoc connection form; parsing and authentication belong to its caller."""

from __future__ import annotations

from typing import Callable, Optional, Sequence

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # type: ignore  # noqa: E402

from ... import protocols  # noqa: E402
from ...secure_store import SecureStoreError  # noqa: E402
from ..constants import Icons  # noqa: E402
from ..i18n import _, ngettext  # noqa: E402
from ..quick_connect import CredentialChoice, QuickConnectRequest, form_request  # noqa: E402
from ..theme.tokens import Size, Space  # noqa: E402
from ..validation import validate_port, validate_required  # noqa: E402
from ..widgets.forms import entry, wrapped_label  # noqa: E402
from ..widgets.icon_button import set_accessible_name  # noqa: E402
from ..widgets.icons import make_icon  # noqa: E402
from ..widgets.searchable_list import SearchableList  # noqa: E402
from ..widgets.secret_entry import SecretEntry  # noqa: E402
from ..widgets.settings_forms import ChoiceCards, SettingsSection  # noqa: E402
from .base import BaseDialog, DialogSize, is_accept  # noqa: E402
from .files import choose_open_file  # noqa: E402


class _CredentialList(SearchableList):
    """Searching may retain a selected ID, but never chooses a replacement."""

    def refilter(self, select: Optional[str] = None) -> None:
        selected = self.selected()
        wanted = select if select is not None else selected[0] if selected else None
        super().refilter(select=wanted)
        if wanted is None or not self.select_value(wanted):
            self.view.get_selection().unselect_all()


class QuickConnectDialog(BaseDialog):
    """Collect a request without resolving secrets, persisting or connecting."""

    def __init__(
        self, parent: Gtk.Window, *, credentials: Callable[[], Sequence[CredentialChoice]],
        manage_credentials: Callable[[], None], validate: Callable[[QuickConnectRequest], Optional[str]],
    ) -> None:
        super().__init__(parent, _("Quick connect"), size=DialogSize.LARGE, height=680)
        self.get_style_context().add_class("settings-window")
        self._credentials = credentials
        self._manage_credentials = manage_credentials
        self._validate = validate
        self._choices: tuple[CredentialChoice, ...] = ()
        self._closed = False
        self._refreshing = False
        self._managing = False
        self._submitted: Optional[QuickConnectRequest] = None
        _connection_fields(self)
        _authentication_fields(self)
        self.add_body(wrapped_label(
            _("This connection does not create an Inventory host. Save to Inventory is available after opening it."),
            css_class="dim-label",
        ))
        self.feedback = wrapped_label(css_class="form-error")
        set_accessible_name(self.feedback, _("Connection validation"))
        self.feedback.set_no_show_all(True)
        self.add_body(self.feedback)
        self.add_cancel()
        self.add_primary(_("_Connect"))
        self.set_response_validator(self._accept)
        self.set_initial_focus(self.target)
        self.connect("destroy", self._destroyed)
        self.connect("focus-in-event", self._focused)
        self.protocol.connect("changed", self._configuration_changed)
        self.target.connect("changed", self._configuration_changed)
        for button in self.auth_source.buttons.values():
            button.connect("toggled", self._configuration_changed)
        self.show_all()
        self._configuration_changed()

    def _configuration_changed(self, *_args) -> None:
        if self._closed:
            return
        self.feedback.hide()
        saved = self.auth_source.get_active_id() == "saved"
        self.manual_section.set_visible(not saved)
        self.saved_section.set_visible(saved)
        if saved:
            self.password.set_text("")
            self.refresh_credentials()
        protocol = self.protocol.get_active_id() or "auto"
        # This only controls presentation. The authoritative parser validates
        # URLs, aliases and all overrides when Connect is pressed.
        if protocol == "auto" and "://" in self.target.get_text():
            protocol = self.target.get_text().split("://", 1)[0].strip().lower()
        kind = protocols.get(protocol)
        keys = protocol == "auto" or bool(kind and kind.supports_keys)
        self.key_section.set_visible(not saved and keys)
        self.credential_list.set_sensitive(protocol == "auto" or bool(kind and kind.supports_credentials))

    def refresh_credentials(self) -> None:
        """Refresh metadata only; keep a still-visible ID and never pick another."""
        if self._closed or self._refreshing or self._managing:
            return
        self._refreshing = True
        try:
            choices = tuple(self._credentials())
            if self._closed:
                return
            if choices == self._choices:
                return
            previous = self.credential_list.selected()
            self._choices = choices
            self.credential_list.set_items(
                [(c.id, _("{name} — {user} · Username and password").format(name=c.name, user=c.username))
                 for c in choices], initial=previous[0] if previous else None,
            )
            if previous and not self.credential_list.selected():
                self.set_error(_("The selected credential is no longer available. Select a credential to continue."))
        except SecureStoreError:
            if not self._closed:
                self._choices = ()
                self.credential_list.set_items(())
                self.set_error(_("Credentials are unavailable. Open Manage credentials to review or unlock the store."))
        finally:
            self._refreshing = False

    def _focused(self, *_args) -> bool:
        if self.auth_source.get_active_id() == "saved":
            self.refresh_credentials()
        return False

    def _manage(self, *_args) -> None:
        if self._closed or self._managing:
            return
        self._managing = True
        try:
            self._manage_credentials()
        finally:
            self._managing = False
            self.refresh_credentials()

    def _browse_key(self, *_args) -> None:
        path = choose_open_file(self, _("Choose private key"))
        if path and not self._closed:
            self.identity_file.set_text(path)

    def set_error(self, message: str) -> None:
        if not self._closed:
            self.feedback.set_text(message)
            self.feedback.set_visible(bool(message))

    def request(self) -> Optional[QuickConnectRequest]:
        if self._closed:
            return None
        if self.auth_source.get_active_id() == "saved":
            self.refresh_credentials()
        if self._closed:
            return None
        if not self.target_row.validate():
            self.target.grab_focus()
            return None
        if self.port.get_text().strip() and not self.port_row.validate():
            self.port.grab_focus()
            return None
        selected = self.credential_list.selected()
        request = form_request(
            target=self.target.get_text(), protocol=self.protocol.get_active_id() or "auto",
            port=self.port.get_text(), auth_source=self.auth_source.get_active_id() or "manual",
            credential_id=selected[0] if selected else "", username=self.username.get_text(),
            password=self.password.get_text(),
            identity_file=self.identity_file.get_text() if self.key_section.get_visible() else "",
        )
        if request.auth_source == "saved" and not request.credential_id:
            self.set_error(_("Select an available saved credential."))
            self.credential_list.entry.grab_focus()
            return None
        message = self._validate(request)
        if self._closed:
            return None
        self.set_error(message or "")
        return None if message else request

    def _accept(self, response: int) -> bool:
        if not is_accept(response):
            return True
        self._submitted = self.request()
        return self._submitted is not None

    def ask(self) -> Optional[QuickConnectRequest]:
        """Convenience lifecycle; callers may also run/request/destroy explicitly."""
        try:
            return self._submitted if is_accept(self.run()) else None
        finally:
            self.destroy()

    def _destroyed(self, *_args) -> None:
        self._closed = True
        self._submitted = None
        self.password.set_text("")


def _connection_fields(dialog: QuickConnectDialog) -> None:
    identity = Gtk.Box(spacing=Space.S)
    identity.pack_start(make_icon(Icons.CONNECT, Size.ICON), False, False, 0)
    identity.pack_start(wrapped_label(_("Open a temporary remote session using manual details or a saved credential.")),
                        True, True, 0)
    dialog.add_body(identity)
    section = SettingsSection(_("Connection details"))
    dialog.target = entry(placeholder=_("[user@]host[:port], connection URL, or saved alias"))
    dialog.target_row = section.add(
        _("_Address or alias"), dialog.target,
        help_text=_("Automatic preserves connection URLs and their options, saved aliases and host:3389 detection."),
        validator=lambda value: validate_required(value.strip(), _("Address or alias")),
    )
    dialog.protocol = Gtk.ComboBoxText()
    dialog.protocol.append("auto", _("Automatic — use address or URL"))
    for kind in protocols.all_kinds():
        dialog.protocol.append(kind.id, _(kind.label))
    dialog.protocol.set_active_id("auto")
    section.add(_("_Protocol"), dialog.protocol)
    dialog.port = entry(placeholder=_("Use address or protocol default"))
    dialog.port_row = section.add(_("P_ort override"), dialog.port, validator=validate_port,
                                  help_text=_("Optional. Changing protocol never rewrites this value."))
    dialog.add_body(section)


def _authentication_fields(dialog: QuickConnectDialog) -> None:
    source = SettingsSection(_("Authentication source"))
    dialog.auth_source = ChoiceCards([
        ("saved", _("Use saved credentials"), "dialog-password-symbolic"),
        ("manual", _("Enter manually"), "document-edit-symbolic"),
    ], "manual")
    source.add_widget(dialog.auth_source)
    dialog.auth_source.buttons["saved"].set_tooltip_text(_("Select an existing credential from your credential store."))
    dialog.auth_source.buttons["manual"].set_tooltip_text(_("Provide authentication details for this session."))
    dialog.add_body(source)
    dialog.saved_section = SettingsSection(_("Saved credential"), _("Only names and usernames are shown. Passwords are resolved securely when connecting."))
    dialog.credential_list = _CredentialList(
        search_label=_("Search credentials"), list_label=_("Saved credentials"),
        placeholder=_("Search credential names or usernames…"),
        min_height=Size.ICON_BUTTON * 4,
        count_text=lambda shown, total, filtered: (
            _("No matching credentials") if filtered and not shown else
            _("No saved credentials") if not total else
            ngettext("{n} credential", "{n} credentials", shown).format(n=shown)),
    )
    dialog.credential_list.entry.set_activates_default(False)
    dialog.credential_list.view.set_tooltip_column(0)
    dialog.saved_section.add_widget(dialog.credential_list)
    manage = Gtk.Button.new_with_mnemonic(_("_Manage credentials…"))
    manage.connect("clicked", dialog._manage)
    dialog.saved_section.add_widget(manage)
    dialog.manual_section = SettingsSection(
        _("Manual authentication"),
        _("Leave fields empty to retain the address's authentication details and normal interactive authentication."),
    )
    dialog.username = entry(placeholder=_("Username (optional)"))
    dialog.manual_section.add(_("_Username"), dialog.username)
    dialog.password = SecretEntry(_("Password (optional)"))
    dialog.manual_section.add(_("_Password"), dialog.password,
                              help_text=_("Used for this session; not automatically saved."))
    dialog.key_section = SettingsSection(_("Private key"),
                                        _("Optional for SSH and SFTP. Leave empty to retain normal key and agent behavior."))
    key = Gtk.Box(spacing=Space.S)
    dialog.identity_file = entry(placeholder=_("Private-key file path"))
    set_accessible_name(dialog.identity_file, _("Private key"))
    key.pack_start(dialog.identity_file, True, True, 0)
    browse = Gtk.Button.new_with_mnemonic(_("_Browse…"))
    browse.connect("clicked", dialog._browse_key)
    key.pack_start(browse, False, False, 0)
    dialog.key_section.add(_("Private _key"), key)
    for section in (dialog.saved_section, dialog.manual_section, dialog.key_section):
        dialog.add_body(section)
        section.show_all()
        section.set_no_show_all(True)
