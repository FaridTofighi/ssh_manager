"""Mouse, selection, clipboard and the context menu of a terminal tab (moved from ``TerminalTab``).

See the package docstring for how moved code reads its owner (``self._tab``) and ``gtk_terminal``'s names
(``self._g``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Optional, Protocol

from . import Component
from . import input_targets, connection_input

if TYPE_CHECKING:  # annotations only (moved signatures are unchanged)
    from gi.repository import Gdk  # type: ignore
    from gi.repository import Vte  # type: ignore
    from ophion.gtkui.menu_spec import MenuSection
    from ophion.terminal_input import MouseAction


class InputHost(Protocol):
    """What ``TabInput`` uses of its owner (``TerminalTab``), read at call time."""

    _active_terminal: Any
    _handled_buttons: Any
    _input_settings: Any
    _log: Any
    _macro_feeding: Any
    _mouse_reporting: Any
    _on_terminal_button_press: Any
    _on_terminal_button_press_after: Any
    _on_terminal_button_release: Any
    _on_terminal_selection_changed: Any
    _perform_mouse_action: Any
    _pointer_window: Any
    _remember_text_cursor: Any
    _session_active: Any
    _text_cursors: Any
    clear_scrollback: Any
    copy_as_plain_text: Any
    copy_clipboard: Any
    decrease_font: Any
    increase_font: Any
    is_split: Any
    on_open_preferences: Any
    paste_clipboard: Any
    paste_primary: Any
    reconnect: Any
    reset_font: Any
    reset_terminal: Any
    save_transcript: Any
    select_all_terminal: Any
    show_terminal_menu: Any
    terminal_menu_spec: Any
    toggle_split: Any


class TabInput(Component):
    """The input part of ``TerminalTab``."""

    def _connect_mouse(self, term: Vte.Terminal) -> None:
        input_targets.connect_actions(self._tab, term, self._g)
        term.connect("button-press-event", self._tab._on_terminal_button_press)
        # After VTE's own handler: it runs only when VTE did not take the press, i.e. the program in the
        # terminal has no mouse reporting on (VTE consumes every press it reports).
        term.connect_after("button-press-event", self._tab._on_terminal_button_press_after)
        term.connect("button-release-event", self._tab._on_terminal_button_release)
        term.connect("selection-changed", self._tab._on_terminal_selection_changed)
        term.connect("realize", self._tab._remember_text_cursor)

    def _remember_text_cursor(self, term: Vte.Terminal) -> None:
        window = self._tab._pointer_window(term)
        self._tab._text_cursors[term] = window.get_cursor() if window is not None else None

    def _mouse_reporting(self, term: Vte.Terminal) -> bool:
        """Whether the program reads the mouse: VTE then shows the arrow instead of its text pointer.

        VTE has no getter for this; the pointer it sets is the only public trace. Used only for a
        non-default middle-click setting (right-click relies on VTE consuming the press instead).
        """

        window = self._tab._pointer_window(term)
        text_cursor = self._tab._text_cursors.get(term)
        if window is None or text_cursor is None:
            return False
        current = window.get_cursor()
        return current is not None and current != text_cursor

    def _on_terminal_button_press(self, term: Vte.Terminal, event: Gdk.EventButton) -> bool:
        if event.type != self._g.Gdk.EventType.BUTTON_PRESS:
            return False
        state = event.state & self._g.Gtk.accelerator_get_default_mod_mask()
        shift = bool(state & self._g.Gdk.ModifierType.SHIFT_MASK)
        ctrl = bool(state & self._g.Gdk.ModifierType.CONTROL_MASK)
        settings = self._tab._input_settings
        if event.button == 3 and shift:  # the menu, even while a program reads the mouse
            return self._tab._perform_mouse_action(term, self._g.MouseAction.SHOW_MENU, event)
        if event.button == 2:
            tracking = not shift and self._tab._mouse_reporting(term)
            action = self._g.decide_mouse_action(2, shift, ctrl, tracking, settings)
            if action is not self._g.MouseAction.PASS_TO_TERMINAL:
                return self._tab._perform_mouse_action(term, action, event)
        return False

    def _on_terminal_button_press_after(self, term: Vte.Terminal, event: Gdk.EventButton) -> bool:
        if event.type != self._g.Gdk.EventType.BUTTON_PRESS or event.button != 3:
            return False
        state = event.state & self._g.Gtk.accelerator_get_default_mod_mask()
        if state & self._g.Gdk.ModifierType.SHIFT_MASK:
            return False
        action = self._g.decide_mouse_action(3, False, bool(state & self._g.Gdk.ModifierType.CONTROL_MASK), False, self._tab._input_settings)
        if action is self._g.MouseAction.PASS_TO_TERMINAL:
            return False
        return self._tab._perform_mouse_action(term, action, event)

    def _on_terminal_button_release(self, term: Vte.Terminal, event: Gdk.EventButton) -> bool:
        key = (term, event.button)
        if key in self._tab._handled_buttons:
            self._tab._handled_buttons.discard(key)
            return True  # no stray selection change from a press VTE never saw
        return False

    def _perform_mouse_action(self, term: Vte.Terminal, action: MouseAction, event: Gdk.EventButton) -> bool:
        term.grab_focus()
        if action is self._g.MouseAction.SHOW_MENU:
            self._tab.show_terminal_menu(term, event)
        elif action is self._g.MouseAction.PASTE_CLIPBOARD:
            self._tab.paste_clipboard(term)
        elif action is self._g.MouseAction.PASTE_PRIMARY:
            self._tab.paste_primary(term)
        self._tab._handled_buttons.add((term, event.button))
        return True

    def _on_terminal_selection_changed(self, term: Vte.Terminal) -> None:
        # VTE itself puts a mouse selection into PRIMARY; the clipboard only when asked, and never empty.
        if self._tab._input_settings.copy_on_select_clipboard and term.get_has_selection():
            self._g._copy_selection(term)

    def select_all_terminal(self, term: Optional[Vte.Terminal] = None) -> None:
        term = term or self._tab._active_terminal()
        if term is None:
            return
        term.select_all()
        if self._tab._input_settings.copy_on_select and hasattr(term, "copy_primary"):
            try:
                term.copy_primary()
            except Exception:  # no PRIMARY selection (some Wayland compositors): nothing to do
                pass

    def paste_primary(self, term: Optional[Vte.Terminal] = None) -> None:
        input_targets.request_paste(self._tab, term or self._tab._active_terminal(), self._g.Gdk.SELECTION_PRIMARY, self._g)

    def clear_scrollback(self, term: Optional[Vte.Terminal] = None) -> None:
        term = term or self._tab._active_terminal()
        if term is not None:
            term.feed(b"\x1b[3J")  # "erase saved lines": the scrollback only, the screen stays

    def reset_terminal(self, term: Optional[Vte.Terminal] = None) -> None:
        term = term or self._tab._active_terminal()
        if term is not None:
            term.reset(True, False)

    def copy_clipboard(self, term: Optional[Vte.Terminal] = None) -> None:
        """Copy (Ctrl+Shift+C): the selection, as VTE copies it."""

        term = term or self._tab._active_terminal()
        if term:
            self._g._copy_selection(term)

    def paste_clipboard(self, term: Optional[Vte.Terminal] = None) -> None:
        input_targets.request_paste(self._tab, term or self._tab._active_terminal(), self._g.Gdk.SELECTION_CLIPBOARD, self._g)

    def show_terminal_menu(self, term: Optional[Vte.Terminal] = None, event: Optional[Gdk.Event] = None) -> None:
        term = term or self._tab._active_terminal()
        if term is None:
            return
        menu = self._g.build_context_menu(self._tab.terminal_menu_spec(term, event), attach_to=term)
        self._g.popup_menu(menu, event, widget=term)

    def terminal_menu_spec(self, term: Vte.Terminal, event: Optional[Gdk.Event] = None) -> list[MenuSection]:
        """The terminal's context menu; every item acts on ``term`` (the pane under the pointer)."""

        del event  # no hyperlink / match handling is enabled in this app's terminals
        has_selection = bool(term.get_has_selection())
        try:
            can_paste = self._g.Gtk.Clipboard.get(self._g.Gdk.SELECTION_CLIPBOARD).wait_is_text_available()
        except Exception:
            can_paste = True
        edit = self._g.MenuSection("edit", [
            self._g.MenuItemSpec(self._g._("_Copy"), lambda: self._tab.copy_clipboard(term), accel=self._g.accel_label("copy"),
                         sensitive=has_selection),
            self._g.MenuItemSpec(self._g._("Copy as Plain _Text"), lambda: self._tab.copy_as_plain_text(term),
                         tooltip=self._g._("The selection, else the whole session, without colours")),
            self._g.MenuItemSpec(self._g._("_Paste"), lambda: self._tab.paste_clipboard(term), accel=self._g.accel_label("paste"), sensitive=can_paste),
            self._g.MenuItemSpec(self._g._("Paste _Selection"), lambda: self._tab.paste_primary(term), accel=self._g.accel_label("paste-primary")),
            self._g.MenuItemSpec(self._g._("Select _All"), lambda: self._tab.select_all_terminal(term),
                         accel=self._g.accel_label("select-all-terminal")),
        ])
        terminal = self._g.MenuSection("terminal", [
            self._g.MenuItemSpec(self._g._("C_lear Scrollback"), lambda: self._tab.clear_scrollback(term), accel=self._g.accel_label("clear-scrollback")),
            self._g.MenuItemSpec(self._g._("_Reset Terminal"), lambda: self._tab.reset_terminal(term), accel=self._g.accel_label("reset-terminal")),
        ])
        zoom = self._g.MenuSection("zoom", [
            self._g.MenuItemSpec(self._g._("Zoom _In"), self._tab.increase_font, accel=self._g.accel_label("font-increase")),
            self._g.MenuItemSpec(self._g._("Zoom _Out"), self._tab.decrease_font, accel=self._g.accel_label("font-decrease")),
            self._g.MenuItemSpec(self._g._("_Normal Size"), self._tab.reset_font, accel=self._g.accel_label("font-reset")),
        ])
        session = self._g.MenuSection("session", [
            self._g.MenuItemSpec(self._g._("Close _Split") if self._tab.is_split else self._g._("Split _Pane"), self._tab.toggle_split,
                         accel=self._g.accel_label("split-pane")),
            self._g.MenuItemSpec(self._g._("_Reconnect"), self._tab.reconnect, accel=self._g.accel_label("reconnect"),
                         visible=not self._tab._session_active),
            self._g.MenuItemSpec(self._g._("Save _Transcript…"), self._tab.save_transcript, accel=self._g.accel_label("save-transcript")),
        ])
        preferences = self._g.MenuSection("preferences", [
            self._g.MenuItemSpec(self._g._("_Preferences…"), lambda: self._tab.on_open_preferences() if self._tab.on_open_preferences else None,
                         sensitive=self._tab.on_open_preferences is not None),
        ])
        return [edit, terminal, zoom, session, preferences]

    def copy_as_plain_text(self, term: Optional[Vte.Terminal] = None) -> int:
        """The selection, else everything the session shows (scrollback and screen), as plain text.

        No colours or other escape sequences, no trailing blanks. Returns the number of lines copied
        (0: nothing to copy, and the clipboard keeps what it had)."""

        term = term or self._tab._active_terminal()
        if term is None:
            return 0
        selected = term.get_has_selection() and hasattr(term, "get_text_selected")
        text = (term.get_text_selected(self._g.Vte.Format.TEXT) if selected else self._g.terminal_text(term)) or ""
        lines = [line.rstrip() for line in self._g.strip_ansi(text).splitlines()]
        while lines and not lines[-1]:
            lines.pop()
        while lines and not lines[0]:
            lines.pop(0)
        if not lines:
            self._tab._log(self._g._("Nothing to copy: the session shows no text yet."), self._g.Level.INFO)
            return 0
        self._g.Gtk.Clipboard.get(self._g.Gdk.SELECTION_CLIPBOARD).set_text("\n".join(lines), -1)
        self._tab._log(self._g.ngettext("Copied {n} line as plain text.", "Copied {n} lines as plain text.",
                           len(lines)).format(n=len(lines)), self._g.Level.SUCCESS)
        return len(lines)

    def macro_send(self, term: Vte.Terminal, data: bytes = b"", paste: Optional[str] = None) -> None:
        """Macro playback: straight to ``term`` (no broadcast; VTE's ``commit`` is ignored meanwhile)."""

        if not input_targets.allowed(self._tab) or not connection_input.ready(self._tab, term):
            return
        self._tab._macro_feeding = True
        try:
            if paste is not None:
                term.paste_text(paste)  # honours the program's bracketed-paste mode
            elif data:
                term.feed_child(data)
        finally:
            self._tab._macro_feeding = False

    def send_interrupt(self) -> None:
        input_targets.interrupt(self._tab)
