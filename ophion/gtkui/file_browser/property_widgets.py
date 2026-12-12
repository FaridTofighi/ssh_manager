"""Properties cards reuse native configuration fields; no remote operations."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Pango  # noqa: E402

from ...transfer.backend import EntryKind  # noqa: E402
from ...transfer.browse import format_mtime, human_size  # noqa: E402
from ..i18n import _  # noqa: E402
from ..theme.tokens import Space  # noqa: E402
from ..widgets.forms import FormRow  # noqa: E402
from ..widgets.icon_button import set_accessible_name  # noqa: E402
from ..widgets.settings_forms import SettingsField, SettingsSection  # noqa: E402


def property_row(grid, row, label, widget):
    if isinstance(widget, Gtk.Label):
        widget.set_xalign(0.0)
        widget.set_selectable(True)
        widget.set_line_wrap(True)
        widget.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        widget.set_max_width_chars(48)
        widget.get_style_context().add_class("transfer-property-value")
    field = FormRow(label, widget)
    field.label.set_xalign(0.0)
    field.label.set_line_wrap(True)
    field.label.get_style_context().add_class("settings-field-label")
    grid.attach(SettingsField(field), 0, row, 2, 1)


def property_details(dialog, entry, row_factory, calculate):
    dialog.get_style_context().add_class("settings-window")
    dialog.get_style_context().add_class("transfer-dialog")
    section = SettingsSection(_("File details"))
    rows = [(_("Name"), entry.name), (_("Location"), entry.path),
            (_("Kind"), {EntryKind.DIR: _("Folder"), EntryKind.FILE: _("File"),
                         EntryKind.SYMLINK: _("Link to {target}").format(target=entry.link_target)}.get(
                             entry.kind, _("Other"))),
            (_("Modified"), format_mtime(entry.mtime)[1] or "—")]
    if entry.owner:
        rows.append((_("Owner"), entry.owner + (f":{entry.group}" if entry.group else "")))
    for index, (label, value) in enumerate(rows):
        row_factory(section.grid, index, label, Gtk.Label(label=value))
    size_label = Gtk.Label(label=human_size(entry.size) if entry.kind is not EntryKind.DIR else "—")
    size_label.set_selectable(True)
    size_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=Space.S)
    size_box.pack_start(size_label, False, False, 0)
    button = None
    if entry.kind is EntryKind.DIR:
        button = Gtk.Button.new_with_mnemonic(_("_Calculate"))
        button.connect("clicked", lambda *_: calculate())
        size_box.pack_start(button, False, False, 0)
    row_factory(section.grid, len(rows), _("Size"), size_box)
    dialog.add_body(section)
    return size_label, button


def permission_controls(dialog, entry_changed, checks_changed):
    section = SettingsSection(_("Permissions"))
    section.get_style_context().add_class("transfer-permissions")
    mode = Gtk.Entry()
    mode.set_width_chars(5)
    mode.set_max_length(4)
    section.add(_("Permissions (octal)"), mode)
    checks = []
    grid = Gtk.Grid(column_spacing=Space.S)
    for column, who in enumerate((_("Owner"), _("Group"), _("Others"))):
        grid.attach(Gtk.Label(label=who), column + 1, 0, 1, 1)
    for row, what in enumerate((_("Read"), _("Write"), _("Execute"))):
        grid.attach(Gtk.Label(label=what), 0, row + 1, 1, 1)
        for column in range(3):
            check = Gtk.CheckButton()
            bit = 1 << (8 - (column * 3 + row))
            set_accessible_name(check, f"{(_('Owner'), _('Group'), _('Others'))[column]} {what}")
            check.connect("toggled", lambda *_: checks_changed())
            grid.attach(check, column + 1, row + 1, 1, 1)
            checks.append((bit, check))
    mode.connect("changed", lambda *_: entry_changed())
    section.add_widget(grid)
    dialog.add_body(section)
    return mode, checks, section
