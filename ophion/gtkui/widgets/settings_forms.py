"""Native Settings cards reuse the existing validated form controls."""

from __future__ import annotations

from typing import Optional, Sequence

from gi.repository import Gtk

from .forms import FormRow, FormSection
from ..theme.density import active
from ..theme.settings import geometry
from .icon_button import set_accessible_name


class SettingsSection(FormSection):
    """A card with full-width, wrapping fields and unchanged validation ownership.

    Stacked labels keep long translated labels and paths usable at the original
    dialog minimum. Pages use the same component instead of shrinking typography.
    """

    def __init__(self, title: str = "", description: str = "") -> None:
        super().__init__(title, description)
        self.get_style_context().add_class("settings-card")
        self.set_spacing(geometry(active()).gap)
        self.grid.set_row_spacing(geometry(active()).gap)
        self.grid.set_hexpand(True)
        self.connect("style-updated", self._density_changed)

    def add_row(self, row: FormRow, label_group: Optional[Gtk.SizeGroup] = None) -> FormRow:
        field = SettingsField(row)
        row.label.set_xalign(0.0)
        row.label.set_line_wrap(True)
        row.label.get_style_context().add_class("settings-field-label")
        self.grid.attach(field, 0, self._next_row, 2, 1)
        self._next_row += 1
        self.rows.append(row)
        return row

    def add_widget(self, widget: Gtk.Widget, *, full_width: bool = False) -> None:
        widget.set_hexpand(True)
        super().add_widget(widget, full_width=True)

    def _density_changed(self, _widget: Gtk.Widget) -> None:
        self.set_spacing(geometry(active()).gap)
        self.grid.set_row_spacing(geometry(active()).gap)


class SettingsField(Gtk.Box):
    """Two-column desktop field, stacked at narrow widths without smaller text."""

    def __init__(self, row: FormRow) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.row = row
        self._wide = False
        self.pack_start(row.label, False, False, 0)
        value = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        for widget in (row.control, row.help, row.error):
            value.pack_start(widget, False, False, 0)
        self.pack_start(value, True, True, 0)

    def _orient(self, width: int) -> None:
        wide = width >= 560
        if wide != self._wide:
            self._wide = wide
            self.set_orientation(Gtk.Orientation.HORIZONTAL if wide else Gtk.Orientation.VERTICAL)
            self.row.label.set_width_chars(16 if wide else -1)
            self.row.label.set_max_width_chars(16 if wide else -1)
            self.row.label.set_valign(Gtk.Align.START)

    def do_get_request_mode(self) -> Gtk.SizeRequestMode:
        return Gtk.SizeRequestMode.HEIGHT_FOR_WIDTH

    def do_get_preferred_height_for_width(self, width: int) -> tuple[int, int]:
        # A parent must reserve the stacked label's height before allocation.
        # Choosing orientation only during allocation leaves a stale wide-row
        # height after narrowing, allowing the control to paint outside its card.
        self._orient(width)
        return Gtk.Box.do_get_preferred_height_for_width(self, width)

    def do_size_allocate(self, allocation) -> None:
        self._orient(allocation.width)
        # Apply the new layout before allocating children, not from a late
        # size-allocate signal that can leave their old positions on screen.
        Gtk.Box.do_size_allocate(self, allocation)

    def do_get_preferred_width(self) -> tuple[int, int]:
        minimum, natural = Gtk.Box.do_get_preferred_width(self)
        if hasattr(self, "row") and self._wide:
            # The horizontal allocation is optional: permit a resize through the
            # breakpoint instead of letting its old width lock the window wide.
            minimum = max(widget.get_preferred_width()[0] for widget in
                          (self.row.label, self.row.control, self.row.help, self.row.error))
        return minimum, max(minimum, natural)


class ChoiceCards(Gtk.FlowBox):
    """Responsive native radio choices with a stable ID value, not display text."""

    def __init__(self, choices: Sequence[tuple[str, str, str]], selected: str) -> None:
        super().__init__()
        self.set_selection_mode(Gtk.SelectionMode.NONE)
        self.set_column_spacing(8)
        self.set_row_spacing(8)
        self.set_min_children_per_line(1)
        self.set_max_children_per_line(3)
        self.set_homogeneous(True)
        self.buttons: dict[str, Gtk.RadioButton] = {}
        group = None
        for key, title, icon in choices:
            button = Gtk.RadioButton.new_from_widget(group)
            group = button
            button.set_mode(False)
            button.get_style_context().add_class("settings-choice")
            content = Gtk.Box(spacing=8)
            content.pack_start(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON), False, False, 0)
            label = Gtk.Label(label=title)
            label.set_line_wrap(True)
            content.pack_start(label, True, True, 0)
            button.add(content)
            set_accessible_name(button, title)
            self.buttons[key] = button
            self.add(button)
            button.get_parent().set_can_focus(False)
        self.set_active_id(selected)

    def set_active_id(self, key: str) -> bool:
        button = self.buttons.get(key)
        if button is None:
            return False
        button.set_active(True)
        return True

    def get_active_id(self) -> Optional[str]:
        return next((key for key, button in self.buttons.items() if button.get_active()), None)
