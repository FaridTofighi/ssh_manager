"""Ordered, Store-local SSH route relationships over one inventory snapshot.

The metadata field holds only Store IDs. The matching ProxyCommand prevents
older SSH consumers from accidentally connecting directly. A caller fetches a
fresh snapshot before saving or connecting. A proposed destination can supply
new links without first mutating that snapshot.
"""
from __future__ import annotations

import ipaddress
import re
from collections import defaultdict
from copy import deepcopy
from typing import Iterable, Sequence

from ..config import HostEntry
from ..i18n import _
from ..protocols import kind_for, protocol_of
from ..validation import validate_hostname

from .route_fields import FIELD as FIELD, GUARD as GUARD, MAX_HOPS as MAX_HOPS

_COMMAND = {"proxycommand", "proxy_command"}
_ROUTE = _COMMAND | {"proxyjump", "proxy_jump", "jump_host"}
_ID = re.compile(r"[0-9a-f]{32}")
_USER = re.compile(r"[\w.][\w.+@\\$-]*")
_SCOPE = re.compile(r"[a-zA-Z0-9_.-]+")


class RouteError(ValueError):
    """Displayable route error. No credential, command or host-supplied text."""


def _valid_id(value: object) -> bool:
    return isinstance(value, str) and _ID.fullmatch(value) is not None


def _validate_ids(ids: Sequence[str]) -> None:
    if len(ids) > MAX_HOPS:
        raise RouteError(_("The SSH route exceeds the 16-hop limit."))
    if not all(_valid_id(value) for value in ids):
        raise RouteError(_("The SSH route contains an invalid inventory host ID."))
    if len(set(ids)) != len(ids):
        raise RouteError(_("The SSH route repeats a jump host."))


def _route_options(host: HostEntry) -> list[tuple[str, str]]:
    if not isinstance(host.options, dict) or not isinstance(host.metadata, dict):
        raise RouteError(_("Invalid inventory host options or metadata."))
    return [(key, value) for key, value in host.options.items() if str(key).strip().lower() in _ROUTE]


def _guard(key: str, value: object) -> bool:
    return key.strip().lower() in _COMMAND and value == GUARD


def _links(host: HostEntry, *, hop: bool = False) -> Sequence[str]:
    options = _route_options(host)
    if FIELD not in host.metadata:
        if any(_guard(k, v) for k, v in options):
            raise RouteError(_("The SSH route guard has no linked inventory route."))
        if hop and options:
            raise RouteError(_("A selected jump host uses an unsupported manual route."))
        return ()
    ids = host.metadata[FIELD]
    if not isinstance(ids, list) or not ids:
        raise RouteError(_("The linked SSH route must contain an ordered list of host IDs."))
    _validate_ids(ids)
    if options != [("proxycommand", GUARD)]:
        raise RouteError(_("The linked SSH route guard is missing or conflicts with a manual route."))
    return ids


def _valid_address(address: str) -> bool:
    if not address or address != address.strip():
        return False
    if ":" in address or address.startswith("["):
        if address.startswith("[") and address.endswith("]"):
            address = address[1:-1]
        literal, percent, scope = address.partition("%")
        if percent and not _SCOPE.fullmatch(scope):
            return False
        try:
            ipaddress.IPv6Address(literal)
        except ValueError:
            return False
        return True
    if re.fullmatch(r"(?:[0-9]+\.){3}[0-9]+", address):
        try:
            ipaddress.IPv4Address(address)
        except ValueError:
            return False
        return True
    return "%" not in address and validate_hostname(address, required=True) is None


def _validate_endpoint(host: HostEntry) -> None:
    kind = kind_for(host) if isinstance(host.protocol, str) else None
    if not kind or not kind.supports_jump_host or protocol_of(host) not in ("ssh", "sftp"):
        raise RouteError(_("The linked route requires an SSH-compatible host."))
    if not isinstance(host.alias, str) or not host.alias.strip() or any(ord(c) < 32 or ord(c) == 127 for c in host.alias):
        raise RouteError(_("The linked route contains an invalid host alias."))
    # Inspect raw values before HostEntry.option strips surrounding whitespace.
    for key, value in host.options.items():
        if not isinstance(key, str) or not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]*", key):
            raise RouteError(_("Invalid SSH option name in the linked route."))
        if any(ord(c) < 32 or ord(c) == 127 for c in str(value)):
            raise RouteError(_("Invalid control character in SSH options."))
    if not _valid_address(host.option("hostname", "host") or host.alias):
        raise RouteError(_("The linked route contains an invalid host address."))
    port = host.option("port")
    if port and (not re.fullmatch(r"[0-9]{1,5}", port) or not 1 <= int(port) <= 65535):
        raise RouteError(_("The linked route contains an invalid SSH port."))
    user = host.option("user")
    if user and not _USER.fullmatch(user):
        raise RouteError(_("The linked route contains an unsupported SSH username."))


def with_links(host: HostEntry, ids: Sequence[str]) -> HostEntry:
    """Stage a detached edit. Clearing drops only the reserved route fields."""
    if not isinstance(ids, (tuple, list)):
        raise RouteError(_("Select jump hosts in route order."))
    _validate_ids(ids)
    draft = deepcopy(host)
    for key, value in _route_options(draft):
        if _guard(key, value):
            del draft.options[key]
        elif ids:
            raise RouteError(_("Clear the manual route before selecting linked jump hosts."))
    if ids:
        draft.metadata[FIELD] = list(ids)
        draft.options["proxycommand"] = GUARD
    else:
        draft.metadata.pop(FIELD, None)
    return draft


class RouteGraph:
    """Non-persistent lookup indexes for a single source inventory."""

    def __init__(self, hosts: Iterable[HostEntry]):
        self._hosts: dict[str, HostEntry] = {}
        self._ambiguous: set[str] = set()
        self._dependents: dict[str, set[str]] = defaultdict(set)
        for host in hosts:
            if not _valid_id(host.id):
                continue
            if host.id in self._hosts:
                self._ambiguous.add(host.id)
            self._hosts[host.id] = host
            # Retain recognizable edges even in broken routes (including a
            # missing guard) so deletion review can still identify dependents.
            raw = host.metadata.get(FIELD) if isinstance(host.metadata, dict) else None
            candidates = raw if isinstance(raw, (list, tuple)) else (raw,)
            for target in candidates:
                if _valid_id(target):
                    self._dependents[target].add(host.id)

    def resolve(self, destination: HostEntry) -> tuple[HostEntry, ...]:
        """Expand inherited routes in declared order. Reject repeated identities."""
        return self._resolve(destination, frozenset())

    def validate_import(self, destination: HostEntry, unavailable: frozenset[str]) -> None:
        """Permit only importer-generated, genuinely absent IDs as unresolved leaves."""
        self._resolve(destination, unavailable)

    def _resolve(self, destination: HostEntry, unavailable: frozenset[str]) -> tuple[HostEntry, ...]:
        links = _links(destination)
        if not links:
            return ()
        if destination.id != "" and not _valid_id(destination.id):
            raise RouteError(_("The destination has an invalid inventory host ID."))
        if destination.id in self._ambiguous:
            raise RouteError(_("The destination inventory host ID is ambiguous."))
        _validate_endpoint(destination)
        result: list[HostEntry] = []
        visited: set[str] = set()
        active = {destination.id}

        def visit(host_id: str) -> None:
            if host_id in active:
                raise RouteError(_("The linked SSH route contains a circular dependency."))
            if host_id in visited:
                raise RouteError(_("The expanded SSH route repeats a jump host."))
            if len(visited) >= MAX_HOPS:
                raise RouteError(_("The SSH route exceeds the 16-hop limit."))
            if host_id in self._ambiguous:
                raise RouteError(_("A linked jump host has an ambiguous inventory host ID."))
            host = self._hosts.get(host_id)
            visited.add(host_id)
            if host_id in unavailable:
                if host is not None:
                    raise RouteError(_("An unavailable import reference collides with an inventory host."))
                return
            if host is None:
                raise RouteError(_("A linked jump host is missing from this inventory."))
            active.add(host_id)
            inherited = _links(host, hop=True)
            _validate_endpoint(host)
            for upstream in inherited:
                visit(upstream)
            active.remove(host_id)
            result.append(host)

        for target in links:
            visit(target)
        return tuple(result)

    def dependents(self, host_id: str) -> tuple[set[str], set[str]]:
        """Return direct and transitive-only source IDs, even for dangling links."""
        if not _valid_id(host_id):
            raise RouteError(_("Invalid inventory host ID for dependency lookup."))
        direct = set(self._dependents.get(host_id, ())) - {host_id}
        seen = {host_id, *direct}
        pending = list(direct)
        while pending:
            for dependent in self._dependents.get(pending.pop(), ()):
                if dependent not in seen:
                    seen.add(dependent)
                    pending.append(dependent)
        return direct, seen - direct - {host_id}
