"""Tiles of the terminal notebook: the grid, zoom and focus between tiles (moved from ``TerminalNotebook``).

See the package docstring for how moved code reads its owner (``self._tab``) and ``gtk_terminal``'s names
(``self._g``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Protocol

from . import Component

if TYPE_CHECKING:  # annotations only (moved signatures are unchanged)
    from ophion.gtk_terminal import TerminalTab  # defined there; for annotations only
    from ophion.gtkui.views.workspace import TileFrame


class TileHost(Protocol):
    """What ``NotebookTiles`` uses of its owner (``TerminalNotebook``), read at call time."""

    _as_user: Any
    _broadcast_included: Any
    _broadcast_mode: Any
    _create_tile_wrapper: Any
    _current_tab: Any
    _detach_tab: Any
    _focus_tab: Any
    _on_broadcast_include_toggled: Any
    _set_tile_mode: Any
    _sync_tile_frames: Any
    _sync_toolbar: Any
    _tabs: Any
    _tile_grid: Any
    _tile_mode: Any
    _tile_wrappers: Any
    _zoomed_tile: Any
    close_tab: Any
    label_for: Any
    set_broadcast_mode: Any
    set_tile_mode: Any
    toggle_tile_zoom: Any


class NotebookTiles(Component):
    """The tiles part of ``TerminalNotebook``."""

    def set_tile_mode(self, active: bool) -> None:
        active = bool(active) and len(self._tab._tabs) > 1
        if not active and self._tab._broadcast_mode:
            self._tab.set_broadcast_mode(False)
        self._tab._set_tile_mode(active)
        self._tab._sync_toolbar()

    def toggle_tile_mode(self) -> None:
        self._tab._as_user(lambda: self._tab.set_tile_mode(not self._tab._tile_mode))

    def _create_tile_wrapper(self, tab: TerminalTab) -> TileFrame:
        self._tab._detach_tab(tab)
        frame = self._g.TileFrame(
            self._tab.label_for(tab),
            tab.status,
            included=self._tab._broadcast_included.get(tab, True),
            on_include_toggled=lambda active, t=tab: self._tab._on_broadcast_include_toggled(t, active),
            on_close=lambda t=tab: self._tab.close_tab(t),
            on_focus=lambda t=tab: self._tab._focus_tab(t),
            on_zoom=lambda t=tab: self._tab.toggle_tile_zoom(t),
            address=tab._pane_address(),
        )
        frame.set_body(tab)
        frame.show_all()
        self._tab._tile_wrappers[tab] = frame
        return frame

    def _rebuild_tile_grid(self) -> None:
        for tab in list(self._tab._tabs):
            self._tab._detach_tab(tab)
        for child in list(self._tab._tile_grid.get_children()):
            self._tab._tile_grid.remove(child)
        self._tab._tile_wrappers.clear()
        self._tab._zoomed_tile = None
        count = len(self._tab._tabs)
        for index, tab in enumerate(self._tab._tabs):
            row, column = self._g.session_tile_position(index, count)
            self._tab._tile_grid.attach(self._tab._create_tile_wrapper(tab), column, row, 1, 1)
        self._tab._tile_grid.show_all()
        self._tab._sync_tile_frames()

    def _sync_tile_frames(self) -> None:
        """Focused tile, broadcast borders and titles of the tile frames."""

        current = self._tab._current_tab()
        for tab, frame in self._tab._tile_wrappers.items():
            frame.set_focused(tab is current, dim_others=len(self._tab._tile_wrappers) > 1)
            frame.set_broadcast(self._tab._broadcast_mode and self._tab._broadcast_included.get(tab, True))
            ctx = frame.style()
            (ctx.add_class if self._tab._broadcast_mode else ctx.remove_class)("broadcasting")
