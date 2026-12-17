"""Unsupported consumers reject linked routes before any network or secret resolution."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from ophion.config import HostEntry
from ophion.linked_route_guard import FIELD, GUARD, message, require_current, unsupported


def linked(value=None, protocol='ssh'):
    return HostEntry('synthetic', {'hostname': 'synthetic.invalid'}, protocol=protocol,
                     metadata={FIELD: value})


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    import socket
    import subprocess
    import paramiko
    for owner, name in ((socket, 'create_connection'), (subprocess, 'Popen'),
                        (paramiko, 'SSHClient'), (paramiko, 'ProxyCommand'), (paramiko, 'Transport')):
        monkeypatch.setattr(owner, name, Mock(side_effect=AssertionError('No network/process permitted')))


@pytest.mark.parametrize('value', [None, [], '', {}, 17, ['missing-id']])
@pytest.mark.parametrize('protocol', ['sftp', 'ftp', 'ftps'])
def test_factory_and_direct_backend_factories_reject_corrupt_metadata(value, protocol):
    from ophion.transfer.factory import make_backend
    from ophion.transfer.sftp import backend_for as sftp
    from ophion.transfer.ftp import backend_for as ftp
    host = linked(value, protocol)
    for factory in (make_backend, sftp if protocol == 'sftp' else ftp):
        with pytest.raises(ValueError, match='only in the native interactive SSH terminal'):
            factory(host, 'synthetic', 'synthetic-secret')


@pytest.mark.parametrize('options', [{'proxycommand': GUARD}, {'Proxy_Command': GUARD}, {FIELD: None}])
def test_sftp_raw_options_cannot_bypass_guard(options):
    from ophion.transfer.sftp import SftpBackend
    from ophion.transfer.backend import BackendError
    backend = SftpBackend('synthetic.invalid', options=options)
    with pytest.raises(BackendError, match='native interactive'):
        backend.open_transport('Run command / tunnel / key deployment')


@pytest.mark.parametrize('metadata,options', [({FIELD: None}, {}), ({FIELD: []}, {}), ({}, {'proxycommand': GUARD})])
def test_paramiko_worker_and_low_level_attempt_reject_before_provider(metadata, options):
    from ophion.gtkui.connector import Connector
    from ophion.connection_state import ConnectionStateMachine, ConnectionState
    provider = Mock(side_effect=AssertionError('No secret resolution'))
    connector = Connector(Mock(), Mock(), SimpleNamespace(), ConnectionStateMachine(),
                          main_queue=lambda fn, args, kwargs: fn(*args, **kwargs))
    connector._password_provider = provider
    aborted = Mock()
    connector.add_aborted_callback(aborted)
    config = SimpleNamespace(metadata=metadata, options=options)
    connector._run_connection(config)
    provider.assert_not_called()
    assert connector.state_machine.state is ConnectionState.ABORTED
    aborted.assert_called_once_with(message())
    result = connector._try_paramiko(config, 'synthetic-secret', (1, 1, 1))
    assert not result.ok and not result.is_auth_error and result.client is None
    assert result.message == message()


@pytest.mark.parametrize('protocol', ['ftp', 'ftps', 'sftp', 'rdp'])
def test_nonterminal_start_guards_before_secrets_and_custom_backend(protocol):
    from ophion.gtkui.file_browser.tab import FileBrowserTab
    from ophion.gtkui.rdp.tab import RdpSessionTab
    tab = SimpleNamespace(_host=linked([], protocol), _window=lambda: None,
                          _password_provider=Mock(side_effect=AssertionError('No secrets')),
                          _set_status=Mock(), _fail=Mock(), _backend_factory=Mock())
    if protocol == 'rdp':
        RdpSessionTab._start(tab, 'synthetic-secret', 'prompt')
        tab._fail.assert_called_once_with(message(), 'credential')
    else:
        FileBrowserTab._connect(tab, 'synthetic-secret', 'prompt')
        assert tab._set_status.call_args.args[1] == message()
        with pytest.raises(ValueError, match='native interactive'):
            FileBrowserTab._make_backend(tab, 'synthetic-secret')
    tab._password_provider.assert_not_called()
    tab._backend_factory.assert_not_called()


def test_paramiko_stale_snapshot_checks_current_uuid_before_config_or_connector(monkeypatch):
    from ophion.gtkui.controllers import connection_errors
    host = HostEntry('synthetic', {}, id='uuid-original')
    current = linked([])
    current.id = host.id
    controller = SimpleNamespace(win=SimpleNamespace(closing=False), paramiko_connectors={},
                                 inventory_host=Mock(return_value=current), build_host_config=Mock())
    class Page(SimpleNamespace):
        __hash__ = object.__hash__
    tab = Page(host=host, _preflight_generation=0, _stop_auth_sources=Mock(), _set_status=Mock(),
                          _connection_failure_presenter=Mock())
    connector = Mock(side_effect=AssertionError('No connector created'))
    connection_errors.start_paramiko(controller, tab, connector)
    controller.inventory_host.assert_called_once_with(host.id)
    controller.build_host_config.assert_not_called()
    connector.assert_not_called()
    assert tab._connection_failure.kind == "route"
    assert tab._connection_failure.description == message()
    assert not tab._connection_failure.retry_allowed


def test_uuid_deletion_and_new_link_block_stale_nonterminal_jobs():
    from ophion.gtkui.session_auth import require_operation
    original = HostEntry('synthetic', {}, id='stable-id')
    lookup = Mock(return_value=linked(None))
    tab = SimpleNamespace(_host=original, _window=lambda: SimpleNamespace(
        sessions=SimpleNamespace(inventory_host=lookup)))
    with pytest.raises(ValueError, match='native interactive'):
        require_operation(tab)
    lookup.return_value = None
    with pytest.raises(ValueError, match='no longer available'):
        require_operation(tab)
    lookup.return_value = original
    require_operation(tab)


@pytest.mark.parametrize('options', [{}, {'proxyjump': 'manual.invalid'}, {'proxycommand': 'ssh -W %h:%p manual.invalid'},
                                    {'proxy_command': 'none'}])
def test_direct_and_manual_options_preserve_backend_construction(options):
    from ophion.transfer.sftp import backend_for
    host = HostEntry('synthetic', options, protocol='sftp')
    assert not unsupported(host)
    require_current(host)
    backend = backend_for(host, 'user', 'synthetic-secret')
    assert backend.options == options and backend._password == 'synthetic-secret'


@pytest.fixture
def stale_store(tmp_path):
    from ophion.inventory.store import InventoryStore, NewHost
    store = InventoryStore(tmp_path / 'isolated.db')
    group = store.create_group(None, 'Synthetic')
    row = store.add_host(NewHost(group.id, 'synthetic', hostname='synthetic.invalid'))
    captured = HostEntry(row.alias, {'hostname': row.hostname}, id=row.id)
    # Deliberately corrupt persisted metadata without a GUARD to exercise fail-closed reading.
    store.conn.execute('UPDATE hosts SET metadata_json=? WHERE id=?', ('{"proxy_jump_ids":null}', row.id))
    yield captured, SimpleNamespace(store=store, tree={})
    store.close()


def test_real_store_wins_stale_cache_and_prevents_direct_latency(stale_store):
    from ophion.gtkui.controllers.host_page import HostPageController
    host, manager = stale_store
    cached = Mock(return_value=host)
    with pytest.raises(ValueError, match='native interactive'):
        require_current(host, cached, manager)
    cached.assert_not_called()
    controller = SimpleNamespace(win=SimpleNamespace(manager=manager))
    assert HostPageController.latency_key(controller, host) is None


@pytest.mark.parametrize('consumer', ['run', 'tunnel'])
def test_current_store_blocks_batch_consumers_before_credential_lookup(stale_store, consumer):
    from ophion.gtkui.controllers.multirun import MultiRunController
    from ophion.gtkui.controllers.tunnels import TunnelController
    host, manager = stale_store
    creds = Mock()
    controller = SimpleNamespace(win=SimpleNamespace(manager=manager, creds=creds),
                                 host=lambda _: host, host_by_key=lambda: {'target': host})
    with pytest.raises(ValueError, match='native interactive'):
        if consumer == 'run':
            MultiRunController.connect(controller, SimpleNamespace(key='target'), 1)
        else:
            TunnelController._connect(controller, 'target')
    assert creds.mock_calls == []


def test_linked_commands_cannot_be_copied_as_direct_targets():
    from ophion.ssh_command import build_ssh_command, build_connection_option_args
    from ophion.host_utils import build_scp_command
    from ophion.gtkui.host_facts import ssh_command_text, uses_proxy
    for value in (None, [], ['missing']):
        host = linked(value)
        for builder in (build_ssh_command, build_scp_command):
            with pytest.raises(ValueError, match='native interactive'):
                builder(host)
        assert ssh_command_text(host, 'synthetic') == ''
        assert uses_proxy(host)
    with pytest.raises(ValueError, match='native interactive'):
        build_connection_option_args({'proxycommand': GUARD})
    assert build_ssh_command(HostEntry('direct', {})) == ['ssh', 'direct']


def test_rdp_tunnel_uses_current_store_before_secret_resolution(stale_store):
    from ophion.gtkui.controllers.session_controller import SessionController
    host, manager = stale_store
    creds = Mock()
    controller = SimpleNamespace(win=SimpleNamespace(manager=manager, creds=creds), inventory_host=lambda _: host)
    with pytest.raises(ValueError, match='native interactive'):
        SessionController.rdp_tunnel_backend(controller, host.id)
    assert creds.mock_calls == []


def test_key_verification_uses_current_store_before_backend_or_passphrase(stale_store, monkeypatch):
    from ophion.gtkui.dialogs import ssh_keys_deploy as deploy
    host, manager = stale_store
    monkeypatch.setattr(deploy, 'same_inventory', lambda *_: True)
    creds, keys = Mock(), Mock()
    dialog = SimpleNamespace(win=SimpleNamespace(manager=manager, creds=creds, ssh_keys=keys),
                             _hosts=lambda: {'target': host}, presentation=SimpleNamespace(
                                 source=object(), identities={'target': deploy.host_identity(host)}))
    verify = deploy.DeployKeyDialog._verify(dialog, SimpleNamespace(path='/synthetic/key'))
    with pytest.raises(ValueError, match='native interactive'):
        verify(SimpleNamespace(key='target'), 1)
    assert creds.mock_calls == [] and keys.mock_calls == []


def test_host_dialog_probe_rejects_stale_direct_draft_before_credential_access(stale_store):
    from ophion.gtkui.controllers.host_actions import HostActions
    host, manager = stale_store
    controller = SimpleNamespace(win=SimpleNamespace(manager=manager))
    # No credential_store port: reaching it would fail rather than accidentally pass.
    with pytest.raises(ValueError, match='native interactive'):
        HostActions.transfer_backend(controller, host, None)
