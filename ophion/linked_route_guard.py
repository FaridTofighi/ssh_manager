"""Fail closed at consumers that cannot execute native linked Inventory routes."""
from __future__ import annotations

from collections.abc import Mapping
from sqlite3 import Error as DatabaseError

from .i18n import _
from .inventory.linked_routes import FIELD, GUARD, RouteError
from .inventory.store import InventoryError


def unsupported(host) -> bool:
    """Presence, not validity/truthiness, protects corrupt or incomplete metadata."""
    metadata = getattr(host, 'metadata', {})
    options = getattr(host, 'options', {})
    return (isinstance(metadata, Mapping) and FIELD in metadata) or guarded_options(options)


def guarded_options(options) -> bool:
    return isinstance(options, Mapping) and (FIELD in options or any(
        str(key).strip().lower() in ('proxycommand', 'proxy_command') and value == GUARD
        for key, value in options.items()
    ))


def message() -> str:
    return _('Linked Inventory SSH routes are supported only in the native interactive SSH terminal. '
             'This operation was stopped before connecting.')


def require_supported(host) -> None:
    if unsupported(host):
        raise RouteError(message())


def require_current(host, lookup=None, manager=None):
    """Check both the captured host and its current authoritative UUID row."""
    require_supported(host)
    store = getattr(manager, 'store', None)
    if store is not None:
        lookup = store.get_host
    identity = getattr(host, 'id', None)
    if identity and callable(lookup):
        current = lookup(identity)
        if current is None:
            raise RouteError(_('The Inventory host is no longer available. Reopen the connection.'))
        require_supported(current)
    return host


class Origin:
    """One session's original Store, independent of the selected workspace."""

    def __init__(self, host, manager, current_manager=None):
        self.manager = manager
        self.current_manager = current_manager
        self.store = getattr(manager, 'store', None)
        self.connection = _connection(self.store)
        self.host_id = getattr(host, 'id', None)

    def require(self, host) -> None:
        require_supported(host)
        if getattr(host, 'id', None) != self.host_id:
            raise RouteError(_('The originating Inventory host changed. Reopen the connection.'))
        if self.store is None:
            return  # Folder/manual sessions retain their captured host semantics.
        if self.current_manager is not None and self.current_manager() is not self.manager:
            raise RouteError(_('The originating Inventory workspace changed. Reopen the connection.'))
        if getattr(self.manager, 'store', None) is not self.store or _connection(self.store) is not self.connection:
            raise RouteError(_('The originating Inventory Store changed. Reopen the connection.'))
        try:
            require_current(host, self.store.get_host)
        except (InventoryError, DatabaseError):
            raise RouteError(_('The originating Inventory is unavailable. Reopen the connection.')) from None


def _connection(store):
    try:
        return store.conn if store is not None else None
    except (InventoryError, DatabaseError):
        raise RouteError(_('The originating Inventory is unavailable. Reopen the connection.')) from None
