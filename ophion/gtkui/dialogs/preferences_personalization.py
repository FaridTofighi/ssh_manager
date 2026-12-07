"""Native Settings page composition; values and persistence remain with their owners."""
from __future__ import annotations
from typing import TYPE_CHECKING
from gi.repository import Gtk, Vte
from ..i18n import _
from ..theme.loader import ThemeMode
from ..theme.tokens import Size
from ..theme.terminal_schemes import SCHEMES
from .preferences_controls import (
    MIDDLE_CLICK_LABELS, RIGHT_CLICK_LABELS,
    TAB_LABEL_CHOICES, DENSITY_CHOICES, THEME_CHOICES, CURSOR_SHAPES, _combo, _spin, _rgba,
)
if TYPE_CHECKING:
    from .preferences import PreferencesDialog

def build_appearance(self: PreferencesDialog, theme_mode: ThemeMode, terminal_font_scale: float, ui_font_size: int) -> None:
    page = self.layout.new_page("appearance", _("Appearance"), _("Theme and text size of the application."))
    from ..widgets.settings_forms import ChoiceCards

    sec = self._section(page, _("Theme"), _("Choose the appearance of this device."))
    icons = {"system": "computer-symbolic", "light": "weather-clear-symbolic", "dark": "weather-clear-night-symbolic"}
    self._theme_combo = ChoiceCards([(key, title, icons[key]) for key, title in THEME_CHOICES], theme_mode.value)
    sec.add(_("_Theme"), self._theme_combo, label_group=self._labels,
            help_text=_("“Follow system” uses the desktop's light or dark preference."))
    from ..theme.loader import get_theme_manager
    from ..widgets.accent_picker import AccentPicker

    sec = self._section(page, _("Accent colour"))
    theme = get_theme_manager()
    self.initial_accent = theme.accent  # Cancel restores it (the picker applies each choice at once)
    self.accent_picker = AccentPicker(theme.accent, on_change=theme.set_accent, dark=theme.is_dark)
    sec.add(_("Accent colour"), self.accent_picker, label_group=self._labels,
            help_text=_("Buttons and highlights. Status colours (connected, warnings, errors, Broadcast) "
                        "keep theirs."))
    from ..widgets.accent_picker import IconColorPicker

    from ..controllers.preferences_state import preview_tree_colors

    colors = self._tree_colors
    self.initial_tree_colors = ((colors.default_group_color, colors.default_host_color) if colors is not None
                                else None)  # Cancel restores them
    sec = self._section(page, _("Default group colour"))
    self.group_color_picker = IconColorPicker(
        "group", colors.default_group_color if colors is not None else "",
        on_change=lambda value: preview_tree_colors(colors, group=value))
    sec.add(_("Default group colour"), self.group_color_picker, label_group=self._labels,
            help_text=_("Folders without a colour of their own or from a group above them."))
    sec = self._section(page, _("Default host colour"))
    self.host_color_picker = IconColorPicker(
        "host", colors.default_host_color if colors is not None else "",
        on_change=lambda value: preview_tree_colors(colors, host=value))
    sec.add(_("Default host colour"), self.host_color_picker, label_group=self._labels,
            help_text=_("Hosts without a colour of their own or from their groups. Status badges keep "
                        "their colours."))
    self.layout.set_reset_action("appearance", _("Reset accent and default icon colours only"),
                                 lambda: reset_colours(self))
    sec = self._section(page, _("Interface"), _("Density, labels and text size."))
    self._density_combo = _combo(DENSITY_CHOICES, self._density.value)
    sec.add(_("Interface _density"), self._density_combo, label_group=self._labels,
            help_text=_("Compact gives the terminal more room; Comfortable uses larger text and spacing."))
    self._tab_label_combo = _combo(TAB_LABEL_CHOICES, self._tab_label_mode.value)
    sec.add(_("Tab _label"), self._tab_label_combo, label_group=self._labels,
            help_text=_("What session tabs show. A name given with Rename (F2) always wins."))
    self._ui_font_spin = _spin(10, 48, 1, max(10, min(48, ui_font_size)))
    sec.add(_("Application _font size"), self._ui_font_spin, label_group=self._labels,
            help_text=_("Scales all text in the interface (points)."))
    self._font_spin = _spin(0.6, 2.5, 0.1, terminal_font_scale, digits=1)
    sec.add(_("Terminal _zoom"), self._font_spin, label_group=self._labels,
            help_text=_("Default zoom for new sessions (Ctrl+plus / Ctrl+minus change it per session)."))

def build_terminal(self: PreferencesDialog) -> None:
    page = self.layout.new_page("terminal", _("Terminal"), _("Font, colors and cursor of session terminals."))
    appearance = self._appearance
    font = self._section(page, _("Font"))
    self._use_system_font = Gtk.CheckButton.new_with_mnemonic(_("Use the system _monospace font"))
    self._use_system_font.set_active(appearance.use_system_mono_font)
    self._use_system_font.connect("toggled", lambda *_: self._update_font_controls())
    font.add_widget(self._use_system_font)
    self._font_button = Gtk.Button(label=self._custom_font or _("Choose font…"))
    self._font_button.connect("clicked", self._choose_font)
    font.add(_("Custom _font"), self._font_button, label_group=self._labels)
    self._font_size_spin = _spin(8.0, 36.0, 0.5, appearance.font_size or 11.0, digits=1)
    font.add(_("Font _size"), self._font_size_spin, label_group=self._labels)
    self._font_size_spin.connect("value-changed", lambda *_: self._update_preview_terminal())

    colors = self._section(page, _("Colors"))
    self._scheme_combo = _combo(SCHEMES, appearance.color_scheme)
    self._scheme_combo.connect("changed", lambda *_: self._update_preview_terminal())
    colors.add(_("Color _scheme"), self._scheme_combo, label_group=self._labels)
    self._custom_colors_check = Gtk.CheckButton.new_with_mnemonic(_("Use _custom foreground and background"))
    self._custom_colors_check.set_active(appearance.use_custom_colors)
    self._custom_colors_check.connect("toggled", lambda *_: self._update_color_controls())
    colors.add_widget(self._custom_colors_check)
    self._fg_button = Gtk.ColorButton()
    self._bg_button = Gtk.ColorButton()
    for button, value in ((self._fg_button, appearance.fg_color), (self._bg_button, appearance.bg_color)):
        rgba = _rgba(value)
        if rgba is not None:
            button.set_rgba(rgba)
        button.set_halign(Gtk.Align.START)
        button.connect("color-set", lambda *_: self._update_preview_terminal())
    colors.add(_("_Foreground"), self._fg_button, label_group=self._labels)
    colors.add(_("_Background"), self._bg_button, label_group=self._labels)

    mouse = self._section(page, _("Mouse and selection"),
                          _("Shift+right-click always opens the terminal menu, also in programs that use the mouse."))
    inputs = self._settings.terminal_input
    self._middle_click_combo = _combo(MIDDLE_CLICK_LABELS, inputs.middle_click)
    mouse.add(_("_Middle-click"), self._middle_click_combo, label_group=self._labels)
    self._right_click_combo = _combo(RIGHT_CLICK_LABELS, inputs.right_click)
    mouse.add(_("_Right-click"), self._right_click_combo, label_group=self._labels)
    self._copy_select_clipboard_check = Gtk.CheckButton.new_with_mnemonic(
        _("Selecting text also copies it to the _clipboard (it always goes to the selection buffer)"))
    self._copy_select_clipboard_check.set_active(inputs.copy_on_select_clipboard)
    mouse.add_widget(self._copy_select_clipboard_check)

    local = self._section(page, _("Local terminal"), _("The shell of a new tab (Ctrl+Shift+T or “+”)."))
    shell = self._settings.local_shell
    self._shell_entry = Gtk.Entry()
    self._shell_entry.set_text(shell.command)
    self._shell_entry.set_placeholder_text(_("Automatic ($SHELL)"))
    local.add(_("S_hell"), self._shell_entry, label_group=self._labels)
    self._login_shell_check = Gtk.CheckButton.new_with_mnemonic(_("Run it as a _login shell"))
    self._login_shell_check.set_active(shell.login_shell)
    local.add_widget(self._login_shell_check)
    self._start_in_combo = _combo((("current", _("The current local terminal's folder")),
                                   ("home", _("The home folder"))), shell.start_in)
    local.add(_("_Start in"), self._start_in_combo, label_group=self._labels)
    self._on_exit_combo = _combo((("close", _("Close the tab")), ("hold", _("Keep the tab open")),
                                  ("hold_on_error", _("Keep it open when the shell failed"))), shell.on_exit)
    local.add(_("When the shell _exits"), self._on_exit_combo, label_group=self._labels)

    cursor = self._section(page, _("Cursor and rendering"))
    self._cursor_combo = _combo(CURSOR_SHAPES, appearance.cursor_shape)
    self._cursor_combo.connect("changed", lambda *_: self._update_preview_terminal())
    cursor.add(_("Cursor _shape"), self._cursor_combo, label_group=self._labels)
    self._cursor_blink_check = Gtk.CheckButton.new_with_mnemonic(_("Cursor _blinks"))
    self._cursor_blink_check.set_active(appearance.cursor_blink)
    self._bold_is_bright_check = Gtk.CheckButton.new_with_mnemonic(_("_Bold text is bright"))
    self._bold_is_bright_check.set_active(appearance.bold_is_bright)
    for check in (self._cursor_blink_check, self._bold_is_bright_check):
        check.connect("toggled", lambda *_: self._update_preview_terminal())
        cursor.add_widget(check)

    preview_title = Gtk.Label(label=_("Preview"))
    preview_title.set_xalign(0.0)
    preview_title.get_style_context().add_class("section-title")
    page.append(preview_title)
    self._preview_term = Vte.Terminal()
    self._preview_term.set_size_request(-1, Size.TERMINAL_PREVIEW)
    self._preview_term.set_scrollback_lines(100)
    self._preview_term.feed(b"Ophion terminal preview\r\n\x1b[1;32mdeploy@web-01\x1b[0m:\x1b[1;34m~\x1b[0m$ echo example\r\nexample\r\n")
    frame = Gtk.Frame()
    frame.set_shadow_type(Gtk.ShadowType.IN)
    frame.add(self._preview_term)
    page.append(frame)


def reset_colours(dialog: PreferencesDialog) -> None:
    from .confirm import confirm

    if confirm(dialog, _("Reset appearance colours?"),
               _("Reset the accent and default group and host colours. Other preferences and explicitly "
                 "coloured groups and hosts are unchanged. Save to keep this change."),
               confirm_label=_("_Reset colours")):
        for picker in (dialog.accent_picker, dialog.group_color_picker, dialog.host_color_picker):
            picker.reset_button.clicked()
