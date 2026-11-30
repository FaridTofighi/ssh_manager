"""Broadcast input and the ended-session keys of a terminal tab (moved from ``TerminalTab``), and the
notebook side of broadcast (``NotebookBroadcast``, moved from ``TerminalNotebook``).

See the package docstring for how moved code reads its owner (``self._tab``) and ``gtk_terminal``'s names
(``self._g``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Callable, List, Optional, Protocol

from . import Component

if TYPE_CHECKING:  # annotations only (moved signatures are unchanged)
    from gi.repository import Gdk, Vte  # type: ignore
    from ophion.gtk_terminal import TerminalTab  # defined there; for annotations only
    from ophion.gtkui.session_page import SessionPage


class BroadcastHost(Protocol):
    """What ``TabBroadcast`` uses of its owner (``TerminalTab``), read at call time."""

    _active_terminal: Any
    _has_handler: Any
    _input_observer: Any
    _last_key_input: Any
    _observe_terminal_input: Any
    _pane_frames: Any
    _pane_holder: Any
    _request_close: Any
    _request_close_ended: Any
    _request_reconnect: Any
    _session_active: Any
    emit: Any
    focus_neighbor: Any
    reconnect: Any


class TabBroadcast(Component):
    """The broadcast part of ``TerminalTab``."""

    def set_broadcast_highlight(self, active: bool) -> None:
        ctx = self._tab._pane_holder.get_style_context()
        (ctx.add_class if active else ctx.remove_class)("broadcast-active")
        for frame in self._tab._pane_frames.values():
            frame.set_broadcast(active)

    def set_input_observer(self, observer: Optional[Callable[["TerminalTab", str], None]]) -> None:
        self._tab._input_observer = observer

    def feed_input(self, data: str) -> None:
        term = self._tab._active_terminal()
        if term and data:
            term.feed_child(data.encode("utf-8"))

    def _on_terminal_key_press(self, _term: Vte.Terminal, event: Gdk.EventKey) -> bool:
        keyval = event.keyval
        default_mask = self._g.Gtk.accelerator_get_default_mod_mask()
        modifiers = event.state & default_mask
        lower = self._g.Gdk.keyval_to_lower(keyval)

        direction = self._g._PANE_KEYS.get(keyval) if modifiers == self._g.Gdk.ModifierType.MOD1_MASK else None
        if direction is not None and self._tab.focus_neighbor(direction):
            return True  # Alt+arrow moved focus to another pane (otherwise the terminal gets it)

        if lower == self._g.Gdk.KEY_r and modifiers == 0:
            if not self._tab._session_active:
                self._tab._request_reconnect()
                return True
            return False

        if lower == self._g.Gdk.KEY_q and modifiers == 0:
            if not self._tab._session_active:
                self._tab._request_close_ended()
                return True
        payload = self._g.terminal_key_event_payload(event)
        if payload:
            self._tab._last_key_input = (_term, payload, self._g.time.monotonic())
            self._tab._observe_terminal_input(_term, payload)
            if self._tab._input_observer:
                self._tab._input_observer(self._tab, payload)
        return False

    def _request_close(self) -> None:
        self._tab.emit("close-requested")

    def _has_handler(self, signal: str) -> bool:
        return self._g.GObject.signal_has_handler_pending(self._tab, self._g.GObject.signal_lookup(signal, self._g.TerminalTab), 0, False)

    def _request_close_ended(self) -> None:
        """The user closes this ended session (``q``, the banner): in broadcast, its ended peers go too."""

        if self._tab._has_handler("close-ended-requested"):
            self._tab.emit("close-ended-requested")
        else:  # not in a notebook (tests)
            self._tab._request_close()

    def _request_reconnect(self) -> None:
        """The user reconnects this ended session (``r``, the banner): in broadcast, its ended peers too."""

        if self._tab._has_handler("reconnect-requested"):
            self._tab.emit("reconnect-requested")
        else:  # not in a notebook (tests)
            self._tab.reconnect()


class NotebookBroadcastHost(Protocol):
    """What ``NotebookBroadcast`` uses of its owner (``TerminalNotebook``), read at call time."""

    _active_terminal: Any
    _as_user: Any
    _broadcast_included: Any
    _broadcast_mode: Any
    _broadcast_strip: Any
    _close_tab_after_idle: Any
    _current_tab: Any
    _has_handler: Any
    _in_tab_order: Any
    _input_observer: Any
    _last_key_input: Any
    _log: Any
    _observe_terminal_input: Any
    _on_tab_activated: Any
    _ordered_tabs: Any
    _pane_frames: Any
    _pane_holder: Any
    _reconnect_peer: Any
    _request_close: Any
    _request_close_ended: Any
    _request_reconnect: Any
    _session_active: Any
    _set_tile_mode: Any
    _sync_tile_frames: Any
    _sync_toolbar: Any
    _tab_status: Any
    _tabs: Any
    _terminal_tabs: Any
    _tile_mode: Any
    _update_broadcast_ui: Any
    close_tab: Any
    emit: Any
    ended_broadcast_peers: Any
    focus_neighbor: Any
    reconnect: Any
    set_broadcast_mode: Any


class NotebookBroadcast(Component):
    """The broadcast part of ``TerminalNotebook``."""

    def set_broadcast_mode(self, active: bool) -> None:
        active = bool(active)
        if active == self._tab._broadcast_mode:
            self._tab._sync_toolbar()
            return
        if active and len(self._tab._terminal_tabs()) < 2:  # file browsers never take part
            self._tab._log(self._g._("Broadcast needs at least two open terminal sessions."), self._g.Level.INFO)
            self._tab._sync_toolbar()
            return
        self._tab._broadcast_mode = active
        if active and not self._tab._tile_mode:
            self._tab._set_tile_mode(True)
        self._tab._update_broadcast_ui()
        self._tab._sync_toolbar()
        self._tab._log(
            self._g._("Broadcast input enabled. Excluded sessions will not receive mirrored input.")
            if active
            else self._g._("Broadcast input disabled."),
            self._g.Level.WARNING if active else self._g.Level.INFO,
        )

    def toggle_broadcast(self) -> None:
        self._tab._as_user(lambda: self._tab.set_broadcast_mode(not self._tab._broadcast_mode))

    def _terminal_tabs(self) -> List[SessionPage]:
        return [tab for tab in self._tab._tabs if tab.is_terminal]

    def _update_broadcast_ui(self) -> None:
        targets = [t for t in self._tab._terminal_tabs()
                   if self._tab._broadcast_included.get(t, True) and self._tab._tab_status.get(t, False)]
        self._tab._broadcast_strip.set_target_count(len(targets))
        self._tab._broadcast_strip.set_reveal_child(self._tab._broadcast_mode)
        for tab in self._tab._tabs:
            # In tile mode the tile frame shows it; the tab's own outline is for tabs mode.
            tab.set_broadcast_highlight(self._tab._broadcast_mode and self._tab._broadcast_included.get(tab, True))
        self._tab._sync_tile_frames()

    def _on_broadcast_include_toggled(self, tab: TerminalTab, active: bool) -> None:
        self._tab._broadcast_included[tab] = active
        self._tab._update_broadcast_ui()

    def macro_targets(self, source: TerminalTab) -> List[TerminalTab]:
        """Sessions a macro run from ``source`` types into: ``source`` first, then what typed input reaches.

        The same rule as typed input (:func:`broadcast_target_tabs`): with broadcast on and ``source``
        included, every other included, connected terminal session (in tab order); otherwise only
        ``source``. ``[]`` when ``source`` is not a connected terminal session.
        """

        if source not in self._tab._tabs or not getattr(source, "is_terminal", False) \
                or not self._tab._tab_status.get(source, False):
            return []
        if not self._tab._broadcast_mode:
            return [source]
        others = self._g.broadcast_target_tabs(self._tab._terminal_tabs(), source, self._tab._broadcast_included, self._tab._tab_status)
        return [source] + self._tab._in_tab_order(others, source)

    def macro_unreachable(self, source: TerminalTab) -> List[TerminalTab]:
        """Sessions included in the broadcast that a macro from ``source`` skips because they are not connected."""

        if not self._tab._broadcast_mode or source not in self._tab._tabs:
            return []
        everyone = {tab: True for tab in self._tab._terminal_tabs()}
        reachable = set(self._g.broadcast_target_tabs(self._tab._terminal_tabs(), source, self._tab._broadcast_included,
                                              self._tab._tab_status))
        if not self._tab._tab_status.get(source, False):
            return []
        wanted = self._g.broadcast_target_tabs(self._tab._terminal_tabs(), source, self._tab._broadcast_included, everyone)
        return self._tab._in_tab_order([tab for tab in wanted if tab not in reachable], source)

    def _in_tab_order(self, tabs: List[TerminalTab], source: TerminalTab) -> List[TerminalTab]:
        order = {tab: index for index, tab in enumerate(self._tab._ordered_tabs())}
        unique = [tab for tab in dict.fromkeys(tabs) if tab is not source]
        return sorted(unique, key=lambda tab: order.get(tab, len(order)))

    def _on_tab_input(self, source: TerminalTab, data: str) -> None:
        if source is not self._tab._current_tab():
            self._tab._on_tab_activated(source)  # typing into a pane makes it the broadcast source
        if not self._tab._broadcast_mode or not data:
            return
        for target in self._g.broadcast_target_tabs(self._tab._terminal_tabs(), source, self._tab._broadcast_included,
                                            self._tab._tab_status):
            target.feed_input(data)

    def ended_broadcast_peers(self, tab: SessionPage) -> List[SessionPage]:
        """The other ended terminal sessions in the broadcast, in tab order; ``[]`` unless broadcast is on and
        ``tab`` is an included, ended terminal session (sessions still connected are never included)."""

        def ended(page: self._g.SessionPage) -> bool:
            return bool(page.is_terminal and self._tab._broadcast_included.get(page, True)
                        and getattr(page, "session_ended", False))

        if not self._tab._broadcast_mode or tab not in self._tab._tabs or not ended(tab):
            return []
        return [page for page in self._tab._ordered_tabs() if page is not tab and ended(page)]

    def close_with_broadcast_peers(self, tab: SessionPage) -> None:
        """Close ``tab`` and its ended broadcast peers, each through :meth:`close_tab` (asks, cleans up)."""

        for target in [tab, *self._tab.ended_broadcast_peers(tab)]:
            self._g.GLib.idle_add(self._tab._close_tab_after_idle, target)

    def reconnect_with_broadcast_peers(self, tab: SessionPage) -> None:
        """Reconnect ``tab`` at once, then its ended broadcast peers 150 ms apart (in tab order), each on its own."""

        for index, peer in enumerate(self._tab.ended_broadcast_peers(tab), start=1):
            self._g.GLib.timeout_add(self._g.RECONNECT_STAGGER_MS * index, self._tab._reconnect_peer, peer)
        self._tab._reconnect_peer(tab)

    def _reconnect_peer(self, tab: SessionPage) -> bool:
        if tab in self._tab._tabs:  # closed meanwhile: nothing to do
            try:
                tab.reconnect()
            except Exception as exc:  # one session failing never stops the others
                self._g.LOGGER.warning("reconnecting %s failed: %s", getattr(tab, "title", "a session"), type(exc).__name__)
        return self._g.GLib.SOURCE_REMOVE

    def _close_tab_after_idle(self, tab: TerminalTab) -> bool:
        self._tab.close_tab(tab)
        return self._g.GLib.SOURCE_REMOVE
