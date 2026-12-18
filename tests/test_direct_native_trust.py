"""Direct native trust dispatch and strict legacy fallback without mapped GTK."""
from types import SimpleNamespace
from unittest.mock import Mock
import os
import subprocess

import pytest

from ophion.config import ConfigManager
from ophion.gtkui.controllers import linked_session, session_initialization, temporary_connection
from ophion.gtkui.controllers.credentials_controller import CredentialController
from ophion.gtkui.controllers.session_controller import SessionController
from ophion.gtkui.terminal import connection_lifecycle, route_trust
from ophion.inventory.manager import StoreConfigManager
from ophion.inventory.store import InventoryStore, NewHost
from tests.test_credentials import make_store

pytest_plugins = ['tests.test_temporary_credentials']


@pytest.mark.parametrize('prefer_paramiko', [False, True])
@pytest.mark.parametrize('source', ['store', 'folder', 'temporary-saved', 'temporary-manual'])
def test_direct_dispatch_is_metadata_only_and_preserves_paramiko_selection(tmp_path, monkeypatch, source, prefer_paramiko):
    registry = make_store(tmp_path)
    credential = registry.add('Synthetic', 'bound-user', 'synthetic-secret')
    store = None
    if source == 'store':
        store = InventoryStore(tmp_path / 'inventory.db')
        group = store.create_group(None, 'Synthetic')
        store.add_host(NewHost(group.id, 'destination', hostname='destination.invalid', user='configured-user'))
        manager = StoreConfigManager(store)
    else:
        config = tmp_path / 'inventory.conf'
        config.write_text('Host destination\n HostName destination.invalid\n User configured-user\n')
        config.chmod(0o600)
        manager = ConfigManager(config)
    try:
        win = SimpleNamespace(manager=manager, _settings=SimpleNamespace(use_paramiko_vte=prefer_paramiko),
                              _notify=Mock(), _credential_store=registry, _secure_store=SimpleNamespace(get=Mock()))
        credentials = win.creds = CredentialController(win)
        host, = [host for children in manager.tree.values() for group in children.values() for host in group.hosts]
        if source.startswith('temporary'):
            host = temporary_connection.temporary_host(credentials, host,
                         credential.id if source == 'temporary-saved' else None)
        else:
            registry.bind_host(credentials.credential_key(host), credential.id)
        secret = Mock(side_effect=AssertionError('No password before native trust preparation'))
        monkeypatch.setattr(registry, 'get_password', secret)
        bind = Mock(wraps=linked_session.bind)
        monkeypatch.setattr(linked_session, 'bind', bind)
        owner = SessionController(win)
        owner.bind_tab_status = Mock()
        owner.start_session_tunnels = Mock()
        paramiko_tab = SimpleNamespace()
        owner.open_host_paramiko = Mock(return_value=paramiko_tab)
        begins = []

        def new_terminal(resolved, *, autostart, password_provider, **kwargs):
            assert autostart is False
            assert password_provider.native_trust is True
            assert session_initialization.requires_native(password_provider) is False
            tab = SimpleNamespace(_host=resolved, _paramiko_mode=True)
            def begin():
                assert tab._paramiko_mode is False
                assert callable(tab._connection_failure_presenter)
                owner.bind_tab_status.assert_called_once_with(tab, resolved)
                begins.append(tab)
            tab._begin_connect = begin
            return tab

        win.terminal_tabs = SimpleNamespace(new_terminal=Mock(side_effect=new_terminal))
        assert owner.open_ssh_host(host) == host.alias
        bind.assert_called_once()
        secret.assert_not_called()
        win._secure_store.get.assert_not_called()
        if prefer_paramiko:
            owner.open_host_paramiko.assert_called_once()
            win.terminal_tabs.new_terminal.assert_not_called()
            provider = owner.open_host_paramiko.call_args.kwargs['password_provider']
            assert provider.native_trust is True
            assert not session_initialization.requires_native(provider)
            assert not begins
        else:
            owner.open_host_paramiko.assert_not_called()
            assert len(begins) == 1
            expected_user = 'configured-user' if source == 'temporary-manual' else 'bound-user'
            assert begins[0]._host.option('user') == expected_user
    finally:
        if store is not None:
            store.close()


@pytest.fixture
def legacy(monkeypatch):
    from ophion import host_key_preflight
    from ophion.gtkui import tasks
    jobs = []
    monkeypatch.setattr(tasks, 'run_task', lambda fn, **kwargs: jobs.append((fn, kwargs)))
    check = Mock(return_value=SimpleNamespace(target=SimpleNamespace(proxied=False)))
    monkeypatch.setattr(host_key_preflight, 'launch_check', check)
    tab = SimpleNamespace(_destroyed=False, _connection_generation=object(), _terminal=object(),
                          _set_status=Mock(), _start_child=Mock(), _stop_auth_sources=Mock(),
                          _connection_failure_presenter=Mock())
    closed = Mock()
    monkeypatch.setattr(connection_lifecycle, 'closed', closed)
    return SimpleNamespace(tab=tab, check=check, jobs=jobs, closed=closed)


@pytest.mark.parametrize('password', [False, True])
def test_legacy_direct_requires_real_server_key_verification_before_existing_options(legacy, password):
    command = ['ssh', '-o', 'StrictHostKeyChecking=no', 'destination.invalid']
    environment = ['HOME=/synthetic']
    if password:
        command = ['sshpass', '-e', *command]
        environment.append('SSHPASS=synthetic-only')
    original = list(command)
    route_trust.start_plain(legacy.tab, command, environment)
    work, callbacks = legacy.jobs[0]
    legacy.tab._start_child.assert_not_called()
    callbacks['on_result'](work())
    position = 3 if password else 1
    legacy.tab._start_child.assert_called_once_with(
        [*command[:position], '-o', 'StrictHostKeyChecking=yes', *command[position:]], environment)
    assert command == original
    legacy.check.assert_called_once_with(command, environment, probe_unknown=False)
    legacy.closed.assert_not_called()


@pytest.mark.parametrize('target', [None, SimpleNamespace(proxied=True)])
def test_legacy_unverified_or_routed_configuration_never_falls_back_to_launch(legacy, target):
    legacy.check.return_value = SimpleNamespace(target=target)
    route_trust.start_plain(legacy.tab, ['ssh', 'destination.invalid'], [])
    work, callbacks = legacy.jobs[0]
    callbacks['on_result'](work())
    legacy.tab._start_child.assert_not_called()
    assert legacy.tab._connection_failure.retry_allowed is False
    legacy.closed.assert_called_once_with(legacy.tab, False)


@pytest.mark.parametrize('change', ['generation', 'terminal', 'destroyed', 'failed'])
@pytest.mark.parametrize('outcome', ['success', 'error'])
def test_stale_legacy_check_never_launches_or_presents_into_new_attempt(legacy, change, outcome):
    route_trust.start_plain(legacy.tab, ['ssh', 'destination.invalid'], [])
    _, callbacks = legacy.jobs[0]
    if change == 'generation':
        legacy.tab._connection_generation = object()
    elif change == 'terminal':
        legacy.tab._terminal = object()
    elif change == 'destroyed':
        legacy.tab._destroyed = True
    else:
        legacy.tab._connection_failure = object()
    callbacks['on_result'](True) if outcome == 'success' else callbacks['on_error'](OSError('private-value'))
    legacy.tab._start_child.assert_not_called()
    legacy.tab._connection_failure_presenter.assert_not_called()
    legacy.closed.assert_not_called()


def test_legacy_inspection_error_is_sanitized_and_never_launches(legacy):
    route_trust.start_plain(legacy.tab, ['ssh', 'destination.invalid'], [])
    legacy.jobs[0][1]['on_error'](OSError('private-value'))
    legacy.tab._start_child.assert_not_called()
    failure = legacy.tab._connection_failure
    assert 'private-value' not in repr(failure)
    assert failure.retry_allowed is False
    legacy.closed.assert_called_once_with(legacy.tab, False)


@pytest.mark.parametrize('direct', [True, False, None])
def test_only_prepared_direct_attempt_uses_direct_presentation(monkeypatch, direct):
    from ophion.gtkui.terminal import password_sync
    monkeypatch.setattr(password_sync, 'begin', Mock())
    attempt = SimpleNamespace(direct=direct) if direct is not None else None
    tab = SimpleNamespace(_linked_attempt=attempt, _flow=SimpleNamespace(attempt=Mock()), _start_child=Mock())
    route_trust.start(tab, ['sshpass', '-e', 'ssh', 'synthetic.invalid'], ['SSHPASS=synthetic-secret'])
    assert tab._interactive_ssh_route is (direct is not True)
    tab._start_child.assert_called_once_with(['ssh', 'synthetic.invalid'], ['SSH_ASKPASS_REQUIRE=never'])
    assert tab._attempt_password is None


@pytest.mark.parametrize('saved', [False, True])
def test_temporary_split_from_paramiko_parent_gets_fresh_native_binding(context, monkeypatch, saved):
    from ophion.gtkui.controllers.split_connection import bind_split_connection
    host = temporary_connection.temporary_host(context.creds, context.host,
                  context.credential.id if saved else None)
    provider = temporary_connection.connection_provider(context.creds, host)
    parent = SimpleNamespace(_paramiko_mode=True)
    owner = SimpleNamespace(win=context.win)
    bind = Mock(wraps=linked_session.bind)
    monkeypatch.setattr(linked_session, 'bind', bind)
    secret = Mock(side_effect=AssertionError('No secret during split metadata preparation'))
    monkeypatch.setattr(context.store, 'get_password', secret)
    bind_split_connection(owner, parent, host, provider, Mock(return_value=True))
    resolved, split_provider, _profile = parent._prepare_split_connection()
    bind.assert_called_once_with(owner, resolved, split_provider)
    assert split_provider is not provider
    assert split_provider.native_trust is True
    assert resolved.temporary_identity == host.temporary_identity
    secret.assert_not_called()


@pytest.mark.parametrize('override', [None, '', 'synthetic-retry'])
def test_spawn_offers_authoritative_native_attempt_before_ordinary_password_resolution(monkeypatch, override):
    from ophion.config import HostEntry
    from ophion.gtkui.terminal import password_sync
    from ophion.gtkui.terminal.spawn import TabSpawn
    monkeypatch.setattr(password_sync, 'begin', Mock())
    tab = SimpleNamespace(_host=HostEntry('synthetic.invalid', {}), _reset_attempt_state=Mock(),
                          _password_for_attempt=Mock(side_effect=AssertionError('Early password resolution')),
                          _preflight_generation=0)
    direct = Mock(return_value=True)
    explicit = Mock(return_value=True)
    monkeypatch.setattr(linked_session, 'start', direct)
    monkeypatch.setattr(linked_session, 'start_with_password', explicit)
    TabSpawn(tab, SimpleNamespace())._spawn(override, password_origin='retry')
    tab._password_for_attempt.assert_not_called()
    if override is None:
        direct.assert_called_once_with(tab)
        explicit.assert_not_called()
    else:
        explicit.assert_called_once_with(tab, override, 'retry')
        direct.assert_not_called()


@pytest.mark.parametrize('key_state', ['known', 'unknown', 'changed'])
def test_legacy_strict_launch_uses_actual_openssh_verification(tmp_path, monkeypatch, key_state):
    import paramiko
    from tests.fake_sftp import FakeSftpServer
    from ophion.gtkui import tasks
    with FakeSftpServer(tmp_path, users={'synthetic-user': 'synthetic-password'}) as server:
        known = tmp_path / 'known_hosts'
        if key_state != 'unknown':
            key = server.host_key if key_state == 'known' else paramiko.ECDSAKey.generate()
            known.write_text(f'[127.0.0.1]:{server.port} {key.get_name()} {key.get_base64()}\n')
        before = known.read_bytes() if known.exists() else None
        config = tmp_path / 'ssh_config'
        config.write_text(f'''Host *
 UserKnownHostsFile "{known}"
 GlobalKnownHostsFile /dev/null
 StrictHostKeyChecking no
 CheckHostIP no
 UpdateHostKeys no
 IdentityAgent none
 PubkeyAuthentication no
 PreferredAuthentications password
 NumberOfPasswordPrompts 1
 ConnectTimeout 2
''')
        argv = ['sshpass', '-e', 'ssh', '-F', str(config), '-p', str(server.port),
                '-o', 'StrictHostKeyChecking=no', 'synthetic-user@127.0.0.1']
        environment = {'PATH': os.defpath, 'HOME': str(tmp_path), 'LC_ALL': 'C',
                       'SSHPASS': 'synthetic-password'}
        outcomes = []
        def child(command, envv):
            outcomes.append(subprocess.run([*command, 'printf TRUST_OK'],
                env=dict(item.split('=', 1) for item in envv), stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=8))
        tab = SimpleNamespace(_destroyed=False, _connection_generation=object(), _terminal=object(),
                              _set_status=Mock(), _start_child=child)
        monkeypatch.setattr(tasks, 'run_task', lambda fn, **kwargs: kwargs['on_result'](fn()))
        route_trust.start_plain(tab, argv, [f'{key}={value}' for key, value in environment.items()])
        assert len(outcomes) == 1
        if key_state == 'known':
            assert outcomes[0].returncode == 0
            assert outcomes[0].stdout == 'TRUST_OK'
            assert server.password_attempts == 1
        else:
            assert outcomes[0].returncode != 0
            assert 'Host key verification failed' in outcomes[0].stderr
            assert server.password_attempts == 0
            assert server.sessions_opened == 0
        assert (known.read_bytes() if known.exists() else None) == before
