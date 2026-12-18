"""Shared connection preparation and initial manual-password handoff."""
from __future__ import annotations

from functools import partial

from ...ssh_command import manual_jump
from . import linked_session
from .temporary_connection import (
    connection_provider, first_paramiko_password as first_paramiko_password, is_temporary, prepare_identity,
)


def prepare(controller, host):
    credentials = controller.win.creds
    if is_temporary(host):
        resolved = prepare_identity(credentials, host)
        provider = linked_session.bind(controller, host, connection_provider(credentials, host))
        provider.native_trust = True
        if manual_jump(host):
            provider.deferred_linked_start = True
        return resolved, provider
    provider = linked_session.bind(controller, host, partial(credentials.resolve_password, host))
    provider.native_trust = True
    if manual_jump(host) or linked_session.needs_manual(host, provider):
        provider.deferred_linked_start = True
    return credentials.host_with_resolved_identity(host), provider


def requires_native(provider):
    """Install the page and failure presenter before starting this routed OpenSSH session."""
    return getattr(provider, "deferred_linked_start", False) is True


def open_native(controller, resolved, profile, provider):
    """Install the error presenter before reporting an invalid or missing route."""
    from . import connection_errors

    deferred = requires_native(provider) or getattr(provider, "native_trust", False) is True
    tab = controller.win.terminal_tabs.new_terminal(resolved, autostart=not deferred, profile=profile,
                                                    password_provider=provider, password_service=controller.win.creds)
    seed_manual(controller, tab, resolved)
    controller.bind_tab_status(tab, resolved)
    connection_errors.install(controller, tab)
    if deferred:
        tab._paramiko_mode = False
        tab._begin_connect()
    return tab


def seed_manual(controller, tab, host) -> None:
    """Populate only a newly constructed session's existing transient auth state."""
    submission = getattr(controller, "_quick_connect_submission", None)
    if submission is None or not is_temporary(host):
        return
    original, request = submission
    if original.temporary_identity != host.temporary_identity or request.auth_source != "manual":
        return
    if request.password:
        attribute = "_session_password" if getattr(tab, "is_terminal", False) else "_typed_password"
        setattr(tab, attribute, request.password)
