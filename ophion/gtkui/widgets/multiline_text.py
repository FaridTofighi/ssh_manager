"""A native multiline form value with the same text accessors as an entry."""

from __future__ import annotations

from gi.repository import Gtk

from ..theme.tokens import Space


class MultilineText(Gtk.TextView):
    """Plain text only; Return inserts a newline rather than submitting a dialog."""

    def __init__(self, text: str = "") -> None:
        super().__init__()
        self.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.set_left_margin(Space.S)
        self.set_right_margin(Space.S)
        self.set_top_margin(Space.S)
        self.set_bottom_margin(Space.S)
        self.set_text(text)

    def set_text(self, text: str) -> None:
        self.get_buffer().set_text(text)

    def get_text(self) -> str:
        buffer = self.get_buffer()
        return buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), False)
