"""Mouse, selection, clipboard and the context menu of a terminal tab (moved from ``TerminalTab``).

See the package docstring for how moved code reads its owner (``self._tab``) and ``gtk_terminal``'s names
(``self._g``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Optional, Protocol

from . import Component

if TYPE_CHECKING:  # annotations only (moved signatures are unchanged)
    from gi.repository import Gdk  # type: ignore
    from gi.repository import Vte  # type: ignore
    from ophion.terminal_input import MouseAction


class InputHost(Protocol):
    """What ``TabInput`` uses of its owner (``TerminalTab``), read at call time."""

    _active_terminal: Any
    _handled_buttons: Any
    _input_settings: Any
    _mouse_reporting: Any
    _on_terminal_button_press: Any
    _on_terminal_button_press_after: Any
    _on_terminal_button_release: Any
    _on_terminal_selection_changed: Any
    _perform_mouse_action: Any
    _pointer_window: Any
    _remember_text_cursor: Any
    _text_cursors: Any
    show_terminal_menu: Any


class TabInput(Component):
    """The input part of ``TerminalTab``."""

    def _connect_mouse(self, term: Vte.Terminal) -> None:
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
            if not shift and settings.middle_click == "paste_primary":
                return False  # VTE pastes PRIMARY itself (or reports the click to the program)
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
            term.paste_clipboard()
        elif action is self._g.MouseAction.PASTE_PRIMARY:
            term.paste_primary()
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
        term = term or self._tab._active_terminal()
        if term is not None:
            term.paste_primary()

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
        term = term or self._tab._active_terminal()
        if term:
            term.paste_clipboard()
