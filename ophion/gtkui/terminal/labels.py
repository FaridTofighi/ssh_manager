"""Tab labels and tooltips of the terminal notebook (moved from ``TerminalNotebook``).

See the package docstring for how moved code reads its owner (``self._tab``) and ``gtk_terminal``'s names
(``self._g``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, List, Protocol

from . import Component

if TYPE_CHECKING:  # annotations only (moved signatures are unchanged)
    from ophion.gtk_terminal import TerminalTab  # defined there; for annotations only
    from ophion.gtkui.tab_labels import SessionLabelInfo


class LabelHost(Protocol):
    """What ``NotebookLabels`` uses of its owner (``TerminalNotebook``), read at call time."""

    _label_counters: Any
    _label_info: Any
    _label_mode: Any
    _labels: Any
    _open_order: Any
    _ordered_tabs: Any
    _refresh_labels: Any
    _set_tab_label_text: Any
    _tab_labels: Any
    _tab_status: Any
    _tabs: Any
    _tile_wrappers: Any
    label_for: Any


class NotebookLabels(Component):
    """The labels part of ``TerminalNotebook``."""

    def set_label_mode(self, mode: object) -> None:
        """Settings → Appearance → Tab label: name, IP address, or both."""

        self._tab._label_mode = self._g.TabLabelMode.coerce(mode)
        self._tab._refresh_labels()

    def label_for(self, tab: TerminalTab) -> str:
        return self._tab._labels.get(tab) or tab.title

    def labels(self) -> List[str]:
        """Labels of the open sessions in tab order."""

        return [self._tab.label_for(tab) for tab in self._tab._ordered_tabs()]

    def _label_info(self, tab: TerminalTab) -> SessionLabelInfo:
        if getattr(tab, "is_local", False):  # the shell's title ("Local" until it sets one)
            return self._g.SessionLabelInfo(key=tab, alias=tab.title, hostname=tab.title, port=0, custom_name=tab.custom_title)
        try:
            hostname, port, _user = self._g.host_connection_params(tab.host)
        except Exception:  # malformed host entry: fall back to the alias
            hostname, port = tab.host.alias, 22
        return self._g.SessionLabelInfo(key=tab, alias=tab.host.alias, hostname=hostname, port=port,
                                custom_name=tab.custom_title)

    def _refresh_labels(self) -> None:
        order = [tab for tab in self._tab._open_order if tab in self._tab._tabs]
        labels, self._tab._label_counters = self._g.session_tab_labels(
            [self._tab._label_info(tab) for tab in order], self._tab._label_mode, self._tab._label_counters
        )
        self._tab._labels = dict(zip(order, labels))
        for tab in order:
            self._tab._set_tab_label_text(tab)

    def tab_tooltip(self, tab: TerminalTab) -> str:
        """``alias`` / ``user@host:port`` / ``Connected · 121×38`` (+ duplicate hint)."""

        if getattr(tab, "is_local", False):
            details = [tab.title, self._g._("Local terminal: {shell}").format(shell=tab.shell_path)]
            folder = tab.current_directory()
            if folder:
                details.append(folder)
            return "\n".join(details)
        lines = [tab.custom_title or tab.host.alias]
        if tab.custom_title:
            lines.append(tab.host.alias)
        try:
            hostname, port, user = self._g.host_connection_params(tab.host)
            lines.append(f"{user}@{hostname}:{port}")
        except Exception:
            self._g.LOGGER.debug("tab tooltip: no connection parameters", exc_info=True)
        status = self._g.status_text(tab.status)
        columns, rows = tab.terminal_size
        lines.append(f"{status} · {columns}×{rows}" if columns and rows else status)
        if self._g.is_duplicate(self._tab._label_counters.get(tab, 1)):
            lines.append(self._g._("Duplicate session"))
        return "\n".join(lines)

    def _tab_label_text(self, tab: TerminalTab) -> str:
        connected = self._tab._tab_status.get(tab, False)
        indicator = "●" if connected else "○"
        return f"{indicator} {self._tab.label_for(tab)}"

    def _set_tab_label_text(self, tab: TerminalTab) -> None:
        label = self._tab._tab_labels.get(tab)
        if label:
            label.set_title(self._tab.label_for(tab), tab.status)
        frame = self._tab._tile_wrappers.get(tab)
        if frame:
            frame.set_title(self._tab.label_for(tab), tab.status)
        tab.set_pane_label(self._tab.label_for(tab))
