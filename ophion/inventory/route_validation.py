"""Project Store rows and validate changed routes against an authoritative snapshot."""
from __future__ import annotations

from typing import Any, Dict, Iterable, Optional

from ..config import HostEntry
from .route_fields import FIELD


def entry_options(hostname: str, port: Optional[int], user: str, rest: Dict[str, Any]) -> Dict[str, Any]:
    options: Dict[str, Any] = {}
    if hostname:
        options["hostname"] = hostname
    if user:
        options["user"] = user
    if port is not None:
        options["port"] = str(port)
    options.update(rest)
    return options


def host_entry(row):
    return HostEntry(row.alias, entry_options(row.hostname, row.port, row.user, row.options),
                     row.metadata, id=row.id, protocol=row.protocol)


def check(rows, changed: Iterable[str], unavailable=frozenset(), *, expected=None):
    """Validate the edited rows and their transitive dependents, including inherited jumps."""
    if not any(FIELD in row.metadata for row in rows.values()):
        return
    from .linked_routes import RouteError, RouteGraph

    hosts = {key: host_entry(row) for key, row in rows.items()}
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
