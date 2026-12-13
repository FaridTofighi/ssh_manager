"""Paint native Sidebar dragging without taking ownership of pointer movement."""

import gi

gi.require_version("Gdk", "3.0")
from gi.repository import Gdk  # noqa: E402


def _realize(paned) -> None:
    # Crossing the moving input window must not leave the latest motion queued
    # until a subsequent pointer event. Keep compression elsewhere unchanged.
    paned.get_handle_window().set_event_compression(False)


def _clear(paned, *_args) -> None:
    paned.get_style_context().remove_class("sidebar-resizing")


def _event_after(paned, event) -> None:
    if event.type == Gdk.EventType.BUTTON_PRESS and event.get_button()[1] == 1:
        if event.window == paned.get_handle_window():
            paned.get_style_context().add_class("sidebar-resizing")
    elif event.type == Gdk.EventType.GRAB_BROKEN or (
        event.type == Gdk.EventType.BUTTON_RELEASE and event.get_button()[1] == 1
    ):
        _clear(paned)


def bind_sidebar_resize(paned) -> None:
    # Widget-owned observers only: GtkPaned retains its gesture, grab and keyboard handling.
    paned.connect("realize", _realize)
    paned.connect("event-after", _event_after)
    paned.connect("unmap", _clear)
