"""Checked password replacement for an explicitly approved, saved credential.

This helper supplies no remote-success detection or user consent. Its caller owns
both decisions and the lifetime of the snapshot. Only the existing encrypted
provider supports replacement: its strict advisory lock and ``_change`` closure
make the secret comparison and write one operation. Registry guards detect
observed changes; the registry has no cross-process transaction with the secret
file, so concurrent metadata writers must not be presented as serializable.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from .credentials import CredentialStore
from .secure_store import EncryptedFileKeyring, SecureStore, SecureStoreError


class CredentialSyncError(SecureStoreError):
    """A checked replacement did not complete; messages contain no secret data."""


class CredentialConflictError(CredentialSyncError):
    """The original credential or its storage context is no longer current."""


class CredentialStorageError(CredentialSyncError):
    """Storage is unavailable or the outcome of a write is uncertain."""


@dataclass(frozen=True, repr=False, eq=False)
class Snapshot:
    """Opaque, single-use guard; contains no copy of the old account password.

    The three public fields are presentation metadata. Release the snapshot on
    dismissal/shutdown; Python does not guarantee zeroization of immutable data.
    """

    credential_id: str
    name: str
    username: str
    _store: CredentialStore = field(repr=False)
    _secure: SecureStore = field(repr=False)
    _backend: EncryptedFileKeyring = field(repr=False)
    _key: bytes = field(repr=False)
    _guards: tuple = field(repr=False)
    _password_tag: bytes = field(repr=False)
    _consumed: bool = field(default=False, repr=False)


def _tag(key: bytes, label: bytes, value: bytes) -> bytes:
    return hmac.digest(key, label + b"\0" + value, "sha256")


def _stat(path_stat: os.stat_result) -> tuple:
    return (path_stat.st_dev, path_stat.st_ino, path_stat.st_size,
            path_stat.st_mtime_ns, path_stat.st_ctime_ns)


def _registry(store: CredentialStore, credential_id: str) -> tuple:
    path = Path(store._path).absolute()
    with path.open("rb") as stream:
        before = _stat(os.fstat(stream.fileno()))
        raw = stream.read()
        after = _stat(os.fstat(stream.fileno()))
    if before != after or after != _stat(path.stat()):
        raise CredentialConflictError("Saved credential changed; start again.")
    credential = store.get(credential_id)
    if credential is None or credential.id != credential_id:
        raise CredentialConflictError("Saved credential changed; start again.")
    document = json.loads(raw)
    entries = document["credentials"]
    matches = [entry for entry in entries if entry.get("id") == credential_id]
    if matches != [store._entry(credential)] or document["bindings"] != store._bindings:
        raise CredentialConflictError("Saved credential changed; start again.")
    metadata = (credential.id, credential.name, credential.username, credential.private, credential.based_on)
    return (str(path), before, hashlib.sha256(raw).digest(), metadata,
            tuple(sorted(store._bindings.items())))


def _guards(store: CredentialStore, backend: EncryptedFileKeyring, credential_id: str, key: bytes) -> tuple:
    return (_registry(store, credential_id), store._secure_store.service_name,
            str(Path(backend.path).absolute()), backend._keybox_id,
            _tag(key, b"provider", bytes(backend._key)))


def read_bound_password(store: CredentialStore, host_id: str, credential_id: str) -> str | None:
    """Read one bound account password, with the same disk/in-memory metadata checks as sync."""
    if store.binding_for_host(host_id) != credential_id:
        raise CredentialConflictError("The saved credential binding changed.")
    try:
        before = _registry(store, credential_id)
        secure, backend = store._secure_store, store._secure_store.backend
        service = secure.service_name
        password = store.get_password(credential_id)
        if (store._secure_store is not secure or secure.backend is not backend or secure.service_name != service
                or before != _registry(store, credential_id)):
            raise CredentialConflictError("The saved credential binding changed.")
        return password
    except (ValueError, KeyError, TypeError, AttributeError, OSError):
        raise CredentialConflictError("The saved credential metadata is unavailable.") from None


def _secret_tag(backend: EncryptedFileKeyring, service: str, credential_id: str, key: bytes) -> bytes:
    backend._reload(force=True)
    if backend.locked:
        raise CredentialStorageError("Saved credential storage is unavailable.")
    password = backend._data.get((service, f"credential:{credential_id}"))
    if not isinstance(password, str):
        raise CredentialConflictError("Saved credential changed; start again.")
    return _tag(key, b"password", password.encode("utf-8"))


def capture(
    store: CredentialStore, credential_id: str, *, expected_password: str | None = None,
) -> Snapshot | None:
    """Capture only a live encrypted credential, optionally matching resolved auth.

    Missing/locked/unsupported/stale storage returns ``None``. No secret or backend
    exception is surfaced by this read-only eligibility check.
    """
    try:
        secure = store._secure_store
        backend = secure.backend
        if type(backend) is not EncryptedFileKeyring:
            return None
        with backend._lock:
            key = os.urandom(32)
            guards = _guards(store, backend, credential_id, key)
            password_tag = _secret_tag(backend, secure.service_name, credential_id, key)
            if expected_password is not None and not hmac.compare_digest(
                password_tag, _tag(key, b"password", expected_password.encode("utf-8")),
            ):
                return None
            if (secure is not store._secure_store or backend is not secure.backend
                    or guards != _guards(store, backend, credential_id, key)):
                return None
            metadata = guards[0][3]
            return Snapshot(credential_id, metadata[1], metadata[2], store, secure,
                            backend, key, guards, password_tag)
    except Exception:
        # Eligibility fails closed; provider exceptions may contain secret text.
        return None


def _validate(store: CredentialStore, snapshot: Snapshot) -> None:
    if (snapshot._consumed or store is not snapshot._store
            or store._secure_store is not snapshot._secure
            or store._secure_store.backend is not snapshot._backend
            or _guards(store, snapshot._backend, snapshot.credential_id, snapshot._key) != snapshot._guards):
        raise CredentialConflictError("Saved credential changed; start again.")


def unchanged(store: CredentialStore, snapshot: Snapshot) -> bool:
    """Whether the captured credential still matches; unavailable means false."""
    try:
        with snapshot._backend._lock:
            _validate(store, snapshot)
            current = _secret_tag(snapshot._backend, snapshot._secure.service_name,
                                  snapshot.credential_id, snapshot._key)
            _validate(store, snapshot)
            return hmac.compare_digest(current, snapshot._password_tag)
    except Exception:
        # This is a guard, not a successful storage operation or a retry policy.
        return False


def apply(store: CredentialStore, snapshot: Snapshot, password: str) -> None:
    """Replace only the original password after explicit consent; never retry.

    A write error can have an uncertain outcome. The snapshot is retired after
    an attempted write, including errors; inspect storage afresh before retrying.
    No original provider exception (which may contain secrets) is propagated.
    """
    failure: CredentialSyncError | None = None
    try:
        if not isinstance(password, str):
            raise CredentialStorageError("A password value is required.")
        backend = snapshot._backend
        with backend._lock:
            _validate(store, snapshot)

            def replace(data: dict) -> None:
                _validate(store, snapshot)
                entry = (snapshot._secure.service_name, f"credential:{snapshot.credential_id}")
                current = data.get(entry)
                if not isinstance(current, str) or not hmac.compare_digest(
                    _tag(snapshot._key, b"password", current.encode("utf-8")), snapshot._password_tag,
                ):
                    raise CredentialConflictError("Saved credential changed; start again.")
                data[entry] = password

            try:
                backend._change(replace)
            finally:
                object.__setattr__(snapshot, "_consumed", True)
    except CredentialConflictError:
        failure = CredentialConflictError("Saved credential changed; start again.")
    except Exception:
        failure = CredentialStorageError("Credential update failed; verify saved storage before retrying.")
    if failure is not None:
        # Raise outside the handler so no secret-bearing provider exception is
        # retained as __context__ or __cause__ on the public exception.
        raise failure
