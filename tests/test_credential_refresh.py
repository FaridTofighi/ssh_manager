"""Future-authentication cache refresh never changes live connection ownership."""
from types import SimpleNamespace
from unittest.mock import Mock
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from ophion.auth_flow import PasswordFlow, PasswordResolution
from ophion.credentials import CredentialStore
from ophion.gtkui.credential_refresh import (
    CredentialRefreshError, after_update, begin_file_attempt, connected_password, file_save_allowed,
)
from ophion.gtkui.terminal.auth import TabAuth
from ophion.secure_store import InMemoryKeyring, SecureStore, SecureStoreError
from ophion.transfer.backend import CancelToken
from ophion.transfer.engine import Endpoint


def page(credential_id="selected", *, kind="terminal", protocol="ssh", **extra):
    flow = PasswordFlow("same-name")
    flow.stored = "synthetic-old"
    flow.typed = "synthetic-in-flight"
    flow.attempts = 2
    flow.offered = True
    flow.decision = object()
    result = SimpleNamespace(
        kind=kind, protocol=protocol, is_local=False,
        _resolution=PasswordResolution("synthetic-old", "credential", credential_id),
        _session_password="synthetic-old", _attempt_password="synthetic-old",
        _typed_password="synthetic-old", _connected_password="synthetic-old",
        _flow=flow, _endpoint=Endpoint("synthetic", Mock()),
        _host=SimpleNamespace(alias="same-name", username="same-user"),
        _terminal=object(), backend=object(), _connector=object(),
        _authenticated=True, _active=True, _child_pid=123, _generation=object(),
        _password_provider=None, _secondary_connection=None,
        _make_backend=Mock(side_effect=lambda password: SimpleNamespace(
            password=password, connect=Mock(), close=Mock(),
        )),
        reconnect=Mock(side_effect=AssertionError("No reconnect")),
        disconnect=Mock(side_effect=AssertionError("No disconnect")),
        connect=Mock(side_effect=AssertionError("No network")),
    )
    result.__dict__.update(extra)
    return result


def controller(*pages, bindings=None):
    store = SimpleNamespace(
        get_password=Mock(return_value="synthetic-new"),
        binding_for_host=Mock(side_effect=(bindings or {}).get),
    )
    tunnels = SimpleNamespace(_passwords={key: "synthetic-old" for key in bindings or ()}, manager=object())
    notebook = SimpleNamespace(tabs=Mock(return_value=list(pages)), broadcast_active=True)
    window = SimpleNamespace(terminal_tabs=notebook, tunnels=tunnels, macro_recording=object())
    return SimpleNamespace(win=window, credential_store=store)


def assert_untouched(before, obj, changed=()):
    assert set(before) - set(changed) == set(vars(obj)) - set(changed)
    for name, value in before.items():
        if name not in changed:
            assert vars(obj)[name] is value, name


def test_primary_and_secondary_use_independent_resolution_ids():
    matching_split, unrelated_split = page(), page("other")
    unrelated_primary = page("other", _secondary_connection=matching_split)
    matching_primary = page(_secondary_connection=unrelated_split)
    creds = controller(unrelated_primary, matching_primary)
    untouched = [(obj, vars(obj).copy()) for obj in (unrelated_primary, unrelated_split)]
    changed = [(obj, vars(obj).copy(), vars(obj._flow).copy())
               for obj in (matching_primary, matching_split)]

    after_update(creds, "selected")

    for obj, before in untouched:
        assert_untouched(before, obj)
        assert obj._flow.stored == "synthetic-old"
    for obj, before, flow_before in changed:
        assert obj._session_password is None
        assert obj._attempt_password is None
        assert obj._flow.stored is None
        assert_untouched(before, obj, ("_session_password", "_attempt_password"))
        assert_untouched(flow_before, obj._flow, ("stored",))
        obj.reconnect.assert_not_called()
        obj.disconnect.assert_not_called()
        obj.connect.assert_not_called()
    creds.credential_store.get_password.assert_not_called()
    assert creds.win.terminal_tabs.broadcast_active is True


@pytest.mark.parametrize("credential_id", [None, "", "different-id"])
def test_missing_or_other_identity_never_matches_labels_or_passwords(credential_id):
    obj = page(credential_id)
    before = vars(obj).copy()
    creds = controller(obj)
    after_update(creds, "selected")
    assert_untouched(before, obj)
    assert obj._flow.stored == "synthetic-old"
    creds.credential_store.get_password.assert_not_called()


@pytest.mark.parametrize("kind,protocol,is_local", [
    ("rdp", "rdp", False), ("session", "ssh", False),
    ("terminal", "ssh", True), ("files", "rdp", False), ("files", "unknown", False),
])
def test_unsupported_pages_and_local_terminals_unchanged(kind, protocol, is_local):
    obj = page(kind=kind, protocol=protocol, is_local=is_local)
    before = vars(obj).copy()
    creds = controller(obj)
    after_update(creds, "selected")
    assert_untouched(before, obj)
    assert obj._flow.stored == "synthetic-old"
    creds.credential_store.get_password.assert_not_called()


@pytest.mark.parametrize("protocol", ["ssh", "sftp", "ftp", "ftps"])
def test_files_keep_live_backend_and_job_endpoint_pool(protocol):
    obj, other = page(kind="files", protocol=protocol), page("other", kind="files", protocol=protocol)
    before, other_before, flow_before = vars(obj).copy(), vars(other).copy(), vars(obj._flow).copy()
    old_pool = obj._endpoint
    backend = SimpleNamespace(close=Mock(side_effect=AssertionError("No pool close")))
    old_pool._all.append(backend)
    old_pool._idle.append(backend)
    job = SimpleNamespace(endpoint=old_pool, status="running")
    creds = controller(obj, other)

    after_update(creds, "selected")

    assert obj._typed_password is None
    assert obj._flow.stored is None
    assert obj._connected_password == "synthetic-new"
    assert obj._endpoint is old_pool
    assert job.endpoint is old_pool and job.status == "running"
    assert old_pool._all == [backend] and old_pool._idle == [backend]
    backend.close.assert_not_called()
    assert_untouched(before, obj, ("_typed_password", "_connected_password", "_credential_refresh"))
    assert_untouched(flow_before, obj._flow, ("stored",))
    assert_untouched(other_before, other)
    creds.credential_store.get_password.assert_called_once_with("selected")
    for name in ("connect", "reconnect", "disconnect"):
        getattr(obj, name).assert_not_called()


def test_tunnels_check_current_bindings_and_never_touch_manager():
    creds = controller(bindings={"host-id": "selected", "parent::child::host": "selected",
                                 "other-host": "other", "unbound-host": None})
    before = vars(creds.win.tunnels).copy()
    after_update(creds, "selected")
    assert creds.win.tunnels._passwords == {"other-host": "synthetic-old", "unbound-host": "synthetic-old"}
    assert_untouched(before, creds.win.tunnels)
    assert creds.credential_store.binding_for_host.call_count == 4
    creds.credential_store.get_password.assert_not_called()


@pytest.mark.parametrize("failure", [SecureStoreError("synthetic-sensitive-error"),
                                   RuntimeError("synthetic-sensitive-error"), None])
def test_provider_failure_clears_stale_caches_and_raises_only_sanitized_status(failure, caplog, capsys):
    terminal, files = page(), page(kind="files", protocol="sftp")
    creds = controller(terminal, files, bindings={"host-id": "selected"})
    pool = files._endpoint
    creds.credential_store.get_password.side_effect = failure
    creds.credential_store.get_password.return_value = None
    with pytest.raises(CredentialRefreshError) as caught:
        after_update(creds, "selected")
    assert terminal._session_password is terminal._attempt_password is terminal._flow.stored is None
    assert files._typed_password is files._flow.stored is None
    assert files._endpoint is pool
    assert files._connected_password == ""
    assert pool._factory().password == ""
    assert creds.win.tunnels._passwords == {}
    assert str(caught.value) == "Credential saved, but some connection caches could not be refreshed."
    assert caught.value.__context__ is None and caught.value.__cause__ is None
    assert "synthetic-sensitive-error" not in repr(caught.value)
    assert not caplog.records
    captured = capsys.readouterr()
    assert captured.out == captured.err == ""


def test_blank_id_is_noop_even_for_unbound_pages():
    obj = page("")
    before = vars(obj).copy()
    creds = controller(obj)
    after_update(creds, "")
    assert_untouched(before, obj)
    creds.win.terminal_tabs.tabs.assert_not_called()


def test_absent_notebook_does_not_prevent_tunnel_invalidation():
    creds = controller(bindings={"host-id": "selected"})
    del creds.win.terminal_tabs
    after_update(creds, "selected")
    assert creds.win.tunnels._passwords == {}


def test_native_next_attempt_uses_current_authoritative_secret_without_network(tmp_path):
    path = tmp_path / "credentials.json"
    store = CredentialStore(SecureStore(InMemoryKeyring()), path=path)
    saved = store.add("same-name", "same-user", "synthetic-old")
    unrelated = store.add("same-name", "same-user", "synthetic-other")
    store.bind_many({"host-a": saved.id, "host-b": saved.id, "host-c": unrelated.id})
    registry_before = path.read_bytes()
    obj = page(saved.id)
    obj._password_provider = lambda: PasswordResolution(store.get_password(saved.id), "credential", saved.id)
    module = SimpleNamespace(shutil=SimpleNamespace(which=lambda _name: "/synthetic/sshpass"))
    auth = TabAuth(obj, module)
    obj._resolve_password = auth._resolve_password
    creds = controller(obj)
    creds.credential_store = store
    # The caller already obtained consent and performed the authoritative write.
    store.set_password(saved.id, "synthetic-new")
    after_update(creds, saved.id)

    assert auth._password_for_attempt(None, "stored") == (True, "synthetic-new")
    assert obj._resolution.credential_id == saved.id
    assert obj._flow.stored == "synthetic-new"
    assert obj._authenticated is True and obj._active is True
    assert path.read_bytes() == registry_before
    assert store.binding_for_host("host-a") == store.binding_for_host("host-b") == saved.id
    assert store.get_password(unrelated.id) == "synthetic-other"
    obj.connect.assert_not_called()
    obj.reconnect.assert_not_called()
    obj.disconnect.assert_not_called()


def file_setup():
    obj = page(kind="files", protocol="sftp")
    creds = controller(obj)
    creds.credential_store._secure_store = SimpleNamespace(backend=object())
    obj._password_provider = Mock(side_effect=lambda: PasswordResolution(
        creds.credential_store.get_password("selected"), "credential", "selected",
    ))
    return obj, creds


def test_late_callback_reloads_current_secret_and_suppresses_stale_save_offer():
    obj, creds = file_setup()
    before = vars(obj).copy()
    assert file_save_allowed(obj)
    assert connected_password(obj, "synthetic-old") == "synthetic-old"
    after_update(creds, "selected")
    marker = obj._credential_refresh
    assert not file_save_allowed(obj)
    creds.credential_store.get_password.return_value = "synthetic-newer"
    assert connected_password(obj, "synthetic-old") == "synthetic-newer"
    assert obj._typed_password is obj._flow.stored is None
    assert obj._credential_refresh is marker
    assert not file_save_allowed(obj)
    assert "synthetic" not in repr(marker)
    assert set(vars(marker)) == {"credential_id", "store", "current_store", "provider", "secure_store", "backend"}
    assert_untouched(before, obj, ("_typed_password", "_connected_password", "_credential_refresh"))
    for name in ("connect", "reconnect", "disconnect"):
        getattr(obj, name).assert_not_called()


def test_new_attempt_retires_marker_and_preserves_explicit_typed_override():
    obj, creds = file_setup()
    after_update(creds, "selected")
    begin_file_attempt(obj)
    begin_file_attempt(obj)  # No pending marker is also a valid new attempt.
    obj._typed_password = "synthetic-deliberate-new-attempt"
    assert file_save_allowed(obj)
    assert connected_password(obj, obj._typed_password) == "synthetic-deliberate-new-attempt"
    assert obj._typed_password == "synthetic-deliberate-new-attempt"
    obj._password_provider.assert_not_called()


@pytest.mark.parametrize("change", [
    "resolution", "registry", "secure-store", "backend", "provider", "binding", "exception", "missing",
])
def test_late_callback_fails_closed_on_changed_identity_or_unavailable_secret(change, caplog):
    obj, creds = file_setup()
    after_update(creds, "selected")
    store = creds.credential_store
    if change == "resolution":
        obj._resolution = PasswordResolution("synthetic-other", "credential", "other")
    elif change == "registry":
        creds.credential_store = object()
    elif change == "secure-store":
        store._secure_store = SimpleNamespace(backend=store._secure_store.backend)
    elif change == "backend":
        store._secure_store.backend = object()
    elif change == "provider":
        obj._password_provider = Mock(side_effect=AssertionError("Replacement provider must not be called"))
    elif change == "binding":
        obj._password_provider.side_effect = lambda: PasswordResolution("synthetic-other", "credential", "other")
    elif change == "exception":
        obj._password_provider.side_effect = RuntimeError("synthetic-sensitive-provider-error")
    else:
        store.get_password.return_value = None
    assert connected_password(obj, "synthetic-old") == ""
    assert obj._typed_password is obj._flow.stored is None
    assert not file_save_allowed(obj)
    assert [record.getMessage() for record in caplog.records] == [
        "Saved credential changed or is unavailable; file-transfer password cache cleared."
    ]
    assert all(record.exc_info is None for record in caplog.records)


def test_provider_reentrancy_cannot_substitute_a_replacement_store(caplog):
    obj, creds = file_setup()
    after_update(creds, "selected")

    def changed_during_read():
        creds.credential_store = object()
        return PasswordResolution("synthetic-new", "credential", "selected")

    obj._password_provider.side_effect = changed_during_read
    assert connected_password(obj, "synthetic-old") == ""
    assert not file_save_allowed(obj)
    assert len(caplog.records) == 1


def test_new_update_replaces_marker_for_the_current_credential_only():
    obj, creds = file_setup()
    after_update(creds, "selected")
    first = obj._credential_refresh
    after_update(creds, "unrelated")
    assert obj._credential_refresh is first
    after_update(creds, "selected")
    assert obj._credential_refresh is not first
    assert connected_password(obj, "synthetic-old") == "synthetic-new"


def test_real_endpoint_reuses_idle_connection_and_refreshes_new_authentication_only():
    obj, creds = file_setup()
    pool = obj._endpoint
    pool.max_connections = 2
    idle = SimpleNamespace(password="synthetic-old", connect=Mock(), close=Mock())
    pool._all.append(idle)
    pool._idle.append(idle)
    before = vars(pool).copy()
    job = SimpleNamespace(endpoint=pool, status="running")
    after_update(creds, "selected")
    assert obj._endpoint is job.endpoint is pool
    assert_untouched(before, pool, ("_factory",))
    obj._make_backend.assert_not_called()
    first = pool.acquire(CancelToken())
    assert first is idle
    obj._make_backend.assert_not_called()
    idle.connect.assert_not_called()
    second = pool.acquire(CancelToken())
    assert second.password == "synthetic-new"
    obj._make_backend.assert_called_once_with("synthetic-new")
    second.connect.assert_called_once_with()
    idle.close.assert_not_called()
    second.close.assert_not_called()
    # An existing job may need a new backend on retry; ownership stays the same.
    creds.credential_store.get_password.return_value = "synthetic-newest"
    after_update(creds, "selected")
    assert obj._endpoint is job.endpoint is pool
    pool.release(second, broken=True)
    retry_backend = job.endpoint.acquire(CancelToken())
    assert retry_backend.password == "synthetic-newest"
    assert pool.max_connections == 2 and job.status == "running"
    pool.release(first)
    pool.release(retry_backend)
    pool.close()  # Existing owner still retains and can close every pooled backend.
    idle.close.assert_called_once_with()
    retry_backend.close.assert_called_once_with()


def test_inflight_factory_keeps_local_argument_but_later_factory_uses_updated_secret():
    obj, creds = file_setup()
    pool = obj._endpoint
    pool.max_connections = 2
    entered, release = Event(), Event()

    def make_backend(password):
        entered.set()
        assert release.wait(2)
        return SimpleNamespace(password=password, connect=Mock(), close=Mock())

    obj._make_backend.side_effect = make_backend
    after_update(creds, "selected")
    with ThreadPoolExecutor(max_workers=1) as executor:
        pending = executor.submit(pool.acquire, CancelToken())
        try:
            assert entered.wait(2)
            creds.credential_store.get_password.return_value = "synthetic-newest"
            after_update(creds, "selected")
        finally:
            release.set()
        first = pending.result(timeout=2)
    assert first.password == "synthetic-new"
    second = pool.acquire(CancelToken())
    assert second.password == "synthetic-newest"
    assert obj._endpoint is pool
    pool.release(first)
    pool.release(second)
    pool.close()


def test_absent_endpoint_is_not_created_during_refresh():
    obj, creds = file_setup()
    obj._endpoint = None
    after_update(creds, "selected")
    assert obj._endpoint is None
    assert obj._connected_password == "synthetic-new"
    obj._make_backend.assert_not_called()
