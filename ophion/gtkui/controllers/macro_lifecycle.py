"""Window-local macro notifications and original recording connection identity."""
from __future__ import annotations

import logging
from typing import Callable

LOGGER = logging.getLogger(__name__)


class MacroLifecycle:
    def __init__(self) -> None:
        self.listeners: list[Callable[[str], None]] = []
        self.pending = None
        self.offering = False
        self.save_error = ""
        self.duplicates: dict[str, str] = {}
        self.new_drafts: dict[str, tuple[object, float]] = {}

    def subscribe(self, callback: Callable[[str], None]) -> Callable[[], None]:
        def listener(kind: str) -> None:
            callback(kind)

        self.listeners.append(listener)

        def cleanup() -> None:
            if listener in self.listeners:
                self.listeners.remove(listener)

        return cleanup

    def notify(self, kind: str) -> None:
        for callback in tuple(self.listeners):
            try:
                callback(kind)
            except Exception as exc:
                LOGGER.warning("Macro observer failed (%s)", type(exc).__name__)


class RecordingTarget:
    """Retain resource objects, not their recyclable IDs; never follow a reconnect."""

    def __init__(self, tab, term) -> None:
        self.tab, self.term = tab, term
        secondary = getattr(tab, "_secondary_connection", None)
        self.connection = secondary if secondary is not None and secondary._terminal is term else tab
        self.secondary = term is getattr(tab, "_secondary_terminal", None)
        self.fingerprint = self._fingerprint()
        self.invalidated = False

    def _fingerprint(self) -> tuple:
        connection = self.connection
        return (getattr(connection, "_primary_spawn_token", None), getattr(connection, "_bridge", None),
                getattr(connection, "_child_pid", None), getattr(connection, "_session", None),
                getattr(self.tab, "_secondary_spawn_token", None) if self.secondary else None,
                getattr(self.tab, "_secondary_pid", None) if self.secondary else None)

    def valid(self) -> bool:
        if (self.invalidated or getattr(self.tab, "_destroyed", False)
                or getattr(self.connection, "_destroyed", False) or self.term not in self.tab._terminals()
                or not self.connection.is_session_active() or not self._same_resources()):
            return False
        if self.secondary:
            if self.term is not getattr(self.tab, "_secondary_terminal", None):
                return False
            if self.connection is not self.tab:
                return getattr(self.tab, "_secondary_connection", None) is self.connection
            return bool(getattr(self.tab, "_secondary_active", False))
        return self.term is getattr(self.tab, "_terminal", self.term)

    def _same_resources(self) -> bool:
        current = self._fingerprint()
        return (all(current[index] is self.fingerprint[index] for index in (0, 1, 3, 4))
                and current[2] == self.fingerprint[2] and current[5] == self.fingerprint[5])

    def status_changed(self, connected: bool) -> None:
        if not connected or not self.valid():
            self.invalidated = True
