"""Native macro management presentation, independent of stores and execution targets."""

from __future__ import annotations

from typing import Callable, Iterable

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk, Pango  # type: ignore  # noqa: E402

from ..constants import Icons  # noqa: E402
from ..i18n import _  # noqa: E402
from ..macro_list import MacroListRow, project_rows  # noqa: E402
from ..menu_spec import MenuItemSpec, MenuSection  # noqa: E402
from ..theme.tokens import Size, Space  # noqa: E402
from ..widgets.icon_button import set_accessible_name  # noqa: E402
from ..widgets.icons import make_icon, tinted_icon_surface  # noqa: E402
from ..widgets.management import configure_plain_tooltip  # noqa: E402
from ..widgets.menus import build_context_menu, popup_menu  # noqa: E402


class MacroManagementView(Gtk.Box):
    """Emit explicit intentions only; the owner validates and performs every action."""

    def __init__(self) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=Space.S)
        self.on_new: Callable[[], None] = lambda: None
        self.on_record: Callable[[], None] = lambda: None
        self.on_unlock: Callable[[], None] = lambda: None
        self.on_run: Callable[[str], None] = lambda _id: None
        self.on_edit: Callable[[str], None] = lambda _id: None
        self.on_delete: Callable[[str], None] = lambda _id: None
        self.on_duplicate: Callable[[str], None] = lambda _id: None
        self.on_confirm_changed: Callable[[bool], None] = lambda _active: None
        self._rows: tuple[MacroListRow, ...] = ()
        self._selected_id: str | None = None
        self._status = "ready"
        self._error = ""
        self._can_run = False
        self._can_record = False
        self._recording = False
        self._pending = False
        self._updating = False
        self._scroll: float | None = None
        self._menu: Gtk.Menu | None = None
        self.get_style_context().add_class("macro-management")
        header = Gtk.Box(spacing=Space.S)
        header.get_style_context().add_class("macro-management-header")
        title = Gtk.Label(label=_("Macros"), xalign=0)
        title.get_style_context().add_class("title")
        header.pack_start(title, True, True, 0)
        self.count = Gtk.Label(label="0")
        header.pack_start(self.count, False, False, 0)
        self.new_button = Gtk.Button(label=_("New"))
        self.new_button.set_tooltip_text(_("New macro"))
        set_accessible_name(self.new_button, _("New macro"))
        self.new_button.connect("clicked", lambda _button: self.on_new())
        header.pack_end(self.new_button, False, False, 0)
        self.pack_start(header, False, False, 0)
        self.record_button = Gtk.Button(label=_("Record"))
        self.record_button.set_always_show_image(True)
        self.record_button.get_style_context().add_class("macro-management-record")
        self.record_button.connect("clicked", lambda _button: self.on_record())
        self.pack_start(self.record_button, False, False, 0)
        self.record_status = self._label()
        self.search = Gtk.SearchEntry(placeholder_text=_("Search macros…"))
        self.search.set_activates_default(False)
        set_accessible_name(self.search, _("Search macros by name"))
        self.search.connect("changed", lambda _entry: self._rebuild())
        self.pack_start(self.search, False, False, 0)
        self.store = Gtk.ListStore(str, str, str, int, str)
        self.tree = Gtk.TreeView(model=self.store)
        self.tree.set_enable_search(False)
        self.tree.set_activate_on_single_click(False)
        configure_plain_tooltip(self.tree, 4)
        set_accessible_name(self.tree, _("Macros; select a row, then choose Run, Edit or Delete"))
        self._cells: list[Gtk.CellRenderer] = []
        for index, label in ((1, _("Name")), (2, _("Shortcut")), (3, _("Steps"))):
            renderer = Gtk.CellRendererText()
            self._cells.append(renderer)
            if index != 3:
                renderer.set_property("ellipsize", Pango.EllipsizeMode.END)
                renderer.set_property("width-chars", 1)
                renderer.set_property("max-width-chars", 8 if index == 2 else 24)
            column = Gtk.TreeViewColumn(label)
            if index == 1:
                icon = Gtk.CellRendererPixbuf()
                self._cells.append(icon)
                column.pack_start(icon, False)
                column.set_cell_data_func(icon, self._row_icon)
            column.pack_start(renderer, True)
            column.add_attribute(renderer, "text", index)
            column.set_expand(index == 1)
            column.set_resizable(True)
            self.tree.append_column(column)
        self.tree.get_selection().connect("changed", self._selection_changed)
        self.tree.connect("button-press-event", self._context_click)
        self.tree.connect("popup-menu", lambda _tree: self._popup())
        # Deliberately no row-activated or Entry.activate execution handler.
        self.scroller = Gtk.ScrolledWindow()
        self.scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.scroller.add(self.tree)
        self.scroller.set_vexpand(True)
        self.scroller.get_style_context().add_class("macro-management-list")
        self.tree.connect("size-allocate", self._restore_scroll)
        self.pack_start(self.scroller, True, True, 0)
        self.status_label = self._label()
        self.unlock_button = Gtk.Button(label=_("Unlock macros"))
        self.unlock_button.connect("clicked", lambda _button: self.on_unlock())
        self.unlock_button.set_no_show_all(True)
        self.pack_start(self.unlock_button, False, False, 0)
        actions = Gtk.Box(spacing=Space.S, homogeneous=True)
        actions.get_style_context().add_class("macro-management-actions")
        self.run_button = self._action(actions, _("Run"), "run")
        self.edit_button = self._action(actions, _("Edit"), "edit")
        self.delete_button = self._action(actions, _("Delete"), "delete")
        self.pack_start(actions, False, False, 0)
        self.scope_label = self._label()
        self.confirm = Gtk.CheckButton()
        confirm_label = Gtk.Label(label=_("Ask before running on multiple sessions"), xalign=0)
        confirm_label.set_line_wrap(True)
        self.confirm.add(confirm_label)
        set_accessible_name(self.confirm, _("Ask before running on multiple sessions"))
        self._confirm_signal = self.confirm.connect(
            "toggled", lambda button: self.on_confirm_changed(button.get_active()))
        self.pack_start(self.confirm, False, False, 0)
        self._boxes = (self, header, actions)
        self.connect("style-updated", self._density_changed)
        self._density_changed(self)
        self.connect("destroy", self._destroyed)
        self.show_all()
        self.set_recording(False, "", False)
        self.set_state("ready")

    def _label(self) -> Gtk.Label:
        label = Gtk.Label(xalign=0)
        label.set_line_wrap(True)
        label.set_no_show_all(True)
        label.get_style_context().add_class("macro-management-status")
        self.pack_start(label, False, False, 0)
        return label

    def _action(self, box: Gtk.Box, label: str, action: str) -> Gtk.Button:
        button = Gtk.Button(label=label)
        button.connect("clicked", lambda _button: self._dispatch(action))
        box.pack_start(button, True, True, 0)
        return button

    def set_items(self, rows: Iterable[MacroListRow]) -> None:
        ordered = project_rows(rows)
        if ordered == self._rows:
            return
        self._rows = ordered
        if self._selected_id not in {row.id for row in ordered}:
            self._selected_id = None
        self._rebuild()

    def _rebuild(self) -> None:
        if self._scroll is None:
            self._scroll = self.scroller.get_vadjustment().get_value()
        visible = project_rows(self._rows, self.search.get_text())
        self._updating = True
        try:
            self.store.clear()
            for row in visible:
                tooltip = _("{name}\nShortcut: {shortcut}\nSteps: {count}").format(
                    name=row.name, shortcut=row.shortcut_label or _("Not assigned"), count=row.step_count)
                it = self.store.append((row.id, row.name, row.shortcut_label, row.step_count, tooltip))
                if row.id == self._selected_id:
                    self.tree.get_selection().select_iter(it)
        finally:
            self._updating = False
        self.count.set_text(str(len(self._rows)))
        set_accessible_name(self.count, _("%s macros") % len(self._rows))
        if self._status == "ready":
            self._text(self.status_label, self._error or (
                "" if visible else self._empty_message()))
        self._sensitivity()

    def _restore_scroll(self, _tree, _allocation) -> None:
        if self._scroll is not None:
            adjustment = self.scroller.get_vadjustment()
            adjustment.set_value(min(self._scroll, max(adjustment.get_lower(),
                                                       adjustment.get_upper() - adjustment.get_page_size())))
            self._scroll = None

    def _selection_changed(self, selection) -> None:
        if not self._updating:
            model, it = selection.get_selected()
            self._selected_id = model[it][0] if it is not None else None
            self._sensitivity()

    def _current_id(self) -> str | None:
        model, it = self.tree.get_selection().get_selected()
        return model[it][0] if it is not None else None

    def _dispatch(self, action: str, expected: str | None = None) -> None:
        current = self._current_id()
        if self._status != "ready" or current is None or (expected is not None and current != expected):
            return
        if action == "run" and not self._can_run:
            return
        callbacks = {"run": self.on_run, "edit": self.on_edit,
                     "delete": self.on_delete, "duplicate": self.on_duplicate}
        callbacks[action](current)

    def _sensitivity(self) -> None:
        ready = self._status == "ready"
        selected = ready and self._current_id() is not None
        self.new_button.set_sensitive(ready)
        self.run_button.set_sensitive(selected and self._can_run)
        self.edit_button.set_sensitive(selected)
        self.delete_button.set_sensitive(selected)
        self.record_button.set_sensitive(self._recording or self._pending or (ready and self._can_record))

    def set_state(self, status: str, error: str = "") -> None:
        if status not in {"ready", "locked", "loading", "error"}:
            raise ValueError("Unknown macro management state")
        self._status = status
        self._error = error
        if status != "ready":
            self.set_items(())
        messages = {"ready": "", "locked": _("Unlock to manage your macros"),
                    "loading": _("Loading macros…"), "error": _("Macros are unavailable")}
        message = messages[status]
        if status == "ready" and len(self.store) == 0:
            message = self._empty_message()
        self._text(self.status_label, error or message)
        self.unlock_button.set_visible(status == "locked")
        self.search.set_sensitive(status == "ready")
        self._sensitivity()

    def set_recording(self, active: bool, text: str, can_record: bool, *, pending: bool = False) -> None:
        self._recording, self._can_record, self._pending = active, can_record, pending
        label = _("Review recording") if pending else (_("Stop recording") if active else _("Record macro"))
        self.record_button.set_label(label)
        icon = Icons.EDIT if pending else (Icons.STOP if active else Icons.RECORD)
        self.record_button.set_image(make_icon(icon, Size.ICON))
        self._text(self.record_status, _("Unsaved recording") if pending else text)
        self._sensitivity()

    def set_can_run(self, can_run: bool) -> None:
        self._can_run = can_run
        self._sensitivity()

    def set_confirm_multi_session(self, active: bool) -> None:
        with self.confirm.handler_block(self._confirm_signal):
            self.confirm.set_active(active)

    def set_scope(self, text: str) -> None:
        self._text(self.scope_label, text)

    def _text(self, label: Gtk.Label, text: str) -> None:
        label.set_text(text)
        label.set_visible(bool(text))

    def _density_changed(self, _widget) -> None:
        for box in self._boxes:
            if box.get_spacing() != Space.S:
                box.set_spacing(Space.S)
        self.set_margin_start(Space.S)
        self.set_margin_end(Space.S)
        self.set_margin_top(Space.S)
        self.set_margin_bottom(Space.S)
        for cell in self._cells:
            cell.set_padding(Space.XS, Space.XS)

    def _row_icon(self, _column, renderer, _model, it, _data=None) -> None:
        state = (Gtk.StateFlags.SELECTED if self.tree.get_selection().iter_is_selected(it)
                 else Gtk.StateFlags.NORMAL)
        color = self.tree.get_style_context().get_color(state).to_string()
        renderer.set_property("surface", tinted_icon_surface(Icons.RECORD, color,
                                                             widget=self.tree, size=Size.ICON))

    def _empty_message(self) -> str:
        return (_("No matching macros") if self._rows else
                _("No macros yet. Create a macro or record actions from an active session."))

    def focus_search(self) -> None:
        self.search.grab_focus()

    def _context_click(self, _tree, event) -> bool:
        if event.button != 3:
            return False
        hit = self.tree.get_path_at_pos(int(event.x), int(event.y))
        if hit is None:
            return False
        self.tree.get_selection().select_path(hit[0])
        return self._popup(event)

    def _popup(self, event: Gdk.Event | None = None) -> bool:
        current = self._current_id()
        if current is None or self._status != "ready":
            return False
        if self._menu is not None:
            self._menu.destroy()
        specs = [("run", _("Run"), "", self._can_run),
                 ("edit", _("Edit"), Icons.EDIT, True),
                 ("edit", _("Configure shortcut"), "", True),
                 ("duplicate", _("Duplicate"), Icons.DUPLICATE, True),
                 ("delete", _("Delete"), Icons.DELETE, True)]
        items = [MenuItemSpec(label, lambda action=action: self._dispatch(action, current),
                              icon=icon, sensitive=enabled, destructive=action == "delete")
                 for action, label, icon, enabled in specs]
        self._menu = build_context_menu([MenuSection("macro", items)], attach_to=self.tree)
        popup_menu(self._menu, event, widget=self.tree)
        return True

    def _destroyed(self, _widget) -> None:
        self._status = "error"
        if self._menu is not None:
            self._menu.destroy()
            self._menu = None
