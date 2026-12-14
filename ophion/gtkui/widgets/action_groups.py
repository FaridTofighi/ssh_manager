"""Wrapping native action groups shared by configuration and management views."""

from __future__ import annotations

from gi.repository import Gtk, Pango

from ..theme.tokens import Space


def wrap_action(button: Gtk.Button) -> Gtk.Button:
    def visit(widget):
        if isinstance(widget, Gtk.Label):
            widget.set_line_wrap(True)
            widget.set_line_wrap_mode(Pango.WrapMode.WORD)
            widget.set_max_width_chars(32)
        elif isinstance(widget, Gtk.Container):
            # Image buttons place their label in a native alignment/box.
            # Keep that ownership and its mnemonic target intact.
            for child in widget.get_children():
                visit(child)

    child = button.get_child()
    if child is not None:
        visit(child)
    return button


def action_row() -> Gtk.FlowBox:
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


def add_action(row: Gtk.FlowBox, button: Gtk.Widget) -> None:
    row.add(wrap_action(button) if isinstance(button, Gtk.Button) else button)
    button.get_parent().set_can_focus(False)
