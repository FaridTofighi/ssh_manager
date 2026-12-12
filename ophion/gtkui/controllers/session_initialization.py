"""Shared connection preparation and initial manual-password handoff."""
from __future__ import annotations

from functools import partial

from ...auth_flow import PasswordResolution
from .temporary_connection import connection_provider, is_temporary, prepare_identity


def prepare(controller, host):
    credentials = controller.win.creds
    if is_temporary(host):
        return prepare_identity(credentials, host), connection_provider(credentials, host)
    resolved, _resolution = credentials.resolve_host_credentials(host)
    return resolved, partial(credentials.resolve_password, host)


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


def first_paramiko_password(tab, provider):
    """Consume the new tab's submitted value once; splits retain the normal provider."""
    password = tab._session_password
    tab._session_password = None
    return PasswordResolution(password, "prompt", None) if password else provider()
