"""Native Settings page composition; values and persistence remain with their owners."""
from __future__ import annotations
from typing import Dict, TYPE_CHECKING
from gi.repository import Gtk
from ..i18n import _
from ..theme.tokens import Space
from ..widgets.icon_button import set_accessible_name
from .preferences_controls import (
    CONFLICT_CHOICES,
    _combo, _spin, _path_row,
)
if TYPE_CHECKING:
    from .preferences import PreferencesDialog

def build_file_transfer(self: PreferencesDialog) -> None:
    prefs = self._settings.file_transfer
    page = self.layout.new_page("file_transfer", _("File Transfer"),
                                _("FTP, FTPS and SFTP file browsers and the transfer queue."))
    files = self._section(page, _("Files"))
    row, self._download_dir_entry = _path_row(prefs.download_dir, self._choose_download_dir)
    self._download_dir_entry.set_placeholder_text(_("Home folder"))
    set_accessible_name(self._download_dir_entry, _("Download folder"))
    files.add(_("_Download folder"), row, label_group=self._labels,
              help_text=_("The local side of a new file browser starts here (unless the host sets a folder)."))
    self._conflict_combo = _combo(CONFLICT_CHOICES, prefs.conflict_policy)
    files.add(_("When a file _exists"), self._conflict_combo, label_group=self._labels)
    self._show_hidden_check = Gtk.CheckButton.new_with_mnemonic(_("Show _hidden files"))
    self._show_hidden_check.set_active(prefs.show_hidden)
    self._remember_dirs_check = Gtk.CheckButton.new_with_mnemonic(_("_Remember the last folders of each host"))
    self._remember_dirs_check.set_active(prefs.remember_last_dirs)
    self._open_default_check = Gtk.CheckButton.new_with_mnemonic(
        _("_Open remote files with the default application"))
    self._open_default_check.set_active(prefs.open_with_default_app)
    self._clean_temp_check = Gtk.CheckButton.new_with_mnemonic(_("_Delete temporary copies when closing"))
    self._clean_temp_check.set_active(prefs.clean_temp_on_exit)
    for check in (self._show_hidden_check, self._remember_dirs_check, self._open_default_check,
                  self._clean_temp_check):
        files.add_widget(check)

    queue = self._section(page, _("Transfers"))
    self._concurrency_spin = _spin(1, 16, 1, float(prefs.concurrency))
    queue.add(_("_Parallel transfers"), self._concurrency_spin, label_group=self._labels,
              help_text=_("At most this many files at once; each host also has its own connection limit."))
    self._bandwidth_spin = _spin(0, 10_000_000, 64, float(prefs.bandwidth_limit_kbps))
    queue.add(_("_Bandwidth limit (KiB/s)"), self._bandwidth_spin, label_group=self._labels,
              help_text=_("0 means unlimited."))

    safety = self._section(page, _("Security and diagnostics"))
    self._warn_ftp_check = Gtk.CheckButton.new_with_mnemonic(_("_Warn before connecting with unencrypted FTP"))
    self._warn_ftp_check.set_active(prefs.warn_plain_ftp)
    safety.add_widget(self._warn_ftp_check)
    self._protocol_log_check = Gtk.CheckButton.new_with_mnemonic(_("Keep a _protocol log file"))
    self._protocol_log_check.set_active(prefs.protocol_log)
    safety.add_widget(self._protocol_log_check)
    note = Gtk.Label(label=_("The log records server commands and replies for troubleshooting. Passwords are "
                             "always masked; the file is rotated and readable only by you."))
    note.set_xalign(0.0)
    note.set_line_wrap(True)
    note.get_style_context().add_class("form-help")
    safety.add_widget(note)

def build_remote_desktop(self: PreferencesDialog) -> None:
    prefs = self._settings.remote_desktop
    page = self.layout.new_page("remote_desktop", _("Remote Desktop"),
                                _("RDP sessions run through FreeRDP, which is installed separately."))
    engine = self._section(page, _("Engine"))
    self._rdp_engine_combo = _combo([("auto", _("Automatic (embedded when possible)")),
                                     ("embedded", _("Embedded in the tab")),
                                     ("external", _("External window"))], prefs.preferred_engine)
    engine.add(_("_Show sessions"), self._rdp_engine_combo, label_group=self._labels,
               help_text=_("Embedded needs gtk-frdp, or FreeRDP on X11. A host can choose its own engine."))
    row, self._rdp_binary_entry = _path_row(prefs.binary_path, self._choose_rdp_binary)
    self._rdp_binary_entry.set_placeholder_text(_("Found automatically"))
    set_accessible_name(self._rdp_binary_entry, _("FreeRDP client"))
    engine.add(_("FreeRDP _client"), row, label_group=self._labels,
               help_text=_("Only when the right client is not on PATH (xfreerdp3, xfreerdp, sdl-freerdp…)."))
    self._rdp_sessions_spin = _spin(1, 64, 1, float(prefs.max_sessions))
    engine.add(_("_Sessions at once"), self._rdp_sessions_spin, label_group=self._labels)
    diagnostics = Gtk.Button.new_with_mnemonic(_("_Diagnostics…"))
    diagnostics.set_tooltip_text(_("Which FreeRDP clients and engines were found, and why others are not used"))
    diagnostics.connect("clicked", lambda *_: self.open_rdp_diagnostics())
    diagnostics.set_halign(Gtk.Align.START)
    engine.add_widget(diagnostics)

def build_git(self: PreferencesDialog) -> None:
    settings = self._settings
    page = self.layout.new_page("git", _("Git Sync"), _("Watch a Git checkout of your SSH configs and get notified about new commits."))
    sec = self._section(page)
    self._git_watch_enable = Gtk.CheckButton.new_with_mnemonic(_("_Check the remote for updates"))
    self._git_watch_enable.set_active(settings.git_watch_enabled)
    sec.add_widget(self._git_watch_enable)
    row, self._git_path_entry = _path_row(settings.git_watch_path, self._choose_git_path)
    self._git_path_row = sec.add(_("_Repository"), row, label_group=self._labels,
                                 help_text=_("Defaults to the shared inventory folder when empty."))
    self._git_interval_spin = _spin(60, 3600, 30, float(settings.git_watch_interval))
    sec.add(_("Check _interval (seconds)"), self._git_interval_spin, label_group=self._labels)
    self._git_watch_enable.connect("toggled", lambda btn: self._set_sensitive([row, self._git_interval_spin], btn.get_active()))
    self._set_sensitive([row, self._git_interval_spin], settings.git_watch_enabled)

def build_inventory(self: PreferencesDialog, inventory: Dict[str, object]) -> None:
    """Where the app keeps its groups and hosts, with backup, reveal and export."""

    page = self.layout.new_page("inventory", _("Inventory"),
                                _("Ophion keeps its groups and hosts in one database."))
    sec = self._section(page)
    location = Gtk.Label(label=str(inventory.get("location", "")), xalign=0.0)
    location.set_selectable(True)
    location.set_line_wrap(True)
    location.get_style_context().add_class("mono")
    sec.add(_("Location"), location, label_group=self._labels,
            help_text=str(inventory.get("detail") or _("Backups are kept in the backups folder next to it.")))
    buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=Space.S)
    self.inventory_buttons = {}
    for key, label in (("backup", _("_Back Up Now")), ("reveal", _("_Reveal in File Manager")),
                       ("export", _("_Export…"))):
        button = Gtk.Button.new_with_mnemonic(label)
        callback = inventory.get(key)
        button.set_sensitive(callable(callback))
        if callable(callback):
            button.connect("clicked", lambda _b, cb=callback: cb())
        buttons.pack_start(button, False, False, 0)
        self.inventory_buttons[key] = button
    # Across both columns: beside the labels column the three buttons made the page too wide.
    buttons.set_halign(Gtk.Align.END)
    sec.add_widget(buttons, full_width=True)

def build_audit(self: PreferencesDialog) -> None:
    settings = self._settings
    page = self.layout.new_page("audit", _("Audit Logging"), _("Record connections and edits to a local log file."))
    sec = self._section(page)
    self._audit_enable = Gtk.CheckButton.new_with_mnemonic(_("_Enable audit logging"))
    self._audit_enable.set_active(settings.enable_audit_logging)
    sec.add_widget(self._audit_enable)
    row, self._audit_path_entry = _path_row(settings.audit_log_path, self._choose_audit_path)
    sec.add(_("Log _file"), row, label_group=self._labels)
    self._audit_enable.connect("toggled", lambda btn: row.set_sensitive(btn.get_active()))
    row.set_sensitive(settings.enable_audit_logging)

def build_shortcuts(self: PreferencesDialog, registry) -> None:
    from .shortcuts_page import ShortcutEditor, ShortcutsPage

    page = self.layout.new_page("shortcuts", _("Keyboard Shortcuts"),
                                _("Click a row to change it. Shortcuts that are plain keys or Ctrl+letter take "
                                  "those keys away from programs in the terminal."))
    self.shortcuts_page = ShortcutsPage(ShortcutEditor(registry), lambda: self)
    page.append(self.shortcuts_page, expand=True)
    self.layout.set_reset_action("shortcuts", _("Reset keyboard shortcuts to their defaults"),
                                 self.shortcuts_page._reset_all)
