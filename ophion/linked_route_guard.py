"""Fail closed at consumers that cannot execute native linked Inventory routes."""
from __future__ import annotations

from collections.abc import Mapping

from .i18n import _
from .inventory.linked_routes import FIELD, GUARD, RouteError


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
