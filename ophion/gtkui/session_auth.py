"""Shared saved-reference checks for nonterminal session authentication."""
from __future__ import annotations

import logging

from ..auth_flow import NO_PASSWORD
from ..linked_route_guard import Origin, RouteError, require_supported
from .i18n import _

LOGGER = logging.getLogger(__name__)


def validate_reference(tab, fail) -> bool:
    try:
        bind_operation(tab)
        require_operation(tab)
    except ValueError as error:
        fail(str(error))
        return False
    validate = getattr(tab._password_provider, "validate", None)
    if validate is not None:
        try:
            validate()
        except ValueError:
            fail(_("The selected credential changed or is unavailable. Open Quick Connect again."))
            return False
    return True


def bind_operation(tab, window=None) -> None:
    """Owner-thread binding before startup; never replace an existing origin."""
    if hasattr(tab, '_route_origin'):
        return
    if window is None:
        window = tab._window() if callable(getattr(tab, '_window', None)) else None
    sessions = getattr(window, 'sessions', None)
    tab._route_origin = Origin(tab._host, getattr(window, 'manager', None),
                               lambda: getattr(window, 'manager', None))
    tab._route_passphrase_provider = getattr(sessions, 'saved_key_passphrase', None)


def require_operation(tab) -> None:
    """Worker-safe check: no GTK access, selected workspace or cached tree lookup."""
    require_supported(tab._host)
    origin = getattr(tab, '_route_origin', None)
    if origin is not None:
        origin.require(tab._host)
    elif getattr(tab._host, 'id', None):
        raise RouteError(_('The originating Inventory was not bound. Reopen the connection.'))


def file_passphrase(tab) -> str:
    provider = getattr(tab, '_route_passphrase_provider', None)
    return provider(tab._host) if provider is not None else ''


def resolve(tab, fail) -> bool:
    """Saved temporary references cannot fall back to a cached or unrelated secret."""
    referenced = callable(getattr(tab._password_provider, "validate", None))
    if referenced:
        tab._typed_password = None
    try:
        tab._resolution = tab._password_provider() if tab._password_provider else NO_PASSWORD
    except Exception as exc:
        LOGGER.warning("Password resolution failed (%s)", type(exc).__name__)
        tab._resolution = NO_PASSWORD
        if referenced:
            fail(_("The selected credential is locked or unavailable. Review it in Manage credentials."))
            return False
    return True


def rdp_password(tab, typed, origin):
    """Preserve RDP's configured prompt behavior and shared reference resolution."""
    if typed is not None:
        return typed, origin
    if tab.settings.prompt_for_credentials and not tab._typed_password:
        tab._ask_password()
        return None
    if not resolve(tab, lambda text: tab._fail(text, "credential")):
        return None
    password = tab._typed_password or tab._resolution.password
    if not password:
        tab._ask_password()
        return None
    return password, "session" if tab._typed_password else tab._resolution.source
