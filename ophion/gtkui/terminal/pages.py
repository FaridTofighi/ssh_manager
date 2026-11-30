"""The terminal notebook's pages (moved from ``TerminalNotebook``): opening, adding, closing, duplicating and
renaming tabs, the terminal actions and where the status bar is docked.

See the package docstring for how moved code reads its owner (``self._tab``) and ``gtk_terminal``'s names
(``self._g``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Optional, Protocol

from . import Component

if TYPE_CHECKING:  # annotations only (moved signatures are unchanged)
    from ophion.config import HostEntry
    from ophion.gtk_terminal import PasswordProvider  # defined there; for annotations only
    from ophion.gtk_terminal import PasswordService  # defined there; for annotations only
    from ophion.gtk_terminal import TerminalTab  # defined there; for annotations only
    from ophion.gtkui.session_page import SessionPage
    from ophion.profiles import SessionProfile


class PagesHost(Protocol):
    """What ``NotebookPages`` uses of its owner (``TerminalNotebook``), read at call time."""

    _appearance: Any
    _append_tab_to_notebook: Any
    _broadcast_included: Any
    _default_font_scale: Any
    _detach_tab: Any
    _emit_sessions_changed: Any
    _focus_neighbor_tile: Any
    _focus_tab: Any
    _last_current_tab: Any
    _log: Any
    _notebook: Any
    _on_tab_activated: Any
    _on_tab_activity: Any
    _on_tab_close_requested: Any
    _on_tab_input: Any
    _on_tab_session_closed: Any
    _on_tab_status_changed: Any
    _open_order: Any
    _password_update_handler: Any
    _rebuild_tile_grid: Any
    _refresh_labels: Any
    _secure_store: Any
    _show_tab_menu: Any
    _sync_strip: Any
    _tab_labels: Any
    _tab_status: Any
    _tabs: Any
    _tile_mode: Any
    _update_broadcast_ui: Any
    _update_placeholder: Any
    add_page: Any
    close_tab: Any
    close_with_broadcast_peers: Any
    input_settings: Any
    label_for: Any
    on_terminal_preferences: Any
    reconnect_with_broadcast_peers: Any
    tab_tooltip: Any


class NotebookPages(Component):
    """The pages part of ``TerminalNotebook``."""

    def new_terminal(self, host: HostEntry, *, autostart: bool = True, profile: Optional["SessionProfile"] = None,
                     password_provider: Optional[PasswordProvider] = None,
                     password_service: Optional[PasswordService] = None) -> TerminalTab:
        tab = self._g.TerminalTab(
            host,
            self._tab._log,
            self._tab._default_font_scale,
            password_store=self._tab._secure_store,
            password_update_handler=self._tab._password_update_handler,
            autostart=autostart,
            profile=profile,
            appearance=self._tab._appearance,
            password_provider=password_provider,
            password_service=password_service,
        )
        self._tab.add_page(tab)
        return tab

    def add_page(self, tab: SessionPage) -> SessionPage:
        """Add any session page (terminal, file browser …) to the tabs / tile grid."""

        tab.connect("status-changed", self._tab._on_tab_status_changed)
        tab.connect("session-closed", self._tab._on_tab_session_closed)
        tab.connect("close-requested", self._tab._on_tab_close_requested)
        if tab.is_terminal:
            tab.connect("close-ended-requested", lambda t: self._tab.close_with_broadcast_peers(t))
            tab.connect("reconnect-requested", lambda t: self._tab.reconnect_with_broadcast_peers(t))
        tab.on_activated = self._tab._on_tab_activated
        tab.on_focus_neighbor = lambda direction, t=tab: self._tab._focus_neighbor_tile(t, direction)
        tab.set_input_observer(self._tab._on_tab_input)
        tab.connect_activity(self._tab._on_tab_activity)
        if hasattr(tab, "set_input_settings"):  # terminals (file browsers have none)
            tab.set_input_settings(self._tab.input_settings)
            tab.on_open_preferences = lambda: self._tab.on_terminal_preferences() if self._tab.on_terminal_preferences else None

        self._tab._tabs.append(tab)
        self._tab._open_order.append(tab)
        self._tab._tab_status[tab] = False
        self._tab._broadcast_included[tab] = True
        self._tab._last_current_tab = tab

        if self._tab._tile_mode:
            self._tab._rebuild_tile_grid()
        else:
            self._tab._append_tab_to_notebook(tab)
        self._tab._refresh_labels()
        self._tab._update_placeholder()
        self._tab._update_broadcast_ui()
        self._tab._emit_sessions_changed()
        self._g.GLib.idle_add(tab.focus_terminal)
        return tab

    def _append_tab_to_notebook(self, tab: TerminalTab) -> int:
        self._tab._detach_tab(tab)
        label = self._g.SessionTab(
            self._tab.label_for(tab),
            on_activate=lambda t=tab: self._tab._focus_tab(t),
            on_close=lambda t=tab: self._tab.close_tab(t),
            on_context_menu=lambda event, t=tab: self._tab._show_tab_menu(t, event),
            tooltip_text=lambda t=tab: self._tab.tab_tooltip(t),
        )
        label.set_title(self._tab.label_for(tab), tab.status)
        self._tab._tab_labels[tab] = label
        page_num = self._tab._notebook.append_page(tab, None)
        tab.show_all()
        self._tab._sync_strip()
        self._tab._notebook.set_current_page(page_num)
        return page_num
