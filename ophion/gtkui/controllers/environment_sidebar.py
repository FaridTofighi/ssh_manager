"""One window's Environment sidebar state and registry subscription."""
from __future__ import annotations

from ..constants import RowKind
from ..theme.loader import get_theme_manager
from .base import ControllerBase
from .env_filters import current_filters, filter_rows, reveal_all, toggle_filter
from .env_grouping import environment_rows
from .tree_controller import TreeRow


class EnvironmentSidebarController(ControllerBase):
    def __init__(self, win, sidebar, registry) -> None:
        super().__init__(win)
        self.sidebar = sidebar
        self.registry = registry
        self.controls = sidebar.environment_controls
        self.controls.on_mode = self.set_mode
        self.controls.on_filter = self.set_filter
        self.mode = self.ui.group_by if registry.items else "folders"
        self.expansion = {"folders": set(), "environment": set()}
        self.counts = {}
        self._reselect = False
        self._destroyed = False
        self.ui.env_filter = current_filters(self.ui.env_filter, registry)
        self._unsubscribe = registry.subscribe(self._changed)
        self._theme = get_theme_manager()
        self._theme.add_listener(self._theme_changed)
        self.controls.connect("destroy", self._destroy)

    def prepare(self, rows, filtered):
        self.ui.env_filter = current_filters(self.ui.env_filter, self.registry)
        rows, self.counts = filter_rows(rows, self.registry, self.ui.env_filter)
        effective = self.ui.group_by if self.registry.items else "folders"
        if effective != self.mode:
            self.expansion[self.mode] = set(self.win.tree_view.expanded_keys)
            self.win.tree_view.expanded_keys = set(self.expansion[effective])
            self.mode = effective
        self.render()
        return environment_rows(rows, self.registry, TreeRow, grouped=self.mode == "environment",
                                filtered=filtered or bool(self.ui.env_filter))

    def render(self):
        self.controls.update([(env, self.registry.color_of(env)) for env in self.registry.items],
                             self.counts, self.ui.env_filter, self.mode)

    def set_mode(self, mode):
        if mode not in self.expansion or not self.registry.items:
            return
        if self.ui.group_by == mode:
            self.render()
            return
        self.ui.group_by = mode
        self._reselect = True
        self.win.tree.rebuild()
        self.save_ui_state()

    def after_rebuild(self, selected):
        if not self._reselect:
            return
        self._reselect = False
        kind, data = selected
        if kind == RowKind.HOST.value:
            view = self.win.tree_view
            path = view.row_path(kind, data.get("parent", ""), data.get("child", ""), data.get("alias", ""))
            if path is not None:
                parent = path.copy()
                if parent.up():
                    view.expand_to_path(parent)
                self.win.tree.select_path(path, reveal=False)

    def set_filter(self, name, multiple=False):
        selected = toggle_filter(self.ui.env_filter, name, multiple)
        if selected == self.ui.env_filter:
            self.render()
            return
        self.ui.env_filter = selected
        self.win.tree.rebuild()
        self.save_ui_state()

    def clear(self):
        self.set_filter(None)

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


def sidebar_controller(tree):
    return getattr(getattr(tree.win, "environments", None), "sidebar", None)


def prepare_rows(tree, rows, filtered):
    controller = sidebar_controller(tree)
    if controller is not None:
        rows = controller.prepare(rows, filtered)
        filtered = filtered or bool(controller.ui.env_filter)
    return rows, filtered


def reveal_keys(tree, rows, original):
    controller = sidebar_controller(tree)
    return reveal_all(rows) if controller is not None and controller.ui.env_filter else original


def after_rebuild(tree, selected):
    controller = sidebar_controller(tree)
    if controller is not None:
        controller.after_rebuild(selected)
