"""Captured Host moves using the shared destination authority; no GTK objects.

Backend moves retain their existing transaction/partial-write semantics. Folder
file stamps are conservative continuity checks, not cross-process locks or UUIDs.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path
import sqlite3
from typing import TYPE_CHECKING, Callable, Optional, Sequence, cast

from ...config import HostEntry
from ...inventory.backend import InventoryBackend, StoreBackedInventory, has_store
from ...inventory.manager import entry_options
from ...inventory.store import InventoryError
from ..destinations import Destination, DestinationError, ref_for, validate_destination
from ..i18n import _, ngettext

if TYPE_CHECKING:
    from .host_actions import HostActions


@dataclass(frozen=True)
class MoveSource:
    host: HostEntry = field(repr=False)
    location: Destination = field(repr=False)


@dataclass(frozen=True)
class MovePlan:
    sources: tuple[MoveSource, ...] = field(repr=False)

    @property
    def fields(self) -> tuple[tuple[str, str], ...]:
        names = [source.host.alias for source in self.sources]
        locations = list(dict.fromkeys(source.location.path for source in self.sources))
        return ((ngettext("Selected Host", "Selected Hosts ({n})", len(names)).format(n=len(names)),
                 _summary(names)), (_("Current location"), _summary(locations)))

    def destination_error(self, destination: Destination) -> Optional[str]:
        if all((source.host.parent_group, source.host.child_group) == (destination.parent, destination.child)
               for source in self.sources):
            return _("Choose a different destination. The selected Hosts are already here.")
        return None


def _summary(values: Sequence[str]) -> str:
    text = "\n".join(values[:5])
    if len(values) > 5:
        text += "\n" + _("and {n} more").format(n=len(values) - 5)
    return text


def _key(host: HostEntry) -> tuple[str, str, str]:
    return host.parent_group, host.child_group, host.alias


def _current(manager: InventoryBackend, source: MoveSource) -> HostEntry:
    host = source.host
    if has_store(manager):
        store = cast(StoreBackedInventory, manager).store
        row = store.get_host(host.id) if host.id else None
        anchor = source.location.snapshot.node(source.location.anchor_id)
        if row is None or anchor is None or row.group_id != anchor.group_id:
            raise DestinationError("A selected Host was removed or moved. Select the Hosts again.")
        return HostEntry(row.alias, entry_options(row.hostname, row.port, row.user, row.options),
                         metadata=deepcopy(row.metadata), source_file=Path(), parent_group=host.parent_group,
                         child_group=host.child_group, id=row.id, protocol=row.protocol)
    group = manager.tree.get(host.parent_group, {}).get(host.child_group)
    matches = [entry for entry in group.hosts if entry.alias == host.alias] if group else []
    if len(matches) != 1:
        raise DestinationError("A selected Host was removed or replaced. Select the Hosts again.")
    return matches[0]


def _check_sources(manager: InventoryBackend, sources: Sequence[MoveSource],
                   read_only: Callable[[HostEntry], bool]) -> None:
    checked: set[tuple[str, str]] = set()
    for source in sources:
        location = source.location
        key = location.parent, location.child
        if key not in checked:
            error = validate_destination(manager, location)
            if error:
                raise DestinationError(error)
            checked.add(key)
        current = _current(manager, source)
        if current != source.host:
            raise DestinationError("A selected Host changed. Select the Hosts again.")
        permissions = current.metadata.get("permissions", {})
        if read_only(current) or (isinstance(permissions, dict) and not permissions.get("can_edit", True)):
            raise DestinationError("Editing a selected Host is disabled by local permissions.")


def capture(manager: InventoryBackend, hosts: Sequence[HostEntry],
            read_only: Callable[[HostEntry], bool]) -> MovePlan:
    """Pin original displayed identities before opening a nested modal loop."""
    detached = deepcopy(tuple(hosts))
    if not detached:
        raise DestinationError("Select Hosts to move.")
    sources: list[MoveSource] = []
    locations: dict[tuple[str, str], Destination] = {}
    seen: dict[tuple[str, str, str], HostEntry] = {}
    try:
        for host in detached:
            key = _key(host)
            if key in seen:
                if seen[key] != host:
                    raise DestinationError("The selected Hosts changed. Select them again.")
                continue
            seen[key] = host
            path = host.parent_group, host.child_group
            if path not in locations:
                locations[path] = ref_for(manager, *path)
            sources.append(MoveSource(host, locations[path]))
        _check_sources(manager, sources, read_only)
    except (InventoryError, sqlite3.Error, OSError) as exc:
        raise DestinationError("The selected Hosts are unavailable. Select them again.") from exc
    return MovePlan(tuple(sources))


def submit(manager: InventoryBackend, plan: MovePlan, destination: Optional[Destination],
           read_only: Callable[[HostEntry], bool]) -> tuple[bool, str]:
    """No path-only fallback: validate the captured destination and every source."""
    try:
        if destination is None:
            raise DestinationError("Choose the destination again before moving Hosts.")
        error = plan.destination_error(destination) or validate_destination(manager, destination)
        if error:
            raise DestinationError(error)
        _check_sources(manager, plan.sources, read_only)
    except DestinationError as exc:
        return False, _(str(exc))
    except (InventoryError, sqlite3.Error, OSError):
        return False, _("The inventory is unavailable. Select the Hosts and destination again.")
    return manager.move_hosts([_key(source.host) for source in plan.sources], destination.parent,
                              destination.child, create_child=destination.create_child)


def run(actions: HostActions, hosts: Sequence[HostEntry], *, bulk: bool) -> None:
    """Open the existing picker, then retain existing metadata service boundaries."""
    win = actions.win
    try:
        plan = capture(win.manager, hosts, win.creds.host_is_read_only)
    except DestinationError as exc:
        actions.log_event(_(str(exc)), False)
        return
    host = plan.sources[0].host
    title = _("Move Selected Hosts") if bulk else _("Move Host “{alias}”").format(alias=host.alias)
    selection = actions.pick_group(
        title, allow_new_child=True, accept_label=_("_Move"), operation_context=plan,
        initial_parent=None if bulk else host.parent_group, initial_child=None if bulk else host.child_group)
    if selection is None or getattr(win, "closing", False):
        return
    destination = getattr(actions, "_picked_destination", None)
    if not isinstance(destination, Destination) or destination.legacy != selection:
        actions.log_event(_("Choose the destination again before moving Hosts."), False)
        return
    ok, message = submit(win.manager, plan, destination, win.creds.host_is_read_only)
    if not ok:
        actions.log_event(message, False)
        return
    credentials_ok = True
    for source in plan.sources:
        moved = source.host
        if (moved.parent_group, moved.child_group) == (destination.parent, destination.child):
            continue
        old_key = win.creds.credential_key(moved)
        new_key = moved.id or f"{destination.parent}::{destination.child}::{moved.alias}"
        if new_key != old_key:
            if win.creds.rebind_credential(old_key, new_key) is False:
                credentials_ok = False
            win.favorites.rename_host(old_key, new_key)
        win.colors.move_host(_key(moved), (destination.parent, destination.child, moved.alias))
    actions.log_event(message, True)
    if not credentials_ok:
        actions.log_event(_("Hosts moved, but some credential bindings could not be updated. "
                            "Review credentials before connecting."), False)
    win.tree.rebuild(refresh=True)
    if not bulk:
        win.tree.select_host(destination.parent, destination.child, host.alias)
