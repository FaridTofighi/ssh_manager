"""Settings-only layout details; no persistence or global theme changes."""

from __future__ import annotations

from typing import Callable

from gi.repository import Gtk, Pango

from ..i18n import _
from ..theme.tokens import Space
from ..widgets.forms import wrapped_label


def wrap_action(button: Gtk.Button) -> Gtk.Button:
    """Keep a long native action label readable without widening its page."""
    label = button.get_child()
    if isinstance(label, Gtk.Label):
        label.set_line_wrap(True)
        label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        label.set_max_width_chars(32)
    return button


def action_row() -> Gtk.FlowBox:
    """Native focusable buttons wrap instead of squeezing neighboring controls."""
    row = Gtk.FlowBox()
    row.set_selection_mode(Gtk.SelectionMode.NONE)
    row.set_min_children_per_line(1)
    row.set_max_children_per_line(5)
    row.set_column_spacing(Space.XS)
    row.set_row_spacing(Space.XS)
    row.set_halign(Gtk.Align.FILL)
    row.set_hexpand(True)
    row.get_style_context().add_class("settings-actions")
    return row


def add_action(row: Gtk.FlowBox, button: Gtk.Button) -> None:
    row.add(wrap_action(button))
    button.get_parent().set_can_focus(False)


def shortcut_row(title: str, accel: Gtk.Label) -> tuple[Gtk.Box, Gtk.FlowBox]:
    """Separate an action's readable title/binding from its editing controls."""
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=Space.XS)
    box.set_border_width(Space.S)
    heading = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=Space.S)
    label = wrapped_label(title, chars=8, max_chars=36)
    accel.set_line_wrap(True)
    accel.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    accel.set_width_chars(8)
    accel.set_max_width_chars(24)
    heading.pack_start(label, True, True, 0)
    heading.pack_end(accel, False, False, 0)
    box.pack_start(heading, False, False, 0)
    actions = action_row()
    box.pack_start(actions, False, False, 0)
    return box, actions


def environment_name(text: str) -> Gtk.Label:
    """Keep the registry name available in full while a narrow row ellipsizes."""
    label = Gtk.Label(label=text)
    label.set_xalign(0.0)
    label.set_tooltip_text(text)
    label.set_ellipsize(Pango.EllipsizeMode.END)
    return label


def register_environment_reset(layout: object, action: Callable[[], None]) -> None:
    """Use the new shell's existing reset slot, retaining standalone-page support."""
    register = getattr(layout, "set_reset_action", None)
    if callable(register):
        register("environments", _("Reset Environment definitions; hosts keep their text"), action)


def environment_list() -> Gtk.ListBox:
    """Let the registry use its card's available width, not its natural row width."""
    widget = Gtk.ListBox()
    widget.set_hexpand(True)
    widget.set_halign(Gtk.Align.FILL)
    return widget
