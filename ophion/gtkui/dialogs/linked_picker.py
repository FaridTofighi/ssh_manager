"""Choose a personal Store jump host, or reveal an inventory UUID from an open editor."""
from __future__ import annotations

import sqlite3
from collections.abc import Mapping

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Pango  # type: ignore  # noqa: E402

from ...inventory.manager import StoreConfigManager
from ...inventory.store import InventoryError
from ..constants import TreeColumn
from ..controllers import search_navigation
from ..favorites import host_key
from ..i18n import _, ngettext
from ..inventory_view_state import InventoryViewState
from ..tasks import run_task
from ..view_models import status_text
from ..widgets.icon_button import set_accessible_name
from .base import BaseDialog, DialogSize, is_accept
from .linked_picker_model import PAGE_SIZE, LatestQuery, PickerData, StoreRevision, capture_pages, confirmed_id, hosts_in, present


def _host_view(title):
    view = Gtk.TreeView()
    set_accessible_name(view, title)
    view.set_enable_search(False)
    view.get_selection().set_mode(Gtk.SelectionMode.SINGLE)
    view.set_fixed_height_mode(True)
    for index, title in enumerate((_("Host / address"), _("Environment / folder"), _("Protocol / status")), 1):
        cell = Gtk.CellRendererText()
        cell.set_property("ellipsize", Pango.EllipsizeMode.END)
        column = Gtk.TreeViewColumn(title, cell, text=index)
        if index == 1:
            icon = Gtk.CellRendererPixbuf()
            column.pack_start(icon, False)
            column.reorder(icon, 0)
            column.add_attribute(icon, "icon-name", 4)
        column.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
        column.set_fixed_width((200, 180, 145)[index - 1])
        column.set_expand(index != 3)
        view.append_column(column)

    def tooltip(widget, x, y, keyboard, tip):
        found, _, _, model, path, itr = widget.get_tooltip_context(x, y, keyboard)
        if found:
            tip.set_text(model[itr][5])
            widget.set_tooltip_row(tip, path)
        return found

    view.set_has_tooltip(True)
    view.connect("query-tooltip", tooltip)
    return view


def choose(parent, win, exclude_ids=(), allowed_ids=None) -> str | None:
    """Return one explicitly chosen, revalidated UUID. Cancel leaves the draft alone."""
    manager = win.manager
    if not isinstance(manager, StoreConfigManager):
        return None
    store = manager.store
    browsing = isinstance(allowed_ids, Mapping)
    data = PickerData(exclude_ids, allowed_ids)

    title = _("View dependent hosts") if browsing else _("Choose a jump host")
    dialog = BaseDialog(parent, title, size=DialogSize.LARGE, height=470)
    dialog.use_owned_scrolling()
    entry = Gtk.SearchEntry()
    entry.set_placeholder_text(_("Search Inventory hosts…"))
    set_accessible_name(entry, _("Search Inventory hosts"))
    dialog.add_body(entry)
    view = _host_view(title)
    scroll = Gtk.ScrolledWindow()
    scroll.add(view)
    dialog.add_body(scroll, expand=True)
    message = Gtk.Label(xalign=0)
    message.set_line_wrap(True)
    dialog.add_body(message)
    more = Gtk.Button.new_with_mnemonic(_("Show _more hosts"))
    more.set_no_show_all(True)
    dialog.add_body(more)
    dialog.add_cancel()
    button = dialog.add_primary(_("_Reveal") if browsing else _("_Choose"), default=False)
    button.set_sensitive(False)
    dialog.set_initial_focus(entry)
    rendered = None
    matches = []
    offset = 0

    def selection():
        model, itr = view.get_selection().get_selected()
        if itr is not None and rendered == entry.get_text():
            return model[itr][0]
        return None

    def append_page(*_args):
        nonlocal offset
        if not current():
            unavailable()
            return
        model = view.get_model()
        for row in matches[offset:offset + PAGE_SIZE]:
            host = row.host
            state = status_text(data.states[host.id])
            label = data.allowed[host.id] if browsing else None
            fields = present(row, lambda h: data.users[h.id], data.environments.get, state, label)
            model.insert_with_valuesv(-1, (0, 1, 2, 3, 4, 5), (
                host.id, fields.host, fields.location, fields.state, row.icon + "-symbolic", fields.tooltip))
        if offset and offset < len(matches):
            view.scroll_to_cell(Gtk.TreePath.new_from_indices([offset]), None, True, 0.0, 0.0)
        offset = min(len(matches), offset + PAGE_SIZE)
        more.set_visible(offset < len(matches))
        message.set_text(ngettext("Showing {shown} of {total} host", "Showing {shown} of {total} hosts",
                                  len(matches)).format(shown=offset, total=len(matches)))

    def publish(query, rows, error):
        nonlocal rendered, matches, offset
        rendered, matches = query, rows
        offset = 0
        view.set_model(Gtk.ListStore(str, str, str, str, str, str))
        append_page()
        view.get_selection().unselect_all()
        button.set_sensitive(False)
        if error:
            message.set_text(error)

    def unavailable():
        nonlocal rendered
        rendered = None
        button.set_sensitive(False)
        more.hide()
        entry.set_sensitive(False)
        view.set_model(None)
        message.set_text(_("The Inventory is unavailable or has changed. Reopen the picker."))

    def pending(*_args):
        nonlocal rendered
        rendered = None
        button.set_sensitive(False)
        more.hide()
        message.set_text(_("Searching…"))
        scheduler.request(entry.get_text())

    revision = None
    idle = 0

    def current():
        return not win.closing and revision is not None and revision.current(win.manager)

    scheduler = LatestQuery(run_task, current, publish, unavailable)

    def close(*_args):
        nonlocal idle
        scheduler.close()
        if idle:
            GLib.source_remove(idle)
            idle = 0

    def capture():
        nonlocal idle
        if not current():
            idle = 0
            unavailable()
            return False
        try:
            next(pages)
        except StopIteration:
            idle = 0
            scheduler.start(data)
            return False
        except (InventoryError, sqlite3.Error, ValueError):
            idle = 0
            unavailable()
            return False
        return True

    try:
        try:
            revision = StoreRevision.capture(manager)
        except (InventoryError, sqlite3.Error):
            unavailable()
        else:
            favorites = frozenset(win.favorites.keys())
            pages = capture_pages(store, data, username=win.creds.display_username_for_host,
                                  permissions=win.creds.permissions_for_host,
                                  status=lambda h: win.tree.host_status.get(win.creds.host_key(h), "unknown"),
                                  favorite=lambda h: host_key(win.creds.credential_key(h)) in favorites,
                                  environment=win.environments.sidebar.registry.resolve)
            message.set_text(_("Loading Inventory…"))
            entry.connect("changed", pending)
            more.connect("clicked", append_page)
            view.get_selection().connect("changed", lambda *_: button.set_sensitive(selection() is not None))
            view.connect("row-activated", lambda *_: dialog.response(Gtk.ResponseType.OK) if selection() else None)
            dialog.connect("destroy", close)
            idle = GLib.idle_add(capture)
        dialog.show_all()
        while is_accept(dialog.run()):
            identity = selection()
            if identity:
                chosen = confirmed_id(data.catalog, identity, lambda: data.catalog if current() else None)
                if chosen is not None:
                    return chosen
            unavailable()
        return None
    finally:
        close()
        dialog.destroy()


def reveal(win, id) -> bool:
    """Select the UUID in its current personal folder without activating the row."""
    manager = win.manager
    if not id or not isinstance(manager, StoreConfigManager):
        return False
    try:
        manager.refresh()
    except (InventoryError, sqlite3.Error):
        return False
    host = next((h for h in hosts_in(manager) if h.id == id), None)
    if host is None or not win.creds.permissions_for_host(host).get("can_view", True):
        return False
    tree = win.tree
    controller = win.environments.sidebar
    controller.sidebar.on_reopen_content()
    controller.sidebar.show_inventory()
    if controller.results_origin is None:
        search_navigation.remember(controller)
        controller.results_origin = controller.mode, search_navigation.inventory_source(win)
    state = InventoryViewState(expanded=set(controller.states["folders"].expanded))
    search_navigation.show(controller, "folders", state, restore_selection=False)
    path = tree.find_tree_path(lambda model, it: model.get_value(it, TreeColumn.HOST) is host)
    if path is None:
        search_navigation.return_to_results(tree)
        return False
    controller.changing_view = True
    try:
        tree.select_path(path)
    finally:
        controller.changing_view = False
    return True
