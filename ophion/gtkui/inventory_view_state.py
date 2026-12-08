"""Session-local inventory view history; no widgets or persisted schema."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Callable, Iterable, Optional

from ..config import HostEntry

Selection = tuple[str, dict[str, str]]
RowKey = tuple[str, str, str]


@dataclass
class InventoryViewState:
    query: str = ""
    filter_query: str = ""
    expanded: set[RowKey] = field(default_factory=set)
    selection: list[Selection] = field(default_factory=list)
    anchor: float = 0.0
    filtered: bool = False
    filter_selection: Optional[Selection] = None
    filter_scroll: Optional[float] = None

    def snapshot(self) -> InventoryViewState:
        """Keep caller-owned dictionaries/sets out of another view's history."""
        return deepcopy(self)


def view_states(initial: str, filter_query: str = "") -> dict[str, InventoryViewState]:
    states = {name: InventoryViewState() for name in ("folders", "environment", "favorites", "tags")}
    states[initial if initial in ("folders", "environment") else "folders"].filter_query = filter_query
    return states


def host_identity(host: HostEntry, *, shared: bool = False) -> tuple:
    """Store identity never falls back to display paths; shared is a separate source."""
    return ((shared, "id", host.id) if host.id else
            (shared, "path", host.parent_group, host.child_group, host.alias))


def unique_hosts(hosts: Iterable[tuple[HostEntry, bool]]) -> list[HostEntry]:
    result = []
    seen = set()
    for host, shared in hosts:
        key = host_identity(host, shared=shared)
        if key not in seen:
            seen.add(key)
            result.append(host)
    return result


def matches_selection(data: dict[str, str], host: HostEntry, *, shared: bool = False) -> bool:
    if (data.get("shared", "0") == "1") != shared:
        return False
    if data.get("host_id"):
        return data["host_id"] == host.id
    return (data.get("parent", ""), data.get("child", ""), data.get("alias", "")) == (
        ("[Shared] " if shared else "") + host.parent_group, host.child_group, host.alias)


def remap_state(state: InventoryViewState, transform: Callable[[RowKey], RowKey]) -> None:
    """Carry inactive view expansion and selection through an inventory move."""
    state.expanded = {transform(key) for key in state.expanded}

    def remapped(selection: Selection) -> Selection:
        kind, original = selection
        data = dict(original)
        _kind, data["parent"], data["child"] = transform(
            (kind, original.get("parent", ""), original.get("child", "")))
        if "view_parent" in original:
            _kind, data["view_parent"], _child = transform(
                (kind, original["view_parent"], original.get("child", "")))
        return kind, data

    state.selection = [remapped(item) for item in state.selection]
    if state.filter_selection is not None:
        state.filter_selection = remapped(state.filter_selection)


def remap_folder_host(state: InventoryViewState, old_path: str, new_path: str,
                      transform: Callable[[RowKey], RowKey]) -> None:
    """An explicitly completed Folder rename/move updates only that path's history."""
    old, new = old_path.split("::", 2), new_path.split("::", 2)
    if len(old) != 3 or len(new) != 3:
        return

    def remapped(selection: Selection) -> Selection:
        kind, original = selection
        data = dict(original)
        path = [data.get(name, "") for name in ("parent", "child", "alias")]
        if kind == "host" and not data.get("host_id") and data.get("shared", "0") == "0" and path == old:
            data.update(zip(("parent", "child", "alias"), new))
            if "view_parent" in data:
                _kind, data["view_parent"], _child = transform((kind, data["view_parent"], old[1]))
        return kind, data

    state.selection = [remapped(item) for item in state.selection]
    if state.filter_selection is not None:
        state.filter_selection = remapped(state.filter_selection)
