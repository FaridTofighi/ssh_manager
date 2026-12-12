"""GTK-free destination hierarchy and staged choices; no inventory writes.

Snapshots read group metadata once. Selection and search use only that snapshot.
Submission checks live backend authority; Folder paths
are not UUIDs and cannot establish identity before the first submission stat.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path
import sqlite3
import stat
from types import MappingProxyType
from typing import Mapping, Optional, cast

from ..config import _validate_child_path
from ..inventory.backend import InventoryBackend, StoreBackedInventory, has_store
from ..inventory.store import InventoryError, clean_name
from ..validation import validators_for


class DestinationError(ValueError):
    """A destination must be chosen again before continuing."""


@dataclass(frozen=True)
class DestinationNode:
    id: str
    parent_id: Optional[str]
    label: str
    parent: str
    child: str
    selectable: bool
    can_create: bool
    reason: str = ""
    group_id: str = ""
    source_path: Optional[Path] = field(default=None, repr=False)
    host_count: int = 0

    @property
    def path(self) -> str:
        return "/".join(part for part in (self.parent, self.child) if part)


@dataclass(frozen=True)
class DestinationSource:
    manager: InventoryBackend = field(repr=False, compare=False)
    base_path: Path = field(repr=False)
    store: object = field(default=None, repr=False, compare=False)
    connection: object = field(default=None, repr=False, compare=False)


@dataclass(frozen=True)
class DestinationSnapshot:
    nodes: tuple[DestinationNode, ...]
    source: DestinationSource = field(repr=False)
    _by_id: Mapping[str, DestinationNode] = field(init=False, repr=False, compare=False)
    _by_path: Mapping[tuple[str, str], DestinationNode] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "_by_id", MappingProxyType({node.id: node for node in self.nodes}))
        object.__setattr__(self, "_by_path", MappingProxyType({(node.parent, node.child): node for node in self.nodes}))

    def node(self, node_id: str) -> Optional[DestinationNode]:
        return self._by_id.get(node_id)

    def find(self, parent: str, child: str) -> Optional[DestinationNode]:
        return self._by_path.get((parent, child))


@dataclass(frozen=True)
class DestinationRef:
    parent: str
    child: str
    create_child: bool
    node_id: str
    anchor_id: str
    snapshot: DestinationSnapshot = field(repr=False)
    file_stamp: Optional[tuple[int, ...]] = field(default=None, repr=False)

    @property
    def legacy(self) -> tuple[str, str, bool]:
        return self.parent, self.child, self.create_child

    @property
    def path(self) -> str:
        return "/".join(part for part in (self.parent, self.child) if part)


Destination = DestinationRef


def _node_id(parent: str, child: str) -> str:
    # Length framing makes arbitrary readable Store names unambiguous too.
    return f"path:{len(parent)}:{parent}{child}"


def snapshot(manager: InventoryBackend) -> DestinationSnapshot:
    """Capture metadata, never hosts or credentials; do not refresh a Folder tree."""
    backed = has_store(manager)
    store = cast(StoreBackedInventory, manager).store if backed else None
    try:
        source = DestinationSource(manager, Path(manager.base_dir), store, store.conn if store else None)
        readonly = manager.read_only
    except (InventoryError, sqlite3.Error, OSError) as exc:
        raise DestinationError("The inventory is unavailable. Choose a destination again.") from exc
    nodes: list[DestinationNode] = []
    if store is not None:
        try:
            rows = store.list_groups()
        except (InventoryError, sqlite3.Error) as exc:
            raise DestinationError("The inventory is unavailable. Choose a destination again.") from exc
        by_id = {row.id: row for row in rows}
        paths_by_id: dict[str, tuple[str, ...]] = {}
        for row in rows:
            chain, current, seen = [], row, set()
            while current is not None and current.id not in paths_by_id:
                if current.id in seen:
                    raise DestinationError("The group hierarchy is unavailable.")
                seen.add(current.id)
                chain.append(current)
                if current.parent_id and current.parent_id not in by_id:
                    raise DestinationError("The group hierarchy is unavailable.")
                current = by_id.get(current.parent_id or "")
            path = paths_by_id[current.id] if current is not None else ()
            for ancestor in reversed(chain):
                path += (ancestor.name,)
                paths_by_id[ancestor.id] = path
            shared = path[0].startswith("[Shared] ")
            enabled = not readonly and not shared
            reason = "This inventory is read-only." if not enabled else ""
            cached = manager.tree.get(path[0], {}).get("/".join(path[1:]))
            count = len(cached.hosts) if cached is not None and cached.id == row.id else 0
            nodes.append(DestinationNode(row.id, row.parent_id, row.name, path[0], "/".join(path[1:]),
                                         enabled, enabled, reason, row.id, host_count=count))
    else:
        for parent, children in manager.tree.items():
            enabled = not readonly and not parent.startswith("[Shared] ")
            reason = "This inventory is read-only." if not enabled else ""
            root_path = Path(manager.base_dir) / parent
            # Root-level config files have a synthetic displayed parent. The
            # backend cannot create children there using (parent, child).
            root_files = [group for child, group in children.items() if "/" not in child]
            if root_files and all(group.path.parent == Path(manager.base_dir) for group in root_files):
                root_path = Path(manager.base_dir)
            nodes.append(DestinationNode(_node_id(parent, ""), None, parent, parent, "", False,
                                         enabled and root_path != Path(manager.base_dir), reason,
                                         source_path=root_path))
            paths = set(children)
            for child in tuple(paths):
                parts = child.split("/")
                paths.update("/".join(parts[:index]) for index in range(1, len(parts)))
            for child in paths:
                if not child:
                    continue
                holder, _, label = child.rpartition("/")
                group = children.get(child)
                is_file = group is not None
                source_path = group.path if group else root_path / child
                nodes.append(DestinationNode(_node_id(parent, child), _node_id(parent, holder), label,
                                             parent, child, enabled and is_file, enabled and not is_file,
                                             reason, source_path=source_path, host_count=len(group.hosts) if group else 0))
    nodes.sort(key=lambda node: (tuple(part.casefold() for part in (node.parent, *node.child.split("/"))),
                                 node.parent, node.child))
    return DestinationSnapshot(tuple(nodes), source)


def filter_nodes(model: DestinationSnapshot, query: str = "") -> tuple[DestinationNode, ...]:
    """Filter full paths and retain ancestors, without selecting a replacement."""
    needle = query.strip().casefold()
    if not needle:
        return model.nodes
    by_id = {node.id: node for node in model.nodes}
    visible: set[str] = set()
    for node in model.nodes:
        if needle not in node.path.casefold():
            continue
        current: Optional[DestinationNode] = node
        while current is not None and current.id not in visible:
            visible.add(current.id)
            current = by_id.get(current.parent_id or "")
    return tuple(node for node in model.nodes if node.id in visible)


def select_destination(model: DestinationSnapshot, node_id: str) -> DestinationRef:
    node = model.node(node_id)
    if node is None or not node.selectable:
        raise DestinationError(node.reason if node and node.reason else "Choose a group that can contain hosts.")
    return DestinationRef(node.parent, node.child, False, node.id, node.id, model)


def stage_child(model: DestinationSnapshot, anchor_id: str, name: str) -> DestinationRef:
    """Validate and stage a relative child path. Creation remains a controller action."""
    anchor = model.node(anchor_id)
    if anchor is None or not anchor.can_create:
        raise DestinationError("Choose a writable folder for the new group.")
    text = name.strip()
    # Do not let forgiving inline validators turn absolute/traversal input into
    # a different relative path when the backend receives it.
    if not text or text.startswith("/") or text.endswith("/") or any(
            not part or (model.source.store is None and part in {".", ".."}) for part in text.split("/")):
        raise DestinationError("Enter a valid relative group path.")
    error = (validators_for(model.source.manager)["child_path"](text) if model.source.store is not None
             else _validate_child_path(text))
    if error:
        raise DestinationError(error)
    if model.source.store is not None:
        text = "/".join(clean_name(part) for part in text.split("/"))
    elif not text.casefold().endswith(".conf"):
        text += ".conf"
    child = "/".join(part for part in (anchor.child, text) if part)
    if model.source.store is not None:
        child = _canonical_store_child(model, anchor.parent, child)
    folded = clean_name(child).casefold() if model.source.store is not None else child
    for node in model.nodes:
        candidate = clean_name(node.child).casefold() if model.source.store is not None else node.child
        if node.parent == anchor.parent and candidate == folded:
            raise DestinationError("A group or folder with this name already exists.")
        if model.source.store is None and node.parent == anchor.parent and node.selectable:
            if child.startswith(node.child + "/"):
                raise DestinationError("A configuration file cannot contain another group.")
    return DestinationRef(anchor.parent, child, True, "", anchor.id, model)


def capture_destination(manager: InventoryBackend, ref: DestinationRef) -> DestinationRef:
    try:
        stamp = _check_authority(manager, ref)
    except (OSError, InventoryError, sqlite3.Error) as exc:
        raise DestinationError("The destination is unavailable. Choose it again.") from exc
    return replace(ref, file_stamp=stamp)


def validate_destination(manager: InventoryBackend, ref: DestinationRef) -> Optional[str]:
    try:
        _check_authority(manager, ref)
    except DestinationError as exc:
        return str(exc)
    except (OSError, InventoryError, sqlite3.Error):
        return "The destination is unavailable. Choose it again."
    return None


def ref_for(manager: InventoryBackend, parent: str, child: str, create: bool = False) -> DestinationRef:
    cached_id: Optional[str] = None
    if has_store(manager):
        cached = manager.tree.get(parent, {}).get(child)
        try:
            cached_id = cached.id if cached else cast(StoreBackedInventory, manager).group_id(parent, child)
        except (InventoryError, sqlite3.Error) as exc:
            raise DestinationError("The inventory is unavailable. Choose a destination again.") from exc
    model = snapshot(manager)
    node = model.find(parent, child)
    if not create:
        if node is None or (cached_id is not None and node.group_id != cached_id):
            raise DestinationError("The destination no longer exists.")
        return capture_destination(manager, select_destination(model, node.id))
    anchor = model.find(parent, "")
    if anchor is None:
        raise DestinationError("The destination no longer exists.")
    return capture_destination(manager, stage_child(model, anchor.id, child))


def _check_authority(manager: InventoryBackend, ref: DestinationRef) -> Optional[tuple[int, ...]]:
    source = ref.snapshot.source
    if manager is not source.manager or Path(manager.base_dir) != source.base_path:
        raise DestinationError("The inventory changed. Choose a destination again.")
    if manager.read_only or ref.parent.startswith("[Shared] "):
        raise DestinationError("This inventory is read-only.")
    current_store = cast(StoreBackedInventory, manager).store if has_store(manager) else None
    if current_store is not source.store:
        raise DestinationError("The inventory changed. Choose a destination again.")
    anchor = ref.snapshot.node(ref.anchor_id)
    if anchor is None:
        raise DestinationError("The destination no longer exists.")
    if ref.create_child:
        if not anchor.can_create or ref.parent != anchor.parent or not ref.child:
            raise DestinationError("Choose a writable folder for the new group.")
    elif not anchor.selectable or (ref.parent, ref.child) != (anchor.parent, anchor.child):
        raise DestinationError("Choose a group that can contain hosts.")
    if current_store is not None:
        if current_store.conn is not source.connection:
            raise DestinationError("The inventory changed. Choose a destination again.")
        expected = (anchor.parent, *anchor.child.split("/")) if anchor.child else (anchor.parent,)
        if current_store.get_group(anchor.group_id) is None or current_store.group_path(anchor.group_id) != expected:
            raise DestinationError("The destination was removed or moved. Choose it again.")
        if ref.create_child:
            path = (ref.parent, *ref.child.split("/"))
            if current_store.find_group(path) is not None:
                raise DestinationError("A group with this name already exists.")
            # Existing intermediate holders are pinned too. A removed holder
            # must not be silently recreated by create_child_group.
            for index in range(1, len(path)):
                old = ref.snapshot.find(path[0], "/".join(path[1:index]))
                current = current_store.find_group(path[:index])
                if old is not None and (current is None or current.id != old.group_id):
                    raise DestinationError("The destination was removed or moved. Choose it again.")
                if old is None and current is not None:
                    raise DestinationError("The destination changed. Choose it again.")
        return None
    return _check_folder(manager, ref, anchor)


def _check_folder(manager: InventoryBackend, ref: DestinationRef,
                  anchor: DestinationNode) -> tuple[int, ...]:
    base = ref.snapshot.source.base_path
    # ConfigManager.refresh creates a missing base: reject BEFORE refreshing.
    base_stat = base.stat()
    if not stat.S_ISDIR(base_stat.st_mode) or anchor.source_path is None:
        raise DestinationError("The destination is unavailable. Choose it again.")
    path = anchor.source_path
    current = path.stat()
    expected_mode = stat.S_ISDIR if ref.create_child else stat.S_ISREG
    if not expected_mode(current.st_mode):
        raise DestinationError("The destination changed. Choose it again.")
    target = base / ref.parent / ref.child if ref.create_child else path
    stamp = _folder_stamp(base, target.parent)
    if not ref.create_child:
        link = path.lstat()
        stamp += (current.st_dev, current.st_ino, link.st_dev, link.st_ino,
                  current.st_size, current.st_mtime_ns, current.st_ctime_ns)
    if ref.file_stamp is not None and ref.file_stamp != stamp:
        raise DestinationError("The destination changed. Choose it again.")
    if ref.create_child:
        target = base / ref.parent / ref.child
        if target.exists() or target.is_symlink():
            raise DestinationError("A group or folder with this name already exists.")
        holder = target.parent
        while holder != base:
            if holder.exists() and not holder.is_dir():
                raise DestinationError("A configuration file cannot contain another group.")
            if holder == holder.parent:
                raise DestinationError("Enter a valid relative group path.")
            holder = holder.parent
    manager.refresh()
    if not ref.create_child:
        group = manager.tree.get(ref.parent, {}).get(ref.child)
        if group is None or group.path != path:
            raise DestinationError("The destination was removed or moved. Choose it again.")
    elif ref.parent not in manager.tree:
        raise DestinationError("The destination was removed or moved. Choose it again.")
    return stamp


def _folder_stamp(base: Path, holder: Path) -> tuple[int, ...]:
    """Pin existing directory identities, including intermediate staged holders."""
    try:
        relative = holder.relative_to(base)
    except ValueError as exc:
        raise DestinationError("The destination changed. Choose it again.") from exc
    stamp: list[int] = []
    current = base
    for index, part in enumerate(("", *relative.parts)):
        current = current / part if part else current
        try:
            link = current.lstat()
        except FileNotFoundError:
            continue
        state = current.stat()
        if not stat.S_ISDIR(state.st_mode):
            raise DestinationError("A configuration file cannot contain another group.")
        stamp.extend((index, link.st_dev, link.st_ino, state.st_dev, state.st_ino))
    return tuple(stamp)


def _canonical_store_child(model: DestinationSnapshot, parent: str, child: str) -> str:
    """Reuse existing holders' spelling exactly as Store.create_group_path does."""
    existing = {clean_name(node.child).casefold(): node.child for node in model.nodes if node.parent == parent}
    canonical = ""
    for part in child.split("/"):
        candidate = "/".join(value for value in (canonical, part) if value)
        canonical = existing.get(clean_name(candidate).casefold(), candidate)
    return canonical
