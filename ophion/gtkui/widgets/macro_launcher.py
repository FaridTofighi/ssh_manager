"""Native, display-only macro chooser; execution and target validation belong to its caller."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Sequence

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk, Pango  # type: ignore  # noqa: E402

from ..i18n import _, ngettext  # noqa: E402
from ..theme.tokens import Size, Space  # noqa: E402
from .icon_button import set_accessible_name  # noqa: E402
from .management import configure_plain_tooltip  # noqa: E402
from .searchable_list import COL_LABEL, COL_VALUE, SearchableList  # noqa: E402


@dataclass(frozen=True)
class MacroLauncherRow:
    """Immutable display metadata: deliberately contains no command or terminal reference."""

    id: str
    name: str
    shortcut_label: str = ""


class _MacroList(SearchableList):
    def _visible(self, model, it, _data) -> bool:
        # Unlike the generic chooser, opaque stable IDs are never searchable.
        return self.entry.get_text().strip().casefold() in model.get_value(it, COL_LABEL).casefold()

    def refilter(self, select: str | None = None) -> None:
        query = self.entry.get_text()
        selected = self.selected()
        # Gtk.SearchEntry emits changed immediately and search-changed later.
        # The delayed notification must not undo arrow navigation in between.
        if select is None and query == getattr(self, "_last_query", None) and selected is not None:
            select = selected[0]
        self._last_query = query
        super().refilter(select)
        if self.selected() is None:
            self._select_path(0)  # Highlight only; execution requires Enter or an explicit click.


class MacroLauncher(Gtk.Popover):
    """Search names and activate a stable ID once per opening, never on selection/hover."""

    def __init__(self, relative_to: Gtk.Widget, rows: Sequence[MacroLauncherRow], scope: str,
                 on_activate: Callable[[str], None], on_closed: Callable[[], None]) -> None:
        Gtk.Popover.__init__(self, relative_to=relative_to)
        self.set_modal(True)
        self.set_position(Gtk.PositionType.BOTTOM)
        self.get_style_context().add_class("sm-popover")
        set_accessible_name(self, _("Run macro"))
        self._on_activate = on_activate
        self._on_closed = on_closed
        self._open = False
        self._activated = False
        self._rows: dict[str, MacroLauncherRow] = {}
        self._point_x: int | None = None
        self._anchor = relative_to
        self._anchor_handler = relative_to.connect("size-allocate", self._anchor_allocated)

        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=Space.S)
        body.set_border_width(Space.M)
        title = Gtk.Label(label=_("Run macro"), xalign=0.0)
        title.get_style_context().add_class("section-title")
        body.pack_start(title, False, False, 0)
        self.scope_label = Gtk.Label(xalign=0.0)
        self.scope_label.set_ellipsize(Pango.EllipsizeMode.END)
        self.scope_label.set_max_width_chars(1)
        self.scope_label.get_style_context().add_class("dim-label")
        body.pack_start(self.scope_label, False, False, 0)
        self.list = _MacroList(search_label=_("Search macros"), list_label=_("Macros"),
                               placeholder=_("Search macros"), on_activate=self._activate,
                               min_height=Size.TREE_ROW * 5, count_text=self._count_text)
        self.list.entry.set_activates_default(False)
        self.list.view.set_activate_on_single_click(True)
        self.list.view.set_hover_selection(False)
        configure_plain_tooltip(self.list.view, COL_LABEL)
        self.list.view.connect_after("map", self._reveal_selected)
        self.list.entry.connect("key-press-event", self._key_pressed)
        self.list.view.connect("key-press-event", self._key_pressed)
        self.list.entry.connect("activate", lambda *_args: self._activate())
        shortcut = Gtk.CellRendererText(xalign=1.0)
        shortcut.set_property("ellipsize", Pango.EllipsizeMode.END)
        column = Gtk.TreeViewColumn(_("Shortcut"), shortcut)
        column.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
        column.set_fixed_width(112)
        column.set_cell_data_func(shortcut, self._shortcut_cell)
        self.list.view.append_column(column)
        self.list.scroller.set_max_content_height(Size.POPOVER_MAX_HEIGHT)
        body.pack_start(self.list, True, True, 0)
        self.add(body)
        self.connect("key-press-event", self._key_pressed)
        self.connect_after("map", self._mapped)
        self.connect("closed", self._closed)
        self.connect("destroy", self._closed)
        self.connect("destroy", self._detach_anchor)
        self.set_scope(scope)
        self.set_items(rows)

    @staticmethod
    def _count_text(shown: int, total: int, filtered: bool) -> str:
        if not total:
            return _("No macros configured")
        if not shown:
            return _("No matching macros")
        if filtered:
            return ngettext("{n} of {total} macro", "{n} of {total} macros", total).format(n=shown, total=total)
        return ngettext("{n} macro", "{n} macros", total).format(n=total)

    def _shortcut_cell(self, _column, cell, model, it, _data) -> None:
        row = self._rows.get(model.get_value(it, COL_VALUE))
        cell.set_property("text", row.shortcut_label if row is not None else "")

    def _reveal_selected(self, _view) -> None:
        # The pre-map scroll request can overshoot the first row while GTK
        # measures a large model. Reveal current identity after native mapping.
        selected = self.list.selected()
        if selected is not None:
            self.list.select_value(selected[0])

    def set_items(self, rows: Sequence[MacroLauncherRow]) -> None:
        """Refresh names/shortcuts, retaining query and surviving selected identity."""
        ordered = sorted(rows, key=lambda row: (row.name.casefold(), row.name, row.id))
        identities = [row.id for row in ordered]
        if any(not identity for identity in identities) or len(set(identities)) != len(identities):
            raise ValueError("Macro display IDs must be nonempty and unique")
        selected = self.list.selected()
        self._rows = {row.id: row for row in ordered}
        self.list.set_items([(row.id, row.name) for row in ordered], selected[0] if selected else None)

    def set_scope(self, scope: str) -> None:
        """Display caller-supplied target scope; the widget never resolves targets."""
        self.scope_label.set_text(scope)
        self.scope_label.set_tooltip_text(scope)

    def popup(self) -> None:
        """Open at the session anchor with search focused and a fresh activation guard."""
        if not self._open:
            self._activated = False
        self._open = True
        anchor = self.get_relative_to()
        top = anchor.get_toplevel() if anchor is not None else None
        width = top.get_allocated_width() if isinstance(top, Gtk.Window) else Size.POPOVER_WIDE + 2 * Space.M
        if anchor is not None:
            self._position_anchor(anchor.get_allocated_width())
        self.get_child().set_size_request(min(Size.POPOVER_WIDE + 2 * Space.M, max(1, width - 4 * Space.M)), -1)
        self.show_all()
        Gtk.Popover.popup(self)
        self.list.entry.grab_focus()

    def _anchor_allocated(self, _anchor, allocation) -> None:
        self._position_anchor(allocation.width)

    def _mapped(self, *_args) -> None:
        # GTK can briefly unmap/remap a popover while its relative tile shrinks.
        # Restore its entry only when no other widget owns focus; external focus
        # changes belong to the controller and must never be overridden here.
        top = self._anchor.get_toplevel()
        if self._open and isinstance(top, Gtk.Window) and top.get_focus() is None:
            self.list.entry.grab_focus()

    def _position_anchor(self, width: int) -> None:
        # A full-height VTE needs a top-edge anchor. Tile restoration can shrink
        # that VTE after popup(); a stale point outside it makes GTK unmap the UI.
        center = max(0, width // 2)
        if center != self._point_x:
            self._point_x = center
            point = Gdk.Rectangle()
            point.x, point.y = center, 0
            point.width = point.height = 1
            self.set_pointing_to(point)

    def _detach_anchor(self, *_args) -> None:
        if self._anchor.handler_is_connected(self._anchor_handler):
            self._anchor.disconnect(self._anchor_handler)

    def close(self) -> None:
        """Dismiss without executing; duplicate native close/destroy signals are harmless."""
        self.popdown()
        self._closed()

    def _closed(self, *_args) -> None:
        if self._open:
            self._open = False
            self._on_closed()

    def _key_pressed(self, _widget, event: Gdk.EventKey) -> bool:
        if event.keyval == Gdk.KEY_Escape:
            self.close()
            return True
        if event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self._activate()
            return True
        return False

    def _activate(self) -> None:
        selected = self.list.selected()
        if not self._open or self._activated or selected is None or selected[0] not in self._rows:
            return
        self._activated = True
        identity = selected[0]
        self.close()
        self._on_activate(identity)


__all__ = ["MacroLauncher", "MacroLauncherRow"]
