"""Mouse, selection, clipboard and the context menu of a terminal tab (moved from ``TerminalTab``).

See the package docstring for how moved code reads its owner (``self._tab``) and ``gtk_terminal``'s names
(``self._g``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Protocol

from . import Component

if TYPE_CHECKING:  # annotations only (moved signatures are unchanged)
    from gi.repository import Vte  # type: ignore


class InputHost(Protocol):
    """What ``TabInput`` uses of its owner (``TerminalTab``), read at call time."""

    _on_terminal_button_press: Any
    _on_terminal_button_press_after: Any
    _on_terminal_button_release: Any
    _on_terminal_selection_changed: Any
    _pointer_window: Any
    _remember_text_cursor: Any
    _text_cursors: Any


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
