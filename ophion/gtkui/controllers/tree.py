"""Session tree: rows, selection, filters, smart groups and context menus."""

from __future__ import annotations

import logging
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Dict, Iterable, Iterator, List, Optional, Set, Tuple

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GObject, Gtk  # type: ignore  # noqa: E402

from ...config import HostEntry  # noqa: E402
from ... import protocols  # noqa: E402
from ...smart_groups import SmartGroup, load_smart_groups, save_smart_groups  # noqa: E402
from ..favorites import host_key as favorite_host_key  # noqa: E402
from ..constants import RowKind, TreeColumn  # noqa: E402
from ..inventory_view_state import InventoryViewState, matches_selection, unique_hosts  # noqa: E402
from ..i18n import _  # noqa: E402
from . import context_menus, details_presenter  # noqa: E402
from ..views.sidebar import TreePage  # noqa: E402
from ..views.environment_rows import selection_data  # noqa: E402
from ..widgets.menus import build_context_menu, popup_menu  # noqa: E402
from ..shortcut_keys import is_favorite_key  # noqa: E402 (moved there in phase 4.2)
from .shortcuts import accel_label  # noqa: E402
from .tree_controller import (  # noqa: E402
    FilterTerms, TreeCallbacks, TreeRow, build_tree_rows, filter_host as filter_host, filter_host_resolved,
    host_tooltip, parse_filter, search_text_for_host, sidebar_page_for,
)
from .base import ControllerBase  # noqa: E402
from .env_grouping import view_key  # noqa: E402
from . import environment_sidebar, search_navigation  # noqa: E402
from .env_filters import reveal_all  # noqa: E402
from .search_results import SearchQuery  # noqa: E402
from .search_session import SearchHistory, folders_from_browsing  # noqa: E402
from .tree_controller import SearchTreeCallbacks  # noqa: E402

if TYPE_CHECKING:  # pragma: no cover
    from ...gtk_app import SSHManagerWindow


LOGGER = logging.getLogger(__name__)


class TreeController(ControllerBase):
    """Session tree: rows, selection, filters, smart groups and context menus."""

    def __init__(self, win: "SSHManagerWindow") -> None:
        self.win = win
        self.host_lookup: Dict[str, HostEntry] = {}
        self.host_status: Dict[str, str] = {}
        self.host_iters: Dict[str, Gtk.TreeIter] = {}
        self.read_only_keys: set = set()
        self.filter_query: str = win._ui.filter_query
        self.filter_error: str = ""
        self.smart_groups: List[SmartGroup] = load_smart_groups()
        self._restoration = _TreeRestoration()

    def inventories(self):
        inventories = [(self.win.manager.tree, False)]
        if self.win.inventory.shared_manager:
            inventories.append((self.win.inventory.shared_manager.tree, True))
        return inventories

    def rebuild(self, *, refresh: bool = False) -> None:
        _rebuild_inventory(self, refresh=refresh)

    @property
    def searching(self) -> bool:
        """True while showing results or restoring browsing after a search."""
        return self._restoration.search.local or search_navigation.can_return(self)

    def recolor(self) -> None:
        """Icon colours again (defaults or theme changed), in place: selection, expansion and scroll stay."""

        self._restoration.search.folder_rows = None
        model = self.win.tree_store
        color_for = self.win.colors.item_color_for

        def walk(tree_iter) -> None:
            while tree_iter is not None:
                kind = model.get_value(tree_iter, TreeColumn.KIND)
                parent = model.get_value(tree_iter, TreeColumn.PARENT) or ""
                child = model.get_value(tree_iter, TreeColumn.CHILD) or ""
                alias = (model.get_value(tree_iter, TreeColumn.ALIAS) or "") if kind == RowKind.HOST.value else ""
                color = color_for(parent, "" if kind == RowKind.PARENT.value else child, alias)
                if (model.get_value(tree_iter, TreeColumn.COLOR) or "") != color:
                    model.set_value(tree_iter, TreeColumn.COLOR, color)
                walk(model.iter_children(tree_iter))
                tree_iter = model.iter_next(tree_iter)

        walk(model.get_iter_first())
        self.update_details()

    def restore_selection(self, kind: str, data: Dict[str, str]) -> None:
        """Re-select the previous row after a rebuild, only if it is visible: never expands anything."""
        self.select_path(_selection_path(self, kind, data), reveal=False)

    def capture_view_state(self):
        return capture_view_state(self)

    def load_view_state(self, state):
        load_view_state(self, state)

    def restore_view_selection(self, selected):
        restore_view_selection(self, selected)

    # ------------------------------------------------------ expand state
    def expand_all_groups(self) -> None:
        self.win.tree_view.expand_all_rows()

    def collapse_all_groups(self) -> None:
        self.win.tree_view.collapse_all_rows()

    def reveal_imported(self, top_groups: Iterable[str]) -> None:
        """After an import: open only the first level of the imported top-level groups and select the first."""

        names = [name for name in top_groups if name]
        view = self.win.tree_view
        for name in names:
            view.set_row_expanded(RowKind.PARENT.value, name)
        if names:
            self.select_parent_group(names[0])

    def remap_group_keys(self, old_parent: str, new_parent: str, old_child: str = "", new_child: str = "") -> None:
        """A group was renamed or moved: it stays open if it was (call before the rebuild)."""

        self.win.tree_view.remap_keys(old_parent, new_parent, old_child, new_child)
        environment_sidebar.remap_history(self, old_parent, new_parent, old_child, new_child)

    def search_text_for_host(self, host: HostEntry) -> str:
        return search_text_for_host(host, self.win.creds.display_username_for_host(host))

    def refresh_smart_groups(self) -> None:
        self.win._sidebar.set_smart_groups([group.name for group in self.smart_groups])

    def on_filter_text_changed(self, text: str) -> None:
        if self.filter_query != text.strip():
            search_navigation.invalidate(self)
        self.filter_query = text.strip()
        self.win._sidebar.set_filter_active(self.filter_query)
        self.rebuild(refresh=False)

    def on_smart_group_activated(self, index: int) -> None:
        if index < 0 or index >= len(self.smart_groups):
            return
        group = self.smart_groups[index]
        self.win._sidebar.set_filter_text(group.query)
        self.on_filter_text_changed(group.query)

    def save_current_filter_as_group(self) -> None:
        if not self.filter_query:
            self.win._sidebar.set_filter_error(_("Enter a filter to save it as a smart group."))
            return
        name = self.win._prompt_text(
            _("Save Smart Group"),
            _("Name for the filter “{query}”:").format(query=self.filter_query),
            accept_label=_("_Save"),
        )
        if not name:
            return
        self.smart_groups.append(SmartGroup(name=name, query=self.filter_query))
        if not save_smart_groups(self.smart_groups):
            self.smart_groups.pop()
            self.notify_error(_("Could not save the smart group."))
            return
        self.refresh_smart_groups()
        self.notify_info(_("Saved smart group “{name}”.").format(name=name))

    def delete_smart_group(self, index: int) -> None:
        if index < 0 or index >= len(self.smart_groups):
            return
        group = self.smart_groups[index]
        if not self.win._confirm(
            _("Delete smart group “{name}”?").format(name=group.name),
            detail=_("Only the saved filter is deleted; hosts are not affected."),
            confirm_label=_("_Delete Smart Group"),
        ):
            return
        removed = self.smart_groups.pop(index)
        if not save_smart_groups(self.smart_groups):
            self.smart_groups.insert(index, removed)
            self.notify_error(_("Could not delete the smart group."))
            return
        self.refresh_smart_groups()

    def get_selected_iter(self) -> Optional[Gtk.TreeIter]:
        selection = self.win.tree_view.get_selection()
        if selection is None:  # tree already destroyed
            return None
        model_rows, paths = selection.get_selected_rows()
        if model_rows and paths:
            first_path = paths[0]
            return model_rows.get_iter(first_path)
        return None

    def coerce_host(self, obj) -> Optional[HostEntry]:
        if isinstance(obj, HostEntry):
            return obj
        if isinstance(obj, (list, tuple)):
            for item in obj:
                if isinstance(item, HostEntry):
                    return item
        return None

    def current_item(self) -> Tuple[str, Dict[str, str]]:
        tree_iter = self.get_selected_iter()
        if not tree_iter:
            return "", {}
        return _item_for_iter(self, tree_iter)

    def current_item_is_read_only(self) -> bool:
        kind, data = self.current_item()
        if kind != RowKind.HOST.value:
            return False
        if data.get("shared") == "1":
            return True
        host = self.selected_host()
        if host:
            perms = self.win.creds.permissions_for_host(host)
            return not perms.get("can_edit", True)
        return False

    def selected_hosts(self) -> List[HostEntry]:
        selection = self.win.tree_view.get_selection()
        if selection is None:
            return []
        model, paths = selection.get_selected_rows()
        hosts = []
        if not model:
            return hosts
        for path in paths:
            tree_iter = model.get_iter(path)
            host = model.get_value(tree_iter, TreeColumn.HOST)
            coerced = self.coerce_host(host)
            if coerced:
                parent = model.get_value(tree_iter, TreeColumn.PARENT) or ""
                row = self.win.tree_view.environment_row(path)
                hosts.append((coerced, row.shared if row is not None else parent.startswith("[Shared] ")))
        return unique_hosts(hosts)

    def selected_host(self) -> Optional[HostEntry]:
        tree_iter = self.get_selected_iter()
        if not tree_iter:
            return None
        host_obj = self.win.tree_store.get_value(tree_iter, TreeColumn.HOST)
        return self.coerce_host(host_obj)

    def set_host_status_for_key(self, key: str, state: str) -> None:
        state = state if state in {"connected", "connecting", "failed", "unknown"} else "unknown"
        previous = self.host_status.get(key, "unknown")
        self.host_status[key] = state
        if previous != state:
            self._restoration.search.folder_rows = None
        host_page = getattr(self.win, "host_page", None)
        if host_page is not None:
            host_page.on_host_status(key, previous, state)
        for tree_iter in self.win.tree_view.iter_host_rows(key):
            try:
                self.win.tree_store.set_value(tree_iter, TreeColumn.STATUS, state)
                host = self.host_lookup.get(key)
                if host is not None:  # the tooltip spells the status out (color is not the only cue)
                    user = self.win.creds.display_username_for_host(host)
                    self.win.tree_store.set_value(tree_iter, TreeColumn.TOOLTIP,
                                                  host_tooltip(host, user, state, self.win.creds.password_summary(host)))
            except Exception:
                LOGGER.debug("tree: the host status could not be shown", exc_info=True)
        favorites = getattr(self.win, "favorites", None)
        if favorites is not None:
            favorites.on_status(key, state)
        if getattr(self.win, "closing", False):
            return
        if host_page is not None and self.selected_host() is not None:
            self.update_details()

    def set_host_status(self, host: HostEntry, state: str) -> None:
        self.set_host_status_for_key(self.win.creds.host_key(host), state)

    def on_key_press(self, _widget: Gtk.TreeView, event: Gdk.EventKey) -> bool:
        modifiers = event.state & Gtk.accelerator_get_default_mod_mask()
        if event.keyval == Gdk.KEY_Escape and not modifiers:
            if self.win.terminal_tabs.broadcast_active:
                self.win.terminal_tabs.set_broadcast_mode(False)
                return True
            if self.win._sidebar.search_text:
                self.win._sidebar.search_entry.set_text("")
                return True
            _forget_view_history(self)
            self.win.tree_view.get_selection().unselect_all()
            return True
        if event.keyval in (Gdk.KEY_Delete, Gdk.KEY_KP_Delete) and not modifiers:
            self.win.hosts.delete_current_item()
            return True
        if is_favorite_key(event):
            self.win.favorites.toggle_selected()
            return True
        return False

    def on_selection_changed(self, *_args) -> None:
        if not self._restoration.rebuilding:
            search_navigation.invalidate(self)
        _record_view_selection(self)
        self.win.favorites.sync_selection()
        self.update_details()
        self.update_action_state()
        sidebar = getattr(self.win, "_sidebar", None)
        if sidebar is not None and hasattr(sidebar, "set_bulk_count"):
            sidebar.set_bulk_count(len(self.selected_hosts()))

    def on_row_activated(self, view: Gtk.TreeView, path, _column) -> None:
        # Double-click connects the activated host, even if it was not part of the selection.
        selection = view.get_selection()
        if selection:
            selection.unselect_all()
            selection.select_path(path)
        tree_iter = self.win.tree_store.get_iter(path)
        if not tree_iter:
            return
        host_obj = self.win.tree_store.get_value(tree_iter, TreeColumn.HOST)
        host = self.coerce_host(host_obj)
        if host:
            self.win.sessions.open_hosts([host])
        elif view.row_expanded(path):
            view.collapse_row(path)
        else:
            view.expand_row(path, False)

    def on_button_press(self, widget: Gtk.TreeView, event: Gdk.EventButton) -> bool:
        if event.button == 1:
            if not widget.get_path_at_pos(int(event.x), int(event.y)):
                _forget_view_history(self)
                widget.get_selection().unselect_all()
            return False
        if event.button != 3 or event.type != Gdk.EventType.BUTTON_PRESS:
            return False
        pos = widget.get_path_at_pos(int(event.x), int(event.y))
        if pos:
            path, column, _x, _y = pos
            widget.grab_focus()
            selection = widget.get_selection()
            # Preserve multi-selection when right-clicking on already-selected rows.
            if not selection.path_is_selected(path):
                widget.set_cursor(path, column, False)
        else:
            widget.get_selection().unselect_all()
        self.show_context_menu(event)
        return True

    def menu_accels(self) -> Dict[str, str]:
        return {name: accel_label(name) for name in ("host-connect", "rename", "host-delete", "new-host", "quick-connect",
                                                     "expand-all-groups", "collapse-all-groups", "toggle-favorite")}

    def context_menu_spec(self):
        kind_value, data = self.current_item()
        kind = RowKind.coerce(kind_value)
        accels = self.menu_accels()
        if kind is RowKind.HOST:
            host = self.selected_host()
            perms = self.win.creds.permissions_for_host(host) if host else {}
            can_edit = bool(host) and not self.win.creds.host_is_read_only(host)
            has_session = bool(host and self.win.terminal_tabs.find_tab(host))
            menu = context_menus.host_menu(
                self.win.actions,
                can_edit=can_edit and perms.get("can_edit", True),
                has_session=has_session,
                is_ssh=bool(host) and protocols.is_ssh(host),
                is_rdp=bool(host) and protocols.protocol_of(host) == "rdp",
                can_wake=bool(host) and bool(((host.metadata or {}).get("rdp") or {}).get("wol_mac")),
                favorite=self.win.favorites.selection_state(),
                accels=accels,
            )
            return search_navigation.result_menu(self, menu, (kind_value, data))
        return _group_context_menu(self, kind, data, accels)

    def show_context_menu(self, event: Optional[Gdk.Event] = None) -> None:
        menu = build_context_menu(self.context_menu_spec(), attach_to=self.win.tree_view)
        if event is not None:
            popup_menu(menu, event)
            return
        rect = self.win.tree_view.selected_row_rect()
        window = self.win.tree_view.get_bin_window()
        if rect is not None and window is not None:
            menu.popup_at_rect(window, rect, Gdk.Gravity.SOUTH_WEST, Gdk.Gravity.NORTH_WEST, None)
        else:
            popup_menu(menu, None, widget=self.win.tree_view)

    def hosts_in_child_group(self, parent: str, child: str) -> List[HostEntry]:
        groups = self.win.manager.tree.get(parent, {})
        group = groups.get(child)
        if group:
            return list(group.hosts)
        prefix = f"{child}/" if child else ""
        hosts: List[HostEntry] = []
        if prefix:
            for name, grp in groups.items():
                if name.startswith(prefix):
                    hosts.extend(grp.hosts)
        return hosts

    def hosts_in_parent_group(self, parent: str) -> List[HostEntry]:
        groups = self.win.manager.tree.get(parent, {})
        hosts: List[HostEntry] = []
        for group in groups.values():
            hosts.extend(group.hosts)
        return list(hosts)

    def find_tree_path(self, predicate) -> Optional[Gtk.TreePath]:
        def traverse(model, tree_iter):
            while tree_iter:
                if predicate(model, tree_iter):
                    return model.get_path(tree_iter)
                if model.iter_has_child(tree_iter):
                    child = traverse(model, model.iter_children(tree_iter))
                    if child is not None:
                        return child
                tree_iter = model.iter_next(tree_iter)
            return None

        return traverse(self.win.tree_store, self.win.tree_store.get_iter_first())

    def select_path(self, path: Optional[Gtk.TreePath], *, reveal: bool = True) -> None:
        """Select a row as navigation, or restore an already-visible selection.

        Restoration keeps focus and viewport; navigation reveals and scrolls.
        Missing or user-hidden rows are never selected by restoration.
        """
        _select_tree_path(self, path, reveal=reveal)

    def select_host(self, parent: str, child: str, alias: str, *, reveal: bool = True) -> None:
        path = self.find_tree_path(
            lambda model, tree_iter: (
                model.get_value(tree_iter, TreeColumn.KIND) == RowKind.HOST.value
                and model.get_value(tree_iter, TreeColumn.PARENT) == parent
                and model.get_value(tree_iter, TreeColumn.CHILD) == child
                and model.get_value(tree_iter, TreeColumn.ALIAS) == alias
            )
        )
        self.select_path(path, reveal=reveal)

    def select_child_group(self, parent: str, child: str, *, reveal: bool = True) -> None:
        path = self.find_tree_path(
            lambda model, tree_iter: (
                model.get_value(tree_iter, TreeColumn.KIND) == RowKind.CHILD.value
                and model.get_value(tree_iter, TreeColumn.PARENT) == parent
                and model.get_value(tree_iter, TreeColumn.CHILD) == child
            )
        )
        self.select_path(path, reveal=reveal)

    def select_parent_group(self, parent: str, *, reveal: bool = True) -> None:
        path = self.find_tree_path(
            lambda model, tree_iter: (
                model.get_value(tree_iter, TreeColumn.KIND) == RowKind.PARENT.value
                and model.get_value(tree_iter, TreeColumn.PARENT) == parent
            )
        )
        self.select_path(path, reveal=reveal)

    def infer_target_group(self) -> Tuple[Optional[str], Optional[str]]:
        kind, data = self.current_item()
        if kind == RowKind.HOST.value:
            return data["parent"], data["child"]
        if kind == RowKind.CHILD.value:
            return data["parent"], data["child"]
        if kind == RowKind.PARENT.value:
            return data["parent"], None
        return None, None

    def _environment_key(self, value: str) -> str:
        env = self.win.environments.registry.resolve(value) if hasattr(self.win, "environments") else None
        return env.name.casefold() if env is not None else ""

    def make_host_key(self, parent: str, child: str, alias: str) -> str:
        return f"{parent}::{child}::{alias}"

    def generate_duplicate_alias(self, host: HostEntry) -> str:
        base = f"{host.alias}-copy"
        candidate = base
        counter = 2
        existing = {
            h.alias
            for groups in self.win.manager.tree.values()
            for group in groups.values()
            for h in group.hosts
        }
        while candidate in existing:
            candidate = f"{base}-{counter}"
            counter += 1
        return candidate

    def find_host_by_alias(self, alias: str) -> Optional[HostEntry]:
        for groups in self.win.manager.tree.values():
            for group in groups.values():
                for host in group.hosts:
                    if host.alias == alias:
                        return host
        return None

    def update_action_state(self) -> None:
        hosts = self.selected_hosts()
        kind, data = self.current_item()
        has_hosts = bool(hosts)
        editable = True
        if hosts:
            editable = not self.win.creds.host_is_read_only(hosts[0])
        if not has_hosts:
            if kind == RowKind.CHILD.value:
                parent = data.get("parent", "")
                child = data.get("child", "")
                has_hosts = bool(self.hosts_in_child_group(parent, child))
            elif kind == RowKind.PARENT.value:
                parent = data.get("parent", "")
                has_hosts = bool(self.hosts_in_parent_group(parent))
        for name in ("host-edit", "host-duplicate", "host-move", "host-delete"):
            action = self.win.lookup_action(name)
            if action:
                action.set_enabled(has_hosts and editable)

    def update_details(self) -> None:
        host_page = getattr(self.win, "host_page", None)
        if host_page is not None:
            host_page.refresh()

    def detail_content(self):
        hosts = self.selected_hosts()
        if len(hosts) > 1:
            return details_presenter.multi_detail(hosts, self.win.actions)
        kind_value, data = self.current_item()
        kind = RowKind.coerce(kind_value)
        if kind is RowKind.HOST:
            host = self.selected_host()
            if not host:
                return details_presenter.empty_detail()
            perms = self.win.creds.permissions_for_host(host)
            key = self.make_host_key(data.get("parent", ""), data.get("child", ""), data.get("alias", ""))
            profile = self.win.creds.profile_for_host(host)
            return details_presenter.host_detail(
                host,
                self.win.actions,
                display_user=self.win.creds.display_username_for_host(host),
                status=self.host_status.get(key, "unknown"),
                profile_name=profile.name if profile else "",
                permissions_text=self.win.creds.render_permissions(host),
                read_only=self.win.creds.host_is_read_only(host),
                can_view=perms.get("can_view", True),
                can_connect=perms.get("can_connect", True),
            )
        if kind is not None and kind not in (RowKind.ENVIRONMENT, RowKind.TAG):
            parent = data.get("parent", "")
            child = data.get("child", "")
            if kind is RowKind.PARENT:
                children = self.win.manager.tree.get(parent, {})
                host_count = sum(len(group.hosts) for group in children.values())
                path = str(self.win.manager.base_dir / parent)
                return details_presenter.group_detail(
                    kind, parent, child, self.win.actions, host_count=host_count, child_count=len(children), path=path,
                    read_only=parent.startswith("[Shared] "),
                )
            host_count = len(self.hosts_in_child_group(parent, child))
            group = self.win.manager.tree.get(parent, {}).get(child)
            path = str(group.path) if group else str(self.win.manager.base_dir / parent / child)
            return details_presenter.group_detail(
                kind, parent, child, self.win.actions, host_count=host_count, path=path,
                read_only=parent.startswith("[Shared] "),
            )
        return details_presenter.empty_detail()


def _item_for_iter(owner, tree_iter):
    model = owner.win.tree_store
    kind = model.get_value(tree_iter, TreeColumn.KIND)
    data = {name: model.get_value(tree_iter, column) or "" for name, column in
            (("parent", TreeColumn.PARENT), ("child", TreeColumn.CHILD), ("alias", TreeColumn.ALIAS))}
    host = owner.coerce_host(model.get_value(tree_iter, TreeColumn.HOST))
    if host is not None:
        row = owner.win.tree_view.environment_row(model.get_path(tree_iter))
        shared = row.shared if row is not None else data["parent"].startswith("[Shared] ")
        data.update(host_id=host.id, shared="1" if shared else "0")
        if row is not None and row.env_scope:
            data["view_parent"] = view_key(row)[1]
    return kind, selection_data(owner.win.tree_view, tree_iter, data)


def _selection_path(owner, kind, data):
    if not kind:
        return None
    view = owner.win.tree_view
    if kind == RowKind.HOST.value:
        key = owner.make_host_key(data.get("parent", ""), data.get("child", ""), data.get("alias", ""))
        path = _visible_host_path(owner, key, data)
        if path is None and data.get("host_id"):
            # A Store UUID survives a move or rename even when the coordinates change.
            for current_key, host in owner.host_lookup.items():
                if current_key != key and host.id == data["host_id"]:
                    path = _visible_host_path(owner, current_key, data)
                    if path is not None:
                        break
        return path
    return view.row_path(kind, data.get("view_parent", data.get("parent", "")), data.get("child", ""))


def _visible_host_path(owner, key, data):
    view = owner.win.tree_view
    first = None
    for tree_iter in view.iter_host_rows(key):
        path = owner.win.tree_store.get_path(tree_iter)
        row = view.environment_row(path)
        if row is None or row.host is None or not matches_selection(data, row.host, shared=row.shared):
            continue
        if view.is_row_visible(path):
            if "view_parent" not in data or data["view_parent"] == view_key(row)[1]:
                return path
            if first is None:
                first = path
    return first


def _selected_items(owner):
    model, paths = owner.win.tree_view.get_selection().get_selected_rows()
    return [_item_for_iter(owner, model.get_iter(path)) for path in paths] if model is not None else []


def capture_view_state(owner):
    state, view = owner._restoration, owner.win.tree_view
    selected = _selected_items(owner)
    anchor = state.pending_scroll
    if anchor is None:
        anchor = state.requested_scroll
    if anchor is None:
        anchor = view.get_property("vadjustment").get_value()
    return InventoryViewState(expanded=set(view.expanded_keys), selection=selected, anchor=anchor,
                              filtered=state.filtered, filter_selection=state.selected,
                              filter_scroll=state.scroll).snapshot()


def load_view_state(owner, saved):
    _cancel_pending_callbacks(owner)
    state = owner._restoration
    owner.win.tree_view.expanded_keys = set(saved.expanded)
    state.filtered = saved.filtered
    state.selected = saved.filter_selection
    state.scroll = saved.filter_scroll
    state.pending_scroll = state.requested_scroll = saved.anchor
    state.scroll_extent = None
    state.view_selection = list(saved.selection)


def restore_view_selection(owner, selected):
    view = owner.win.tree_view
    selection = view.get_selection()
    selection.unselect_all()
    paths = [path for kind, data in selected if (path := _selection_path(owner, kind, data)) is not None
             and view.is_row_visible(path)]
    if paths:
        view.set_cursor(paths[0])
        for path in paths:
            selection.select_path(path)


def bind_search(owner, sidebar):
    def search_changed(text):
        controller = environment_sidebar.sidebar_controller(owner)
        mode = controller.mode if controller else "folders"
        if environment_sidebar.view_switching(owner):
            return
        if text.strip() != owner._restoration.search.queries.get(mode, ""):
            search_navigation.invalidate(owner)
            _rebuild_inventory(owner, from_input=True)

    def options_changed():
        search_navigation.invalidate(owner)
        _rebuild_inventory(owner, from_input=True)

    def tool_changed(stack, _param):
        if stack.get_visible_child_name() == "macros":
            search_navigation.invalidate(owner)

    sidebar._content_stack.connect("notify::visible-child-name", tool_changed)
    sidebar.on_search_changed = search_changed
    sidebar.search_controls.on_change = options_changed
    sidebar.search_controls.on_return = lambda: search_navigation.return_to_results(owner)


def _rebuild_inventory(owner, *, refresh=False, from_input=False):
    if environment_sidebar.view_switching(owner):
        return
    if refresh:
        owner.win.manager.refresh()
    sidebar = owner.win._sidebar
    query = sidebar.search_text
    controller = environment_sidebar.sidebar_controller(owner)
    controls = sidebar.search_controls
    owner._restoration.search.transition(owner, sidebar, controller, query)
    plan = _search_plan(owner, query, controls.exact, controller) if query else None
    terms, error = parse_filter(owner.filter_query)
    owner.filter_error = error
    sidebar.set_filter_error(error)
    inventories = owner.inventories()
    history = owner._restoration.search
    folders = controller is not None and controller.mode == "folders"
    if from_input and folders and history.folder_rows is not None and not error:
        rows, result = folders_from_browsing(history, controller, plan, controls.tree_mode)
        filtered = bool(query or terms)
    else:
        history.folder_rows = None
        if plan is None:
            rows = _build_inventory_rows(owner, inventories, query, terms)
        elif plan.error or error:
            rows = []
        else:
            rows = _inventory_rows(owner, inventories, query, terms, plan)
        rows, filtered = environment_sidebar.prepare_rows(owner, rows, bool(query or terms))
        result = plan.project(rows, controls.tree_mode) if plan else None
        if folders and not query and not error:
            history.folder_rows = rows
    if result is not None:
        rows = result.rows
        temporary = reveal_all(rows) if controls.tree_mode else set()
    else:
        temporary = search_reveal_keys_resolved(rows, query, terms, owner.win.favorites.is_favorite_host,
                                               owner._environment_key) if filtered else None
        temporary = environment_sidebar.reveal_keys(owner, rows, temporary)

    # Capture all selected identities before replacing the shared model.
    selection = owner._restoration.view_selection
    if selection is None and query:
        selection = _selected_items(owner)
    with _begin_view_rebuild(owner, filtered) as selected:
        owner.host_lookup.clear()
        owner.read_only_keys.clear()
        for top in rows:
            for row in top.walk():
                if row.kind is RowKind.HOST and row.host is not None:
                    owner.host_lookup[row.key] = row.host
                    owner.host_status.setdefault(row.key, "unknown")
                    if row.shared:
                        owner.read_only_keys.add(row.key)
        view = owner.win.tree_view
        view.set_search_results(result.matches if result else {}, tree_mode=bool(result and controls.tree_mode))
        owner.host_iters = view.populate(rows, temporary=temporary)
        if not from_input:
            environment_sidebar.inventory_changed(owner)
        if selection is not None:
            owner.restore_view_selection(selection)
        else:
            owner.restore_selection(*selected)
        environment_sidebar.after_rebuild(owner, selected)
        page = environment_sidebar.projection_page(owner, rows, filtered, sidebar_page_for(inventories, rows, filtered))
        sidebar.set_page(TreePage.NO_RESULTS if query and not rows else TreePage(page))
        environment_sidebar.update_count(owner)
        controls.update(bool(query), result.count if result else 0, (error or result.error) if result else "",
                        search_navigation.can_return(owner))
        owner.update_details()
        owner.update_action_state()
    owner._restoration.search.local = bool(query)


def _search_plan(owner, query, exact, controller):
    keys = frozenset(owner.win.favorites.keys())

    def favorite(host):
        return bool(keys) and favorite_host_key(owner.win.creds.credential_key(host)) in keys

    return SearchQuery(query, exact, environment=controller.registry.resolve if controller else lambda _name: None,
                       username=owner.win.creds.display_username_for_host, favorite=favorite)


def _build_inventory_rows(owner, inventories, query, terms):
    return _inventory_rows(owner, inventories, query, terms, None)


def _inventory_rows(owner, inventories, query, terms, plan):
    from functools import partial

    controller = environment_sidebar.sidebar_controller(owner)
    flat = controller is not None and controller.mode == "folders" and not controller.sidebar.search_controls.tree_mode
    factory = partial(SearchTreeCallbacks, plan=plan, flat_folders=flat) if plan is not None else TreeCallbacks
    callbacks = factory(
        display_user=owner.win.creds.display_username_for_host,
        status=lambda key: owner.host_status.get(key, "unknown"), color=owner.win.colors.item_color_for,
        read_only=lambda host: not owner.win.creds.permissions_for_host(host).get("can_edit", True),
        password=owner.win.creds.password_summary, favorite=owner.win.favorites.is_favorite_host,
        environment=owner._environment_key)
    return build_tree_rows(inventories, query, terms, callbacks)


def _group_context_menu(owner, kind, data, accels):
    if kind is RowKind.TAG:
        view = owner.win.tree_view
        path, _column = view.get_cursor()
        return context_menus.virtual_group_menu(
            lambda: view.expand_row(path, False) if path is not None else None,
            lambda: view.collapse_row(path) if path is not None else None)
    if kind is RowKind.ENVIRONMENT:
        view = owner.win.tree_view
        path, _column = view.get_cursor()
        return context_menus.environment_menu(
            lambda: view.expand_row(path, False) if path is not None else None,
            lambda: view.collapse_row(path) if path is not None else None,
            lambda: owner.win.app_dialogs.open_settings("environments"))
    if kind is None:
        return context_menus.blank_menu(owner.win.actions, accels=accels)
    parent, child = data.get("parent", ""), data.get("child", "")
    hosts = owner.hosts_in_parent_group(parent) if kind is RowKind.PARENT else owner.hosts_in_child_group(parent, child)
    return context_menus.group_menu(owner.win.actions, kind, read_only=parent.startswith("[Shared] "),
                                    has_hosts=bool(hosts), favorite=owner.win.favorites.selection_state(), accels=accels)


def search_reveal_keys(rows: Iterable[TreeRow], query: str, terms: Optional[FilterTerms],
                       favorite=None) -> Set[Tuple[str, str, str]]:
    """:func:`search_reveal_keys_resolved` without an environment lookup (the signature tests patch)."""

    return search_reveal_keys_resolved(rows, query, terms, favorite)


def search_reveal_keys_resolved(rows: Iterable[TreeRow], query: str, terms: Optional[FilterTerms],
                                favorite=None, environment=None) -> Set[Tuple[str, str, str]]:
    """Group keys to open (temporarily) so every match of a search/filter is visible.

    A host matches when the query is in its search text (or, with only filter
    terms, when it passes them); a group matches when the query is in its own
    search text. Their ancestors are opened, not the matching groups themselves.
    """

    needle = (query or "").strip().lower()
    keys: Set[Tuple[str, str, str]] = set()

    def visit(row: TreeRow, ancestors: List[Tuple[str, str, str]]) -> None:
        if row.kind is RowKind.HOST:
            matched = (needle in row.search) if needle else bool(
                terms and row.host and filter_host_resolved(row.host, terms, None if row.shared else favorite,
                                                            environment))
        else:
            matched = bool(needle) and needle in row.search
        if matched:
            keys.update(ancestors)
        if row.children:
            own = view_key(row)
            for child in row.children:
                visit(child, ancestors + [own])

    for top in rows:
        visit(top, [])
    return keys


@dataclass
class _TreeRestoration:
    """Transient view history, owned by one TreeController and never used for actions."""

    search: SearchHistory = field(default_factory=SearchHistory)
    filtered: bool = False
    rebuilding: bool = False
    selected: Optional[Tuple[str, Dict[str, str]]] = None
    scroll: Optional[float] = None
    pending_scroll: Optional[float] = None
    requested_scroll: Optional[float] = None
    scroll_extent: Optional[Tuple[float, float, float]] = None
    scroll_tick: int = 0
    paint_handler: Optional[Tuple[GObject.Object, int]] = None
    handlers: List[Tuple[GObject.Object, int]] = field(default_factory=list)
    destroyed: bool = False
    view_selection: Optional[List[Tuple[str, Dict[str, str]]]] = None


def _bind_view_restoration(owner: TreeController) -> None:
    state, view = owner._restoration, owner.win.tree_view
    if state.handlers or state.destroyed:
        return

    def painted(_clock):
        clock, handler = state.paint_handler
        state.paint_handler = None
        clock.disconnect(handler)
        target, state.pending_scroll = state.pending_scroll, None
        if target is not None and not state.destroyed:
            adjustment = view.get_property("vadjustment")
            adjustment.set_value(max(adjustment.get_lower(),
                                     min(target, adjustment.get_upper() - adjustment.get_page_size())))

    def allocated(widget, _allocation):
        # Allocation alone is insufficient: TreeView can validate row heights and
        # reposition its top row while drawing. Consume the target after painting.
        clock = widget.get_frame_clock()
        if state.pending_scroll is not None and state.paint_handler is None and clock is not None:
            state.paint_handler = (clock, clock.connect_after("after-paint", painted))

    def extent_changed(adjustment):
        extent = (adjustment.get_lower(), adjustment.get_upper(), adjustment.get_page_size())
        if extent == state.scroll_extent:
            return
        state.scroll_extent = extent
        # GTK can validate more rows after the first paint. A provisional clamp
        # is not completion: retain the requested pixel anchor until navigation.
        if state.requested_scroll is not None and not state.rebuilding and not state.destroyed:
            state.pending_scroll = state.requested_scroll
            allocated(view, None)
            view.queue_draw()

    def user_scroll(*_args):
        pending = state.pending_scroll is not None
        state.scroll = state.pending_scroll = state.requested_scroll = None
        if pending and not state.scroll_tick:
            # Read the user's resulting adjustment before the next GTK layout.
            # Layout may still contain a cursor scroll queued by set_cursor().
            def before_layout(widget, _clock):
                state.scroll_tick = 0
                state.requested_scroll = state.pending_scroll = widget.get_property("vadjustment").get_value()
                widget.queue_resize()
                return False

            state.scroll_tick = view.add_tick_callback(before_layout)
        return False

    def tree_navigation(*_args):
        if not state.rebuilding:
            user_scroll()

    def key_navigation(_widget, event):
        if event.keyval in (Gdk.KEY_Up, Gdk.KEY_Down, Gdk.KEY_Left, Gdk.KEY_Right,
                            Gdk.KEY_Home, Gdk.KEY_End, Gdk.KEY_Page_Up, Gdk.KEY_Page_Down,
                            Gdk.KEY_KP_Up, Gdk.KEY_KP_Down, Gdk.KEY_KP_Left, Gdk.KEY_KP_Right,
                            Gdk.KEY_KP_Home, Gdk.KEY_KP_End, Gdk.KEY_KP_Page_Up, Gdk.KEY_KP_Page_Down):
            user_scroll()
        return False

    def destroyed(*_args):
        _cancel_pending_callbacks(owner)
        state.destroyed = True
        state.rebuilding = False
        state.selected = None
        state.scroll = state.pending_scroll = state.requested_scroll = None
        for widget, handler in state.handlers:
            if widget.handler_is_connected(handler):
                widget.disconnect(handler)
        state.handlers.clear()

    state.handlers.append((view, view.connect_after("size-allocate", allocated)))
    state.handlers.append((view, view.connect("destroy", destroyed)))
    state.handlers.append((view, view.connect("key-press-event", key_navigation)))
    for signal in ("row-expanded", "row-collapsed"):
        state.handlers.append((view, view.connect(signal, tree_navigation)))
    adjustment = view.get_property("vadjustment")
    state.handlers.append((adjustment, adjustment.connect("changed", extent_changed)))
    scroller = view.get_ancestor(Gtk.ScrolledWindow)
    if scroller is not None:
        state.handlers.append((scroller, scroller.connect("scroll-event", user_scroll)))
        scrollbar = scroller.get_vscrollbar()
        for signal in ("button-press-event", "key-press-event"):
            state.handlers.append((scrollbar, scrollbar.connect(signal, user_scroll)))


@contextmanager
def _begin_view_rebuild(owner: TreeController, filtered: bool) -> Iterator[Tuple[str, Dict[str, str]]]:
    _bind_view_restoration(owner)
    state, view = owner._restoration, owner.win.tree_view
    selected = owner.current_item()
    if state.view_selection is not None:
        selected = state.view_selection[0] if state.view_selection else ("", {})
    _cancel_pending_callbacks(owner)
    scroll = state.pending_scroll
    if scroll is None:
        scroll = view.get_property("vadjustment").get_value()
    if filtered and not state.filtered:
        state.selected = selected if selected[0] == RowKind.HOST.value else None
        state.scroll = scroll
    elif state.filtered and not filtered:
        if not selected[0] and state.selected is not None:
            selected = state.selected
        if state.scroll is not None:
            scroll = state.scroll
        state.selected = None
        state.scroll = None
    state.filtered = filtered
    state.rebuilding = True
    state.requested_scroll = state.pending_scroll = scroll
    try:
        yield selected
    finally:
        _end_view_rebuild(owner)


def _end_view_rebuild(owner: TreeController) -> None:
    owner._restoration.rebuilding = False
    owner._restoration.view_selection = None
    # GTK validates/repositions the model during allocation, after rebuild returns.
    # Paint applies one pending target; extent changes can rearm its requested
    # anchor until navigation invalidates it. No polling, idle retry or timer.
    if not owner._restoration.destroyed:
        owner.win.tree_view.queue_resize()


def _forget_view_history(owner: TreeController) -> None:
    _cancel_pending_callbacks(owner)
    state = owner._restoration
    state.selected = None
    state.scroll = state.pending_scroll = state.requested_scroll = None


def _cancel_pending_callbacks(owner: TreeController) -> None:
    state = owner._restoration
    if state.scroll_tick:
        owner.win.tree_view.remove_tick_callback(state.scroll_tick)
        state.scroll_tick = 0
    if state.paint_handler is not None:
        clock, handler = state.paint_handler
        if clock.handler_is_connected(handler):
            clock.disconnect(handler)
        state.paint_handler = None


def _record_view_selection(owner: TreeController) -> None:
    state = owner._restoration
    if not state.rebuilding:
        _forget_view_history(owner)
        selected = owner.current_item()
        if state.filtered and selected[0] == RowKind.HOST.value:
            state.selected = selected


def _select_tree_path(owner: TreeController, path: Optional[Gtk.TreePath], *, reveal: bool) -> None:
    if path is None:
        return
    view = owner.win.tree_view
    if reveal:
        _forget_view_history(owner)
        view.reveal_path(path)
    elif not view.is_row_visible(path):
        return
    view.set_cursor(path)
    if reveal:
        view.scroll_to_cell(path)
