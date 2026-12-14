"""Explicit manual synchronization; never claims remote password-change verification."""
from __future__ import annotations

import logging
from typing import Callable

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, GObject, Gtk  # noqa: E402

from ..i18n import _  # noqa: E402
from ..widgets.forms import wrapped_label  # noqa: E402
from ..widgets.secret_entry import SecretEntry  # noqa: E402
from .base import BaseDialog, DialogSize, is_accept  # noqa: E402


LOGGER = logging.getLogger(__name__)


class CredentialSyncDialog(BaseDialog):
    """Application-owned, default-deny manual entry; secrets never enter VTE."""

    def __init__(self, parent: Gtk.Window, name: str, username: str, remote: str,
                 save: Callable[[str], str | None]) -> None:
        super().__init__(parent, _("Update saved credential?"), size=DialogSize.MEDIUM)
        self._save = save
        self._timeout = 0
        self.add_body(wrapped_label(_(
            "Ophion cannot verify a remote password change. Only continue if you independently "
            "confirmed it succeeded. Re-enter the accepted password to update this saved credential locally.")))
        self.add_body(wrapped_label(_("Credential: {name}\nUsername: {user}\nRemote host: {remote}").format(
            name=name, user=username, remote=remote)))
        self.add_body(wrapped_label(_(
            "Future connections using this credential will use the new password. "
            "This does not change passwords on other remote hosts.")))
        self.confirmed = Gtk.CheckButton.new_with_mnemonic(_("I independently confirmed the remote password _change"))
        self.confirmed.get_child().set_line_wrap(True)
        self.confirmed.get_child().set_max_width_chars(48)
        self.add_body(self.confirmed)
        self.secret = self._secret_field(_("New password"))
        self.repeat = self._secret_field(_("Confirm new password"))
        self.error = wrapped_label(css_class="form-error")
        self.error.set_no_show_all(True)
        self.add_body(self.error)
        self.keep = self.add_cancel(_("_Keep unchanged"))
        self.update = self.add_primary(_("_Update credential"), default=False)
        self.keep.set_can_default(True)
        self.set_default_response(Gtk.ResponseType.CANCEL)
        self.set_initial_focus(self.keep)
        self.confirmed.connect("toggled", self._validate)
        self.connect("response", self._respond)
        self.connect("destroy", self._clear)
        self._timeout = GLib.timeout_add_seconds(300, self._expire)
        self.show_all()
        self._validate()

    def _secret_field(self, label: str) -> SecretEntry:
        self.add_body(wrapped_label(label))
        field = SecretEntry(label, activates_default=False)
        field.entry.get_accessible().set_name(label)
        # This is synchronization confirmation, not a secret-reveal/copy tool.
        field._reveal.set_no_show_all(True)
        field._reveal.hide()
        for signal in ("copy-clipboard", "cut-clipboard"):
            field.entry.connect(signal, lambda entry, s=signal: GObject.signal_stop_emission_by_name(entry, s))
        field.entry.connect("changed", self._validate)
        self.add_body(field)
        return field

    def _validate(self, *_args) -> bool:
        if not hasattr(self, "update"):
            return False
        valid = (self.confirmed.get_active() and bool(self.secret.get_text())
                 and self.secret.get_text() == self.repeat.get_text())
        self.update.set_sensitive(valid and self._save is not None)
        return valid

    def _respond(self, _dialog, response: int) -> None:
        if not is_accept(response):
            self.destroy()
            return
        if self._save is None or not self._validate():
            return
        password = self.secret.get_text()
        self.secret.set_text("")
        self.repeat.set_text("")
        save, self._save = self._save, None  # single submission; errors require reopening
        try:
            error = save(password)
        except Exception:
            LOGGER.error("Credential synchronization could not be confirmed; inspect saved storage before retrying")
            error = _("The local update could not be confirmed. Review the saved credential before retrying. The remote password was not rolled back.")
        finally:
            password = ""
        if error:
            self.error.set_text(error)
            self.error.show()
            self.update.set_sensitive(False)
        else:
            self.destroy()

    def _expire(self) -> bool:
        self._timeout = 0
        self.destroy()
        return GLib.SOURCE_REMOVE

    def _clear(self, *_args) -> None:
        self._save = None
        self.secret.set_text("")
        self.repeat.set_text("")
        if self._timeout:
            GLib.source_remove(self._timeout)
            self._timeout = 0
