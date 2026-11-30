"""Tiles of the terminal notebook: the grid, zoom and focus between tiles (moved from ``TerminalNotebook``).

See the package docstring for how moved code reads its owner (``self._tab``) and ``gtk_terminal``'s names
(``self._g``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Optional, Protocol

from . import Component

if TYPE_CHECKING:  # annotations only (moved signatures are unchanged)
    from gi.repository import Vte  # type: ignore
    from ophion.gtk_terminal import TerminalTab  # defined there; for annotations only
    from ophion.gtkui.views.workspace import TileFrame


class TileHost(Protocol):
    """What ``NotebookTiles`` uses of its owner (``TerminalNotebook``), read at call time."""

    _append_tab_to_notebook: Any
    _as_user: Any
    _broadcast_included: Any
    _broadcast_mode: Any
    _create_tile_wrapper: Any
    _current_tab: Any
    _detach_tab: Any
    _dock_statusbar: Any
    _emit_sessions_changed: Any
    _focus_after_layout: Any
    _focus_in_sessions: Any
    _focus_tab: Any
    _last_current_tab: Any
    _notebook: Any
    _on_broadcast_include_toggled: Any
    _on_switch_page: Any
    _rebuild_tile_grid: Any
    _rebuilding_layout: Any
    _set_tile_mode: Any
    _sync_tile_frames: Any
    _sync_toolbar: Any
    _tabs: Any
    _tile_grid: Any
    _tile_mode: Any
    _tile_wrappers: Any
    _update_placeholder: Any
    _user_layout_change: Any
    _zoomed_tile: Any
    close_tab: Any
    get_toplevel: Any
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

    def toggle_tile_zoom(self, tab: Optional[TerminalTab] = None) -> None:
        """Show one tile alone without leaving tile mode; again to restore the grid."""

        if not self._tab._tile_mode:
            return
        tab = tab or self._tab._current_tab()
        zoom = self._tab._zoomed_tile is None and tab is not None
        self._tab._zoomed_tile = tab if zoom else None
        for other, frame in self._tab._tile_wrappers.items():
            frame.set_visible(not zoom or other is tab)
            frame.set_zoomed(zoom)
        if tab is not None:
            self._tab._focus_tab(tab)

    def _focus_neighbor_tile(self, tab: TerminalTab, direction: str) -> bool:
        """Alt+arrows in tile mode: the tile next to ``tab`` in the grid."""

        if not self._tab._tile_mode or tab not in self._tab._tabs or len(self._tab._tabs) < 2:
            return False
        count = len(self._tab._tabs)
        positions = {t: self._g.session_tile_position(i, count) for i, t in enumerate(self._tab._tabs)}
        row, column = positions[tab]
        d_row, d_col = {"left": (0, -1), "right": (0, 1), "up": (-1, 0), "down": (1, 0)}[direction]
        target = next((t for t, pos in positions.items() if pos == (row + d_row, column + d_col)), None)
        if target is None:
            return False
        self._tab._focus_tab(target)
        return True

    def _set_tile_mode(self, active: bool) -> None:
        """Tile ↔ tabs. The session the user was in stays current and gets the keyboard back once shown.

        Re-parenting the tabs drops GTK's focus, and the notebook's switch-page fired by removing and
        re-adding pages used to make another session current: both are handled here, for every path
        (toolbar, menu, shortcut, broadcast, the last-but-one session closed).
        """

        if active == self._tab._tile_mode:
            return
        keep = self._tab._current_tab() or (self._tab._tabs[0] if self._tab._tabs else None)
        restore = self._tab._focus_in_sessions()
        self._tab._tile_mode = active
        self._tab._rebuilding_layout = True
        try:
            if active:
                self._tab._last_current_tab = keep
                self._tab._rebuild_tile_grid()
            else:
                for tab in list(self._tab._tabs):
                    self._tab._detach_tab(tab)
                for tab in self._tab._tabs:
                    self._tab._append_tab_to_notebook(tab)
        finally:
            self._tab._rebuilding_layout = False
        self._tab._last_current_tab = keep
        if active:
            self._tab._sync_tile_frames()
        elif keep in self._tab._tabs:
            page_num = self._tab._notebook.page_num(keep)
            if page_num != -1:
                self._tab._notebook.set_current_page(page_num)
                self._tab._on_switch_page(self._tab._notebook, keep, page_num)  # labels, strip (no signal if already current)
        self._tab._update_placeholder()
        self._tab._dock_statusbar()
        self._tab._sync_toolbar()
        self._tab._emit_sessions_changed()  # host bar, status bar
        if restore and keep is not None and not self._tab._user_layout_change:  # a user toggle: _as_user does it
            self._g.GLib.idle_add(self._tab._focus_after_layout, keep)

    def _focus_in_sessions(self) -> bool:
        """Keyboard focus is in the sessions area, or nowhere (then the session may take it)."""

        toplevel = self._tab.get_toplevel()
        focus = toplevel.get_focus() if isinstance(toplevel, self._g.Gtk.Window) else None
        return focus is None or focus is self._tab or focus.is_ancestor(self._tab)

    def _focus_after_layout(self, tab: TerminalTab) -> bool:
        """Once the new layout is shown: the kept session's active pane gets the keyboard (if still current)."""

        if tab in self._tab._tabs and tab is self._tab._current_tab():
            tab.focus_terminal()  # waits until the terminal is realized and mapped
        return self._g.GLib.SOURCE_REMOVE

    def activate_pane(self, tab: TerminalTab, terminal: Optional[Vte.Terminal] = None) -> bool:
        """Make ``tab`` (and ``terminal``, one of its panes) active and give it the keyboard.

        The single activation path for the workspace: clicks on a pane or tile,
        Alt+arrows, Ctrl+Tab, Alt+1…9, the session strip and the tab menu all end
        up in :meth:`TerminalTab.activate_pane`, which reports back through
        :meth:`_on_tab_activated`. Returns whether the active pane of ``tab`` changed.
        """

        if tab not in self._tab._tabs:
            return False
        return tab.activate_pane(terminal)
