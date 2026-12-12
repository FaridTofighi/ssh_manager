"""Explicit non-secret projections for Credentials and Known Hosts presentation."""

from __future__ import annotations

from typing import Iterable, Sequence

from ..credentials import Credential
from ..i18n import _
from ..secure_store import EncryptedFileKeyring, FileKeyring, InMemoryKeyring, SecureStore


def credential_rows(credentials: Iterable[Credential], query: str = "") -> list[tuple[str, str, str]]:
    """Search only shared credential names/usernames, retaining IDs and store order."""
    needle = query.strip().casefold()
    return [(credential.id, credential.name, credential.username) for credential in credentials
            if not credential.private and (not needle or any(
                needle in value.casefold() for value in (credential.name, credential.username)))]


def provider_fields(store: SecureStore) -> tuple[tuple[str, str], ...]:
    """Describe existing provider metadata only; never test or read a password."""
    backend = store.backend
    if store.saving_disabled:
        provider, state = _("Password saving disabled"), _("Unavailable for saving")
    else:
        if isinstance(backend, EncryptedFileKeyring):
            provider = _("Encrypted password file")
        elif isinstance(backend, FileKeyring):
            provider = _("Encrypted legacy password file") if backend.encrypted else _("Legacy password file")
        elif isinstance(backend, InMemoryKeyring):
            provider = _("In-memory password store")
        else:
            provider = type(backend).__name__
        locked = getattr(backend, "locked", None)
        state = (_("Locked or unavailable") if locked is True else _("Unlocked") if locked is False
                 else _("Availability checked when used"))
    return ((_("Password provider"), provider), (_("Provider state"), state))


def known_host_fields(values: Sequence[object]) -> tuple[tuple[str, str], ...]:
    """Project the seven visible columns and existing public fingerprint tooltip."""
    labels = (_("Host"), _("Address"), _("Key type"), _("SHA256 fingerprint"),
              _("Line"), _("Marker"), _("Comment"))
    result = tuple((label, str(value)) for label, value in zip(labels, values[:7]))
    # Tooltip is explicitly composed by KnownHostsDialog from public fingerprints
    # and key bits, or malformed public known_hosts text; never a key's secret.
    return result + ((_("Fingerprint details"), str(values[10])),) if len(values) > 10 and values[10] else result
