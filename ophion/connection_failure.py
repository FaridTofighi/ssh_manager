"""Immutable presentation of an established connection failure; no lifecycle registry.

Authentication classification remains auth_flow's responsibility. Raw terminal or
exception text is used only to select a known category, never retained/displayed.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import re
import signal

from .auth_flow import AuthOutcome, classify_exit
from .i18n import _
from .ssh_command import has_proxy_route, manual_jump
from .text_utils import strip_ansi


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


def manual_native_route(tab) -> bool:
    """Use the resolved attempt mode, or the original -J for ordinary native spawns."""
    if not getattr(tab, '_interactive_ssh_route', False):
        return False
    manual = getattr(tab, '_resolved_manual_jump', None)
    if isinstance(manual, bool):
        return manual
    host = getattr(tab, 'host', None) or getattr(tab, '_host', None)
    return host is not None and manual_jump(host) is not None


def destination_timeout(value: object) -> str | None:
    """Only a positive numeric OpenSSH ConnectTimeout can enter Manual route details."""
    if type(value) not in (int, float) or not 0 < value <= 2**31 - 1:
        return None
    return f'{value} s'


def _signal_description(number: int) -> str:
    try:
        label = f'{number} ({signal.Signals(number).name})'
    except ValueError:
        label = str(number)  # A kernel signal without a Python enum name.
    return _('The local SSH process was terminated by signal {signal}.').format(signal=label)


def manual_signal_failure(number: int, *, authenticated: bool) -> Failure:
    reason = _signal_description(number)
    stage = _('Stage: after SSH login') if authenticated else _('Stage: before SSH login was confirmed')
    details = '\n'.join((_('Outcome: signal'), stage, reason, _('SSH exit status: unavailable')))
    return Failure('signal', _('SSH process terminated'), reason, _('Reconnect to start a new SSH session.'), details)


def manual_route_failure(output: str, exit_code: int, *, signal_number: int | None = None) -> Failure:
    """Reduce a bounded pre-login tail to fixed diagnostics. No captured field is displayed."""
    tail = strip_ansi(output[-4096:])
    lines = [line.strip() for line in tail.splitlines()]
    # This process is native ssh. sshpass-specific exit codes are not
    # evidence of a password or host-key failure on this path.
    outcome = classify_exit(-1, tail)
    tcp = re.compile(r'ssh: connect to host \S+ port [0-9]+: (.+)', re.I)
    forward = re.compile(r'channel [0-9]+: open failed: connect failed: (.+)', re.I)
    reasons = {match[1].lower() for line in lines if (match := tcp.fullmatch(line))}
    forward_reasons = {match[1].lower() for line in lines if (match := forward.fullmatch(line))}
    reasons.update(forward_reasons)
    title = None

    if outcome in (AuthOutcome.HOSTKEY, AuthOutcome.HOSTKEY_UNKNOWN) or tail == 'Host key changed':
        evidence = 'Host key verification failed'
        detail = _('OpenSSH reported a host key verification failure.')
    elif 'connection refused' in forward_reasons:
        evidence = 'Connection refused'
        detail = _('An SSH forwarding channel could not open its requested TCP connection: connection refused.')
    elif 'connection refused' in reasons:
        evidence = 'Connection refused'
        detail = _('An SSH client on the route reported that its TCP connection was refused.')
    elif reasons & {'connection timed out', 'operation timed out'}:
        evidence = 'Connection timed out'
        detail = _('An SSH client on the route reported that its TCP connection timed out.')
    elif reasons & {'no route to host', 'network is unreachable'}:
        evidence = 'Network unreachable'
        detail = _('An SSH client on the route reported that the requested network endpoint was unreachable.')
    elif any(re.fullmatch(r'ssh: Could not resolve hostname \S+: .+', line, re.I) for line in lines):
        evidence = 'DNS failure'
        detail = _('OpenSSH reported a name resolution failure on the route.')
    elif outcome in (AuthOutcome.AUTH_FAILED, AuthOutcome.NO_PASSWORD_METHOD):
        evidence = 'Authentication failed'
        detail = _('OpenSSH reported an authentication failure on the route.')
    elif any(re.fullmatch(r'channel [0-9]+: open failed: administratively prohibited:.*', line, re.I)
             for line in lines):
        evidence = 'Proxy forwarding denied'
        title = _('SSH forwarding denied')
        detail = _('An SSH server on the route denied the TCP forwarding request.')
    elif forward_reasons or 'stdio forwarding failed' in lines:
        evidence = 'Proxy forwarding failed'
        title = _('SSH forwarding failed')
        detail = _('OpenSSH could not establish the forwarding channel for the route.')
    elif any(line.lower() in {'kex_exchange_identification: connection closed by remote host',
                              'kex_exchange_identification: read: connection reset by peer'} for line in lines):
        evidence = 'Proxy connection closed'
        detail = _('The SSH stream closed during key exchange.')
    elif any(re.fullmatch(r'Connection (?:closed|reset) by \S+ port [0-9]+', line, re.I) for line in lines):
        evidence = 'Proxy connection closed'
        detail = _('OpenSSH reported that the connection closed before login. The underlying cause is unknown.')
    else:
        evidence = ''
        detail = _('No recognized OpenSSH cause was available.')

    if signal_number is not None and not evidence:
        return manual_signal_failure(signal_number, authenticated=False)
    failure = classify(evidence, route=True, exit_code=exit_code if exit_code >= 0 else None)
    details = [failure.details]
    if exit_code < 0:
        details.append(_('SSH exit status: unavailable'))
    details.append(_('Stage: before SSH login was confirmed'))
    if signal_number is not None:
        details.append(_signal_description(signal_number))

    description = failure.description if failure.kind == 'trust' else detail
    guidance = failure.guidance
    if evidence.startswith('Proxy forwarding'):
        guidance = _('Check TCP forwarding permissions on the jump hosts and connectivity to the next endpoint.')
    details.extend((detail, _('Affected hop: unknown')))
    return replace(failure, title=title or failure.title, description=description, guidance=guidance,
                   details='\n'.join(details))
