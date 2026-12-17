"""Shared saved-reference checks for nonterminal session authentication."""
from __future__ import annotations

import logging

from ..auth_flow import NO_PASSWORD
from ..linked_route_guard import require_current
from .i18n import _

LOGGER = logging.getLogger(__name__)


def validate_reference(tab, fail) -> bool:
    try:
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


def require_operation(tab) -> None:
    window = tab._window() if callable(getattr(tab, '_window', None)) else None
    sessions = getattr(window, 'sessions', None)
    require_current(tab._host, getattr(sessions, 'inventory_host', None), getattr(window, 'manager', None))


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
