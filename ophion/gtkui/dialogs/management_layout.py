"""Small allocation bindings for management-owned viewports, without domain state."""

from __future__ import annotations

from gi.repository import Gtk

from ..theme.tokens import Size


def bind_viewport_height(viewport: Gtk.ScrolledWindow, *, minimum_rows: int = 0,
                         maximum_rows: int | None = None) -> None:
    """Follow live density without rebuilding content or changing scroll position.

    Rows are density units, not a promise that wrapped metadata fits on one line.
    The viewport remains independently scrollable at any application font size.
    """
    def density(_widget: Gtk.Widget) -> None:
        # GTK rejects a new minimum above the preceding maximum during growth.
        viewport.set_max_content_height(-1)
        viewport.set_min_content_height(minimum_rows * Size.TREE_ROW)
        if maximum_rows is not None:
            viewport.set_max_content_height(maximum_rows * Size.TREE_ROW)

    viewport.connect("style-updated", density)
    density(viewport)
