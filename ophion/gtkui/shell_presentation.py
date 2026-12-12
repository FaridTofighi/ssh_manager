"""Small allocation policies for existing shell labels; no session or action state."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Pango  # noqa: E402

from .theme.tokens import Size  # noqa: E402


def set_full_text(label: Gtk.Label, text: str) -> None:
    """Keep the complete plain-text status available when its display ellipsizes."""
    label.set_text(text)
    label.set_tooltip_text(text or None)


def status_label() -> Gtk.Label:
    """A flexible single-line RDP status; controls retain their own natural sizes."""
    label = Gtk.Label(xalign=0.0)
    label.set_ellipsize(Pango.EllipsizeMode.END)
    label.set_width_chars(1)
    label.get_style_context().add_class("dim-label")
    return label


def fit_tab_label(label: Gtk.Label) -> None:
    """Recompute the established pixel budget from the current font and density."""
    metrics = label.get_pango_context().get_metrics(None, None)
    char = max(1.0, metrics.get_approximate_char_width() / Pango.SCALE)
    maximum = max(4, int(Size.TAB_LABEL_MAX / char))
    if label.get_max_width_chars() != maximum:
        label.set_max_width_chars(maximum)
    if label.get_size_request() != (Size.TAB_LABEL_MIN, -1):
        label.set_size_request(Size.TAB_LABEL_MIN, -1)


def recording_status_label() -> Gtk.Label:
    """Keep recording text within the available toolbar width and existing style."""
    label = status_label()
    label.get_style_context().remove_class("dim-label")
    label.get_style_context().add_class("macro-recording-status")
    return label
