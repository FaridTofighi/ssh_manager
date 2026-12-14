"""Checked manual synchronization uses synthetic encrypted stores, never GTK."""

import errno
import multiprocessing
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import fields
from pathlib import Path
from threading import Barrier
from unittest import mock

import pytest

from ophion import credential_sync as sync
from ophion.credentials import CredentialStore
from ophion.keybox import Keybox
from ophion.secure_store import EncryptedFileKeyring, InMemoryKeyring, SecureStore


@pytest.fixture
def saved(tmp_path):
    box = Keybox.create("synthetic master", tmp_path / "keybox.json", scrypt_n=2 ** 15)
    secure = SecureStore.for_keybox(box, tmp_path / "passwords.json")
    store = CredentialStore(secure, tmp_path / "credentials.json")
    credential = store.add("Shared testing", "tester", "synthetic original")
    store.bind_many({"host-one": credential.id, "host-two": credential.id})
    yield store, credential, box
    box.forget()


def _reopen(store, box):
    return CredentialStore(SecureStore.for_keybox(box, store._secure_store.backend.path), store._path)


def test_capture_guards_resolved_secret_without_retaining_plaintext(saved):
    store, credential, _ = saved
    snapshot = sync.capture(store, credential.id, expected_password="synthetic original")
    assert snapshot is not None
    assert (snapshot.credential_id, snapshot.name, snapshot.username) == (
        credential.id, credential.name, credential.username,
    )
    assert sync.unchanged(store, snapshot)
    assert sync.capture(store, credential.id, expected_password="wrong attempt") is None
    assert sync.capture(store, "missing") is None
    assert "synthetic original" not in repr(snapshot)
    assert credential.name not in repr(snapshot)
    assert all(getattr(snapshot, item.name) != "synthetic original" for item in fields(snapshot))
    another = sync.capture(store, credential.id)
    assert snapshot._key != another._key
    assert snapshot._password_tag != another._password_tag


@pytest.mark.parametrize("private", [False, True])
def test_password_only_update_preserves_identity_metadata_bindings_and_encryption(saved, private):
    store, credential, box = saved
    if private:
        credential.private, credential.based_on = True, "original-shared-id"
        store._save()
    snapshot = sync.capture(store, credential.id)
    metadata_before = store._path.read_bytes()
    registry_stat = store._path.stat()
    before = dict(vars(credential))
    provider = store._secure_store.backend
    sync.apply(store, snapshot, "synthetic replacement")
    assert store._secure_store.backend is provider
    assert store._path.read_bytes() == metadata_before
    assert store._path.stat() == registry_stat
    assert vars(credential) == before
    assert store._bindings == {"host-one": credential.id, "host-two": credential.id}
    fresh = _reopen(store, box)
    assert fresh.get_password(credential.id) == "synthetic replacement"
    assert fresh.binding_for_host("host-two") == credential.id
    assert not sync.unchanged(store, snapshot)
    with pytest.raises(sync.CredentialConflictError):
        sync.apply(store, snapshot, "another replacement")
    for path in store._path.parent.iterdir():
        if path.is_file():
            assert b"synthetic original" not in path.read_bytes()
            assert b"synthetic replacement" not in path.read_bytes()
    assert os.stat(provider.path).st_mode & 0o777 == 0o600


@pytest.mark.parametrize("change", ["password", "delete", "name", "username", "binding", "disk-delete",
                                    "rewrite-identical", "secure", "backend", "keybox", "key", "service"])
def test_changes_since_capture_fail_closed(saved, change):
    store, credential, box = saved
    snapshot = sync.capture(store, credential.id)
    backend = store._secure_store.backend
    if change == "password":
        _reopen(store, box).set_password(credential.id, "newer external value")
    elif change == "delete":
        store.delete(credential.id)
    elif change == "name":
        credential.name = "renamed without saving yet"
    elif change == "username":
        store.update(credential.id, credential.name, "different-user")
    elif change == "binding":
        store.bind_host("host-three", credential.id)
    elif change == "disk-delete":
        _reopen(store, box).delete(credential.id)
    elif change == "rewrite-identical":
        temporary = store._path.with_suffix(".replacement")
        temporary.write_bytes(store._path.read_bytes())
        temporary.replace(store._path)
    elif change == "secure":
        store._secure_store = SecureStore(backend)
    elif change == "backend":
        store._secure_store.backend = EncryptedFileKeyring(box, backend.path)
    elif change == "keybox":
        backend._keybox_id = "different-keybox"
    elif change == "key":
        backend._key = b"x" * 32
    elif change == "service":
        store._secure_store.service_name = "different-namespace"
    assert not sync.unchanged(store, snapshot)
    before = backend.path.read_bytes()
    with pytest.raises(sync.CredentialConflictError):
        sync.apply(store, snapshot, "must not write")
    assert backend.path.read_bytes() == before


def test_snapshot_cannot_be_applied_to_different_store_even_same_provider(saved):
    store, credential, _ = saved
    snapshot = sync.capture(store, credential.id)
    other = CredentialStore(store._secure_store, store._path)
    assert not sync.unchanged(other, snapshot)
    with pytest.raises(sync.CredentialConflictError):
        sync.apply(other, snapshot, "must not write")
    assert store.get_password(credential.id) == "synthetic original"


def test_stale_in_memory_registry_is_not_captured(saved):
    store, credential, box = saved
    _reopen(store, box).update(credential.id, "new name", "new user")
    assert sync.capture(store, credential.id) is None


def test_capture_rechecks_registry_after_reading_current_password(saved):
    store, credential, box = saved
    backend = store._secure_store.backend
    reload = backend._reload

    def interleave(*args, **kwargs):
        reload(*args, **kwargs)
        _reopen(store, box).update(credential.id, "new metadata", credential.username)

    with mock.patch.object(backend, "_reload", side_effect=interleave):
        assert sync.capture(store, credential.id, expected_password="synthetic original") is None


def test_capture_rechecks_provider_after_reading_current_password(saved):
    store, credential, box = saved
    backend = store._secure_store.backend
    reload = backend._reload

    def interleave(*args, **kwargs):
        reload(*args, **kwargs)
        store._secure_store = _reopen(store, box)._secure_store

    with mock.patch.object(backend, "_reload", side_effect=interleave):
        assert sync.capture(store, credential.id) is None


def test_registry_aba_content_restore_is_still_a_conflict(saved):
    store, credential, box = saved
    snapshot = sync.capture(store, credential.id)
    original = store._path.read_bytes()
    _reopen(store, box).update(credential.id, "intermediate", "intermediate")
    store._path.write_bytes(original)
    assert not sync.unchanged(store, snapshot)
    with pytest.raises(sync.CredentialConflictError):
        sync.apply(store, snapshot, "must not write")
    assert store.get_password(credential.id) == "synthetic original"


def test_removed_secret_file_is_not_recreated_from_snapshot(saved):
    store, credential, _ = saved
    snapshot = sync.capture(store, credential.id)
    backend = store._secure_store.backend
    backend.path.unlink()
    assert not sync.unchanged(store, snapshot)
    with pytest.raises(sync.CredentialConflictError):
        sync.apply(store, snapshot, "must not write")
    assert not backend.path.exists()


def test_same_name_and_username_do_not_select_another_credential(saved):
    store, credential, _ = saved
    another = store.add(credential.name, credential.username, "another credential secret")
    snapshot = sync.capture(store, credential.id)
    sync.apply(store, snapshot, "synthetic replacement")
    assert store.get_password(credential.id) == "synthetic replacement"
    assert store.get_password(another.id) == "another credential secret"


def test_missing_secret_and_unsupported_provider_fail_closed(saved, tmp_path):
    store, credential, _ = saved
    store.delete_password(credential.id)
    assert sync.capture(store, credential.id) is None
    unsupported = CredentialStore(SecureStore(InMemoryKeyring()), tmp_path / "memory.json")
    item = unsupported.add("test", "test", "synthetic")
    assert sync.capture(unsupported, item.id) is None


def test_locked_corrupt_store_is_never_overwritten(saved):
    store, credential, _ = saved
    snapshot = sync.capture(store, credential.id)
    path = store._secure_store.backend.path
    path.write_bytes(b"damaged encrypted file")
    assert sync.capture(store, credential.id) is None
    assert not sync.unchanged(store, snapshot)
    with pytest.raises(sync.CredentialStorageError):
        sync.apply(store, snapshot, "must not write")
    assert path.read_bytes() == b"damaged encrypted file"


@pytest.mark.parametrize("lock_error", [errno.ENOSYS, errno.ENOTSUP, errno.EIO])
def test_lock_acquisition_failure_prevents_update(saved, lock_error):
    store, credential, _ = saved
    snapshot = sync.capture(store, credential.id)
    before = store._secure_store.backend.path.read_bytes()
    with mock.patch("fcntl.flock", side_effect=OSError(lock_error, "synthetic sensitive provider failure")):
        with pytest.raises(sync.CredentialStorageError) as caught:
            sync.apply(store, snapshot, "must not write")
    assert "synthetic sensitive" not in str(caught.value)
    assert caught.value.__context__ is None
    assert caught.value.__cause__ is None
    assert store._secure_store.backend.path.read_bytes() == before


def test_failed_persistence_does_not_report_success_or_retain_provider_exception(saved):
    store, credential, _ = saved
    snapshot = sync.capture(store, credential.id)
    before = store._secure_store.backend.path.read_bytes()
    with mock.patch("ophion.keybox.write_private_atomic", side_effect=OSError("synthetic-secret-in-error")):
        with pytest.raises(sync.CredentialStorageError) as caught:
            sync.apply(store, snapshot, "synthetic replacement")
    assert "synthetic-secret-in-error" not in str(caught.value)
    assert caught.value.__context__ is None and caught.value.__cause__ is None
    assert not sync.unchanged(store, snapshot)
    assert store._secure_store.backend.path.read_bytes() == before
    assert store.get_password(credential.id) == "synthetic original"


def test_uncertain_post_write_failure_retires_snapshot(saved):
    from ophion.keybox import write_private_atomic

    store, credential, _ = saved
    snapshot = sync.capture(store, credential.id)

    def uncertain(*args, **kwargs):
        write_private_atomic(*args, **kwargs)
        raise OSError("post-commit storage failure")

    with mock.patch("ophion.keybox.write_private_atomic", side_effect=uncertain):
        with pytest.raises(sync.CredentialStorageError, match="verify saved storage"):
            sync.apply(store, snapshot, "synthetic replacement")
    assert not sync.unchanged(store, snapshot)
    assert store.get_password(credential.id) == "synthetic replacement"


@pytest.mark.parametrize("change", ["secret", "metadata", "provider"])
def test_guard_is_rechecked_inside_atomic_change_not_only_before_it(saved, change):
    store, credential, box = saved
    snapshot = sync.capture(store, credential.id)
    backend = store._secure_store.backend
    original = backend._change

    def interleave(callback):
        other = _reopen(store, box)
        if change == "secret":
            other.set_password(credential.id, "concurrent winner")
        elif change == "metadata":
            other.update(credential.id, "concurrent rename", credential.username)
        else:
            store._secure_store = other._secure_store
        original(callback)

    with mock.patch.object(backend, "_change", side_effect=interleave):
        with pytest.raises(sync.CredentialConflictError):
            sync.apply(store, snapshot, "must not overwrite")
    assert _reopen(store, box).get_password(credential.id) == (
        "concurrent winner" if change == "secret" else "synthetic original"
    )


def test_unrelated_secret_write_is_preserved(saved):
    store, credential, box = saved
    snapshot = sync.capture(store, credential.id)
    other = _reopen(store, box)
    other._secure_store.set("synthetic-host", 22, "another-user", "another-secret")
    assert sync.unchanged(store, snapshot)
    sync.apply(store, snapshot, "synthetic replacement")
    fresh = _reopen(store, box)
    assert fresh._secure_store.get("synthetic-host", 22, "another-user") == "another-secret"
    assert fresh.get_password(credential.id) == "synthetic replacement"


def test_two_threaded_operations_on_same_snapshot_are_single_use_even_same_password(saved):
    store, credential, _ = saved
    snapshot = sync.capture(store, credential.id)
    barrier = Barrier(2)

    def update():
        barrier.wait(timeout=5)
        try:
            sync.apply(store, snapshot, "synthetic original")
            return "updated"
        except sync.CredentialConflictError:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: update(), range(2)))
    assert sorted(results) == ["conflict", "updated"]


def _process_update(directory, credential_id, value, barrier, results):
    try:
        root = Path(directory)
        box = Keybox.load(root / "keybox.json")
        assert box.unlock("synthetic master")
        store = CredentialStore(SecureStore.for_keybox(box, root / "passwords.json"), root / "credentials.json")
        snapshot = sync.capture(store, credential_id)
        assert snapshot is not None
        barrier.wait(timeout=10)
        try:
            sync.apply(store, snapshot, value)
        except sync.CredentialConflictError:
            results.put(("conflict", value))
        else:
            results.put(("updated", value))
        box.forget()
    except Exception:
        results.put(("worker failed", ""))
        raise


def test_two_processes_compare_under_lock_and_only_one_wins(saved):
    store, credential, box = saved
    context = multiprocessing.get_context("spawn")
    barrier, results = context.Barrier(2), context.Queue()
    children = [context.Process(target=_process_update, args=(
        str(store._path.parent), credential.id, f"synthetic winner {index}", barrier, results,
    )) for index in range(2)]
    try:
        for child in children:
            child.start()
        observed = [results.get(timeout=20) for _ in children]
        for child in children:
            child.join(timeout=10)
            assert child.exitcode == 0
        assert sorted(status for status, _ in observed) == ["conflict", "updated"]
        winner = next(value for status, value in observed if status == "updated")
        assert _reopen(store, box).get_password(credential.id) == winner
    finally:
        for child in children:
            if child.is_alive():
                child.terminate()
                child.join(timeout=5)
        results.close()
        results.join_thread()
