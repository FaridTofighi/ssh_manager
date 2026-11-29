"""Remote statistics of a terminal tab: CPU, memory and disk in its status bar (moved from ``TerminalTab``).

A worker thread asks the server every 10 s (over the session's own connection when it has one, else a separate
``ssh`` command); the result is shown on the main thread.

See the package docstring for how moved code reads its owner (``self._tab``) and ``gtk_terminal``'s names
(``self._g``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Protocol

from . import Component

if TYPE_CHECKING:  # annotations only (moved signatures are unchanged)
    pass


class StatsHost(Protocol):
    """What ``TabStats`` uses of its owner (``TerminalTab``), read at call time."""

    _cpu_label: Any
    _disk_label: Any
    _info_spinner: Any
    _log: Any
    _mem_label: Any
    _reset_stats_labels: Any
    _session_active: Any
    _show_stats_once: Any
    _start_stats_updates: Any
    _stats_enabled: Any
    _stats_source_id: Any
    _stats_updating: Any
    _statusbar: Any
    _stop_stats_updates: Any
    _update_stats: Any


class TabStats(Component):
    """The stats part of ``TerminalTab``."""

    def _reset_stats_labels(self) -> None:
        for label, text in ((self._tab._cpu_label, "CPU: —"), (self._tab._mem_label, "Mem: —"), (self._tab._disk_label, "Disk: —")):
            label.set_text(text)
            label.set_tooltip_text(None)
            self._g.apply_stat_level(label, None)
        self._g.set_spinner_busy(self._tab._info_spinner, False)
        if hasattr(self._tab, "_statusbar"):
            self._tab._statusbar.set_stats_visible(False)

    def set_stats_visible(self, visible: bool) -> None:
        self._tab._stats_enabled = bool(visible)
        if visible:
            self._tab._show_stats_once()
        else:
            self._tab._stop_stats_updates()

    def _show_stats_once(self) -> None:
        if not self._tab._session_active:
            self._tab._log(self._g._("Remote stats require an active session."), self._g.Level.INFO)
            return
        self._tab._start_stats_updates()

    def _start_stats_updates(self) -> None:
        if self._tab._stats_source_id or not self._tab._stats_enabled:
            return
        self._tab._statusbar.set_stats_visible(True)
        self._tab._update_stats()
        self._tab._stats_source_id = self._g.GLib.timeout_add_seconds(10, self._tab._update_stats)

    def _stop_stats_updates(self) -> None:
        if self._tab._stats_source_id:
            self._g.GLib.source_remove(self._tab._stats_source_id)
            self._tab._stats_source_id = 0
        self._tab._stats_updating = False
        self._tab._reset_stats_labels()
