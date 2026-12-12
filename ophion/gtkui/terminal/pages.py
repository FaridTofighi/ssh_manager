"""The terminal notebook's pages (moved from ``TerminalNotebook``): opening, adding, closing, duplicating and
renaming tabs, the terminal actions and where the status bar is docked.

See the package docstring for how moved code reads its owner (``self._tab``) and ``gtk_terminal``'s names
(``self._g``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Optional, Protocol

from . import Component
from .input_targets import bind
from ..session_close import CloseSnapshot, confirm_terminals

if TYPE_CHECKING:  # annotations only (moved signatures are unchanged)
    from gi.repository import Gtk  # type: ignore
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
    _current_tab: Any
    _default_font_scale: Any
    _detach_tab: Any
    _dock_statusbar: Any
    _emit_sessions_changed: Any
    _focus_after_layout: Any
    _focus_in_sessions: Any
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
    _ordered_tabs: Any
    _password_update_handler: Any
    _rebuild_tile_grid: Any
    _refresh_labels: Any
    _secure_store: Any
    _show_tab_menu: Any
    _status_dock: Any
    _sync_strip: Any
    _sync_tile_frames: Any
    _sync_toolbar: Any
    _tab_labels: Any
    _tab_status: Any
    _tabs: Any
    _tile_grid: Any
    _tile_mode: Any
    _tile_wrappers: Any
    _update_broadcast_ui: Any
    _update_placeholder: Any
    add_page: Any
    close_tab: Any
    close_with_broadcast_peers: Any
    get_toplevel: Any
    input_settings: Any
    label_for: Any
    new_local_terminal: Any
    new_terminal: Any
    on_duplicate_session: Any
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
        bind(self._tab, tab)
        tab.connect_activity(self._tab._on_tab_activity)
        if hasattr(tab, "set_input_settings"):  # terminals (file browsers have none)
            tab.set_input_settings(self._tab.input_settings)
            tab.on_open_preferences = lambda: self._tab.on_terminal_preferences() if self._tab.on_terminal_preferences else None

        self._tab._tabs.append(tab)
        self._tab._open_order.append(tab)
        self._tab._tab_status[tab] = False
        self._tab._broadcast_included[tab] = not bool(getattr(tab.host, "temporary_identity", ""))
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

    def close_tab(self, tab: Optional[TerminalTab] = None) -> None:
        target = tab or self._tab._current_tab()
        _close_pages(self, [target] if target is not None else [])

    def close_others(self, keep: Optional[TerminalTab]) -> None:
        _close_pages(self, [tab for tab in self._tab._tabs if tab is not keep])

    def close_to_right(self, tab: TerminalTab) -> None:
        ordered = self._tab._ordered_tabs()
        if tab in ordered:
            _close_pages(self, ordered[ordered.index(tab) + 1:])

    def _detach_tab(self, tab: TerminalTab) -> None:
        page_num = self._tab._notebook.page_num(tab)
        if page_num != -1:
            self._tab._notebook.remove_page(page_num)
        parent = tab.get_parent()
        if parent and hasattr(parent, "remove"):
            parent.remove(tab)
        wrapper = self._tab._tile_wrappers.pop(tab, None)
        if wrapper and wrapper.get_parent() is self._tab._tile_grid:
            self._tab._tile_grid.remove(wrapper)
        self._tab._tab_labels.pop(tab, None)
        self._tab._sync_strip()

    def duplicate_tab(self, tab: TerminalTab) -> None:
        if getattr(tab, "is_local", False):  # another shell in the same folder
            self._tab.new_local_terminal(cwd=tab.current_directory())
            return
        if self._tab.on_duplicate_session is not None:
            self._tab.on_duplicate_session(tab)
        else:
            self._tab.new_terminal(tab.host, profile=tab.profile)

    def rename_tab(self, tab: TerminalTab) -> None:
        toplevel = self._tab.get_toplevel()
        title = self._g.prompt_text(
            toplevel if isinstance(toplevel, self._g.Gtk.Window) else None,
            self._g._("Rename Session"),
            self._g._("Tab title for {alias} (enter the host alias to reset):").format(alias=tab.host.alias),
            tab.title,
            accept_label=self._g._("_Rename"),
        )
        if title:
            tab.title = title
            self._tab._refresh_labels()

    def terminal_action(self, name: str, focus: Optional[Gtk.Widget]) -> bool:
        """Run terminal action ``name`` on the focused terminal (``True`` when something handled it).

        Terminal shortcuts (copy, paste, Shift+Insert …) must never reach a terminal in the background:
        in a text field they do the field's own copy / paste / select all, anywhere else nothing.
        """

        if isinstance(focus, self._g.Vte.Terminal):
            tab = next((t for t in self._tab._tabs if getattr(t, "is_terminal", False) and focus in t._terminals()), None)
            if tab is None:
                return False
            run = {
                "copy": lambda: tab.copy_clipboard(focus),
                "paste": lambda: tab.paste_clipboard(focus),
                "paste-primary": lambda: tab.paste_primary(focus),
                "select-all-terminal": lambda: tab.select_all_terminal(focus),
                "clear-scrollback": lambda: tab.clear_scrollback(focus),
                "reset-terminal": lambda: tab.reset_terminal(focus),
                "terminal-menu": lambda: tab.show_terminal_menu(focus),
            }.get(name)
            if run is None:
                return False
            run()
            return True
        if isinstance(focus, (self._g.Gtk.Editable, self._g.Gtk.TextView)):
            signal = {"copy": "copy-clipboard", "paste": "paste-clipboard", "paste-primary": "paste-clipboard"}.get(name)
            if signal is not None:
                focus.emit(signal)  # what Ctrl+Insert / Shift+Insert do in the field itself
            elif name == "select-all-terminal":
                if isinstance(focus, self._g.Gtk.TextView):
                    focus.emit("select-all", True)
                else:
                    focus.select_region(0, -1)
            return True
        return False

    def _dock_statusbar(self) -> None:
        dock = self._tab._status_dock
        if dock is None:
            return
        current = None if self._tab._tile_mode else self._tab._current_tab()
        for tab in self._tab._tabs:
            if tab is not current:
                tab.reclaim_statusbar()
        for child in list(dock.get_children()):
            if current is None or child is not current.statusbar:
                if isinstance(child, self._g.SessionStatusBar):
                    owner = next((t for t in self._tab._tabs if t.statusbar is child), None)
                    if owner is not None:
                        owner.reclaim_statusbar()
                    else:
                        dock.remove(child)
        if current is not None and current.statusbar.get_parent() is not dock:
            bar = current.release_statusbar()
            dock.pack_start(bar, True, True, 0)
            bar.show()

    def set_status_dock(self, dock: Optional[Gtk.Box]) -> None:
        """Show the current session's status bar in ``dock`` (tabs mode only)."""

        self._tab._status_dock = dock
        self._tab._dock_statusbar()

    def _on_tab_activated(self, tab: TerminalTab) -> None:
        """A pane of ``tab`` became active: it is the current session (no-op if it already is)."""

        if tab not in self._tab._tabs:
            return
        if self._tab._tile_mode:
            if self._tab._last_current_tab is tab:
                return
            self._tab._last_current_tab = tab
            self._tab._sync_tile_frames()
            self._tab._sync_toolbar()
            self._tab._emit_sessions_changed()  # host bar, status bar, health
            return
        self._tab._last_current_tab = tab
        page = self._tab._notebook.page_num(tab)
        if page != -1 and page != self._tab._notebook.get_current_page():
            self._tab._notebook.set_current_page(page)  # _on_switch_page: strip, host bar, status bar
            self._tab._sync_toolbar()


def _close_pages(component: NotebookPages, requested) -> None:
    notebook = component._tab
    parent = notebook.get_toplevel()
    targets = tuple(dict.fromkeys(tab for tab in requested if tab in notebook._tabs))
    if (not targets or getattr(notebook, "_session_close_pending", False)
            or getattr(notebook, "_destroyed", False) or getattr(parent, "closing", False)):
        return
    notebook._session_close_pending = True
    try:
        with CloseSnapshot(notebook._ordered_tabs()) as snapshot:
            window = parent if isinstance(parent, component._g.Gtk.Window) else None
            if not confirm_terminals(window, targets):
                return
            for target in targets:
                if not _unchanged(component, snapshot) or not target.confirm_close():
                    return
            if not _unchanged(component, snapshot):
                return
            for target in targets:
                if getattr(notebook, "_destroyed", False):
                    break
                if target in notebook._tabs:
                    if not getattr(target, "_destroyed", False) and not snapshot.valid_page(target):
                        notebook._log(component._g._("Sessions changed. Remaining sessions were kept open."),
                                      component._g.Level.WARNING)
                        break
                    _close_approved(component, target)
    finally:
        notebook._session_close_pending = False


def _unchanged(component: NotebookPages, snapshot: CloseSnapshot) -> bool:
    if snapshot.valid(component._tab._ordered_tabs()):
        return True
    component._tab._log(component._g._("Sessions changed while confirming. Nothing was closed; try again."),
                        component._g.Level.WARNING)
    return False


def _close_approved(component: NotebookPages, target) -> None:
    restore = component._tab._focus_in_sessions()  # before: the closed session may hold the keyboard
    component._tab._detach_tab(target)
    component._tab._tabs.remove(target)
    if target in component._tab._open_order:
        component._tab._open_order.remove(target)
    component._tab._tab_status.pop(target, None)
    component._tab._tab_labels.pop(target, None)
    component._tab._refresh_labels()
    component._tab._tile_wrappers.pop(target, None)
    component._tab._broadcast_included.pop(target, None)
    target.set_input_observer(None)
    if component._tab._last_current_tab is target:
        component._tab._last_current_tab = component._tab._tabs[0] if component._tab._tabs else None
    if not getattr(target, "_destroyed", False):
        target.destroy()
    if component._tab._tile_mode:
        component._tab._rebuild_tile_grid()  # re-parents every tile: GTK drops the keyboard focus
    component._tab._update_placeholder()
    component._tab._update_broadcast_ui()
    component._tab._emit_sessions_changed()
    current = component._tab._current_tab()
    if restore and current is not None:
        component._g.GLib.idle_add(component._tab._focus_after_layout, current)
