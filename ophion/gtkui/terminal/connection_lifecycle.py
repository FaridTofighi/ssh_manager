"""Attempt ownership around the existing TerminalTab state and resource lifecycle."""
from __future__ import annotations

from dataclasses import replace

from gi.repository import GLib

from ...connection_failure import Failure, classify, routed
from ...i18n import _
from ..theme.tokens import Level, ConnectionStatus
from .linked_attempt import Attempt, release


def begin(tab) -> None:
    release(tab)
    tab._linked_destination = None
    tab._connection_generation = object()
    tab._connection_failure = None
    tab._preflight_generation += 1
    dialog = getattr(tab, '_connection_error_dialog', None)
    if dialog is not None:
        dialog.destroy()


def started(tab) -> None:
    # A spawned PTY is interruptible, but it is not evidence of successful SSH login.
    attempt = getattr(tab, '_linked_attempt', None)
    if isinstance(attempt, Attempt) and attempt.password_requests is not None:
        attempt.password_requests.started(tab._child_pid)
        if getattr(tab, '_connection_failure', None) is not None:
            return
    tab._set_status('Connecting…', False)
    tab._session_active = True
    tab._start_password_prompt_poll()


def failed(tab, failure: Failure, *, log_message: str | None = None) -> None:
    if getattr(tab, '_destroyed', False) or getattr(tab, '_connection_failure', None) is not None:
        return
    release(tab)
    tab._connection_failure = failure
    tab._stop_auth_sources()
    tab._set_status(failure.title, False)
    presenter = getattr(tab, '_connection_failure_presenter', None)
    if presenter is not None:
        presenter(tab, failure)
    else:
        tab._log(log_message or failure.title, Level.INFO if failure.kind == 'cancelled' else Level.ERROR)


def closed(tab, normal: bool) -> None:
    """A deferred old exit must not publish into a new attempt or replacement VTE."""
    generation = getattr(tab, '_connection_generation', None)
    token, terminal = getattr(tab, '_primary_spawn_token', None), tab._terminal

    def emit():
        if (not getattr(tab, '_destroyed', False)
                and generation is getattr(tab, '_connection_generation', None)
                and token is getattr(tab, '_primary_spawn_token', None) and tab._terminal is terminal):
            tab.emit('session-closed', tab.host.alias, normal)
        return GLib.SOURCE_REMOVE

    GLib.idle_add(emit)


def native_failure(tab, message: str, exit_code: int) -> None:
    route = routed(tab)
    failed(tab, classify(message, exit_code=exit_code, route=route))


def retry_exit(tab) -> None:
    """A terminal auth rejection must still publish its final, guarded exit."""
    if getattr(tab, "_connection_failure", None) is not None:
        closed(tab, False)


def auth_exhausted(tab, attempts: int) -> None:
    failure = classify('Authentication failed')
    failed(tab, replace(failure, title=_(
        'Authentication failed after {attempts} attempts. Use Reconnect to try again.').format(attempts=attempts)))


def bridge_closed(tab, session):
    generation = getattr(tab, '_connection_generation', None)

    def closed_current():
        if (not getattr(tab, '_destroyed', False)
                and getattr(tab, '_session_client', None) is session
                and getattr(tab, '_connection_generation', None) is generation):
            tab._on_paramiko_remote_closed()

    return closed_current


def presentation_status(tab, message: str, connected: bool, fallback):
    failure = getattr(tab, '_connection_failure', None)
    if not connected and failure is not None and message == failure.title:
        return ConnectionStatus.UNKNOWN if failure.kind == 'cancelled' else ConnectionStatus.FAILED
    return fallback(message, connected)


def statusbar_message(tab, state, message):
    attempt = getattr(tab, '_linked_attempt', None)
    if state is ConnectionStatus.CONNECTING and isinstance(attempt, Attempt) and attempt.has_bound_credential:
        if attempt.password_requests is not None:
            return attempt.auth_notice or _("Connecting… Authenticating each SSH host separately.")
        return _("Connecting… Enter any SSH passwords manually. This client or route configuration "
                 "does not support verified saved-password requests.")
    return message


def preflight_failure(tab, message: str) -> None:
    failure = classify(message)
    phase = _("Could not read the server's key; nothing was sent.")
    if failure.kind == 'unknown':
        failure = replace(failure, title=_("Connection failed"))
    failure = replace(failure, description=f'{phase} {failure.description}',
                      details=f'{phase}\n{failure.details}')
    failed(tab, failure, log_message=phase)
    closed(tab, False)


def confirm_preflight(tab, generation: int, result) -> bool:
    approved = tab.confirm_host_key(tab.host.alias, result.key_type, result.fingerprint)
    if generation != tab._preflight_generation or getattr(tab, '_destroyed', False):
        return False
    if not approved:
        failure = classify('Connection cancelled')
        reason = _('Connection cancelled; its host key was not trusted.')
        failed(tab, replace(failure, description=reason), log_message=reason)
        closed(tab, False)
    return approved
