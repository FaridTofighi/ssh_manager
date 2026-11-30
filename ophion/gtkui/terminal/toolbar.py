"""The terminal notebook's toolbar, tab strip and menus (moved from ``TerminalNotebook``).

See the package docstring for how moved code reads its owner (``self._tab``) and ``gtk_terminal``'s names
(``self._g``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Protocol

from . import Component

if TYPE_CHECKING:  # annotations only (moved signatures are unchanged)
    from ophion.gtkui.views.workspace import SessionTab


class ToolbarHost(Protocol):
    """What ``NotebookToolbar`` uses of its owner (``TerminalNotebook``), read at call time."""

    _notebook: Any
    _on_broadcast_toggled: Any
    _on_split_toggled: Any
    _on_stats_toggled: Any
    _on_strip_reorder: Any
    _on_tabs_menu_toggled: Any
    _on_tile_toggled: Any
    _ordered_tabs: Any
    _overflow_menu_spec: Any
    _request_quick_connect: Any
    _strip: Any
    _strip_separator: Any
    _sync_strip: Any
    _tab_labels: Any
    _tabs_menu_button: Any
    _tile_mode: Any
    _toggle_handlers: Any
    _toolbar: Any
    _toolbar_row: Any
    _toolbar_slot: Any
    copy_current_as_plain_text: Any
    new_local_terminal: Any
    on_record_clicked: Any
    pack_start: Any
    reconnect_current: Any
    save_current_transcript: Any


class NotebookToolbar(Component):
    """The toolbar part of ``TerminalNotebook``."""

    def _build_toolbar(self) -> None:
        bar = self._g.SessionToolbar()
        self._tab._toolbar = bar
        self._tab._toggle_handlers = {
            bar.split: bar.split.connect("toggled", self._tab._on_split_toggled),
            bar.tile: bar.tile.connect("toggled", self._tab._on_tile_toggled),
            bar.broadcast: bar.broadcast.connect("toggled", self._tab._on_broadcast_toggled),
            bar.stats: bar.stats.connect("toggled", self._tab._on_stats_toggled),
        }
        bar.save.connect("clicked", lambda *_: self._tab.save_current_transcript())
        bar.plain_copy.connect("clicked", lambda *_: self._tab.copy_current_as_plain_text())
        bar.reconnect.connect("clicked", lambda *_: self._tab.reconnect_current())
        bar.record.connect("clicked", lambda *_: self._tab.on_record_clicked() if self._tab.on_record_clicked else None)
        bar.set_overflow(self._tab._overflow_menu_spec())
        # In tabs mode the toolbar lives at the right end of the session strip
        # (the notebook's tab row); in tile mode it gets this row of its own.
        self._tab._toolbar_row = self._g.Gtk.Box(orientation=self._g.Gtk.Orientation.HORIZONTAL, spacing=0)
        self._tab._toolbar_row.get_style_context().add_class("session-toolbar-row")
        self._tab._toolbar_row.pack_end(bar, False, False, 0)
        self._tab._toolbar_row.show_all()
        self._tab._toolbar_row.set_no_show_all(True)  # _place_toolbar() owns its visibility
        self._tab.pack_start(self._tab._toolbar_row, False, False, 0)

    def _build_strip(self) -> None:
        """One row: session tabs, ``+`` after the last tab, the all-sessions menu and the toolbar."""

        strip = self._g.SessionStrip(self._tab.new_local_terminal, on_quick_connect=self._tab._request_quick_connect)
        strip.on_reorder = self._tab._on_strip_reorder
        self._tab._tabs_menu_button = self._g.IconMenuButton(self._g.Icons.CHEVRON_DOWN, self._g._("All sessions"))
        self._tab._tabs_menu_button.connect("toggled", self._tab._on_tabs_menu_toggled)
        strip.actions.pack_start(self._tab._tabs_menu_button, False, False, 0)
        separator = self._g.Gtk.Separator(orientation=self._g.Gtk.Orientation.VERTICAL)
        self._tab._strip_separator = separator
        strip.actions.pack_start(separator, False, False, 0)
        self._tab._toolbar_slot = self._g.Gtk.Box(orientation=self._g.Gtk.Orientation.HORIZONTAL, spacing=0)
        strip.actions.pack_start(self._tab._toolbar_slot, False, False, 0)
        strip.show_all()
        strip.set_no_show_all(True)  # _update_placeholder() owns its visibility
        strip.hide()
        self._tab._strip = strip
        self._tab.pack_start(strip, False, False, 0)

    def _on_strip_reorder(self, widget: SessionTab, index: int) -> None:
        tab = next((t for t, label in self._tab._tab_labels.items() if label is widget), None)
        if tab is not None and not self._tab._tile_mode:
            self._tab._notebook.reorder_child(tab, index)  # emits page-reordered → _sync_tab_order
            self._tab._sync_strip()

    def _sync_strip(self) -> None:
        self._tab._strip.set_tabs([self._tab._tab_labels[t] for t in self._tab._ordered_tabs() if t in self._tab._tab_labels])
