"""Application settings dialog.

Pages are small builder methods on top of :class:`SettingsPageLayout`. The
dialog returns a :class:`PreferencesValues` dataclass instead of the previous
19-item positional tuple.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, TYPE_CHECKING

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Vte", "2.91")
from gi.repository import Gdk, Gtk, Pango, Vte  # type: ignore  # noqa: E402

from ...settings import (  # noqa: E402
    AppSettings, FileTransferPreferences, LocalShellSettings, RemoteDesktopPreferences, TerminalAppearanceSettings,
    TerminalInputSettings,
)
from ..i18n import _  # noqa: E402
from ..tab_labels import TabLabelMode  # noqa: E402
from ..theme.density import DEFAULT_DENSITY, Density  # noqa: E402
from ..theme.loader import ThemeMode  # noqa: E402
from ..theme.terminal_schemes import SCHEMES as SCHEMES, resolve_terminal_colors  # noqa: E402
from ..theme.tokens import Size as Size, Space as Space  # noqa: E402
from ..widgets.forms import entry as entry
from ..widgets.settings_forms import SettingsSection as FormSection  # noqa: E402
from ..widgets.icon_button import set_accessible_name as set_accessible_name  # noqa: E402
from .base import BaseDialog, DialogSize  # noqa: E402
from .files import choose_folder, choose_open_file, choose_save_file  # noqa: E402
from .settings_layout import SettingsPageLayout, let_shrink
from .preferences_layout import PreferencesLayout
from . import preferences_controls as controls  # noqa: E402

if TYPE_CHECKING:
    from ..widgets.accent_picker import AccentPicker, IconColorPicker
    from ..widgets.forms import FormRow
    from ..widgets.settings_forms import ChoiceCards
    from .security_page import SecurityPage
    from .ssh_agent_section import AgentSection


TAB_LABEL_CHOICES = controls.TAB_LABEL_CHOICES
DENSITY_CHOICES = controls.DENSITY_CHOICES
THEME_CHOICES = controls.THEME_CHOICES
CURSOR_SHAPES = controls.CURSOR_SHAPES
CONFLICT_CHOICES = controls.CONFLICT_CHOICES


@dataclass
class PreferencesValues:
    """Everything the Preferences dialog edits."""

    theme_mode: ThemeMode
    terminal_font_scale: float
    ui_font_size: int
    host_key_policy: str
    connect_timeout: float
    auth_timeout: float
    banner_timeout: float
    use_paramiko_vte: bool
    allowed_ciphers: List[str]
    allowed_kex: List[str]
    secrets_policy: Dict[str, Any]
    enable_audit_logging: bool
    audit_log_path: str
    git_watch_enabled: bool
    git_watch_path: str
    git_watch_interval: int
    latency_probe: bool = True
    terminal_appearance: TerminalAppearanceSettings = field(default_factory=TerminalAppearanceSettings)
    density: Density = DEFAULT_DENSITY
    tab_label_mode: TabLabelMode = TabLabelMode.NAME
    file_transfer: Optional[FileTransferPreferences] = None
    remote_desktop: Optional[RemoteDesktopPreferences] = None
    terminal_input: Optional[TerminalInputSettings] = None
    accent_color: Optional[str] = None  # a preset id or #RRGGBB; None: unchanged
    shortcuts: Optional[Dict[str, List[str]]] = None  # the user's shortcut changes (only differences)
    local_shell: Optional[LocalShellSettings] = None
    environments: Optional[Any] = None  # EnvironmentSettings when changed (Settings → Environments)

    @property
    def prefer_dark(self) -> bool:
        return self.theme_mode is ThemeMode.DARK


MIDDLE_CLICK_LABELS = controls.MIDDLE_CLICK_LABELS
RIGHT_CLICK_LABELS = controls.RIGHT_CLICK_LABELS


def _combo(choices, active: str) -> Gtk.ComboBoxText:
    return controls._combo(choices, active)


def _spin(low: float, high: float, step: float, value: float, digits: int = 0) -> Gtk.SpinButton:
    return controls._spin(low, high, step, value, digits)


def _rgba(color: Optional[str]) -> Optional[Gdk.RGBA]:
    return controls._rgba(color)


def _hex(rgba: Gdk.RGBA) -> str:
    return controls._hex(rgba)


def _path_row(initial: str, on_browse: Callable[[Gtk.Entry], None]) -> tuple:
    return controls._path_row(initial, on_browse)


class PreferencesDialog(BaseDialog):
    """Settings for appearance, terminal, connections, security and integrations."""

    def __init__(
        self,
        parent: Gtk.Window,
        theme_mode: object,
        terminal_font_scale: float,
        ui_font_size: int,
        settings: AppSettings,
        *,
        on_reset: Optional[Callable[[], None]] = None,
        on_export: Optional[Callable[[], None]] = None,
        latency_probe: bool = True,
        density: object = DEFAULT_DENSITY,
        tab_label_mode: object = TabLabelMode.NAME,
        inventory: Optional[Dict[str, object]] = None,
        shortcuts: object = None,
        security: object = None,
        ssh_keys: object = None,
        tree_colors: object = None,
    ) -> None:
        BaseDialog.__init__(self, parent, _("Settings"), size=DialogSize.SETTINGS, height=760)
        # Stable delegated control surface: builders initialize these owned widgets.
        self._allow_plaintext_check: Gtk.CheckButton
        self._audit_enable: Gtk.CheckButton
        self._audit_path_entry: Gtk.Entry
        self._auth_timeout_spin: Gtk.SpinButton
        self._auto_add_hint: Gtk.Label
        self._bandwidth_spin: Gtk.SpinButton
        self._banner_timeout_spin: Gtk.SpinButton
        self._bg_button: Gtk.Button
        self._bold_is_bright_check: Gtk.CheckButton
        self._cipher_entry: Gtk.Entry
        self._clean_temp_check: Gtk.CheckButton
        self._concurrency_spin: Gtk.SpinButton
        self._conflict_combo: Gtk.ComboBoxText
        self._connect_timeout_spin: Gtk.SpinButton
        self._copy_select_clipboard_check: Gtk.CheckButton
        self._cursor_blink_check: Gtk.CheckButton
        self._cursor_combo: Gtk.ComboBoxText
        self._custom_colors_check: Gtk.CheckButton
        self._density_combo: Gtk.ComboBoxText
        self._download_dir_entry: Gtk.Entry
        self._fg_button: Gtk.Button
        self._font_button: Gtk.Button
        self._font_size_spin: Gtk.SpinButton
        self._font_spin: Gtk.SpinButton
        self._git_interval_spin: Gtk.SpinButton
        self._git_path_entry: Gtk.Entry
        self._git_path_row: FormRow
        self._git_watch_enable: Gtk.CheckButton
        self._kex_entry: Gtk.Entry
        self._latency_check: Gtk.CheckButton
        self._login_shell_check: Gtk.CheckButton
        self._middle_click_combo: Gtk.ComboBoxText
        self._on_exit_combo: Gtk.ComboBoxText
        self._open_default_check: Gtk.CheckButton
        self._paramiko_check: Gtk.CheckButton
        self._policy_auto: Gtk.RadioButton
        self._policy_strict: Gtk.RadioButton
        self._preview_term: Vte.Terminal
        self._protocol_log_check: Gtk.CheckButton
        self._rdp_binary_entry: Gtk.Entry
        self._rdp_engine_combo: Gtk.ComboBoxText
        self._rdp_sessions_spin: Gtk.SpinButton
        self._remember_dirs_check: Gtk.CheckButton
        self._right_click_combo: Gtk.ComboBoxText
        self._rotation_spin: Gtk.SpinButton
        self._scheme_combo: Gtk.ComboBoxText
        self._shell_entry: Gtk.Entry
        self._show_hidden_check: Gtk.CheckButton
        self._start_in_combo: Gtk.ComboBoxText
        self._tab_label_combo: Gtk.ComboBoxText
        self._theme_combo: ChoiceCards
        self._ui_font_spin: Gtk.SpinButton
        self._use_system_font: Gtk.CheckButton
        self._warn_ftp_check: Gtk.CheckButton
        self._warn_plaintext_check: Gtk.CheckButton
        self.accent_picker: AccentPicker
        self.agent_section: Optional[AgentSection]
        self.group_color_picker: IconColorPicker
        self.host_color_picker: IconColorPicker
        self.initial_accent: str
        self.initial_tree_colors: Optional[tuple[str, str]]
        self.inventory_buttons: Dict[str, Gtk.Button]
        self.security_page: Optional[SecurityPage]
        self._latency_probe = latency_probe
        self._density = Density.coerce(density)
        self._tab_label_mode = TabLabelMode.coerce(tab_label_mode)
        content = self.get_content_area()
        for setter in (content.set_margin_start, content.set_margin_end, content.set_margin_top):
            setter(0)
        self._settings = settings
        self._on_reset = on_reset
        self._security = security
        self._ssh_keys = ssh_keys
        self._tree_colors = tree_colors  # ColorController: the tree's default icon colours (applied live)
        self._on_export = on_export
        self._appearance = settings.terminal_appearance or TerminalAppearanceSettings()
        self._custom_font = self._appearance.custom_font
        if isinstance(theme_mode, bool):
            theme_mode = ThemeMode.from_prefer_dark(theme_mode)
        self._labels = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)

        self.layout: SettingsPageLayout = PreferencesLayout()
        self.get_style_context().add_class("settings-window")
        self._build_appearance(ThemeMode.coerce(theme_mode), terminal_font_scale, ui_font_size)
        self._build_terminal()
        self._build_connection()
        self._build_security()
        self._build_secrets()
        self._build_keys()
        self._build_file_transfer()
        self._build_remote_desktop()
        self._build_git()
        self._build_audit()
        if inventory:
            self._build_inventory(inventory)
        self.shortcuts_page = None
        if shortcuts is not None:
            self._build_shortcuts(shortcuts)
        # Unwrapped, the check boxes, the labels column and the shortcut rows made it at least 1115 px wide
        # for the LARGE 760 (991 for 646 in Compact).
        for page_id in self.layout.page_ids:
            let_shrink(self.layout.page(page_id), self._labels.get_widgets())
        self.add_body(self.layout, expand=True)

        self.add_cancel()
        self.add_primary(_("_Apply"))
        self.layout.mount_footer(self)
        self._update_font_controls()
        self._update_color_controls()
        self.show_all()

    # ------------------------------------------------------------- pages
    def _section(self, page, title: str = "", description: str = "") -> FormSection:
        section = FormSection(title, description)
        page.append(section)
        return section

    def _build_appearance(self, theme_mode: ThemeMode, terminal_font_scale: float, ui_font_size: int) -> None:
        from .preferences_personalization import build_appearance

        build_appearance(self, theme_mode, terminal_font_scale, ui_font_size)

    def _build_terminal(self) -> None:
        from .preferences_personalization import build_terminal

        build_terminal(self)

    def _build_connection(self) -> None:
        from .preferences_connections import build_connection

        build_connection(self)

    def _build_security(self) -> None:
        from .preferences_connections import build_security

        build_security(self)

    def _build_secrets(self) -> None:
        from .preferences_connections import build_secrets

        build_secrets(self)

    def _build_keys(self) -> None:
        from .preferences_connections import build_keys

        build_keys(self)

    def _build_file_transfer(self) -> None:
        from .preferences_workspace import build_file_transfer

        build_file_transfer(self)

    def _build_remote_desktop(self) -> None:
        from .preferences_workspace import build_remote_desktop

        build_remote_desktop(self)

    def open_rdp_diagnostics(self):
        from .rdp_diagnostics import RdpDiagnosticsDialog

        dialog = RdpDiagnosticsDialog(self, preference=self._rdp_engine_combo.get_active_id() or "auto",
                                      override=self._rdp_binary_entry.get_text().strip())
        dialog.connect("response", lambda d, _r: d.destroy())
        return dialog

    def remote_desktop_values(self) -> RemoteDesktopPreferences:
        return RemoteDesktopPreferences.from_dict({
            "preferred_engine": self._rdp_engine_combo.get_active_id() or "auto",
            "binary_path": self._rdp_binary_entry.get_text().strip(),
            "max_sessions": int(self._rdp_sessions_spin.get_value()),
            "release_shortcut": self._settings.remote_desktop.release_shortcut,
        })

    def file_transfer_values(self) -> FileTransferPreferences:
        return FileTransferPreferences.from_dict({
            "download_dir": self._download_dir_entry.get_text().strip(),
            "conflict_policy": self._conflict_combo.get_active_id() or "ask",
            "concurrency": int(self._concurrency_spin.get_value()),
            "warn_plain_ftp": self._warn_ftp_check.get_active(),
            "open_with_default_app": self._open_default_check.get_active(),
            "clean_temp_on_exit": self._clean_temp_check.get_active(),
            "bandwidth_limit_kbps": int(self._bandwidth_spin.get_value()),
            "show_hidden": self._show_hidden_check.get_active(),
            "remember_last_dirs": self._remember_dirs_check.get_active(),
            "protocol_log": self._protocol_log_check.get_active(),
        })

    def _build_git(self) -> None:
        from .preferences_workspace import build_git

        build_git(self)

    def _build_inventory(self, inventory: Dict[str, object]) -> None:
        from .preferences_workspace import build_inventory

        build_inventory(self, inventory)

    def _build_audit(self) -> None:
        from .preferences_workspace import build_audit

        build_audit(self)

    @staticmethod
    def _set_sensitive(widgets, sensitive: bool) -> None:
        for widget in widgets:
            widget.set_sensitive(sensitive)

    # ------------------------------------------------------------ values
    def values(self) -> PreferencesValues:
        return PreferencesValues(
            theme_mode=ThemeMode.coerce(self._theme_combo.get_active_id()),
            accent_color=self.accent_picker.value,
            terminal_font_scale=float(self._font_spin.get_value()),
            ui_font_size=int(self._ui_font_spin.get_value()),
            host_key_policy="auto-add" if self._policy_auto.get_active() else "reject",
            connect_timeout=float(self._connect_timeout_spin.get_value()),
            auth_timeout=float(self._auth_timeout_spin.get_value()),
            banner_timeout=float(self._banner_timeout_spin.get_value()),
            use_paramiko_vte=self._paramiko_check.get_active(),
            allowed_ciphers=[v.strip() for v in self._cipher_entry.get_text().split(",") if v.strip()],
            allowed_kex=[v.strip() for v in self._kex_entry.get_text().split(",") if v.strip()],
            secrets_policy={
                "allow_plaintext_host_passwords": self._allow_plaintext_check.get_active(),
                "warn_on_plaintext_host_passwords": self._warn_plaintext_check.get_active(),
                "rotation_hint_days": int(self._rotation_spin.get_value()),
            },
            enable_audit_logging=self._audit_enable.get_active(),
            audit_log_path=self._audit_path_entry.get_text().strip(),
            git_watch_enabled=self._git_watch_enable.get_active(),
            git_watch_path=self._git_path_entry.get_text().strip(),
            git_watch_interval=int(self._git_interval_spin.get_value()),
            latency_probe=self._latency_check.get_active(),
            terminal_appearance=self._appearance_from_controls(),
            density=Density.coerce(self._density_combo.get_active_id()),
            tab_label_mode=TabLabelMode.coerce(self._tab_label_combo.get_active_id()),
            file_transfer=self.file_transfer_values(),
            remote_desktop=self.remote_desktop_values(),
            terminal_input=self.terminal_input_values(),
            shortcuts=self.shortcuts_page.editor.to_dict() if self.shortcuts_page is not None else None,
            local_shell=LocalShellSettings.from_dict({
                "command": self._shell_entry.get_text().strip(),
                "login_shell": self._login_shell_check.get_active(),
                "start_in": self._start_in_combo.get_active_id() or "current",
                "on_exit": self._on_exit_combo.get_active_id() or "close",
            }),
        )

    def _build_shortcuts(self, registry) -> None:
        from .preferences_workspace import build_shortcuts

        build_shortcuts(self, registry)

    def terminal_input_values(self) -> TerminalInputSettings:
        return TerminalInputSettings.from_dict({
            "copy_on_select": self._settings.terminal_input.copy_on_select,
            "copy_on_select_clipboard": self._copy_select_clipboard_check.get_active(),
            "middle_click": self._middle_click_combo.get_active_id() or "paste_primary",
            "right_click": self._right_click_combo.get_active_id() or "menu",
        })

    def _appearance_from_controls(self) -> TerminalAppearanceSettings:
        custom = self._custom_colors_check.get_active()
        system_font = self._use_system_font.get_active()
        return TerminalAppearanceSettings(
            use_system_mono_font=system_font,
            custom_font=None if system_font else self._custom_font,
            font_size=None if system_font else float(self._font_size_spin.get_value()),
            color_scheme=self._scheme_combo.get_active_id() or "default",
            use_custom_colors=custom,
            fg_color=_hex(self._fg_button.get_rgba()) if custom else None,
            bg_color=_hex(self._bg_button.get_rgba()) if custom else None,
            palette=self._appearance.palette,
            cursor_shape=self._cursor_combo.get_active_id() or "block",
            cursor_blink=self._cursor_blink_check.get_active(),
            bold_is_bright=self._bold_is_bright_check.get_active(),
        )

    # ------------------------------------------------------------ terminal
    def _update_font_controls(self) -> None:
        custom = not self._use_system_font.get_active()
        self._font_button.set_sensitive(custom)
        self._font_size_spin.set_sensitive(custom)
        self._update_preview_terminal()

    def _update_color_controls(self) -> None:
        custom = self._custom_colors_check.get_active()
        self._fg_button.set_sensitive(custom)
        self._bg_button.set_sensitive(custom)
        self._scheme_combo.set_sensitive(not custom)
        self._update_preview_terminal()

    def _choose_font(self, _button: Gtk.Button) -> None:
        chooser = Gtk.FontChooserDialog(title=_("Choose Terminal Font"), transient_for=self, modal=True)
        chooser.set_filter_func(lambda family, _face, _data=None: family.is_monospace(), None)
        if self._custom_font:
            chooser.set_font(self._custom_font)
        response = chooser.run()
        font_name = chooser.get_font() if response == Gtk.ResponseType.OK else None
        chooser.destroy()
        if font_name:
            self._custom_font = font_name
            self._font_button.set_label(font_name)
            self._update_preview_terminal()

    def _update_preview_terminal(self) -> None:
        if not hasattr(self, "_preview_term"):
            return
        appearance = self._appearance_from_controls()
        term = self._preview_term
        if not appearance.use_system_mono_font:
            desc = Pango.FontDescription(appearance.custom_font or "Monospace")
            if appearance.font_size:
                desc.set_size(int(appearance.font_size * Pango.SCALE))
            term.set_font(desc)
        else:
            term.set_font(None)
        colors = resolve_terminal_colors(appearance)
        palette = [_rgba(c) for c in colors.palette]
        term.set_colors(_rgba(colors.foreground), _rgba(colors.background), [c for c in palette if c is not None])
        term.set_color_cursor(_rgba(colors.cursor))
        term.set_color_highlight(_rgba(colors.highlight))
        term.set_bold_is_bright(appearance.bold_is_bright)
        shape = {"ibeam": Vte.CursorShape.IBEAM, "underline": Vte.CursorShape.UNDERLINE}.get(appearance.cursor_shape, Vte.CursorShape.BLOCK)
        term.set_cursor_shape(shape)
        term.set_cursor_blink_mode(Vte.CursorBlinkMode.ON if appearance.cursor_blink else Vte.CursorBlinkMode.OFF)

    # --------------------------------------------------------------- paths
    def _choose_audit_path(self, path_entry: Gtk.Entry) -> None:
        current = path_entry.get_text()
        filename = choose_save_file(self, _("Audit Log File"), current_file=current, current_name="audit.log")
        if filename:
            path_entry.set_text(filename)

    def _choose_rdp_binary(self, path_entry: Gtk.Entry) -> None:
        current = path_entry.get_text() or "/usr/bin"
        filename = choose_open_file(self, _("FreeRDP Client"), current_folder=os.path.dirname(current) or "/usr/bin")
        if filename:
            path_entry.set_text(filename)

    def _choose_download_dir(self, path_entry: Gtk.Entry) -> None:
        current = path_entry.get_text() or os.path.expanduser("~")
        folder = choose_folder(self, _("Download Folder"), current_folder=current)
        if folder:
            path_entry.set_text(folder)

    def _choose_git_path(self, path_entry: Gtk.Entry) -> None:
        current = path_entry.get_text() or os.path.expanduser("~")
        folder = choose_folder(self, _("Git Repository"), current_folder=current)
        if folder:
            path_entry.set_text(folder)
