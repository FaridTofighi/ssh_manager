"""Project existing session views onto Inventory without a connection registry."""
from __future__ import annotations

from typing import TYPE_CHECKING

from ..theme.tokens import ConnectionStatus
from .temporary_connection import is_temporary

if TYPE_CHECKING:
    from ...config import HostEntry
    from ..session_page import SessionPage
    from .session_controller import SessionController


def bind(controller: SessionController, tab: SessionPage, host: HostEntry) -> None:
    """Attach one projection per Inventory-bound page; temporary pages stay local."""
    if is_temporary(host) or getattr(tab, "is_local", False):
        return
    if isinstance(getattr(tab, "_inventory_status_projection", None), _Projection):
        return
    projection = _Projection(controller, tab, host)
    tab._inventory_status_projection = projection
    tab.connect("status-changed", projection.on_status)
    tab.connect("session-closed", projection.on_closed)
    tab.connect("destroy", projection.on_destroy)
    secondary = getattr(tab, "_secondary_connection", None)
    if secondary is not None:
        bind_secondary(tab, secondary)


def bind_secondary(owner: SessionPage, connection: SessionPage) -> None:
    """Called after native split adoption; a replaced pane is never adopted again."""
    projection = getattr(owner, "_inventory_status_projection", None)
    if (isinstance(projection, _Projection) and not projection.destroyed
            and getattr(owner, "_secondary_connection", None) is connection
            and projection.identity == _identity(projection.controller, connection.host)):
        bind(projection.controller, connection, connection.host)
        child = connection._inventory_status_projection
        terminal = getattr(connection, "_terminal", None)
        if terminal is not None and not child.terminal_bound:
            # Manual split closure retires the connection before destroying its
            # VTE; its auxiliary Gtk.Box may still be alive during that teardown.
            terminal.connect("destroy", child.on_destroy)
            child.terminal_bound = True


def _identity(controller: SessionController, host: HostEntry) -> tuple[str, str]:
    return ("id", host.id) if host.id else ("path", controller.win.creds.host_key(host))


class _Projection:
    """Signal lifetime bookkeeping only; all displayed states come from pages."""

    def __init__(self, controller: SessionController, tab: SessionPage, host: HostEntry) -> None:
        self.controller, self.tab, self.host = controller, tab, host
        self.identity = _identity(controller, host)
        self.notified = False
        self.ended = False
        self.destroyed = False
        self.terminal_bound = False

    def _members(self):
        for page in self.controller.win.terminal_tabs.tabs():
            parent = getattr(page, "_inventory_status_projection", None)
            if not isinstance(parent, _Projection) or parent.destroyed:
                continue
            for candidate in (page, getattr(page, "_secondary_connection", None)):
                projection = getattr(candidate, "_inventory_status_projection", None)
                if (isinstance(projection, _Projection) and not projection.destroyed
                        and projection.identity == self.identity):
                    yield projection

    def _key(self) -> str | None:
        if self.identity[0] == "path":
            return self.identity[1]
        # Inventory keys are paths even for the UUID backend. Use the existing
        # unfiltered Inventory lookup, not the visible search/filter projection.
        host = self.controller.inventory_host(self.identity[1])
        return self.controller.win.creds.host_key(host) if host is not None else None

    def _state(self) -> ConnectionStatus:
        state = ConnectionStatus.coerce(self.tab.status)
        if self.ended and state is not ConnectionStatus.FAILED:
            return ConnectionStatus.UNKNOWN
        return state

    def publish(self, *, preserve_failure: bool = False) -> None:
        key = self._key()
        if key is None or getattr(self.controller.win, "closing", False):
            return
        states = {member._state() for member in self._members()}
        state = next((value for value in (ConnectionStatus.CONNECTED, ConnectionStatus.CONNECTING,
                                         ConnectionStatus.FAILED) if value in states), ConnectionStatus.UNKNOWN)
        tree = self.controller.win.tree
        if preserve_failure and state is ConnectionStatus.UNKNOWN and tree.host_status.get(key) == "failed":
            state = ConnectionStatus.FAILED
        if tree.host_status.get(key, "unknown") != state.value:
            tree.set_host_status_for_key(key, state.value)

    def on_status(self, _tab, _alias: str, connected: bool) -> None:
        if (self.destroyed or getattr(self.controller.win, "closing", False)
                or not any(member is self for member in self._members())):
            return
        self.ended = False
        self.publish()
        if connected and self._state() is ConnectionStatus.CONNECTED and not self.notified:
            self.notified = True
            self.controller.notify_connection_success(self.host)

    def on_closed(self, _tab, _alias: str, _normal: bool) -> None:
        if not self.destroyed:
            self.ended = True
            self.publish()

    def on_destroy(self, *_args) -> None:
        if not self.destroyed:
            self.destroyed = True
            self.publish(preserve_failure=True)
