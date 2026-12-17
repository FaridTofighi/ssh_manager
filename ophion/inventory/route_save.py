"""Checked, Store-local writes for a linked host or one of its jump hosts."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from typing import Iterable

from ..config import HostEntry
from .linked_routes import FIELD, RouteError, RouteGraph
from .manager import entry_options, host_columns, split_child
from .store import HostRow, InventoryError, NewHost


@dataclass(frozen=True)
class RouteHosts:
    manager: object = field(repr=False)
    connection: sqlite3.Connection = field(repr=False)
    rows: dict[str, HostRow] = field(repr=False)


def capture_hosts(manager):
    """Pin chooser identities before the modal, even if the destination changes later."""
    store = getattr(manager, "store", None)
    if store is None:
        raise RouteError("Linked jump routes require a Store inventory.")
    try:
        return RouteHosts(manager, store.conn, {row.id: row for row in store.list_hosts()})
    except (InventoryError, sqlite3.Error) as error:
        raise RouteError("The inventory could not be read.") from error


@dataclass(frozen=True)
class RouteEdit:
    expected: RouteHosts = field(repr=False)
    parent: str
    child: str
    group_id: str
    original: HostRow | None = field(repr=False)


def _entry(row):
    return HostEntry(row.alias, entry_options(row.hostname, row.port, row.user, row.options),
                     row.metadata, id=row.id, protocol=row.protocol)


def capture(manager, parent, child, host=None, *, expected_hops=None):
    store = getattr(manager, "store", None)
    if store is None:
        raise RouteError("Linked jump routes require a Store inventory.")
    try:
        expected = expected_hops if expected_hops is not None else capture_hosts(manager)
        if expected.manager is not manager or expected.connection is not store.conn:
            raise RouteError("The inventory changed. Reopen the editor.")
        group = store.find_group([parent, *split_child(child)])
        if group is None:
            raise RouteError("The destination group no longer exists.")
        original = None
        if host is not None:
            original = store.get_host(host.id)
            if (original is None or original.group_id != group.id or
                    replace(host, parent_group="", child_group="") != _entry(original)):
                raise RouteError("The original host changed. Reopen the editor.")
            permissions = original.metadata.get("permissions")
            if isinstance(permissions, dict) and not permissions.get("can_edit", True):
                raise RouteError("Editing this host is disabled by its inventory permissions.")
        return RouteEdit(expected, parent, child, group.id, original)
    except (InventoryError, sqlite3.Error) as error:
        raise RouteError("The inventory could not be read.") from error


@contextmanager
def editing_link(store, host_id):
    """Allow this row's route to change only under the caller's Store transaction."""
    previous = getattr(store, "_editing_link", None)
    store._editing_link = host_id
    try:
        yield
    finally:
        store._editing_link = previous


def validate_graph(store, changed: Iterable[str], unavailable=frozenset(), *, expected=None):
    rows = {item.id: item for item in store.list_hosts()}
    if not any(FIELD in row.metadata for row in rows.values()):
        return
    hosts = {key: _entry(row) for key, row in rows.items()}
    graph = RouteGraph(hosts.values())
    edited = set(changed)
    affected = edited.copy()
    for identity in edited:
        direct, indirect = graph.dependents(identity)
        affected.update(direct, indirect)
    for identity in affected:
        destination = hosts[identity]
        if FIELD in destination.metadata:
            if unavailable:
                graph.validate_import(destination, unavailable)
            else:
                hops = graph.resolve(destination)
                if expected is not None:
                    for hop in hops:
                        if hop.id not in edited and rows[hop.id] != expected.rows.get(hop.id):
                            raise RouteError("A selected jump host changed. Reopen the editor.")
                        permissions = hop.metadata.get("permissions")
                        if isinstance(permissions, dict) and not all(
                                permissions.get(key, True) for key in ("can_view", "can_connect")):
                            raise RouteError("Inventory permissions prevent using a selected jump host.")


def save(manager, snapshot, draft, *, source=None):
    """Commit once, then publish. A refresh failure must never invite a duplicate write."""
    if snapshot.expected.manager is not manager:
        return False, "The inventory changed. Reopen the editor."
    original = snapshot.original
    if draft.id and (original is None or draft.id != original.id):
        return False, "The edited host identity changed."
    ready_to_commit = False
    try:
        store = manager.store
        with store.transaction():
            if store.conn is not snapshot.expected.connection or store._depth != 1:
                return False, "The inventory changed or another save is in progress."
            group = store.find_group([snapshot.parent, *split_child(snapshot.child)])
            if group is None or group.id != snapshot.group_id:
                return False, "The destination group changed. Select it again."
            if source is not None:
                if (original is not None or source.original is None or source.expected.manager is not manager
                        or source.expected.connection is not store.conn):
                    return False, "The duplicate source changed. Reopen the editor."
                source_group = store.find_group([source.parent, *split_child(source.child)])
                if (source_group is None or source_group.id != source.group_id
                        or store.get_host(source.original.id) != source.original):
                    return False, "The duplicate source changed. Reopen the editor."
            hostname, port, user, options = host_columns(draft.options)
            if original is None:
                row = store.add_host(NewHost(group.id, draft.alias, hostname, port, user, options,
                                             draft.metadata, protocol=draft.protocol))
            else:
                if store.get_host(original.id) != original:
                    return False, "The host changed during editing. Reopen the editor."
                with editing_link(store, original.id):
                    row = store.update_host(original.id, alias=draft.alias, hostname=hostname, port=port, user=user,
                                            options=options, metadata=draft.metadata, protocol=draft.protocol)
            validate_graph(store, [row.id], expected=snapshot.expected)
            ready_to_commit = True
    except (InventoryError, RouteError, sqlite3.Error) as error:
        if ready_to_commit:
            return False, "The save outcome is uncertain. Reopen the inventory before retrying."
        return False, str(error)
    draft.id, draft.alias = row.id, row.alias
    draft.parent_group, draft.child_group = snapshot.parent, snapshot.child
    try:
        manager.refresh()
    except (InventoryError, sqlite3.Error):
        return True, "Host saved. Reopen the inventory to refresh its contents."
    return True, "Host saved."
