"""Sidebar destinations; the containing shell retains inventory and tool pages."""
from __future__ import annotations

from typing import Callable

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402

from ..constants import Icons  # noqa: E402
from ..i18n import _  # noqa: E402
from ..inventory_views import InventoryView  # noqa: E402
from ..sidebar_views import SidebarViewId  # noqa: E402
from ..theme.tokens import Size, Space  # noqa: E402
from .icon_button import IconButton, IconToggleButton, set_accessible_name  # noqa: E402


class ActivityRail(Gtk.Box):
    """Persistent, keyboard-accessible view buttons and the existing Settings action."""

    def __init__(self) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.get_style_context().add_class("activity-rail")
        set_accessible_name(self, _("Sidebar views"))
        self.on_select: Callable[[SidebarViewId], None] = lambda _mode: None
        self._mode = SidebarViewId.FOLDERS
        self._updating = False
        self.buttons: dict[SidebarViewId, Gtk.ToggleButton] = {}
        self._icons = {}
        views = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=Space.S)
        self._views = views
        for mode, label, icon in (
            (SidebarViewId.FOLDERS, _("Folders"), Icons.FOLDER),
            (SidebarViewId.ENVIRONMENTS, _("Environments"), Icons.SHARED),
            (SidebarViewId.FAVORITES, _("Favorites"), Icons.STAR),
            (SidebarViewId.TAGS, _("Tags"), Icons.TAG),
            (SidebarViewId.MACROS, _("Macros"), Icons.RECORD),
        ):
            button = IconToggleButton(icon, label, css_classes=("activity-rail-button",))
            button.connect("clicked", self._activate_view, mode)
            button.connect("key-press-event", self._key_pressed)
            self.buttons[mode] = button
            self._icons[button] = button.get_image()
            views.pack_start(button, False, False, 0)
        self.pack_start(views, False, False, 0)
        self.settings_button = IconButton(Icons.SETTINGS, _("Settings"), action_name="win.settings",
                                          css_classes=("activity-rail-button",))
        self.pack_end(self.settings_button, False, False, 0)
        self._icons[self.settings_button] = self.settings_button.get_image()
        macro_button = self.buttons[SidebarViewId.MACROS]
        icon = self._icons[macro_button]
        macro_button.set_image(None)
        overlay = Gtk.Overlay()
        overlay.add(icon)
        self._recording_mark = Gtk.Label(label="●")
        self._recording_mark.get_style_context().add_class("activity-recording-indicator")
        self._recording_mark.set_halign(Gtk.Align.END)
        self._recording_mark.set_valign(Gtk.Align.START)
        self._recording_mark.set_no_show_all(True)
        overlay.add_overlay(self._recording_mark)
        overlay.set_overlay_pass_through(self._recording_mark, True)
        macro_button.set_image(overlay)
        self.set_recording(False)
        self.set_active_view(self._mode)
        self.apply_density()

    @property
    def width(self) -> int:
        # Existing icon targets plus symmetric clearance for the native focus ring.
        return Size.ICON_BUTTON + 2 * Space.S + 1

    def apply_density(self) -> None:
        self.set_size_request(self.width, -1)
        self._views.set_spacing(Space.S)
        self._views.set_margin_top(Space.M)
        self.settings_button.set_margin_bottom(Space.M)
        for button in (*self.buttons.values(), self.settings_button):
            button.set_halign(Gtk.Align.CENTER)
            button.set_size_request(Size.ICON_BUTTON, Size.ICON_BUTTON)
            self._icons[button].set_pixel_size(Size.ICON)

    def set_view(self, mode: InventoryView) -> None:
        self.set_active_view(SidebarViewId(InventoryView(mode).value))

    def set_active_view(self, mode: SidebarViewId) -> None:
        self._mode = SidebarViewId(mode)
        self._updating = True
        try:
            for value, button in self.buttons.items():
                button.set_active(value == self._mode)
        finally:
            self._updating = False

    def _clicked(self, _button: Gtk.ToggleButton, mode: InventoryView) -> None:
        self._activate_view(_button, SidebarViewId(InventoryView(mode).value))

    def _activate_view(self, _button: Gtk.ToggleButton, mode: SidebarViewId) -> None:
        # Even clicking the active button reopens collapsed content. Selection
        # is committed by the coordinator, never inferred from hover or focus.
        if not self._updating:
            self.set_active_view(self._mode)
            self.on_select(mode)

    def set_recording(self, active: bool, text: str = "", *, pending: bool = False) -> None:
        """A visible mark plus accessible text; recording is never colour-only."""
        button = self.buttons[SidebarViewId.MACROS]
        label = (_("Macros — Recording") if active else
                 _("Macros — Unsaved recording") if pending else _("Macros"))
        self._recording_mark.set_text("●" if active else "!")
        self._recording_mark.set_visible(bool(active or pending))
        for name, enabled in (("recording-active", active), ("recording-pending", pending and not active)):
            context = button.get_style_context()
            (context.add_class if enabled else context.remove_class)(name)
        button.set_tooltip_text(f"{label}\n{text}" if (active or pending) and text else label)
        set_accessible_name(button, label, text if active or pending else "")

    def _key_pressed(self, button: Gtk.ToggleButton, event: Gdk.EventKey) -> bool:
        if event.state & Gtk.accelerator_get_default_mod_mask():
            return False
        if event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            button.clicked()
            return True
        buttons = list(self.buttons.values())
        if event.keyval in (Gdk.KEY_Up, Gdk.KEY_Down, Gdk.KEY_Home, Gdk.KEY_End):
            index = buttons.index(button)
            index = (index + (1 if event.keyval == Gdk.KEY_Down else -1)) % len(buttons)
            if event.keyval in (Gdk.KEY_Home, Gdk.KEY_End):
                index = 0 if event.keyval == Gdk.KEY_Home else len(buttons) - 1
            buttons[index].grab_focus()
            return True
        return False
