"""Export as an Ophion file (``*.ophion``): what to export, what to include, an optional passphrase.

One page. The scope is the whole inventory, the selected group (with its
subgroups) or the selected hosts. The passphrase is typed twice, checked for
strength and never stored; without one a notice says that the file lists
servers, users and settings but no passwords.
"""

from __future__ import annotations

from typing import Optional, Tuple

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # type: ignore  # noqa: E402

from ...exporters.native import ExportOptions  # noqa: E402
from ..i18n import _, ngettext as ngettext  # noqa: E402
from ..widgets.forms import FormSection as FormSection, wrapped_label  # noqa: E402
from ..widgets.icon_button import set_accessible_name as set_accessible_name  # noqa: E402
from ..widgets.secret_entry import SecretEntry as SecretEntry  # noqa: E402
from ..widgets.settings_forms import SettingsSection  # noqa: E402
from ..widgets.management import configure_dialog  # noqa: E402
from ..constants import Icons  # noqa: E402
from .native_export_content import scope_section, protection_fields, privacy_section  # noqa: E402
from .native_environment_options import export_checks  # noqa: E402
from .base import BaseDialog, DialogSize, is_accept  # noqa: E402

MIN_PASSPHRASE = 8


def passphrase_strength(text: str) -> Tuple[int, str]:
    """``(0–3, hint)``: length and the kinds of characters (a hint, not a guarantee)."""

    if not text:
        return 0, ""
    kinds = sum(bool(test) for test in (any(c.islower() for c in text), any(c.isupper() for c in text),
                                        any(c.isdigit() for c in text), any(not c.isalnum() for c in text)))
    if len(text) < MIN_PASSPHRASE:
        return 0, _("Too short: use at least {n} characters.").format(n=MIN_PASSPHRASE)
    if len(text) >= 16 or (len(text) >= 12 and kinds >= 3):
        return 3, _("Strong.")
    if len(text) >= 12 or kinds >= 3:
        return 2, _("Fair: a longer passphrase is better.")
    return 1, _("Weak: use more words, or mix letters, digits and symbols.")


class NativeExportDialog(BaseDialog):
    """``values()`` → ``(scope, ExportOptions, passphrase or None)``."""

    def __init__(self, parent: Optional[Gtk.Window], *, group_label: str = "", host_count: int = 0,
                 scope: str = "all", has_smart_groups: bool = False) -> None:
        BaseDialog.__init__(self, parent, _("Export as Ophion File"), size=DialogSize.MEDIUM)
        configure_dialog(self, _("Export inventory"),
                         _("Create a portable Ophion file. Choose its scope, metadata and protection."), Icons.SAVE)
        what, cards = scope_section(group_label, host_count, scope)
        self.all_radio = cards.buttons["all"]
        self.group_radio = cards.buttons["groups"]
        self.hosts_radio = cards.buttons["hosts"]
        self.add_body(what)
        include = SettingsSection(_("Included metadata"),
                                  _("These options change the exported copy only."))
        (self.colors_check, self.notes_check, self.credentials_check,
         self.smart_check, self.environments_check) = export_checks(parent, include, has_smart_groups)
        self.add_body(include)
        protect = SettingsSection(_("File protection"),
                                  _("A passphrase encrypts the file; keep it separately so you can import it later."))
        self.protect_check = Gtk.CheckButton.new_with_mnemonic(_("_Protect with a passphrase (recommended)"))
        protect.add_widget(self.protect_check)
        self.passphrase_fields, self.pass1, self.pass2, self.strength = protection_fields(protect)
        self.error = wrapped_label(css_class="form-error")
        set_accessible_name(self.error, _("Export validation"))
        protect.add_widget(self.error)
        self.add_body(protect)
        privacy, self.notice = privacy_section()
        self.add_body(privacy)
        self.protect_check.connect("toggled", lambda *_a: self._sync())
        for entry in (self.pass1, self.pass2):
            entry.entry.connect("changed", lambda *_a: self._sync())
        self.add_cancel()
        self.add_primary(_("_Export…"))
        self.set_initial_focus(cards.buttons.get(scope, self.all_radio))
        self.set_response_validator(lambda response: not is_accept(response) or self._valid())
        self.connect("destroy", lambda *_a: self.forget())
        self.show_all()
        self._sync()

    def _sync(self) -> None:
        protect = self.protect_check.get_active()
        for entry in (self.pass1, self.pass2):
            entry.set_sensitive(protect)
        self.passphrase_fields.set_visible(protect)
        self.notice.set_text(_("The file will be encrypted with your passphrase. It still contains inventory details.")
                             if protect else _("This file is not encrypted. It lists your servers, users and settings. "
                                              "It contains no passwords."))
        self.strength.set_text(passphrase_strength(self.pass1.get_text())[1] if protect else "")
        self.error.set_text("")

    def _valid(self) -> bool:
        selected = next((radio for radio in (self.all_radio, self.group_radio, self.hosts_radio)
                         if radio.get_active()), None)
        if selected is None or not selected.get_sensitive():
            self.error.set_text(_("Select an available export scope."))
            return False
        if not self.protect_check.get_active():
            return True
        first, second = self.pass1.get_text(), self.pass2.get_text()
        if len(first) < MIN_PASSPHRASE:
            self.error.set_text(_("The passphrase is too short."))
            return False
        if first != second:
            self.error.set_text(_("The two passphrases differ."))
            return False
        return True

    def values(self) -> Tuple[str, ExportOptions, Optional[str]]:
        scope = "groups" if self.group_radio.get_active() else "hosts" if self.hosts_radio.get_active() else "all"
        options = ExportOptions(colors=self.colors_check.get_active(), notes=self.notes_check.get_active(),
                                credential_refs=self.credentials_check.get_active(),
                                smart_groups=self.smart_check.get_active(), environments=self.environments_check.get_active())
        passphrase = self.pass1.get_text() if self.protect_check.get_active() else None
        return scope, options, passphrase

    def forget(self) -> None:
        for entry in (self.pass1, self.pass2):
            entry.set_text("")


__all__ = ["NativeExportDialog", "passphrase_strength"]
