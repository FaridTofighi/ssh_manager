"""Source-scoped ProxyJump discovery and checked destructive Inventory actions."""
from __future__ import annotations

import sqlite3
from functools import partial
from dataclasses import dataclass, field

from ...config import HostEntry
from ...inventory.linked_routes import FIELD, RouteError, RouteGraph
from ...inventory.manager import StoreConfigManager, entry_options, split_child
from ...inventory.store import InventoryError
from ..i18n import _, ngettext


def _changed():
    return RouteError(_("Inventory changed. Refresh and review the selection again."))


@dataclass(frozen=True)
class Review:
    targets: dict = field(repr=False)
    groups: dict = field(repr=False)
    direct: frozenset
    indirect: frozenset


def review(manager, hosts, group):
    """Read one coherent Store view. Caller owns the transaction."""
    store = manager.store
    rows = store.list_hosts()
    groups = {}
    if group is not None:
        parent, child = group
        root = store.find_group([parent, *split_child(child)])
        if root is None or root.id != manager.group_id(parent, child):
            raise _changed()
        members = {root.id, *store.descendants(root.id)}
        groups = {row.id: row for row in store.list_groups() if row.id in members}
        targets = {row.id: row for row in rows if row.group_id in members}
    else:
        ids = {host.id for host in hosts}
        targets = {row.id: row for row in rows if row.id in ids}
        if not ids or len(targets) != len(hosts):
            raise _changed()
        selected = {id(host) for host in hosts}
        owned = {id(host) for children in manager.tree.values() for bucket in children.values()
                 for host in bucket.hosts if id(host) in selected}
        if selected != owned:
            raise _changed()
        paths = {key: store.group_path(key) for key in {row.group_id for row in targets.values()}}
        for host in hosts:
            row = targets[host.id]
            if (row.alias != host.alias or
                    row.metadata != host.metadata or row.protocol != host.protocol or
                    entry_options(row.hostname, row.port, row.user, row.options) != host.options or
                    paths[row.group_id] != (host.parent_group, *split_child(host.child_group))):
                raise _changed()
    for target in targets.values():
        permissions = target.metadata.get("permissions")
        if isinstance(permissions, dict) and not permissions.get("can_edit", True):
            raise RouteError(_("Editing this host is disabled by local permissions."))
    graph = _graph(rows)
    direct, indirect = set(), set()
    for identity in targets:
        first, later = graph.dependents(identity)
        direct.update(first)
        indirect.update(later)
    return Review(targets, groups, frozenset(direct.difference(targets)),
                  frozenset(indirect.difference(targets, direct)))


def remove(owner, title, detail, label, fallback, *, hosts=(), group=None):
    """Confirm outside the lock. Return the manager result, or None on cancellation."""
    win = owner.win
    manager = win.manager
    if getattr(win, "closing", False):
        return None
    if group is not None:
        selected = win.tree.get_selected_iter()
        if selected is None or win.tree_view.get_selection().count_selected_rows() != 1:
            return False, str(_changed())
        row = win.tree_view.environment_row(win.tree_store.get_path(selected))
        if row is None or row.shared or (row.parent, row.child) != group:
            return False, str(_changed())
    if not isinstance(manager, StoreConfigManager):
        original_tree = manager.tree
        if len(hosts) > 1:
            return False, _("Select a single item to delete.")
        if not win._confirm(title, detail=detail, confirm_label=label):
            return None
        if manager is not win.manager or manager.tree is not original_tree or getattr(win, "closing", False):
            return False, str(_changed())
        return fallback()

    store = manager.store
    try:
        connection = store.conn
        with store.transaction():
            if manager.changed_externally():
                raise _changed()
            snapshot = review(manager, hosts, group)
        if snapshot.direct or snapshot.indirect:
            detail += "\n\n" + _("Dependent routes may become invalid. Directly affected hosts: {direct}. "
                                  "Additional indirectly affected hosts: {indirect}.").format(
                                      direct=len(snapshot.direct), indirect=len(snapshot.indirect))
        if not win._confirm(title, detail=detail, confirm_label=label):
            return None
        if (manager is not win.manager or manager.store is not store or store.conn is not connection
                or getattr(win, "closing", False)):
            raise _changed()
        if group is not None:
            root = manager.group_id(*group)
            if root not in snapshot.groups:
                raise _changed()
            manager.backup_before("before-delete", root)
        with store.transaction():
            if review(manager, hosts, group) != snapshot:
                raise _changed()
            if group is None:
                store.delete_hosts(list(snapshot.targets))
            else:
                store.delete_group(root)
    except (RouteError, InventoryError, sqlite3.Error) as error:
        return False, str(error)
    try:
        manager.refresh()
    except (InventoryError, sqlite3.Error):
        return True, _("Deletion completed. Reopen the inventory to refresh it.")
    if group is not None:
        return True, _("Removed group '{name}'.").format(name=group[1] or group[0])
    if len(hosts) == 1:
        return True, _("Removed host '{alias}'.").format(alias=hosts[0].alias)
    return True, ngettext(
        "Removed {n} host.", "Removed {n} hosts.", len(hosts)).format(n=len(hosts))


def _graph(rows):
    return RouteGraph(HostEntry(row.alias, id=row.id, metadata=row.metadata) for row in rows if FIELD in row.metadata)


def _visible_ids(store, source_id):
    rows = store.list_hosts()
    if not any(row.id == source_id and _can_view(row) for row in rows):
        return set(), set()
    graph = _graph(rows)
    direct, indirect = graph.dependents(source_id)
    visible = {row.id for row in rows if _can_view(row)}
    return direct & visible, indirect & visible


def _can_view(row):
    permissions = row.metadata.get("permissions")
    return not isinstance(permissions, dict) or permissions.get("can_view", True)


def with_dependents(owner, host, content):
    """Build a compact action from the current manager projection; check live rows on activation."""
    win = owner.win
    manager = getattr(win, "manager", None)
    if not isinstance(manager, StoreConfigManager):
        return content
    # The manager publishes a new tree on every refresh. Share a derived index
    # across Host Details refreshes on this window, including its clock ticks.
    cache = getattr(owner, "_dependency_index", None)
    if cache is None or cache[0] is not manager.tree:
        entries = [h for children in manager.tree.values() for grp in children.values() for h in grp.hosts]
        cache = (manager.tree, RouteGraph(entries), {h.id: h for h in entries if _can_view(h)})
        owner._dependency_index = cache
    if cache[2].get(host.id) is not host:
        return content
    direct, indirect = cache[1].dependents(host.id)
    direct = {key for key in direct if key in cache[2]}
    indirect = {key for key in indirect if key in cache[2]}
    if not direct and not indirect:
        return content
    count = len(direct) + len(indirect)
    summary = ngettext("Used as ProxyJump by {n} host", "Used as ProxyJump by {n} hosts", count).format(n=count)
    content.facts.append((_("ProxyJump dependents"), summary, False))
    try:
        connection = manager.store.conn
    except InventoryError:
        return content
    content.view_dependents = partial(_choose, win, manager, manager.store, connection, host.id)
    return content


def _choose(win, manager, store, connection, source_id):
    from ..dialogs import linked_picker

    def allowed():
        if (win.manager is not manager or manager.store is not store or store.conn is not connection
                or getattr(win, "closing", False)):
            return {}
        direct, indirect = _visible_ids(store, source_id)
        return {**dict.fromkeys(direct, _("Direct")), **dict.fromkeys(indirect, _("Transitive"))}

    try:
        ids = allowed()
        if ids:
            selected = linked_picker.choose(win, win, allowed_ids=ids)
            if selected in ids and ids[selected] == allowed().get(selected):
                linked_picker.reveal(win, selected)
    except (InventoryError, sqlite3.Error):
        win.host_page.notify_error(_("Could not read dependent hosts. Refresh the inventory."))


def remove_group(owner, parent, child):
    count = owner._host_count(parent, child)
    path = "/".join(filter(None, (parent, child)))
    title = _("Delete group “{name}”?").format(name=path)
    if child:
        fallback = partial(owner.win.manager.delete_child_group, parent, child)
        label = _("_Delete Child Group")
    else:
        fallback = partial(owner.win.manager.delete_parent_group, parent)
        label = _("_Delete Group")
    detail = ngettext("The group, its subgroups and {n} host are deleted (saved credentials are kept). "
                      "This cannot be undone.",
                      "The group, its subgroups and {n} hosts are deleted (saved credentials are kept). "
                      "This cannot be undone.", count).format(n=count)
    if child and not owner._store_names:
        title = _("Delete child group “{name}”?").format(name=path)
        detail = _("The config file and every host in it are deleted. This cannot be undone.")
    return remove(owner, title, detail, label, fallback, group=(parent, child))
