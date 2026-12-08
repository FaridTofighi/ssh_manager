"""Native protocol-page presentation, retaining existing controls and ownership."""

from __future__ import annotations

from typing import Callable, Iterable, Mapping, Optional, Sequence

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Pango  # noqa: E402

from ...tunnels.model import Forward  # noqa: E402
from ..i18n import _  # noqa: E402
from ..theme.tokens import Space  # noqa: E402
from ..widgets.forms import FormRow, FormSection  # noqa: E402
from ..widgets.settings_forms import SettingsSection  # noqa: E402


def connection_test_section(button: Gtk.Button) -> tuple[SettingsSection, Gtk.Spinner, Gtk.Label]:
    """Keep the existing test action/result in a full-width native card."""

    section = SettingsSection(_("Connection test"))
    spinner = Gtk.Spinner()
    result = Gtk.Label()
    result.set_xalign(0.0)
    result.set_line_wrap(True)
    result.set_selectable(True)
    result.get_style_context().add_class("form-help")
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=Space.S)
    row.pack_start(button, False, False, 0)
    row.pack_start(spinner, False, False, 0)
    section.add_widget(row)
    section.add_widget(result)
    return section, spinner, result


def show_protocol_rows(protocol: str, scopes: Mapping[str, Sequence[FormRow]],
                       sections: Sequence[FormSection]) -> None:
    """Hide a whole adaptive field, including its error, for inapplicable rows."""

    for scope, rows in scopes.items():
        visible = scope == "all" or (scope == "ftp" and protocol in ("ftp", "ftps")) or \
            (scope == "ftps" and protocol == "ftps")
        for row in rows:
            field = row.label.get_parent()
            field.set_no_show_all(not visible)
            field.set_visible(visible)
            for widget in (row.label, row.control, row.help):
                widget.set_no_show_all(not visible)
                widget.set_visible(visible and (widget is not row.help or bool(row.help.get_text())))
                if visible and widget is row.control:
                    widget.show_all()
    for section in sections:
        visible = any(row.label.get_visible() for row in section.rows)
        section.set_no_show_all(not visible)
        section.set_visible(visible)


def reveal_protocol_problem(problems: Sequence[str], target: tuple[str, str],
                            control: Optional[Gtk.Widget], sections: Iterable[FormSection],
                            show_page: Callable[[str], None]) -> bool:
    """Open the failing page before focusing its existing field and inline error."""

    for section in sections:
        for row in section.rows:
            row.set_error(None)
            if problems and control is not None and (row.control is control or control.is_ancestor(row.control)):
                row.set_error(_(problems[0]))
    if not problems:
        return False
    show_page(target[0])
    if control is not None:
        control.grab_focus()
    return True


def populate_raw_forwards(box: Gtk.Box, raw: Sequence[tuple[str, str, Optional[Forward]]],
                          import_option: Callable[[Forward], Optional[Forward]]) -> list[Gtk.Button]:
    """Present unchanged raw options and their existing import action without truncation."""

    buttons = []
    for key, value, parsed in raw:
        row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=Space.XS)
        label = Gtk.Label(label=f"{key} {value}")
        label.set_xalign(0.0)
        label.set_line_wrap(True)
        label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        label.set_selectable(True)
        label.get_style_context().add_class("mono")
        row.pack_start(label, False, False, 0)
        if parsed is None:
            action = Gtk.Label(label=_("not understood; left as it is"))
            action.set_xalign(0.0)
            action.set_line_wrap(True)
            action.get_style_context().add_class("dim-label")
        else:
            action = Gtk.Button.new_with_label(_("Import as Managed Forward"))
            action.set_halign(Gtk.Align.START)
            action.connect("clicked", lambda _b, f=parsed: import_option(f))
            buttons.append(action)
        row.pack_start(action, False, False, 0)
        box.pack_start(row, False, False, 0)
    box.show_all()
    return buttons
