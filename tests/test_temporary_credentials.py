"""Ad-hoc credential boundaries with synthetic stores/ports; no GUI or network."""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

from ophion.auth_flow import NO_PASSWORD
from ophion.config import HostEntry
from ophion.credentials import CredentialStore
from ophion.secure_store import InMemoryKeyring, SecureStore, SecureStoreError
from ophion.gtkui.controllers.credentials_controller import CredentialController
from ophion.gtkui.controllers import temporary_connection as temporary
from ophion.gtkui.controllers.split_connection import bind_split_connection, SplitConnectionUnavailable
from ophion.gtkui.terminal.auth import TabAuth


@pytest.fixture
def context(tmp_path):
    secure = SecureStore(InMemoryKeyring())
    store = CredentialStore(secure, tmp_path / 'credentials.json')
    cred = store.add('Synthetic shared', 'synthetic-user', 'synthetic-secret-one')
    host = HostEntry('synthetic.example', {'hostname': 'synthetic.example', 'user': 'entered-user'},
                     metadata={'notes': 'nonsecret metadata'}, parent_group='group', child_group='child')
    manager = SimpleNamespace(base_dir=tmp_path, tree={'group': {'child': SimpleNamespace(hosts=[host])}})
    win = SimpleNamespace(_credential_store=store, _secure_store=secure, manager=manager,
                          _profiles={}, _notify=mock.Mock(), ssh_keys=None)
    creds = CredentialController(win)
    win.creds = creds
    return SimpleNamespace(host=host, credential=cred, creds=creds, win=win, store=store, secure=secure,
                           path=tmp_path / 'credentials.json')


def saved(context):
    return temporary.temporary_host(context.creds, context.host, context.credential.id)


def test_reference_has_no_secret_or_persistent_identity(context):
    before = context.path.read_bytes()
    context.host.source_file = Path('/synthetic/config')
    host = saved(context)
    assert not host.id and not host.parent_group and not host.child_group
    assert host.source_file == Path("")
    assert host.credential_reference == context.credential.id
    assert host.option('user') == 'synthetic-user'
    assert host.metadata == context.host.metadata
    assert 'synthetic-secret-one' not in repr(host)
    assert context.path.read_bytes() == before
    assert context.store.binding_for_host(context.creds.credential_key(host)) is None
    assert context.host.option('user') == 'entered-user'


@pytest.mark.parametrize('copy', [deepcopy, lambda value: replace(value, alias='renamed')])
def test_runtime_identity_survives_supported_copies(context, copy):
    host = saved(context)
    copied = copy(host)
    assert temporary.is_temporary(copied)
    assert copied.temporary_identity == host.temporary_identity
    assert context.creds.host_with_resolved_identity(copied).credential_reference == host.credential_reference


def test_metadata_resolution_does_not_read_password(context):
    host = saved(context)
    with mock.patch.object(context.store, 'get_password', side_effect=AssertionError('secret read')):
        assert temporary.prepare_identity(context.creds, host).option('user') == 'synthetic-user'
        assert context.creds.resolve_host_credentials(host)[1] is NO_PASSWORD
        temporary.connection_provider(context.creds, host).validate()


@pytest.mark.parametrize('protocol', ['ssh', 'sftp', 'ftp', 'ftps', 'rdp'])
def test_existing_generic_username_password_credentials_support_existing_protocols(context, protocol):
    context.host.protocol = protocol
    assert temporary.connection_provider(context.creds, saved(context))().credential_id == context.credential.id


def test_unknown_protocol_is_rejected(context):
    context.host.protocol = 'unsupported'
    with pytest.raises(temporary.TemporaryConnectionUnavailable):
        saved(context)


def test_manual_never_reads_binding_or_address_secret(context):
    context.store.bind_host('::synthetic.example', context.credential.id)
    context.secure.set('synthetic.example', 22, 'entered-user', 'synthetic-legacy')
    host = temporary.temporary_host(context.creds, context.host)
    with mock.patch.object(context.store, 'get_password', side_effect=AssertionError('credential read')), \
            mock.patch.object(context.secure, 'get', side_effect=AssertionError('legacy read')):
        assert context.creds.resolve_password(host) is NO_PASSWORD
        assert context.creds.credential_for_host(host) is None
        assert temporary.connection_provider(context.creds, host)() is NO_PASSWORD
        assert context.creds.find_current_host(host) is None
        assert not context.creds.host_is_read_only(host)


def test_same_endpoint_still_resolves_explicit_id_only(context):
    unrelated = context.store.add('Other', 'synthetic-user', 'synthetic-other')
    context.store.bind_host('::synthetic.example', unrelated.id)
    context.secure.set('synthetic.example', 22, 'synthetic-user', 'synthetic-legacy')
    result = context.creds.resolve_password(saved(context))
    assert result.password == 'synthetic-secret-one'
    assert result.credential_id == context.credential.id


def test_saved_provider_reloads_changed_password_without_cache(context):
    provider = temporary.connection_provider(context.creds, saved(context))
    assert provider().password == 'synthetic-secret-one'
    context.store.set_password(context.credential.id, 'synthetic-secret-two')
    assert provider().password == 'synthetic-secret-two'
    assert 'synthetic-secret' not in repr(vars(provider))


@pytest.mark.parametrize('mutation', ['deleted', 'username', 'private', 'replaced_store'])
def test_revoked_or_changed_identity_fails_closed(context, mutation):
    host = saved(context)
    provider = temporary.connection_provider(context.creds, host)
    if mutation == 'deleted':
        context.store.delete(context.credential.id)
    elif mutation == 'username':
        context.credential.username = 'different-account'
    elif mutation == 'private':
        context.credential.private = True
    else:
        context.win._credential_store = CredentialStore(context.secure, context.path)
    with pytest.raises(temporary.TemporaryConnectionUnavailable):
        temporary.prepare_identity(context.creds, host)
    with pytest.raises(temporary.TemporaryConnectionUnavailable):
        provider()


@pytest.mark.parametrize('failure', [SecureStoreError('synthetic backend error'), None])
def test_unavailable_secret_has_no_legacy_fallback(context, failure):
    provider = temporary.connection_provider(context.creds, saved(context))
    with mock.patch.object(context.store, 'get_password', side_effect=failure,
                           return_value=None), mock.patch.object(context.secure, 'get') as legacy:
        with pytest.raises(temporary.TemporaryConnectionUnavailable):
            provider()
        legacy.assert_not_called()


def test_identity_rechecked_after_secret_read(context):
    provider = temporary.connection_provider(context.creds, saved(context))

    def changed(_credential_id):
        context.credential.username = 'replacement-user'
        return 'synthetic-new-secret'

    with mock.patch.object(context.store, 'get_password', side_effect=changed):
        with pytest.raises(temporary.TemporaryConnectionUnavailable):
            provider()


def test_temporary_password_save_paths_cannot_modify_store(context):
    host = saved(context)
    before = context.path.read_bytes()
    assert not context.creds.password_save_context(host).can_save
    assert context.creds.save_host_password(host, 'synthetic-attempt')[0] == 'gone'
    assert not context.creds.save_detected_password_change(host, 'synthetic-attempt')
    assert not context.creds.apply_host_credentials(host, context.credential.id)
    assert context.path.read_bytes() == before
    assert context.store.get_password(context.credential.id) == 'synthetic-secret-one'
    context.store.delete(context.credential.id)
    assert not context.creds.password_save_context(host).can_save


def test_temporary_instance_keys_do_not_collide(context):
    first = saved(context)
    second = saved(context)
    assert context.creds.credential_key(first) != context.creds.credential_key(second)
    assert context.creds.credential_key(first) != context.creds.credential_key(context.host)


def test_split_preparation_retains_reference_without_reading_secret(context):
    host = saved(context)
    tab = SimpleNamespace()
    controller = SimpleNamespace(win=context.win)
    bind_split_connection(controller, tab, host, temporary.connection_provider(context.creds, host), lambda *a, **k: True)
    with mock.patch.object(context.store, 'get_password', side_effect=AssertionError('early read')):
        prepared, provider, profile = tab._prepare_split_connection()
    assert temporary.is_temporary(prepared) and prepared is not host
    assert provider().password == 'synthetic-secret-one'
    context.store.set_password(context.credential.id, 'synthetic-updated')
    assert tab._prepare_split_connection()[1]().password == 'synthetic-updated'
    context.credential.username = 'changed'
    with pytest.raises(SplitConnectionUnavailable):
        tab._prepare_split_connection()


def test_manual_split_does_not_reuse_initial_password_provider(context):
    host = temporary.temporary_host(context.creds, context.host)
    original = mock.Mock(side_effect=AssertionError('manual initial secret reused'))
    tab = SimpleNamespace()
    bind_split_connection(SimpleNamespace(win=context.win), tab, host, original, lambda *a, **k: True)
    assert tab._prepare_split_connection()[1]() is NO_PASSWORD
    original.assert_not_called()


def auth_port(context):
    host = saved(context)
    tab = SimpleNamespace(_host=host, _password_provider=temporary.connection_provider(context.creds, host),
                          _session_password='synthetic-previous-session', _set_status=mock.Mock(),
                          _log=mock.Mock(), _flow=SimpleNamespace(stored=None), _ask_password=mock.Mock())
    module = SimpleNamespace(shutil=SimpleNamespace(which=lambda name: '/synthetic/sshpass'),
                             _=lambda text: text, Level=SimpleNamespace(WARNING='warning'))
    auth = TabAuth(tab, module)
    tab._resolve_password = auth._resolve_password
    return auth, tab


def test_native_reconnect_reloads_saved_password_instead_of_cached_session(context):
    auth, tab = auth_port(context)
    context.store.set_password(context.credential.id, 'synthetic-current')
    assert auth._password_for_attempt(None, 'prompt') == (True, 'synthetic-current')
    assert tab._session_password is None


@pytest.mark.parametrize('kind', ['deleted', 'locked', 'username'])
def test_native_unavailable_reference_aborts_without_manual_fallback(context, kind):
    auth, tab = auth_port(context)
    if kind == 'deleted':
        context.store.delete(context.credential.id)
    elif kind == 'username':
        context.credential.username = 'changed'
    with mock.patch.object(context.store, 'get_password', side_effect=SecureStoreError('synthetic lock')):
        assert auth._password_for_attempt(None, 'prompt') == (False, None)
    tab._ask_password.assert_not_called()
    tab._set_status.assert_called_with('Connection failed', False)


def test_native_retry_rechecks_reference_before_explicit_override(context):
    auth, tab = auth_port(context)
    context.store.delete(context.credential.id)
    assert auth._password_for_attempt('synthetic-retry', 'retry') == (False, None)


def test_paramiko_unavailable_reference_aborts_before_connection_or_prompt(context):
    from ophion.gtkui.connector import Connector
    from ophion.connection_state import ConnectionState

    provider = temporary.connection_provider(context.creds, saved(context))
    context.store.delete(context.credential.id)
    connector = SimpleNamespace(_password_provider=provider, settings=SimpleNamespace(),
                                _set_state=mock.Mock(), _notify_error=mock.Mock(), _cleanup=mock.Mock(),
                                _emit_aborted=mock.Mock(), _try_paramiko=mock.Mock(),
                                _call_on_main_thread=mock.Mock())
    config = SimpleNamespace(host='synthetic.example', port=22, username='synthetic-user', timeout=1)
    Connector._run_connection(connector, config)
    connector._try_paramiko.assert_not_called()
    connector._call_on_main_thread.assert_not_called()
    connector._set_state.assert_called_with(ConnectionState.ABORTED)


def test_paramiko_revalidates_after_interactive_retry(context):
    from ophion.gtkui.connector import Connector, TryResult
    from ophion.connection_state import ConnectionState

    provider = temporary.connection_provider(context.creds, saved(context))
    connector = SimpleNamespace(_password_provider=provider, settings=SimpleNamespace(),
                                _set_state=mock.Mock(), _notify_error=mock.Mock(), _cleanup=mock.Mock(),
                                _emit_aborted=mock.Mock(), _try_paramiko=mock.Mock(return_value=TryResult(False, True, 'synthetic')),
                                _zeroize=mock.Mock())

    def prompt(_callback):
        context.credential.username = 'changed'
        return 'synthetic-retry', False

    connector._call_on_main_thread = prompt
    config = SimpleNamespace(host='synthetic.example', port=22, username='synthetic-user', timeout=1)
    Connector._run_connection(connector, config)
    assert connector._try_paramiko.call_count == 1
    connector._set_state.assert_called_with(ConnectionState.ABORTED)


def test_persistent_host_resolution_still_uses_existing_binding_and_legacy(context):
    context.store.bind_host(context.creds.credential_key(context.host), context.credential.id)
    assert context.creds.resolve_password(context.host).password == 'synthetic-secret-one'
    context.store.bind_host(context.creds.credential_key(context.host), None)
    context.secure.set('synthetic.example', 22, 'entered-user', 'synthetic-legacy')
    assert context.creds.resolve_password(context.host).password == 'synthetic-legacy'


def test_provider_holds_original_store_identity_strongly(context):
    provider = temporary.connection_provider(context.creds, saved(context))
    original_store = context.store
    context.win._credential_store = CredentialStore(context.secure, context.path)
    assert provider._store is original_store
    with pytest.raises(temporary.TemporaryConnectionUnavailable):
        provider.validate()
