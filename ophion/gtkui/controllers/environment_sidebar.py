"""One tree, four inventory projections, and independent session-local view state."""
from __future__ import annotations

from ..inventory_views import InventoryView
from ..inventory_view_state import remap_folder_host, remap_state, view_states
from ..theme.loader import get_theme_manager
from . import search_navigation
from .base import ControllerBase
from .env_filters import current_filters, filter_rows, reveal_all, toggle_filter
from .env_grouping import environment_rows, remap_favorite_view_key, remap_view_key
from .inventory_projection import favorites_rows, host_count, tag_counts, tag_rows
from .tree_controller import TreeRow


class EnvironmentSidebarController(ControllerBase):
    def __init__(self, win, sidebar, registry) -> None:
        super().__init__(win)
        self.sidebar = sidebar
        self.registry = registry
        self._inventory_source = _inventory_source(win)
        self.controls = sidebar.environment_controls
        self.controls.on_mode = self.set_mode
        self.controls.on_filter = self.set_filter
        self.search_options = {}
        self.results_origin = None
        self.mode = InventoryView.coerce(self.ui.group_by).value
        self.states = view_states(self.mode, self.win.tree.filter_query)
        self.expansion = {name: state.expanded for name, state in self.states.items()}
        self.sidebar.on_view_changed = self.set_mode
        self.sidebar.tag_controls.on_filter = self.set_tag_filter
        self.tags = []
        self.tag_counts = {}
        self.counts = {}
        self.visible_count = 0
        self.switching = False
        self.changing_view = False
        self._reselect = False
        self._destroyed = False
        self.ui.env_filter = _environment_filters(self.ui.env_filter, registry)
        self._unsubscribe = registry.subscribe(self._changed)
        self._theme = get_theme_manager()
        self._theme.add_listener(self._theme_changed)
        self.controls.connect("destroy", self._destroy)
        self.win.favorites.listeners.append(self._favorites_changed)

    def prepare(self, rows, filtered):
        source = _inventory_source(self.win)
        if source != self._inventory_source:
            self._inventory_source = source
            self.states = view_states(self.mode, self.win.tree.filter_query)
            self.expansion = {name: state.expanded for name, state in self.states.items()}
            self.results_origin = None
            self.search_options.clear()
            self.sidebar.search_controls.set_options(False, False)
            self.tags = []
            self.win.tree.load_view_state(self.states[self.mode].snapshot())
            self._reselect = True
        self.ui.env_filter = _environment_filters(self.ui.env_filter, self.registry)
        selected = self.ui.env_filter if self.mode == "environment" else []
        rows, self.counts = filter_rows(rows, self.registry, selected)
        rows = environment_rows(rows, self.registry, TreeRow, grouped=self.mode == "environment",
                                filtered=filtered or bool(selected))
        if self.mode == "favorites":
            favorites = self.win.favorites
            rows = favorites_rows(rows, favorites.keys(),
                                  lambda row: favorites.key_for(row.kind, row.parent, row.child, row.host))
        elif self.mode == "tags":
            self.tag_counts = tag_counts(rows)
            rows = tag_rows(rows, TreeRow, selected=self.tags)
        self.visible_count = host_count(rows)
        self.render()
        return rows

    def render(self):
        self.controls.update([(env, self.registry.color_of(env)) for env in self.registry.items],
                             self.counts, self.ui.env_filter, self.mode)
        self.sidebar.tag_controls.update(self.tag_counts, self.tags)
        self.sidebar.set_inventory_view(self.mode)
        self.sidebar.set_host_count(self.visible_count)

    def set_mode(self, mode):
        if mode not in self.states or self._destroyed:
            return
        mode = InventoryView.coerce(mode).value
        if self.mode == mode:
            search_navigation.invalidate(self.win.tree)
            self.render()
            return
        if self.results_origin is None:
            search_navigation.remember(self)
        self.results_origin = None
        if mode in ("folders", "environment"):
            self.ui.group_by = mode
        search_navigation.show(self, mode, self.states[mode].snapshot())
        if mode in ("folders", "environment"):
            self.save_ui_state()

    def after_rebuild(self, selected):
        if not self._reselect:
            return
        self._reselect = False
        self.win.tree.restore_view_selection(self.states[self.mode].selection)

    def set_filter(self, name, multiple=False):
        selected = toggle_filter(self.ui.env_filter, name, multiple)
        if selected == self.ui.env_filter:
            self.render()
            return
        self.ui.env_filter = selected
        if self.mode == "environment":
            self.win.tree.rebuild()
        self.save_ui_state()

    def set_tag_filter(self, name, multiple=False):
        selected = toggle_filter(self.tags, name, multiple)
        if selected != self.tags:
            self.tags = selected
            if self.mode == "tags":
                self.win.tree.rebuild()
        self.render()

    def clear(self):
        if self.mode == "tags":
            self.set_tag_filter(None)
        else:
            self.set_filter(None)

    def _favorites_changed(self):
        if not self._destroyed and not self.win.tree._restoration.rebuilding and (
                self.mode == "favorites" or self.sidebar.search_text):
            self.win.tree.rebuild()

    def _changed(self, _registry):
        if not self._destroyed:
            self.win.tree.rebuild()

    def _theme_changed(self, _dark):
        if not self._destroyed:
            self.render()

    def _destroy(self, *_args):
        self._destroyed = True
        self._unsubscribe()
        self._theme.remove_listener(self._theme_changed)
        if self._favorites_changed in self.win.favorites.listeners:
            self.win.favorites.listeners.remove(self._favorites_changed)


def _environment_filters(values, registry):
    # An empty registry still has a meaningful No environment projection/filter.
    return current_filters(values, registry) if registry.items else [value for value in values if value == ""][:1]


def _inventory_source(win):
    return search_navigation.inventory_source(win)


def sidebar_controller(tree):
    return getattr(getattr(tree.win, "environments", None), "sidebar", None)


def prepare_rows(tree, rows, filtered):
    controller = sidebar_controller(tree)
    if controller is not None:
        rows = controller.prepare(rows, filtered)
        filtered = filtered or bool(controller.ui.env_filter if controller.mode == "environment" else
                                    controller.tags if controller.mode == "tags" else [])
    return rows, filtered


def reveal_keys(tree, rows, original):
    controller = sidebar_controller(tree)
    selected = controller is not None and ((controller.mode == "environment" and controller.ui.env_filter)
                                          or (controller.mode == "tags" and controller.tags))
    return reveal_all(rows) if selected else original


def after_rebuild(tree, selected):
    controller = sidebar_controller(tree)
    if controller is not None:
        controller.after_rebuild(selected)


def persisted_filter_query(tree):
    controller = sidebar_controller(tree)
    if search_navigation.can_return(tree):
        return controller.states[controller.ui.group_by].filter_query
    if controller is None or controller.mode in ("folders", "environment"):
        return tree.filter_query
    return controller.states[controller.ui.group_by].filter_query


def view_switching(tree):
    controller = sidebar_controller(tree)
    return controller is not None and controller.switching


def projection_page(tree, rows, filtered, default):
    controller = sidebar_controller(tree)
    if controller is not None and controller.mode in ("favorites", "tags") and not rows:
        return "no-results" if filtered else "empty"
    return default


def inventory_changed(tree):
    controller = sidebar_controller(tree)
    if controller is not None and controller.changing_view:
        return
    tree.win.creds.prune_bindings()
    favorites = getattr(tree.win, "favorites", None)
    if favorites is not None:
        favorites.inventory_changed()


def update_count(tree):
    controller = sidebar_controller(tree)
    if controller is not None:
        controller.sidebar.set_host_count(controller.visible_count)
    elif hasattr(tree.win._sidebar, "set_host_count"):
        tree.win._sidebar.set_host_count(
            sum(len(group.hosts) for groups in tree.win.manager.tree.values() for group in groups.values()))


def _histories(tree, controller):
    return [*controller.states.values(), *tree._restoration.search.browsing.values()]


def remap_history(tree, old_parent, new_parent, old_child="", new_child=""):
    controller = sidebar_controller(tree)
    if controller is not None:
        for state in _histories(tree, controller):
            remap_state(state, lambda key: remap_view_key(key, old_parent, new_parent, old_child, new_child))
        controller.expansion = {name: state.expanded for name, state in controller.states.items()}


def remap_host_history(tree, old_path, new_path):
    controller = sidebar_controller(tree)
    if controller is not None:
        revealed = search_navigation.can_return(tree)
        active = controller.states[controller.mode]
        if not controller._reselect:
            active = tree.capture_view_state()
            active.query, active.filter_query = controller.sidebar.search_text, tree.filter_query
            if not revealed:
                controller.states[controller.mode] = active
        states = _histories(tree, controller)
        if all(state is not active for state in states):
            states.append(active)
        for state in states:
            remap_folder_host(state, old_path, new_path,
                              lambda key: remap_favorite_view_key(key, "host:" + old_path, "host:" + new_path))
        tree.load_view_state(active.snapshot())
        controller._reselect = not revealed
