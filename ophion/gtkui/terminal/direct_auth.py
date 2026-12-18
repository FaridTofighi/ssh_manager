"""Preserve direct-terminal authentication hooks on a single verified SSH process."""
from __future__ import annotations

import os
from pathlib import Path

from ...auth_flow import PasswordResolution
from ...secure_store import SecureStoreError
from . import password_sync


def legacy_password(credentials, host, endpoint):
    address = credentials.host_connection_params(host)
    if address != endpoint:
        return None
    secure = credentials.secure_store
    backend, service = secure.backend, secure.service_name
    try:
        secret = secure.get(*endpoint)
    except SecureStoreError:
        return None
    if credentials.secure_store is secure and secure.backend is backend and secure.service_name == service:
        return secret
    return None


def record(tab, secret, source, binding):
    tab._password_source = source
    tab._resolution = PasswordResolution(None, source, binding)
    password_sync.capture(tab, secret)
    prompted = source in ("prompt", "retry")
    if prompted:
        tab._attempt_password = secret
    tab._flow.attempt(source, secret if prompted else None, resolved=True)


def enable_key_passphrase(channel, tab, host, check):
    provider = getattr(tab, "passphrase_provider", None)
    identity = host.option("identityfile")
    if not provider or not identity:
        return
    path = Path(os.path.expanduser(identity))
    # Token expansion and relative filenames are context-dependent. Leave
    # those to OpenSSH's normal manual key-unlock interaction.
    if not path.is_absolute() or any(c in str(path) for c in "%$\n\r\x00'"):
        return
    try:
        expected = path.resolve()
    except (OSError, RuntimeError):
        return

    def read():
        check()
        if tab.passphrase_provider is not provider or path.resolve() != expected:
            return None
        secret = provider(expected)
        check()
        if tab.passphrase_provider is not provider or path.resolve() != expected:
            return None
        return secret

    channel.direct_passphrase = b"Enter passphrase for key '" + os.fsencode(path) + b"': ", read
