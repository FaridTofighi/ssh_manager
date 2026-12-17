"""Transient browsing history for the Inventory search projection."""
from __future__ import annotations

from dataclasses import dataclass, field

from ..inventory_view_state import InventoryViewState, unique_hosts
from .env_filters import filter_rows
from .inventory_projection import host_count
from .search_navigation import inventory_source
from .tree_controller import TreeRow


@dataclass
class SearchHistory:
    browsing: dict[str, InventoryViewState] = field(default_factory=dict)
    # The last query actually applied, keyed by the independent rail destination.
    queries: dict[str, str] = field(default_factory=dict)
    source: tuple | None = None
    local: bool = False
    # References to the current fully decorated browsing rows, reused only for
    # SearchEntry edits. Explicit inventory rebuilds always consult the manager.
    folder_rows: list[TreeRow] | None = None

    def transition(self, tree, sidebar, controller, query):
        mode = controller.mode if controller else "folders"
        source = inventory_source(tree.win)
        changed = self.source is not None and source != self.source
        if self.source != source:
            self.folder_rows = None
            self.browsing.clear()
            self.queries.clear()
            self.source = source
            if changed:
                sidebar.search_controls.set_options(False, False)
        previous = self.queries.get(mode, "")
        self.local = bool(previous or query)
        self.queries[mode] = query
        if controller and (controller.switching or controller.changing_view):
            return
        if previous and not query:
            saved = self.browsing.pop(mode, None)
            if saved is not None:
                tree.load_view_state(saved)
            sidebar.search_controls.set_options(False, False)
        elif query and not previous:
            self.browsing[mode] = InventoryViewState(filter_query=tree.filter_query) if changed else tree.capture_view_state()


def folders_from_browsing(history, controller, plan, tree_mode):
    """Project a query-only edit without reloading permissions, colors or credentials."""
    result = plan.project(history.folder_rows, tree_mode) if plan else None
    rows = result.rows if result else history.folder_rows
    _, controller.counts = filter_rows(rows, controller.registry, [])
    controller.visible_count = result.count if result else host_count(rows)
    controller.render()
    return rows, result


def matching_hosts_in_view(win):
    """Read the current view's real rows, including distinct sources sharing display coordinates."""
    query = win._sidebar.search_text
    controller = getattr(getattr(win, "environments", None), "sidebar", None)
    mode = controller.mode if controller else "folders"
    if query != win.tree._restoration.search.queries.get(mode, ""):
        # A debounced entry change has not reached the displayed projection.
        # A pending narrower query must never hand the previous target set to Run.
        return []
    if query:
        rows = win.tree_view._environment_rows.values()
        return unique_hosts((row.host, row.shared) for row in rows if row.host is not None)
    return list(win.tree.host_lookup.values())
