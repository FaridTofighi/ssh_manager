"""Runtime-only ad-hoc identity and saved credential references.

No host bindings, address-based fallback, persistence, or secret cache is used.
The ordinary CredentialStore remains the only source of saved passwords.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, fields, replace
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Optional
from uuid import uuid4

from ...auth_flow import NO_PASSWORD, PasswordResolution
from ...config import HostEntry
from ...credentials import Credential
from ...secure_store import SecureStoreError

if TYPE_CHECKING:
    from .credentials_controller import CredentialController


class TemporaryConnectionUnavailable(ValueError):
    """A temporary connection's explicitly chosen credential cannot be used."""


@dataclass
class TemporaryHost(HostEntry):
    """Connection-local metadata; never a persistent inventory identity."""

    credential_reference: Optional[str] = None
    credential_username: str = ""
    credential_store_identity: int = 0
    temporary_identity: str = ""


def is_temporary(host: HostEntry) -> bool:
    return isinstance(host, TemporaryHost)


def identity_key(host: HostEntry) -> str:
    return "temporary:" + host.temporary_identity if isinstance(host, TemporaryHost) else ""


def has_saved_credential(host: HostEntry) -> bool:
    return isinstance(host, TemporaryHost) and bool(host.credential_reference)


def temporary_host(creds: CredentialController, host: HostEntry,
                   credential_id: Optional[str] = None) -> TemporaryHost:
    """Detach a request from inventory; inspect metadata only, never a secret."""

    values = {item.name: deepcopy(getattr(host, item.name)) for item in fields(HostEntry)}
    values.update(id="", parent_group="", child_group="", source_file=Path(""))
    result = TemporaryHost(**values, temporary_identity=uuid4().hex)
    if credential_id is not None:
        credential = creds.credential_store.get(credential_id)
        if not credential or credential.private or not credential.username:
            raise TemporaryConnectionUnavailable("The selected credential is no longer available.")
        result.credential_reference = credential.id
        result.credential_username = credential.username
        result.credential_store_identity = id(creds.credential_store)
        result = prepare_identity(creds, result)
    return result


def credential_for_host(creds: CredentialController, host: TemporaryHost) -> Optional[Credential]:
    """Resolve the exact shared ID, rejecting identity changes and private entries."""

    if not host.credential_reference:
        return None
    if host.protocol not in {"ssh", "sftp", "ftp", "ftps", "rdp"}:
        raise TemporaryConnectionUnavailable("The selected credential is incompatible with this protocol.")
    store = creds.credential_store
    credential = store.get(host.credential_reference)
    if (id(store) != host.credential_store_identity or credential is None
            or credential.private or credential.username != host.credential_username):
        raise TemporaryConnectionUnavailable("The selected credential changed or is unavailable. Open Quick Connect again.")
    return credential


def prepare_identity(creds: CredentialController, host: HostEntry) -> HostEntry:
    """Validate saved identity without changing the account of an existing session."""

    if not isinstance(host, TemporaryHost):
        return host
    credential = credential_for_host(creds, host)
    if credential is None:
        return host
    options = {key: value for key, value in host.options.items() if key.strip().lower() != "user"}
    options["user"] = credential.username
    return replace(host, options=options, metadata=deepcopy(host.metadata))


def resolve_password(creds: CredentialController, host: HostEntry) -> PasswordResolution:
    """Read the selected ID only. Manual requests never consult any saved secret."""

    if not isinstance(host, TemporaryHost):
        raise TypeError("Temporary credential resolution requires a temporary host.")
    credential = credential_for_host(creds, host)
    if credential is None:
        return NO_PASSWORD
    try:
        password = creds.credential_store.get_password(credential.id)
    except SecureStoreError:
        raise TemporaryConnectionUnavailable("The selected credential is locked or unavailable.") from None
    credential_for_host(creds, host)  # A nested unlock or replacement must not change identity.
    if not password:
        raise TemporaryConnectionUnavailable("The selected credential has no available password.")
    return PasswordResolution(password, "credential", credential.id)


class TemporaryPasswordProvider:
    """Deferred secure reads; contains a reference and metadata, never a password."""

    def __init__(self, creds: CredentialController, host: TemporaryHost) -> None:
        self._creds = creds
        self._store = creds.credential_store  # Keep the original store alive: IDs cannot be recycled.
        self._host = deepcopy(host)

    def validate(self) -> None:
        if self._creds.credential_store is not self._store:
            raise TemporaryConnectionUnavailable("The credential store changed. Open Quick Connect again.")
        credential_for_host(self._creds, self._host)

    def __call__(self) -> PasswordResolution:
        self.validate()
        return resolve_password(self._creds, self._host)


def connection_provider(creds: CredentialController, host: HostEntry,
                        manual_provider: Optional[Callable[[], PasswordResolution]] = None
                        ) -> Callable[[], PasswordResolution]:
    if not isinstance(host, TemporaryHost):
        return partial(creds.resolve_password, host)
    if has_saved_credential(host):
        return TemporaryPasswordProvider(creds, host)
    return manual_provider if manual_provider is not None else lambda: NO_PASSWORD


def first_paramiko_password(tab, provider):
    """Consume the new tab's submitted value once; splits retain the normal provider."""
    password = tab._session_password
    tab._session_password = None
    return PasswordResolution(password, "prompt", None) if password else provider()
