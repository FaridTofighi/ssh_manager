"""Session-local rail-only collapse alongside the existing full-sidebar hide."""
from __future__ import annotations

from ..theme import density
from ..views.sidebar_resize import bind_sidebar_resize


def content_visible(layout) -> bool:
    return bool(getattr(layout.sidebar, "content_visible", True))


def saved_width(layout) -> int:
    if layout.sidebar_visible and content_visible(layout):
        return int(layout.paned.get_position())
    return layout.sidebar_width_saved


def constrain_rail(layout) -> bool:
    if content_visible(layout):
        return False
    width = layout.sidebar.rail_width
    if layout.paned.get_position() != width:
        layout.paned.set_position(width)
    layout.update_sidebar_toggle_ui()
    return True


def collapse_content(layout) -> None:
    sidebar = layout.sidebar
    if not layout.sidebar_visible or not sidebar.content_visible:
        return
    layout.sidebar_width_saved = max(density.MIN_SIDEBAR_PX, saved_width(layout))
    sidebar.set_content_visible(False)
    layout.paned.set_position(sidebar.rail_width)
    layout.update_sidebar_toggle_ui()


def reopen_content(layout) -> None:
    if layout.maximized:
        layout.set_maximized(False)
    if not layout.sidebar_visible:
        layout.set_sidebar_visible(True)
    sidebar = layout.sidebar
    if not sidebar.content_visible:
        sidebar.set_content_visible(True)
        layout.paned.set_position(layout.sidebar_width_saved)
        layout.update_sidebar_toggle_ui()


def show_content(layout) -> None:
    layout.sidebar.set_content_visible(True)
    layout.sidebar.show()


def bind_sidebar(layout, sidebar, paned) -> None:
    """Composition-root ports; helpers never reach through private window state."""
    layout.sidebar, layout.paned = sidebar, paned
    bind_sidebar_resize(paned)
    sidebar.on_collapse_content = lambda: collapse_content(layout)
    sidebar.on_reopen_content = lambda: reopen_content(layout)
