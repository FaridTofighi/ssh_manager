"""Dialogs for reusable credentials (username/password pairs)."""

from __future__ import annotations

from typing import Optional, Tuple

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # type: ignore  # noqa: E402

from ...credentials import Credential, CredentialStore  # noqa: E402
from ...secure_store import SecureStoreError  # noqa: E402
from ..constants import Icons  # noqa: E402
from ..i18n import _  # noqa: E402
from ..theme.tokens import Level  # noqa: E402
from ..validation import validate_required  # noqa: E402
from ..widgets.forms import FormSection as FormSection, entry  # noqa: E402
from ..widgets.secret_entry import SecretEntry  # noqa: E402
from .base import BaseDialog, DialogSize, is_accept  # noqa: E402
from .confirm import confirm, show_message  # noqa: E402
from ..widgets.management import configure_dialog  # noqa: E402
from ..widgets.settings_forms import SettingsSection  # noqa: E402
from .credential_presentation import CredentialPresentation  # noqa: E402
from .list_manager import ListManagerDialog  # noqa: E402


class CredentialEditDialog(BaseDialog):
    """Add or edit a stored credential."""

    def __init__(self, parent: Gtk.Window, credential: Optional[Credential] = None) -> None:
        title = _("Edit Credential") if credential else _("New Credential")
        BaseDialog.__init__(self, parent, title, size=DialogSize.SMALL, resizable=False)
        self._editing = credential is not None

        section = _account_section(self, title)
        self.name_entry = entry(credential.name if credential else "", _("e.g. Production"))
        self._name_row = section.add(
            _("_Name"), self.name_entry, validator=lambda v: validate_required(v, _("Name"))
        )
        self.user_entry = entry(credential.username if credential else "", _("Username"))
        self._user_row = section.add(
            _("_Username"), self.user_entry, validator=lambda v: validate_required(v, _("Username"))
        )
        self.pass_secret = SecretEntry(_("Password"), generate=True)
        self.pass_entry = self.pass_secret.entry
        self.pass_entry.set_width_chars(12)  # beside its two buttons the default minimum widened the dialog
        self._pass_row = section.add(
            _("_Password"),
            self.pass_secret,
            help_text=_("Leave empty to keep the current password.") if credential else "",
            validator=None if credential else (lambda v: validate_required(v, _("Password"))),
        )
        self.add_body(section)

        self.add_cancel()
        self.add_primary(_("_Save"))
        self.set_response_validator(lambda r: not is_accept(r) or section.validate())
        self.set_initial_focus(self.name_entry)
        self.show_all()

    def values(self) -> Optional[Tuple[str, str, Optional[str]]]:
        """``(name, username, password_or_None)`` or ``None`` when invalid."""

        name = self.name_entry.get_text().strip()
        user = self.user_entry.get_text().strip()
        password = self.pass_entry.get_text()
        valid = self._name_row.validate() & self._user_row.validate()
        if not self._editing and not password:
            self._pass_row.set_error(_("Password is required."))
            valid = False
        if not valid or not name or not user:
            return None
        return name, user, password or None


class CredentialManagerDialog(ListManagerDialog):
    """List, add, edit and delete reusable credentials."""

    def __init__(self, parent: Gtk.Window, store: CredentialStore) -> None:
        ListManagerDialog.__init__(
            self,
            parent,
            _("Credentials"),
            [_("Name"), _("Username")],
            empty_icon=Icons.CREDENTIALS,
            empty_title=_("No saved credentials"),
            empty_description=_("Save a username and password once and reuse it for many hosts."),
            add_label=_("_Add Credential…"),
            size=DialogSize.LARGE, height=680,
        )
        self._store = store
        self.export_button: Gtk.Button
        self.import_button: Gtk.Button
        _transfer_actions(self)
        self._presentation = CredentialPresentation(self)
        self.refresh()

    def load_rows(self):
        return self._presentation.rows()

    def refresh(self) -> None:
        super().refresh()
        self._presentation.refreshed()

    def _show_store_error(self, message: str, exc: SecureStoreError) -> None:
        show_message(self, message, str(exc), level=Level.ERROR)

    def _run_editor(self, credential: Optional[Credential]) -> Optional[Tuple[str, str, Optional[str]]]:
        dialog = CredentialEditDialog(self, credential)
        try:
            if not is_accept(dialog.run()):
                return None
            return dialog.values()
        finally:
            dialog.destroy()

    def on_add(self) -> None:
        values = self._run_editor(None)
        if not values or values[2] is None:
            return
        name, user, password = values
        try:
            created = self._store.add(name, user, password)
        except SecureStoreError as exc:
            self._show_store_error(_("Could not save the credential."), exc)
            return
        self.refresh()
        self.select_id(created.id)

    def on_export(self) -> None:
        from .credentials_transfer import run_export

        run_export(self, self._store)

    def on_import(self) -> None:
        from .credentials_transfer import run_import

        if run_import(self, self._store) is not None:
            self.refresh()

    def on_edit(self, item_id: str) -> None:
        cred = self._store.get(item_id)
        if not cred:
            return
        values = self._run_editor(cred)
        if not values:
            return
        name, user, password = values
        try:
            self._store.update(cred.id, name, user, password=password)
        except SecureStoreError as exc:
            self._show_store_error(_("Could not update the credential."), exc)
            return
        self.refresh()

    def on_delete(self, item_id: str) -> None:
        cred = self._store.get(item_id)
        if not cred:
            self.refresh()
            return
        if not confirm(
            self,
            _("Delete credential “{name}”?").format(name=cred.name),
            _("The stored username and password are removed and any hosts using it are unbound."),
            confirm_label=_("_Delete Credential"),
            destructive=True,
        ):
            return
        try:
            self._store.delete(item_id)
        except SecureStoreError as exc:
            self._show_store_error(_("Could not delete the credential."), exc)
            return
        self.refresh()


def _account_section(dialog: CredentialEditDialog, title: str) -> SettingsSection:
    configure_dialog(dialog, title, _("Save a reusable username and password for your hosts."), Icons.CREDENTIALS)
    return SettingsSection(_("Account details"))


def _transfer_actions(dialog: CredentialManagerDialog) -> None:
    dialog.export_button = Gtk.Button.new_with_mnemonic(_("E_xport…"))
    dialog.export_button.set_tooltip_text(_("Save the credentials and their passwords in a file encrypted with a "
                                          "passphrase"))
    dialog.export_button.connect("clicked", lambda *_a: dialog.on_export())
    dialog.import_button = Gtk.Button.new_with_mnemonic(_("_Import…"))
    dialog.import_button.set_tooltip_text(_("Add credentials from an exported file"))
    dialog.import_button.connect("clicked", lambda *_a: dialog.on_import())
    for button in (dialog.export_button, dialog.import_button):
        dialog.toolbar.pack_start(button, False, False, 0)
