"""Immutable presentation of an established connection failure; no lifecycle registry.

Authentication classification remains auth_flow's responsibility. Raw terminal or
exception text is used only to select a known category, never retained/displayed.
"""
from __future__ import annotations

from dataclasses import dataclass

from .i18n import _
from .ssh_command import has_proxy_route


def routed(tab) -> bool:
    """An effective native route or explicit supported proxy option needs hop attribution."""
    host = getattr(tab, 'host', None) or tab._host
    return bool(getattr(tab, '_interactive_ssh_route', False)) or has_proxy_route(host)


def route_trust_message() -> str:
    return _('SSH host key verification failed somewhere in the configured connection route.')


@dataclass(frozen=True)
class Failure:
    kind: str
    title: str
    description: str
    guidance: str
    details: str
    retry_allowed: bool = True
    trust_scope: str = ""


def classify(message: str, *, exit_code: int | None = None, route: bool = False) -> Failure:
    """Present existing connector/auth diagnostics without exposing raw conversations."""
    text = message.lower()
    if any(word in text for word in ('host key', 'host-key', 'hostkey', 'known_hosts', 'revoked')):
        kind, title = 'trust', _('Host key verification failed')
        if 'changed' in text:
            title = _('Host key changed')
        description = _('The SSH identity could not be verified. The connection was blocked.')
        guidance = _('Review the host through the existing SSH trust-management workflow.')
    elif 'cancel' in text:
        kind, title = 'cancelled', _('Connection cancelled')
        description = _('The connection attempt was cancelled.')
        guidance = _('Start a new connection when you are ready.')
    elif 'timed out' in text or 'timeout' in text:
        kind, title = 'timeout', _('Connection timed out')
        description = _('Ophion could not establish an SSH connection within the configured timeout period.')
        guidance = _('Check network connectivity, routing or VPN, firewall rules and SSH service availability.')
    elif 'refused' in text:
        kind, title = 'refused', _('Connection refused')
        description = _('The connection was refused by the SSH endpoint.')
        guidance = _('Check the configured port and whether the remote service is listening.')
    elif any(word in text for word in ('dns', 'name or service not known', 'resolve hostname', 'name resolution')):
        kind, title = 'dns', _('Host name could not be resolved')
        description = _('The SSH host name could not be resolved.')
        guidance = _('Check the host address, DNS settings and network connectivity.')
    elif 'unreachable' in text or 'no route to host' in text:
        kind, title = 'network', _('SSH endpoint unreachable')
        description = _('The network connection could not reach an SSH endpoint.')
        guidance = _('Check network connectivity, routing or VPN and firewall rules.')
    elif 'does not accept password login' in text:
        kind, title = 'authentication', _('The server does not accept password login for this account')
        description = _('The server does not accept password login for this account')
        guidance = _('Check the configured authentication method and credentials.')
    elif any(word in text for word in ('authentication', 'permission denied', 'publickey', 'password method')):
        kind, title = 'authentication', _('Authentication failed')
        description = _('The configured SSH authentication did not succeed.')
        guidance = _('Check the configured authentication method and credentials.')
    elif 'proxy' in text:
        kind, title = 'proxy', _('SSH proxy connection failed')
        description = _('The configured SSH connection route could not be established.')
        guidance = _('Check the configured route and review the affected hop when it is known.')
    elif 'terminated unexpectedly' in text:
        kind, title = 'transport', _('SSH connection interrupted')
        description = _('The established SSH connection ended unexpectedly.')
        guidance = _('Check network connectivity and review the retained terminal output before retrying.')
    elif 'transport attachment failed' in text:
        kind, title = 'attachment', _('Failed to attach terminal session.')
        description = _('The SSH transport could not be attached to the terminal. Its resources were released.')
        guidance = _('Retry the connection or close this failed session.')
    else:
        kind, title = 'unknown', _('SSH connection failed')
        description = _('The SSH transport ended without completing the requested connection.')
        guidance = _('Review the connection settings and the retained terminal output before retrying.')
    if route and kind == 'trust':
        title = _('SSH host key verification failed')
        description = route_trust_message()
        guidance = _('Identify and verify the affected hop before changing any saved host key. '
                     'Review the native SSH diagnostic; the requested destination may not be the failing host.')
    elif route and kind != 'cancelled':
        description = _('The configured SSH connection route failed; the affected hop is not established by this diagnostic.')
        if kind == 'authentication':
            title = _('Authentication failed')
    details = _('Outcome: {kind}').format(kind=kind)
    if exit_code is not None:
        details += '\n' + _('SSH exit status: {code}').format(code=exit_code)
    return Failure(kind, title, description, guidance, details, kind not in {'trust', 'cancelled'})
