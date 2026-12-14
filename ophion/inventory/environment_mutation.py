"""Internal Environment plans and conditional writes; no GTK.

A guard is captured with the original displayed entry, never reconstructed from
its current path. The existing pure planning functions carry it unchanged.
"""
from __future__ import annotations

import logging
import hashlib
import os
from copy import deepcopy
from pathlib import Path
import sqlite3
from dataclasses import dataclass, field, replace
from enum import Enum
from typing import Callable, Iterable, List, Mapping, Sequence, cast
from weakref import ReferenceType, ref

from ..config import HostEntry, parse_ssh_config_file
from ..environment_hosts import Change, HostKey, HostValue, _GuardedChange, _GuardedValue, _snapshot_pairs, snapshot
from .backend import InventoryBackend, StoreBackedInventory, has_store
from .manager import entry_options
from .store import GroupRow, HostRow, InventoryError, InventoryLocked, InventoryStore

LOGGER = logging.getLogger(__name__)
ReadOnly = Callable[[HostEntry], bool]
_default_snapshot = snapshot


class Status(str, Enum):
    WRITTEN = "written"
    UNCHANGED = "unchanged"
    SATISFIED = "already_satisfied"
    STALE = "stale"
    IDENTITY = "identity_mismatch"
    MISSING = "missing"
    READ_ONLY = "read_only"
    BUSY = "busy"
    FAILED = "failed"
    UNCERTAIN = "uncertain"


@dataclass(frozen=True)
class Outcome:
    key: HostKey
    status: Status


@dataclass(frozen=True)
class MutationResult:
    outcomes: tuple[Outcome, ...] = ()
    publication_failed: bool = False
    reopen_required: bool = False

    def count(self, status: Status) -> int:
        return sum(item.status == status for item in self.outcomes)


@dataclass(frozen=True)
class _Raw:
    present: bool
    value: str | None
    supported: bool


def _raw(metadata: Mapping[str, object]) -> _Raw:
    value = metadata.get("environment")
    if value is None or type(value) is str:
        return _Raw("environment" in metadata, value, True)
    return _Raw("environment" in metadata, None, False)


@dataclass(frozen=True)
class _ConnectionOrigin:
    connection: sqlite3.Connection
    token: object = field(default_factory=object)


def _connection_token(store: InventoryStore) -> object:
    # The store owns this connection reference; plans retain only the opaque token.
    # Keeping the old connection here until comparison also prevents id reuse.
    current = store.conn
    origin = getattr(store, "_environment_connection_origin", None)
    if not isinstance(origin, _ConnectionOrigin) or origin.connection is not current:
        origin = _ConnectionOrigin(current)
        setattr(store, "_environment_connection_origin", origin)
    return origin.token


@dataclass(frozen=True)
class _Guard:
    owner: ReferenceType[InventoryBackend]
    store: ReferenceType[InventoryStore]
    connection: object
    host_id: str
    expected: _Raw
    belongs: bool
    read_only: bool


@dataclass(frozen=True)
class _FolderGuard:
    owner: ReferenceType[InventoryBackend]
    host: ReferenceType[HostEntry]
    base: Path
    path: Path
    revision: tuple | None
    expected: _Raw
    read_only: bool


def _revision(path: Path) -> tuple | None:
    """Observed file revision, not a lock or a compare-and-swap guarantee."""
    try:
        with path.open("rb") as stream:
            before = os.fstat(stream.fileno())
            digest = hashlib.sha256(stream.read()).digest()
            after = os.fstat(stream.fileno())
        def stamp(st):
            return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns
        return (*stamp(after), digest) if stamp(before) == stamp(after) == stamp(path.stat()) else None
    except OSError:
        return None


def capture(manager: InventoryBackend, hosts: Iterable[HostEntry], read_only: ReadOnly) -> List[HostValue]:
    """Main-thread snapshot with backend-specific, nonpersistent provenance."""
    entries = list(hosts)
    if not has_store(manager):
        values = snapshot(entries)
        revisions = {}
        for host in entries:
            if host.source_file not in revisions:
                revision = _revision(host.source_file)
                parsed = parse_ssh_config_file(host.source_file, host.parent_group, host.child_group)
                group = manager.tree.get(host.parent_group, {}).get(host.child_group)
                consistent = group is not None and parsed == group.hosts
                revisions[host.source_file] = revision if consistent and revision == _revision(host.source_file) else None
        return [_GuardedValue(value.key, value.value, _FolderGuard(
            ref(manager), ref(host), manager.base_dir, host.source_file, revisions[host.source_file],
            _raw(host.metadata), manager.read_only or read_only(host))) for value, host in zip(values, entries)]
    # Finish all key/value extraction before read_only callbacks can change hosts.
    # A replaced snapshot alias remains an authoritative, patchable input port.
    pairs = (list(_snapshot_pairs(entries)) if snapshot is _default_snapshot
             else [(value.key, value.value) for value in snapshot(entries)])
    store = cast(StoreBackedInventory, manager).store
    owned = {id(h) for children in manager.tree.values() for group in children.values() for h in group.hosts}
    return [_GuardedValue(key, value,
                         _Guard(ref(manager), ref(store), _connection_token(store), host.id, _raw(host.metadata),
                                id(host) in owned, manager.read_only or read_only(host)))
            for (key, value), host in zip(pairs, entries)]


def _entry(store: InventoryStore, row: HostRow, groups: dict[str, GroupRow]) -> HostEntry:
    names: list[str] = []
    group_id = row.group_id
    seen: set[str] = set()
    while group_id:
        if group_id in seen:
            raise InventoryError("Invalid group ancestry.")
        seen.add(group_id)
        group = groups.get(group_id)
        if group is None:
            group = store.get_group(group_id)
            if group is None:
                raise InventoryError("The host group no longer exists.")
            groups[group_id] = group
        names.append(group.name)
        group_id = group.parent_id or ""
    names.reverse()
    return HostEntry(row.alias, entry_options(row.hostname, row.port, row.user, row.options),
                     metadata=dict(row.metadata), parent_group=names[0], child_group="/".join(names[1:]),
                     id=row.id, protocol=row.protocol)


def _origin(change: Change, manager: InventoryBackend, store: InventoryStore) -> _Guard | None:
    guard = change.guard if isinstance(change, _GuardedChange) else None
    if (not isinstance(guard, _Guard) or guard.owner() is not manager or guard.store() is not store
            or guard.connection is not _connection_token(store) or not guard.belongs or not guard.host_id):
        return None
    return guard


def _target(change: Change, manager: InventoryBackend, store: InventoryStore,
            read_only: ReadOnly, groups: dict[str, GroupRow]) -> Status:
    guard = _origin(change, manager, store)
    if guard is None:
        return Status.IDENTITY
    if guard.read_only or manager.read_only or store.read_only:
        return Status.READ_ONLY
    row = store.get_host(guard.host_id)
    if row is None:
        return Status.MISSING
    if read_only(_entry(store, row, groups)):
        return Status.READ_ONLY
    permissions = row.metadata.get("permissions")
    if isinstance(permissions, dict) and not permissions.get("can_edit", True):
        return Status.READ_ONLY
    current = _raw(row.metadata)
    if not current.supported or not guard.expected.supported or type(change.new) is not str:
        return Status.STALE
    desired = _Raw(bool(change.new), change.new if change.new else None, True)
    if current != guard.expected:
        return Status.SATISFIED if current == desired else Status.STALE
    if current == desired:
        return Status.UNCHANGED
    metadata = dict(row.metadata)
    if change.new:
        metadata["environment"] = change.new
    else:
        metadata.pop("environment", None)
    store.update_host(guard.host_id, metadata=metadata)
    return Status.WRITTEN


def apply_store(manager: InventoryBackend, changes: Sequence[Change], read_only: ReadOnly) -> MutationResult:
    return _apply_store(manager, changes, read_only, _target, environment=True)


def add_store_tags(manager: InventoryBackend, value: HostValue, tags: Sequence[str],
                   read_only: ReadOnly) -> MutationResult:
    """Append requested tags to the original host's authoritative options.

    Tags and Environment remain separate operations: Environment preconditions
    are retained, but are not preconditions for a tag-only change.
    """
    change = _GuardedChange(value.key, value.value, value.value, value.guard) if isinstance(
        value, _GuardedValue) else Change(value.key, value.value, value.value)

    def target(change, manager, store, read_only, groups):
        guard = _origin(change, manager, store)
        if guard is None:
            return Status.IDENTITY
        if guard.read_only or manager.read_only or store.read_only:
            return Status.READ_ONLY
        row = store.get_host(guard.host_id)
        if row is None:
            return Status.MISSING
        permissions = row.metadata.get("permissions")
        if read_only(_entry(store, row, groups)) or (
                isinstance(permissions, dict) and not permissions.get("can_edit", True)):
            return Status.READ_ONLY
        options = dict(row.options)
        existing = [t.strip() for t in str(options.get("tags", "")).split(",") if t.strip()]
        for tag in tags:
            tag = tag.strip()
            if tag and tag not in existing:
                existing.append(tag)
        combined = ",".join(existing)
        if options.get("tags", "") == combined:
            return Status.UNCHANGED
        options["tags"] = combined
        store.update_host(guard.host_id, options=options)
        return Status.WRITTEN

    return _apply_store(manager, [change], read_only, target, environment=False)


def _apply_store(manager: InventoryBackend, changes: Sequence[Change], read_only: ReadOnly,
                 target: Callable, *, environment: bool) -> MutationResult:
    """Own the existing Store transaction; publish separately after confirmed COMMIT.

    Uncertain outcomes or failed publication block further Environment writes on
    this manager. Reopening the inventory creates a new owner and fresh plans.
    No automatic retry or mutation of a Folder backend is performed here.
    """
    def all_as(status: Status, *, reopen: bool = False) -> MutationResult:
        return MutationResult(tuple(Outcome(c.key, status) for c in changes), reopen_required=reopen)

    if not changes:
        return MutationResult()
    if not has_store(manager):
        return all_as(Status.IDENTITY)
    blocked = getattr(manager, "_environment_reopen_required", "")
    if blocked and environment:
        return all_as(Status.UNCERTAIN if blocked == "uncertain" else Status.FAILED, reopen=True)
    store = cast(StoreBackedInventory, manager).store
    outcomes: list[Outcome] = []
    entered = completed = False
    try:
        if store.conn.in_transaction:  # joining an outer transaction cannot establish our COMMIT boundary
            return all_as(Status.BUSY)
        if manager.read_only or store.read_only:
            return all_as(Status.READ_ONLY)
        with store.transaction():
            entered = True
            groups: dict[str, GroupRow] = {}
            for change in changes:
                outcomes.append(Outcome(change.key, target(change, manager, store, read_only, groups)))
            completed = True
    except Exception as exc:
        LOGGER.warning("Environment transaction failed (%s).", type(exc).__name__)
        try:
            rolled_back = not completed and not store.conn.in_transaction
        except InventoryError:
            rolled_back = False
        if not rolled_back:
            setattr(manager, "_environment_reopen_required", "uncertain")
            uncertain = [Outcome(o.key, Status.UNCERTAIN if o.status == Status.WRITTEN else o.status)
                         for o in outcomes]
            uncertain.extend(Outcome(c.key, Status.UNCERTAIN if entered and i == len(outcomes) else Status.FAILED)
                             for i, c in enumerate(changes) if i >= len(outcomes))
            return MutationResult(tuple(uncertain), reopen_required=True)
        status = Status.BUSY if isinstance(exc, InventoryLocked) and not entered else Status.FAILED
        # Earlier rejected/no-op targets remain truthful; attempted and unvisited writes failed.
        kept = [Outcome(o.key, Status.FAILED if o.status == Status.WRITTEN else o.status) for o in outcomes]
        kept.extend(Outcome(c.key, status) for c in changes[len(outcomes):])
        return MutationResult(tuple(kept))
    try:
        manager.refresh()
    except Exception as exc:
        LOGGER.warning("Environment commit completed; view refresh failed (%s).", type(exc).__name__)
        setattr(manager, "_environment_reopen_required", "publication")
        return MutationResult(tuple(outcomes), publication_failed=True, reopen_required=True)
    return MutationResult(tuple(outcomes))


def apply_folder(manager: InventoryBackend, changes: Sequence[Change], read_only: ReadOnly) -> MutationResult:
    """Detached per-target legacy writes, with conservative observed-state checks.

    No cross-process exclusion: a noncooperating write after the revision check
    can still race atomic replacement. Refresh invalidates captured identities;
    only refreshes performed by this batch may advance its observed revisions.
    """
    def hosts():
        return {(h.parent_group, h.child_group, h.alias): h
                for children in manager.tree.values() for group in children.values() for h in group.hosts}

    if getattr(manager, "_environment_reopen_required", ""):
        return MutationResult(tuple(Outcome(c.key, Status.UNCERTAIN) for c in changes), reopen_required=True)
    original = hosts()
    revisions = {}
    valid = {}
    for change in changes:
        host = original.get(change.key)
        guard = change.guard if isinstance(change, _GuardedChange) else None
        if guard is not None:
            valid[id(change)] = (isinstance(guard, _FolderGuard) and guard.owner() is manager
                                 and guard.base == manager.base_dir and guard.host() is host
                                 and host is not None and guard.path == host.source_file
                                 and guard.revision is not None)
            if isinstance(guard, _FolderGuard):
                revisions.setdefault(guard.path, guard.revision)
    outcomes = []
    for change in changes:
        host = hosts().get(change.key)
        guard = change.guard if isinstance(change, _GuardedChange) else None
        status = None
        if guard is not None and not valid[id(change)]:
            status = Status.IDENTITY
        elif host is None:
            status = Status.MISSING
        elif manager.read_only or read_only(host) or (isinstance(guard, _FolderGuard) and guard.read_only):
            status = Status.READ_ONLY
        elif isinstance(guard, _FolderGuard) and (revisions[guard.path] is None or _revision(guard.path) != revisions[guard.path]):
            status = Status.STALE
        else:
            current = _raw(host.metadata)
            expected = guard.expected if isinstance(guard, _FolderGuard) else _Raw(
                bool(change.old), change.old if change.old else None, True)
            desired = _Raw(bool(change.new), change.new if change.new else None, True)
            if not current.supported or not expected.supported or type(change.new) is not str:
                status = Status.STALE
            elif current != expected:
                status = Status.SATISFIED if current == desired else Status.STALE
            elif current == desired:
                status = Status.UNCHANGED
        if status is not None:
            outcomes.append(Outcome(change.key, status))
            continue
        candidate = deepcopy(host)
        if change.new:
            candidate.metadata["environment"] = change.new
        else:
            candidate.metadata.pop("environment", None)
        before = _revision(host.source_file)
        try:
            ok, _message = manager.update_host(*change.key, candidate)
        except Exception as exc:
            LOGGER.warning("Environment Folder write failed (%s).", type(exc).__name__)
            ok = False
        if not ok:
            # An error may have followed replacement. Never restore stale cached
            # objects or claim rollback; reload authoritative disk state instead.
            changed = before != _revision(host.source_file)
            try:
                manager.refresh()
            except Exception as exc:
                LOGGER.warning("Environment Folder recovery failed (%s).", type(exc).__name__)
                setattr(manager, "_environment_reopen_required", "uncertain")
                outcomes.append(Outcome(change.key, Status.UNCERTAIN))
                outcomes.extend(Outcome(c.key, Status.FAILED) for c in changes[len(outcomes):])
                return MutationResult(tuple(outcomes), reopen_required=True)
            outcomes.append(Outcome(change.key, Status.UNCERTAIN if changed else Status.FAILED))
            # No unrelated changed revision may be adopted after a failed write.
            continue
        outcomes.append(Outcome(change.key, Status.WRITTEN))
        if isinstance(guard, _FolderGuard):
            revisions[guard.path] = _revision(guard.path)
    return MutationResult(tuple(outcomes))


def add_folder_tags(manager: InventoryBackend, values: Sequence[HostValue], value: HostValue,
                    tags: Sequence[str], read_only: ReadOnly) -> tuple[bool, tuple[HostValue, ...]]:
    """Advance only continuity established before our own successful tag write.

    Raw Environment preconditions remain unchanged. External writers retain the
    same check/replacement race as other legacy Folder operations.
    """
    hosts = {(h.parent_group, h.child_group, h.alias): h
             for children in manager.tree.values() for group in children.values() for h in group.hosts}
    revisions = {}
    valid = set()
    for v in values:
        g = v.guard if isinstance(v, _GuardedValue) else None
        if not isinstance(g, _FolderGuard) or g.owner() is not manager or g.base != manager.base_dir:
            continue
        if g.path not in revisions:
            revisions[g.path] = _revision(g.path)
        if g.host() is hosts.get(v.key) and g.revision is not None and g.revision == revisions[g.path]:
            valid.add(id(v))
    host = hosts.get(value.key)
    if (id(value) not in valid or host is None or manager.read_only or value.guard.read_only
            or read_only(host) or getattr(manager, "_environment_reopen_required", "")):
        return False, tuple(values)
    candidate = deepcopy(host)
    existing = [t.strip() for t in (candidate.option("tags") or "").split(",") if t.strip()]
    for tag in tags:
        tag = tag.strip()
        if tag and tag not in existing:
            existing.append(tag)
    candidate.options["tags"] = ",".join(existing)
    try:
        ok, _message = manager.update_host(*value.key, candidate)
    except Exception as exc:
        LOGGER.warning("Folder tags could not be confirmed saved (%s).", type(exc).__name__)
        ok = False
    if not ok:
        try:
            manager.refresh()
        except Exception as exc:
            LOGGER.warning("Folder tag recovery failed (%s).", type(exc).__name__)
            setattr(manager, "_environment_reopen_required", "uncertain")
        return False, tuple(values)
    current = {(h.parent_group, h.child_group, h.alias): h
               for children in manager.tree.values() for group in children.values() for h in group.hosts}
    revision = _revision(host.source_file)
    updated = []
    for v in values:
        if id(v) in valid and v.key in current:
            g = v.guard
            # Refresh recreated the objects; only our own written file advances.
            g = replace(g, host=ref(current[v.key]), revision=revision if g.path == host.source_file else g.revision)
            v = replace(v, guard=g)
        updated.append(v)
    return True, tuple(updated)
