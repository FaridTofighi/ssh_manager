"""Native Settings page composition; values and persistence remain with their owners."""
from __future__ import annotations
from typing import TYPE_CHECKING
from gi.repository import Gtk
from ..i18n import _
from ..widgets.forms import entry
from .preferences_controls import (
    _spin,
)
if TYPE_CHECKING:
    from .preferences import PreferencesDialog

def build_connection(self: PreferencesDialog) -> None:
    settings = self._settings
    page = self.layout.new_page("connection", _("Connection"), _("Timeouts, passwords and the connection backend."))
    timeouts = self._section(page, _("Timeouts"), _("Seconds before giving up."))
    self._connect_timeout_spin = _spin(1.0, 600.0, 1.0, settings.connect_timeout, 1)
    self._auth_timeout_spin = _spin(1.0, 600.0, 1.0, settings.auth_timeout, 1)
    self._banner_timeout_spin = _spin(1.0, 600.0, 1.0, settings.banner_timeout, 1)
    timeouts.add(_("_Connection"), self._connect_timeout_spin, label_group=self._labels)
    timeouts.add(_("_Authentication"), self._auth_timeout_spin, label_group=self._labels)
    timeouts.add(_("_Banner"), self._banner_timeout_spin, label_group=self._labels)

    behaviour = self._section(page, _("Behavior"))
    self._paramiko_check = Gtk.CheckButton.new_with_mnemonic(_("Use the _Paramiko + VTE backend (experimental)"))
    self._paramiko_check.set_active(settings.use_paramiko_vte)
    self._paramiko_check.set_tooltip_text(_("Authenticate in-process. Inventory-linked jump routes use OpenSSH."))
    behaviour.add_widget(self._paramiko_check)
    self._latency_check = Gtk.CheckButton.new_with_mnemonic(_("Measure _latency to the selected host"))
    self._latency_check.set_active(self._latency_probe)
    self._latency_check.set_tooltip_text(
        _("Times a TCP connection to the selected host's SSH port. Hosts behind a jump host are never probed.")
    )
    behaviour.add_widget(self._latency_check)

def build_security(self: PreferencesDialog) -> None:
    settings = self._settings
    page = self.layout.new_page("ssh_security", _("SSH Security"), _("Host key checking and allowed algorithms (Paramiko backend)."))
    policy = self._section(page, _("Host keys"))
    self._policy_strict = Gtk.RadioButton.new_with_mnemonic(None, _("_Strict — reject unknown hosts"))
    self._policy_auto = Gtk.RadioButton.new_with_mnemonic_from_widget(self._policy_strict, _("_Auto-add new hosts"))
    (self._policy_auto if settings.host_key_policy == "auto-add" else self._policy_strict).set_active(True)
    policy.add_widget(self._policy_strict)
    policy.add_widget(self._policy_auto)
    # What auto-add does in the code (transfer/sftp.py, connector.py): an unknown key is accepted for that
    # connection only and never written; a changed key raises; terminals use ssh's own configuration.
    self._auto_add_hint = Gtk.Label(label=_(
        "New keys are trusted without asking, for that connection only (file browser, tunnels, the Paramiko "
        "backend; nothing is saved). A changed key is still refused. Terminals follow ssh's own settings."))
    self._auto_add_hint.set_xalign(0.0)
    self._auto_add_hint.set_line_wrap(True)
    self._auto_add_hint.get_style_context().add_class("form-help")
    self._auto_add_hint.set_no_show_all(True)
    self._auto_add_hint.set_visible(self._policy_auto.get_active())
    self._policy_auto.connect("toggled", lambda button: self._auto_add_hint.set_visible(button.get_active()))
    policy.add_widget(self._auto_add_hint)
    algorithms = self._section(page, _("Algorithms"), _("Comma-separated lists; leave empty to allow the defaults."))
    self._cipher_entry = entry(", ".join(settings.allowed_ciphers), "aes256-gcm@openssh.com, aes128-ctr")
    self._kex_entry = entry(", ".join(settings.allowed_kex), "curve25519-sha256")
    algorithms.add(_("_Ciphers"), self._cipher_entry, label_group=self._labels)
    algorithms.add(_("_Key exchange"), self._kex_entry, label_group=self._labels)

def build_secrets(self: PreferencesDialog) -> None:
    policy = self._settings.secrets_policy_with_defaults()
    page = self.layout.new_page("secrets", _("Secrets Policy"), _("How plain-text passwords in host entries are treated."))
    sec = self._section(page)
    self._allow_plaintext_check = Gtk.CheckButton.new_with_mnemonic(_("_Allow plain-text passwords on hosts"))
    self._allow_plaintext_check.set_active(bool(policy.get("allow_plaintext_host_passwords", True)))
    self._warn_plaintext_check = Gtk.CheckButton.new_with_mnemonic(_("_Warn when saving plain-text passwords"))
    self._warn_plaintext_check.set_active(bool(policy.get("warn_on_plaintext_host_passwords", True)))
    for check in (self._allow_plaintext_check, self._warn_plaintext_check):
        sec.add_widget(check)
    self._rotation_spin = _spin(1, 3650, 1, float(policy.get("rotation_hint_days", 90)))
    sec.add(_("Suggest _rotation after (days)"), self._rotation_spin, label_group=self._labels)

def build_keys(self: PreferencesDialog) -> None:
    page = self.layout.new_page("security", _("Security"),
                                _("The master password encrypts saved passwords and macros on this computer."))
    self.security_page = None
    if self._security is not None:
        from .security_page import SecurityPage

        self.security_page = SecurityPage(self._security, self)
        page.append(self.security_page)
    self.agent_section = None
    if self._ssh_keys is not None:
        from .ssh_agent_section import AgentSection

        self.agent_section = AgentSection(self._ssh_keys, self)
        page.append(self.agent_section)
    export = Gtk.Button.new_with_mnemonic(_("_Export Settings & Policies…"))
    export.set_halign(Gtk.Align.START)
    export.connect("clicked", lambda *_: self._on_export and self._on_export())
    page.append(export)
