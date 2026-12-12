"""Native management/operations presentation, without domain actions or storage."""

from __future__ import annotations

from typing import Sequence
import warnings

from gi.repository import Gtk, Pango

from ..i18n import _
from ..theme.tokens import Size, Space
from .action_groups import action_row, add_action
from .forms import wrapped_label
from .icons import make_icon
from .icon_button import set_accessible_name
from .settings_forms import SettingsSection


def configure_dialog(dialog: Gtk.Dialog, title: str, description: str, icon: str) -> Gtk.Box:
    """Add shared identity once; preserve the caller's modality and response actions."""
    existing = getattr(dialog, "_management_header", None)
    if existing is not None:
        return existing
    context = dialog.get_style_context()
    context.add_class("settings-window")
    context.add_class("management-window")
    header = Gtk.Box(spacing=Space.M)
    header.get_style_context().add_class("management-header")
    image = make_icon(icon, Size.ICON)
    image.set_valign(Gtk.Align.START)
    header.pack_start(image, False, False, 0)
    words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=Space.XS)
    words.pack_start(wrapped_label(title, css_class="settings-heading"), False, False, 0)
    words.pack_start(wrapped_label(description, css_class="settings-status"), False, False, 0)
    header.pack_start(words, True, True, 0)
    body = dialog.get_content_area()
    body.pack_start(header, False, False, 0)
    body.reorder_child(header, 0)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        dialog.get_action_area().get_style_context().add_class("settings-footer")
    dialog._management_header = header
    return header


def configure_compact_dialog(dialog: Gtk.Dialog, description: str) -> Gtk.Label:
    """Opt-in list shell: native title, one description, compact persistent footer.

    Unlike configuration-card headers this adds no repeated content title and no
    body scroller. The caller owns the expanding list and its native viewport.
    Existing configure_dialog consumers retain their composition unchanged.
    """
    existing = getattr(dialog, "_compact_management_header", None)
    if existing is not None:
        return existing
    for name in ("settings-window", "management-window", "compact-management-window"):
        dialog.get_style_context().add_class(name)
    description_label = wrapped_label(description, chars=1, css_class="settings-status")
    body = dialog.get_content_area()
    body.pack_start(description_label, False, False, 0)
    body.reorder_child(description_label, 0)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        footer = dialog.get_action_area()
    footer.get_style_context().add_class("settings-footer")

    def density(_widget: Gtk.Widget) -> None:
        body.set_spacing(Space.S)
        for side in ("start", "end", "top", "bottom"):
            getattr(body, "set_margin_" + side)(Space.S)
        footer.set_margin_start(0)
        footer.set_margin_end(0)
        footer.set_margin_bottom(Space.S)

    dialog.connect("style-updated", density)
    density(dialog)
    dialog._compact_management_header = description_label
    return description_label


class ActionBar(Gtk.Box):
    """Accessible existing actions in a responsive, wrapping native group."""

    def __init__(self, *widgets: Gtk.Widget) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.flow = action_row()
        self.get_style_context().add_class("management-actions")
        Gtk.Box.pack_start(self, self.flow, False, False, 0)
        for widget in widgets:
            self.append(widget)
        self.connect("style-updated", self._density)

    def append(self, widget: Gtk.Widget) -> None:
        parent = widget.get_parent()
        if isinstance(parent, Gtk.Container):
            parent.remove(widget)
            if isinstance(parent, Gtk.FlowBoxChild):
                parent.destroy()
        add_action(self.flow, widget)

    def _density(self, _widget: Gtk.Widget) -> None:
        self.flow.set_column_spacing(Space.XS)
        self.flow.set_row_spacing(Space.XS)


class DetailsInspector(SettingsSection):
    """Small explicitly supplied non-secret fields, never automatic serialization."""

    def __init__(self, title: str = "") -> None:
        super().__init__(title or _("Selection details"))
        self.values = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=Space.S)
        self.add_widget(self.values)
        self.get_style_context().add_class("management-details")

    def set_fields(self, fields: Sequence[tuple[str, str]]) -> None:
        for child in self.values.get_children():
            child.destroy()
        for name, value in fields:
            row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=Space.XS)
            label = wrapped_label(name, css_class="settings-status")
            text = wrapped_label(str(value), chars=8, max_chars=64)
            text.set_selectable(True)
            text.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            text.set_tooltip_text(str(value))
            set_accessible_name(text, name)
            row.pack_start(label, False, False, 0)
            row.pack_start(text, False, False, 0)
            self.values.pack_start(row, False, False, 0)
        self.values.show_all()

    def clear(self, message: str = "") -> None:
        self.set_fields((("", message),) if message else ())


def configure_table(view: Gtk.TreeView) -> None:
    """Retain all columns/models/signals while applying shared native row geometry."""
    if getattr(view, "_management_table", False):
        return
    view._management_table = True
    view.get_style_context().add_class("management-table")
    view.set_grid_lines(Gtk.TreeViewGridLines.NONE)
    view.set_rules_hint(False)
    view.connect("style-updated", _table_density)
    _table_density(view)


def _table_density(view: Gtk.TreeView) -> None:
    padding_y = max(Space.XS, (Size.TREE_ROW - Size.ICON) // 2)
    for column in view.get_columns():
        for renderer in column.get_cells():
            renderer.set_padding(Space.S, padding_y)
    view.queue_resize()


def configure_plain_tooltip(view: Gtk.TreeView, column: int) -> None:
    """Expose a caller-approved text column without treating its contents as markup."""
    view.set_tooltip_column(-1)
    view.set_has_tooltip(True)
    previous = getattr(view, "_management_tooltip_column", None)
    view._management_tooltip_column = column
    if previous is None:
        view.connect("query-tooltip", _plain_tooltip)


def _plain_tooltip(view: Gtk.TreeView, x: int, y: int, keyboard: bool, tooltip: Gtk.Tooltip) -> bool:
    if keyboard:
        path, _column = view.get_cursor()
    else:
        result = view.get_path_at_pos(*view.convert_widget_to_bin_window_coords(x, y))
        path = result[0] if result else None
    model = view.get_model()
    if path is None or model is None:
        return False
    value = model.get_value(model.get_iter(path), view._management_tooltip_column)
    if value is None or not str(value):
        return False
    tooltip.set_text(str(value))
    view.set_tooltip_row(tooltip, path)
    return True
