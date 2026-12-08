"""Inventory navigation only; the containing Sidebar owns the content and tree."""
from __future__ import annotations

from typing import Callable

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402

from ..constants import Icons  # noqa: E402
from ..i18n import _  # noqa: E402
from ..inventory_views import InventoryView  # noqa: E402
from ..theme.tokens import Size, Space  # noqa: E402
from .icon_button import IconButton, IconToggleButton, set_accessible_name  # noqa: E402


class ActivityRail(Gtk.Box):
    """Persistent, keyboard-accessible view buttons and the existing Settings action."""

    def __init__(self) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.get_style_context().add_class("activity-rail")
        set_accessible_name(self, _("Inventory views"))
        self.on_select: Callable[[InventoryView], None] = lambda _mode: None
        self._mode = InventoryView.FOLDERS
        self._updating = False
        self.buttons: dict[InventoryView, Gtk.ToggleButton] = {}
        views = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=Space.S)
        self._views = views
        for mode, label, icon in (
            (InventoryView.FOLDERS, _("Folders"), Icons.FOLDER),
            (InventoryView.ENVIRONMENTS, _("Environments"), Icons.SHARED),
            (InventoryView.FAVORITES, _("Favorites"), Icons.STAR),
            (InventoryView.TAGS, _("Tags"), Icons.TAG),
        ):
            button = IconToggleButton(icon, label, css_classes=("activity-rail-button",))
            button.connect("clicked", self._clicked, mode)
            button.connect("key-press-event", self._key_pressed)
            self.buttons[mode] = button
            views.pack_start(button, False, False, 0)
        self.pack_start(views, False, False, 0)
        self.settings_button = IconButton(Icons.SETTINGS, _("Settings"), action_name="win.settings",
                                          css_classes=("activity-rail-button",))
        self.pack_end(self.settings_button, False, False, 0)
        self.set_view(self._mode)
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
            button.get_image().set_pixel_size(Size.ICON)

    def set_view(self, mode: InventoryView) -> None:
        self._mode = InventoryView(mode)
        self._updating = True
        try:
            for value, button in self.buttons.items():
                button.set_active(value == self._mode)
        finally:
            self._updating = False

    def _clicked(self, _button: Gtk.ToggleButton, mode: InventoryView) -> None:
        # Even clicking the active button reopens collapsed content. Selection
        # is committed by the coordinator, never inferred from hover or focus.
        if not self._updating:
            self.set_view(self._mode)
            self.on_select(mode)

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
