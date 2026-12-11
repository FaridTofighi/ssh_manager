"""Native session-creation menus shared by the Workspace header and tab strip."""

from __future__ import annotations

from typing import Callable, Optional

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # type: ignore  # noqa: E402

from ..constants import Icons  # noqa: E402
from ..i18n import _  # noqa: E402
from ..theme.tokens import Size, Space  # noqa: E402
from .icon_button import IconMenuButton, set_accessible_name  # noqa: E402
from .icons import make_icon  # noqa: E402


def session_menu(
    on_local: Optional[Callable[[], None]] = None,
    on_quick: Optional[Callable[[], None]] = None,
) -> Gtk.Menu:
    """Use window actions by default, or the tab strip's existing callbacks.

    A callback-only strip without Quick Connect retains its local-only menu.
    Gtk.Menu owns keyboard navigation, Escape dismissal and its native grab.
    """

    menu = Gtk.Menu()
    actions = [(_("_Local terminal"), _("Open a local shell"), Icons.TERMINAL, "new-local-tab", on_local)]
    if on_local is None or on_quick is not None:
        actions.append((_("_Quick connect"), _("Connect to a new remote host"), Icons.CONNECT, "quick-connect", on_quick))
    for title, description, icon, action, callback in actions:
        item = Gtk.MenuItem()
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=Space.S)
        row.pack_start(make_icon(icon, Size.ICON, css_class="menu-icon"), False, False, 0)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=Space.XS)
        label = Gtk.Label.new_with_mnemonic(title)
        label.set_xalign(0.0)
        label.set_mnemonic_widget(item)
        text.pack_start(label, False, False, 0)
        detail = Gtk.Label(label=description)
        detail.set_xalign(0.0)
        detail.get_style_context().add_class("dim-label")
        text.pack_start(detail, False, False, 0)
        row.pack_start(text, True, True, 0)
        item.add(row)
        item.set_tooltip_text(description)
        set_accessible_name(item, title.replace("_", ""), description)
        if callback is None:
            item.set_action_name(f"win.{action}")
        else:
            item.connect("activate", lambda _item, cb=callback: cb())
        menu.append(item)
    menu.show_all()
    return menu


class NewSessionButton(IconMenuButton):
    """Selection-independent launcher bound to the existing window actions."""

    def __init__(self) -> None:
        super().__init__(Icons.NEW, _("New session"), menu=session_menu())
        self.remove(self.get_child())
        self._symbols = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=Space.XS)
        self._symbols.pack_start(make_icon(Icons.NEW, Size.ICON), False, False, 0)
        self._symbols.pack_start(make_icon(Icons.CHEVRON_DOWN, Size.ICON_SMALL), False, False, 0)
        self.add(self._symbols)
        self.connect("style-updated", lambda *_: self.apply_density())

    def apply_density(self) -> None:
        self._symbols.set_spacing(Space.XS)
        for icon, size in zip(self._symbols.get_children(), (Size.ICON, Size.ICON_SMALL)):
            icon.set_pixel_size(size)
