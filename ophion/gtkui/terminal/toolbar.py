"""The terminal notebook's toolbar, tab strip and menus (moved from ``TerminalNotebook``).

See the package docstring for how moved code reads its owner (``self._tab``) and ``gtk_terminal``'s names
(``self._g``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Protocol

from . import Component

if TYPE_CHECKING:  # annotations only (moved signatures are unchanged)
    from gi.repository import Gdk, Gtk  # type: ignore
    from ophion.gtk_terminal import TerminalTab  # defined there; for annotations only
    from ophion.gtkui.views.workspace import SessionTab


class ToolbarHost(Protocol):
    """What ``NotebookToolbar`` uses of its owner (``TerminalNotebook``), read at call time."""

    _as_user: Any
    _broadcast_mode: Any
    _current_tab: Any
    _destroyed: Any
    _focus_tab: Any
    _notebook: Any
    _on_broadcast_toggled: Any
    _on_split_toggled: Any
    _on_stats_toggled: Any
    _on_strip_reorder: Any
    _on_tabs_menu_toggled: Any
    _on_tile_toggled: Any
    _ordered_tabs: Any
    _overflow_menu_spec: Any
    _place_toolbar: Any
    _request_quick_connect: Any
    _set_tile_mode: Any
    _set_toggle: Any
    _stack: Any
    _strip: Any
    _strip_separator: Any
    _sync_strip: Any
    _sync_toolbar: Any
    _tab_labels: Any
    _tabs: Any
    _tabs_menu_button: Any
    _terminal_tabs: Any
    _tile_mode: Any
    _toggle_focus_mode: Any
    _toggle_handlers: Any
    _toolbar: Any
    _toolbar_row: Any
    _toolbar_slot: Any
    close_current: Any
    close_others: Any
    close_tab: Any
    close_to_right: Any
    copy_current_as_plain_text: Any
    decrease_font: Any
    duplicate_current: Any
    duplicate_tab: Any
    increase_font: Any
    interrupt_current: Any
    label_for: Any
    macro_menu: Any
    new_local_terminal: Any
    on_record_clicked: Any
    on_strip_changed: Any
    pack_start: Any
    reconnect_current: Any
    rename_current: Any
    rename_tab: Any
    reset_font: Any
    save_current_transcript: Any
    set_broadcast_mode: Any
    set_tile_mode: Any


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

    def _overflow_menu_spec(self):
        return [
            self._g.MenuSection("terminal", [
                self._g.MenuItemSpec(self._g._("Send _Interrupt"), self._tab.interrupt_current, self._g.Icons.INTERRUPT, "Shift+Ctrl+K"),
                self._g.MenuItemSpec(self._g._("Zoom _In"), self._tab.increase_font, "zoom-in-symbolic", "Ctrl++"),
                self._g.MenuItemSpec(self._g._("Zoom _Out"), self._tab.decrease_font, "zoom-out-symbolic", "Ctrl+-"),
                self._g.MenuItemSpec(self._g._("_Reset Zoom"), self._tab.reset_font, "zoom-original-symbolic", "Ctrl+0"),
            ]),
            self._g.MenuSection("session", [
                self._g.MenuItemSpec(self._g._("_Duplicate Session"), self._tab.duplicate_current, self._g.Icons.DUPLICATE, "Shift+Ctrl+D"),
                self._g.MenuItemSpec(self._g._("Re_name Session…"), self._tab.rename_current, self._g.Icons.EDIT, "F2"),
            ]),
            self._g.MenuSection("view", [
                self._g.MenuItemSpec(self._g._("_Focus Mode"), self._tab._toggle_focus_mode, self._g.Icons.MAXIMIZE, "F11"),
            ]),
            *(self._tab.macro_menu() if self._tab.macro_menu is not None else []),
            self._g.MenuSection("close", [
                self._g.MenuItemSpec(self._g._("Close _Other Sessions"), lambda: self._tab.close_others(self._tab._current_tab())),
                self._g.MenuItemSpec(self._g._("_Close Session"), self._tab.close_current, self._g.Icons.CLOSE, "Ctrl+W"),
            ]),
        ]

    def refresh_overflow_menu(self) -> None:
        """Rebuild "More session actions" (the macros changed)."""

        self._tab._toolbar.set_overflow(self._tab._overflow_menu_spec())

    def _show_tab_menu(self, tab: TerminalTab, event: Gdk.EventButton) -> None:
        ordered = self._tab._ordered_tabs()
        index = ordered.index(tab) if tab in ordered else -1
        spec = self._g.tab_menu_spec(
            reconnect=tab.reconnect,
            duplicate=lambda: self._tab.duplicate_tab(tab),
            split=lambda: (tab.toggle_split(), self._tab._sync_toolbar()),
            is_split=tab.is_split,
            rename=lambda: self._tab.rename_tab(tab),
            save=tab.save_transcript,
            close=lambda: self._tab.close_tab(tab),
            close_others=lambda: self._tab.close_others(tab),
            close_right=lambda: self._tab.close_to_right(tab),
            has_others=len(self._tab._tabs) > 1,
            has_right=0 <= index < len(ordered) - 1,
            terminal=tab.is_terminal,
        )
        self._g.popup_menu(self._g.build_context_menu(spec, attach_to=self._tab), event)

    def _on_tabs_menu_toggled(self, button: Gtk.MenuButton) -> None:
        if not button.get_active():
            return
        items = [
            self._g.MenuItemSpec(f"{number}. {self._tab.label_for(tab)}", lambda t=tab: self._tab._focus_tab(t), accel=f"Alt+{number}" if number < 10 else "")
            for number, tab in enumerate(self._tab._ordered_tabs(), start=1)
        ]
        sections = [self._g.MenuSection("tabs", items)] if items else [
            self._g.MenuSection("empty", [self._g.MenuItemSpec(self._g._("No open sessions"), sensitive=False)])
        ]
        button.set_popup(self._g.build_menu(sections))

    def _update_placeholder(self) -> None:
        if not self._tab._tabs:
            visible = "placeholder"
        elif self._tab._tile_mode:
            visible = "tiles"
        else:
            visible = "tabs"
        changed = self._tab._stack.get_visible_child_name() != visible
        self._tab._stack.set_visible_child_name(visible)
        self._tab._strip.set_visible(visible == "tabs")
        self._tab._place_toolbar(in_strip=visible == "tabs")
        if changed and self._tab.on_strip_changed is not None:
            self._tab.on_strip_changed()
        if len(self._tab._tabs) <= 1:
            if self._tab._broadcast_mode:
                self._tab.set_broadcast_mode(False)
            if self._tab._tile_mode:
                self._tab._set_tile_mode(False)
        self._tab._sync_toolbar()

    def _place_toolbar(self, *, in_strip: bool) -> None:
        target = self._tab._toolbar_slot if in_strip else self._tab._toolbar_row
        parent = self._tab._toolbar.get_parent()
        if parent is not target:
            if parent is not None:
                parent.remove(self._tab._toolbar)
            if in_strip:
                target.pack_start(self._tab._toolbar, False, False, 0)
            else:
                target.pack_end(self._tab._toolbar, False, False, 0)
            self._tab._toolbar.show_all()
        self._tab._toolbar_row.set_visible(not in_strip)

    def _set_toggle(self, button: Gtk.ToggleButton, active: bool) -> None:
        if button.get_active() == active:
            return
        handler = self._tab._toggle_handlers[button]
        button.handler_block(handler)
        button.set_active(active)
        button.handler_unblock(handler)

    def _sync_toolbar(self) -> None:
        bar = self._tab._toolbar
        tab = self._tab._current_tab()
        has_tab = tab is not None
        terminal = bool(tab is not None and tab.is_terminal)  # file browsers: no split, transcript, stats …
        multiple = len(self._tab._tabs) > 1
        for widget in (bar.split, bar.save, bar.plain_copy, bar.stats, bar.more):
            widget.set_sensitive(terminal)
        bar.reconnect.set_sensitive(has_tab)
        bar.tile.set_sensitive(multiple)
        bar.broadcast.set_sensitive(len(self._tab._terminal_tabs()) > 1)
        self._tab._set_toggle(bar.split, bool(tab and tab.is_split))
        self._tab._set_toggle(bar.stats, bool(tab and tab.stats_visible))
        self._tab._set_toggle(bar.tile, self._tab._tile_mode)
        self._tab._set_toggle(bar.broadcast, self._tab._broadcast_mode)

    def _sync_toolbar_idle(self) -> bool:
        if not self._tab._destroyed:
            self._tab._sync_toolbar()
        return self._g.GLib.SOURCE_REMOVE

    def _on_split_toggled(self, button: Gtk.ToggleButton) -> None:
        tab = self._tab._current_tab()
        if tab and tab.is_split != button.get_active():
            tab.toggle_split()
        self._tab._sync_toolbar()

    def _on_tile_toggled(self, button: Gtk.ToggleButton) -> None:
        self._tab._as_user(lambda: self._tab.set_tile_mode(button.get_active()))

    def _on_broadcast_toggled(self, button: Gtk.ToggleButton) -> None:
        self._tab._as_user(lambda: self._tab.set_broadcast_mode(button.get_active()))

    def _on_stats_toggled(self, button: Gtk.ToggleButton) -> None:
        tab = self._tab._current_tab()
        if tab:
            tab.set_stats_visible(button.get_active())
