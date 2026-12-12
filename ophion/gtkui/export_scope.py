"""GTK-free identity checks for native export across nested modal dialogs.

Only identity metadata is captured. Documents and credentials remain owned by
the established exporter; this does not lock out concurrent database writers.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import sqlite3
from typing import Optional, Sequence

from ..i18n import _
from ..inventory.store import InventoryError, InventoryStore


class ExportScopeUnavailable(LookupError):
    """The original export source or selected identities cannot be used safely."""


GroupIdentity = tuple[tuple[str, Optional[str], str], ...]
HostIdentity = tuple[str, str, GroupIdentity]


def _group_identity(store: InventoryStore, group_id: Optional[str]) -> GroupIdentity:
    chain = []
    seen = set()
    while group_id:
        if group_id in seen:
            return ()
        seen.add(group_id)
        group = store.get_group(group_id)
        if group is None:
            return ()
        chain.append((group.id, group.parent_id, group.name))
        group_id = group.parent_id
    return tuple(chain)


def _host_identity(store: InventoryStore, host_id: str) -> Optional[HostIdentity]:
    host = store.get_host(host_id) if host_id else None
    if host is None:
        return None
    chain = _group_identity(store, host.group_id)
    return (host.id, host.alias, chain) if chain else None


@dataclass(frozen=True)
class ExportSelection:
    manager: object = field(repr=False)
    store: InventoryStore = field(repr=False)
    connection: sqlite3.Connection = field(repr=False)
    group_id: Optional[str]
    group: GroupIdentity
    host_ids: tuple[str, ...]
    hosts: tuple[Optional[HostIdentity], ...]

    def validate(self, manager: object, scope: str) -> None:
        """Re-read original UUIDs, never the sidebar's possibly changed selection."""
        try:
            if (manager is not self.manager or getattr(manager, "store", None) is not self.store
                    or self.store.conn is not self.connection):
                raise ExportScopeUnavailable(_("The inventory changed. Reopen Export and choose the scope again."))
            if scope == "all":
                return
            if scope == "groups":
                if self.group and _group_identity(self.store, self.group_id) == self.group:
                    return
            elif scope == "hosts":
                if (self.host_ids and all(self.hosts)
                        and tuple(_host_identity(self.store, key) for key in self.host_ids) == self.hosts):
                    return
            raise ExportScopeUnavailable(_("The export selection is unavailable or changed. Select it again."))
        except (InventoryError, sqlite3.Error, OSError) as exc:
            raise ExportScopeUnavailable(_("The inventory is unavailable. Reopen Export and try again.")) from exc


def capture_selection(manager: object, group_id: Optional[str], host_ids: Sequence[str]) -> ExportSelection:
    """Capture candidate scopes before any dialog can change inventory ownership."""
    store = getattr(manager, "store", None)
    if store is None:
        raise ExportScopeUnavailable(_("This inventory does not support Ophion exports."))
    try:
        keys = tuple(dict.fromkeys(host_ids))
        return ExportSelection(manager, store, store.conn, group_id, _group_identity(store, group_id), keys,
                               tuple(_host_identity(store, key) for key in keys))
    except (InventoryError, sqlite3.Error, OSError) as exc:
        raise ExportScopeUnavailable(_("The inventory is unavailable. Reopen Export and try again.")) from exc
