"""Flat, Store-local jump host choices. No widgets or credential values."""
from __future__ import annotations

import re
import sqlite3
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from time import monotonic

from ... import protocols
from ...config import HostEntry
from ...inventory.linked_routes import FIELD, GUARD, RouteError, RouteGraph
from ...inventory.manager import entry_options
from ...inventory.store import InventoryError, _host
from ...tasks import CancelToken
from ..constants import RowKind
from ..controllers.search_results import SearchQuery
from ..controllers.tree_controller import TreeRow
from ..i18n import _


class Candidates:
    """Index the snapshot once; checking one candidate visits only its bounded route."""

    def __init__(self, hosts: Iterable[HostEntry], exclude_ids, allowed_ids, permissions):
        hosts = tuple(hosts)
        self.graph = RouteGraph(hosts)
        self.excluded = frozenset(exclude_ids)
        self.allowed = None if allowed_ids is None else frozenset(allowed_ids)
        self.dependencies = dict(allowed_ids) if isinstance(allowed_ids, Mapping) else None
        self.permissions = permissions
        self.hosts = {h.id: h for h in hosts}

    def route(self, identity):
        if identity not in self.hosts or identity in self.excluded:
            return ()
        if self.allowed is not None and identity not in self.allowed:
            return ()
        if self.dependencies is not None:
            host = self.hosts[identity]
            return (host,) if self.permissions(host).get("can_view", True) else ()
        # Resolve this ID as a hop, which is stricter than resolving it as a
        # destination (in particular for manual routes and unlinked endpoints).
        root = HostEntry("picker", {"proxycommand": GUARD}, {FIELD: [identity]})
        try:
            hops = self.graph.resolve(root)
        except RouteError:
            return ()
        for hop in hops:
            rights = self.permissions(hop)
            if hop.id in self.excluded or not rights.get("can_connect", True) or not rights.get("can_view", True):
                return ()
        return hops

    def rows(self, *, cancelled=lambda: False):
        rows = []
        for host in self.hosts.values():
            if cancelled():
                break
            if self.route(host.id):
                rows.append(TreeRow(kind=RowKind.HOST, text=host.alias, alias=host.alias, parent=host.parent_group,
                                    child=host.child_group, host=host))
        return rows


def search(rows, query, environment, username, favorite):
    return SearchQuery(query, False, environment=environment, username=username,
                       favorite=favorite).project(rows, tree_mode=False)


def confirmed_id(candidates, identity, current):
    """Compare the selected row and its expanded route after modal acceptance."""
    shown = candidates.route(identity)
    if not shown:
        return None
    verified = current()
    if verified is candidates or verified is not None and verified.route(identity) == shown:
        return identity
    return None


def hosts_in(manager):
    return (host for children in manager.tree.values() for group in children.values() for host in group.hosts)


PAGE_SIZE = 100


@dataclass(frozen=True)
class Presentation:
    host: str
    location: str
    state: str
    tooltip: str


def present(row, username, environment, status, relationship=None):
    host = row.host
    target = host.option("hostname", "host") or host.alias
    # Dependency browsing can include malformed imports. Never show URI
    # userinfo, commands, raw option blobs or credentials in labels/tooltips.
    if not re.fullmatch(r"[\w.:%\[\]-]+", target):
        target = _("Unavailable")
    port = host.option("port") or str(protocols.default_port(host.protocol))
    if not port.isascii() or not port.isdecimal() or len(port) > 5 or not 0 < int(port) <= 65535:
        port = "?"
    user = username(host)
    if user and not re.fullmatch(r"[\w.+@\\$-]+", user):
        user = _("Unavailable")
    if ":" in target and not target.startswith("["):
        target = f"[{target}]"
    endpoint = f"{user}@{target}:{port}" if user else _("{address} · Default user").format(address=f"{target}:{port}")
    raw = str(host.metadata.get("environment", "") or "").strip()
    resolved = environment(raw) if raw else None
    env = resolved.name if resolved else raw or _("No environment")
    path = [row.parent, *filter(None, row.child.split("/"))]
    full = " / ".join(path)
    compact = full if len(path) <= 4 else "… / " + " / ".join(path[-3:])
    kind = protocols.kind_for(host)
    state = (kind.badge if kind else _("Unknown protocol")) + " · " + status
    if relationship:
        state += "\n" + str(relationship)
    tooltip = "\n".join((host.alias, endpoint, env, full, state))
    return Presentation(host.alias + "\n" + endpoint, env + "\n" + compact, state, tooltip)


@dataclass(frozen=True, repr=False)
class StoreRevision:
    """An owner-thread guard. data_version covers other connections' commits."""
    manager: object
    store: object
    connection: object
    version: int
    changes: int

    @classmethod
    def capture(cls, manager):
        store = manager.store
        conn = store.conn
        return cls(manager, store, conn, store.data_version(), conn.total_changes)

    def current(self, manager):
        try:
            return (manager is self.manager and manager.store is self.store
                    and self.store.conn is self.connection and not self.connection.in_transaction
                    and self.connection.total_changes == self.changes and self.store.data_version() == self.version)
        except (sqlite3.Error, InventoryError):
            return False


class PickerData:
    """Detached Inventory rows and display metadata, handed to a single worker at a time."""

    def __init__(self, excluded, allowed):
        self.excluded = frozenset(excluded)
        self.allowed = (dict(allowed) if isinstance(allowed, Mapping)
                        else frozenset(allowed) if allowed is not None else None)
        self.hosts = []
        self.users = {}
        self.rights = {}
        self.states = {}
        self.favorites = set()
        self.environments = {}
        self.catalog = None
        self.rows = None

    def rank(self, query, cancel):
        if self.rows is None:
            self.catalog = Candidates(self.hosts, self.excluded, self.allowed, lambda host: self.rights[host.id])
            rows = self.catalog.rows(cancelled=cancel.is_set)
            self.rows = sorted(rows, key=lambda row: (row.text.casefold(), row.parent, row.child))
        if cancel.is_set():
            return (), ""
        if not query.strip():
            return self.rows, ""
        result = search(self.rows, query, self.environments.get, lambda host: self.users[host.id],
                        lambda host: host.id in self.favorites)
        return result.rows, result.error


def capture_pages(store, data, *, username, permissions, status, favorite, environment):
    """Owner-thread keyset reads. Each idle turn releases its read cursor before yielding."""
    paths = {}
    last = None
    while True:
        deadline = monotonic() + 0.004
        if last is None:
            cursor = store.conn.execute("SELECT * FROM hosts ORDER BY id LIMIT ?", (PAGE_SIZE,))
        else:
            cursor = store.conn.execute("SELECT * FROM hosts WHERE id > ? ORDER BY id LIMIT ?", (last, PAGE_SIZE))
        try:
            batch = cursor.fetchall()
        finally:
            cursor.close()
        if not batch:
            return
        for raw in batch:
            row = _host(raw)
            if row.group_id not in paths:
                paths[row.group_id] = store.group_path(row.group_id)
            path = paths[row.group_id]
            if path:
                host = HostEntry(row.alias, entry_options(row.hostname, row.port, row.user, row.options),
                                 row.metadata, parent_group=path[0], child_group="/".join(path[1:]),
                                 id=row.id, protocol=row.protocol)
                data.hosts.append(host)
                data.users[row.id] = username(host)
                data.rights[row.id] = permissions(host)
                data.states[row.id] = status(host)
                if favorite(host):
                    data.favorites.add(row.id)
                key = str(host.metadata.get("environment") or "").strip()
                if key and key not in data.environments:
                    data.environments[key] = environment(key)
            last = row.id
            if monotonic() >= deadline:
                yield
                deadline = monotonic() + 0.004
        yield


class LatestQuery:
    """Owner-thread scheduler. Keep a single running task and one latest desired query."""

    def __init__(self, submit, current, publish, unavailable):
        self.submit = submit
        self.current = current
        self.publish = publish
        self.unavailable = unavailable
        self.generation = 0
        self.query = ""
        self.data = None
        self.cancel = None
        self.closed = False

    def request(self, query):
        if not self.closed:
            self.query = query
            self.generation += 1
            self._schedule()

    def start(self, data):
        self.data = data
        self._schedule()

    def close(self):
        self.closed = True
        if self.cancel is not None:
            self.cancel.cancel()

    def _schedule(self):
        if self.closed or self.cancel is not None or self.data is None:
            return
        if not self.current():
            self.close()
            self.unavailable()
            return
        generation = self.generation
        token = self.cancel = CancelToken()
        self.submit(self.data.rank, self.query, token, cancel=token,
                    on_result=lambda result: self._finish(token, generation, result),
                    on_error=lambda _error: self._finish(token, generation, None))

    def _finish(self, token, generation, result):
        if self.cancel is not token:
            return
        self.cancel = None
        if self.closed:
            return
        if not self.current():
            self.close()
            self.unavailable()
        elif generation != self.generation:
            self._schedule()
        elif result is None:
            self.close()
            self.unavailable()
        else:
            self.publish(self.query, *result)
