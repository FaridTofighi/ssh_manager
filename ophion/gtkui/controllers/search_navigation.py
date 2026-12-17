"""Session-local navigation between inventory results and their real folder rows."""
from __future__ import annotations

from ..constants import RowKind, TreeColumn
from ..i18n import _
from ..inventory_view_state import InventoryViewState, matches_selection
from .tree_controller import SHARED_PREFIX


def _sidebar(owner):
    return getattr(getattr(owner.win, "environments", None), "sidebar", None)


def inventory_source(win):
    """A shared file can be refreshed with a new manager at the same location."""
    return win.manager, getattr(getattr(win.inventory, "shared_manager", None), "base_dir", None)


def remember(controller):
    tree = controller.win.tree
    saved = tree.capture_view_state()
    saved.query = controller.sidebar.search_entry.get_text()
    saved.filter_query = tree.filter_query
    controller.states[controller.mode] = saved
    controller.expansion[controller.mode] = saved.expanded
    controls = controller.sidebar.search_controls
    controller.search_options[controller.mode] = controls.exact, controls.tree_mode


def show(controller, mode, state, *, restore_selection=True):
    """Install one view atomically with respect to entry-change and rebuild signals."""
    tree = controller.win.tree
    controller.mode = mode
    controller.changing_view = True
    try:
        controller.switching = True
        try:
            tree.load_view_state(state)
            tree.filter_query = state.filter_query
            controller.sidebar.set_filter_text(state.filter_query)
            options = controller.search_options.get(mode, (False, False)) if restore_selection else (False, False)
            controller.sidebar.search_controls.set_options(*options)
            controller.sidebar.search_entry.set_text(state.query)
            controller.sidebar.set_filter_active(state.filter_query)
        finally:
            controller.switching = False
        controller._reselect = restore_selection
        tree.rebuild()
    finally:
        controller.changing_view = False


def _host(owner, item):
    kind, data = item
    if kind != RowKind.HOST.value:
        return None
    shared = data.get("shared") == "1"
    manager = owner.win.inventory.shared_manager if shared else owner.win.manager
    if manager is None:
        return None
    identity = data.get("host_id")
    parent = data.get("parent", "")
    if shared:
        parent = parent.removeprefix(SHARED_PREFIX)
    # The Store identity follows moves. The Folder backend identifies a host by
    # its complete source path. Never resolve a Store selection by its old path.
    if identity:
        matches = (host for groups in manager.tree.values() for group in groups.values()
                   for host in group.hosts if host.id == identity)
    else:
        group = manager.tree.get(parent, {}).get(data.get("child"))
        if group is None:
            return None
        matches = (host for host in group.hosts if not host.id and host.alias == data.get("alias"))
    result = next(matches, None)
    return result if next(matches, None) is None else None


def _result_host(owner, item):
    def current_result(model, tree_iter):
        row = owner.win.tree_view.environment_row(model.get_path(tree_iter))
        return row and row.host and matches_selection(item[1], row.host, shared=row.shared)

    path = owner.find_tree_path(current_result)
    return owner.win.tree_view.environment_row(path).host if path is not None else None


def _stale_result(controller, item):
    remember(controller)
    state = controller.states[controller.mode]
    fields = ("shared", "host_id", "parent", "child", "alias")
    state.selection = [(kind, data) for kind, data in state.selection if kind != item[0] or
                       any(data.get(key) != item[1].get(key) for key in fields)]
    show(controller, controller.mode, state.snapshot())
    controller.notify_info(_("This host could not be identified in its inventory folder. Select a refreshed result."))


def reveal_action(owner, item):
    controller = _sidebar(owner)
    if not controller or not controller.sidebar.search_text or item[0] != RowKind.HOST.value:
        return None
    source, mode, query = inventory_source(owner.win), controller.mode, controller.sidebar.search_text
    captured = item[0], dict(item[1])
    # Folder paths can be reused. Even an ordinary refresh may replace the
    # displayed object, in which case the user must choose a refreshed result.
    folder = not captured[1].get("host_id")
    original = _result_host(owner, captured) if folder else None

    def activate():
        if source == inventory_source(owner.win) and mode == controller.mode and query == controller.sidebar.search_text:
            if folder and (original is None or _host(owner, captured) is not original):
                _stale_result(controller, captured)
            else:
                reveal(owner, captured)

    return activate


def reveal(owner, item):
    controller = _sidebar(owner)
    if controller is None or not controller.sidebar.search_text:
        return False
    host = _host(owner, item)
    displayed = _result_host(owner, item)
    if host is None or (displayed is not None and not item[1].get("host_id") and displayed is not host):
        _stale_result(controller, item)
        return False
    if displayed is None:
        controller.notify_info(_("This host is no longer in these search results."))
        return False

    remember(controller)
    controller.results_origin = controller.mode, inventory_source(owner.win)
    folders = owner._restoration.search.browsing.get("folders", controller.states["folders"])
    browsing = InventoryViewState(expanded=set(folders.expanded))
    show(controller, "folders", browsing, restore_selection=False)
    # Resolve the actual model object after projection. Display aliases can be
    # repeated across folders, across stores and in the shared inventory.
    path = owner.find_tree_path(lambda model, it: model.get_value(it, TreeColumn.HOST) is host)
    if path is None:
        return_to_results(owner)
        controller.notify_info(_("This search result is no longer in its inventory folder."))
        return False
    controller.changing_view = True
    try:
        owner.select_path(path)
        owner.win.tree_view.grab_focus()
    finally:
        controller.changing_view = False
    return True


def can_return(owner):
    controller = _sidebar(owner)
    origin = getattr(controller, "results_origin", None)
    return bool(origin and origin[1] == inventory_source(owner.win) and controller.mode == "folders")


def invalidate(owner):
    controller = _sidebar(owner)
    if can_return(owner) and not (controller.switching or controller.changing_view or owner._restoration.rebuilding):
        controller.results_origin = None
        controller.ui.group_by = controller.mode
        controller.sidebar.search_controls.update(False, 0, "", False)


def return_to_results(owner):
    if not can_return(owner):
        return False
    controller = _sidebar(owner)
    mode, _ = controller.results_origin
    controller.results_origin = None
    show(controller, mode, controller.states[mode].snapshot())
    controller.sidebar.search_entry.grab_focus()
    return True


def _menu_scope(controller):
    controls = controller.sidebar.search_controls
    return (inventory_source(controller.win), controller.mode, controller.sidebar.search_text,
            controls.exact, controls.tree_mode, controller.win.tree.filter_query,
            tuple(controller.ui.env_filter), tuple(controller.tags))


def _menu_guard(owner, controller):
    from gi.repository import Gtk

    view = owner.win.tree_view
    scope = _menu_scope(controller)
    model, paths = view.get_selection().get_selected_rows()
    # TreeRowReference is invalidated when the result model is cleared, even
    # when the new projection assigns the same path to a new host.
    references = [Gtk.TreeRowReference.new(model, path) for path in paths]
    targets = []
    for ref, path in zip(references, paths):
        row = view.environment_row(path)
        if row is None or model.get_value(model.get_iter(path), TreeColumn.HOST) is not row.host:
            return lambda: False
        if row.host is not None:
            manager = owner.win.inventory.shared_manager if row.shared else owner.win.manager
            parent = row.parent.removeprefix(SHARED_PREFIX) if row.shared else row.parent
            targets.append((ref, manager, parent, row.child, row.alias, row.host.id, row.host))

    def valid():
        if controller._destroyed or scope != _menu_scope(controller) or not targets:
            return False
        current_model, current_paths = view.get_selection().get_selected_rows()
        if current_model is not model or current_paths != [ref.get_path() for ref in references]:
            return False
        for ref, manager, parent, child, alias, identity, original in targets:
            if model.get_value(model.get_iter(ref.get_path()), TreeColumn.HOST) is not original:
                return False
            if manager is not owner.win.manager and manager is not owner.win.inventory.shared_manager:
                return False
            group = manager.tree.get(parent, {}).get(child)
            matches = [h for h in group.hosts if h.alias == alias] if group else []
            if len(matches) != 1 or matches[0] is not original or original.id != identity:
                return False
        return True

    return valid


def result_menu(owner, menu, item):
    from . import context_menus

    action = reveal_action(owner, item)
    if action is None:
        return menu
    context_menus.guard_callbacks(menu, _menu_guard(owner, _sidebar(owner)))
    return context_menus.with_reveal(menu, action)
