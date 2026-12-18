"""Manual ProxyJump selection and OpenSSH argument audit without a GUI or connection."""
import os
import subprocess
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from ophion.config import ConfigManager, HostEntry
from ophion.gtkui.controllers import linked_session, temporary_connection
from ophion.gtkui.controllers.credentials_controller import CredentialController
from ophion.gtkui.controllers.session_controller import SessionController
from ophion.gtkui.terminal.spawn import TabSpawn
from ophion.inventory.manager import StoreConfigManager
from ophion.inventory.store import InventoryStore, NewHost
from ophion.ssh_command import build_ssh_command, has_proxy_route, manual_jump
from tests.test_credentials import make_store


JUMP = 'hopuser@jump.invalid:2223,next.invalid'
ADDRESS = 'target.invalid'


@pytest.mark.parametrize('prefer_paramiko', [False, True])
@pytest.mark.parametrize('source', ['store', 'folder', 'temporary-saved', 'temporary-manual'])
def test_manual_jump_starts_native_after_identity_and_presenter(tmp_path, monkeypatch, source, prefer_paramiko):
    registry = make_store(tmp_path)
    credential = registry.add('Example', 'bound-user', '')
    options = {'HostName': ADDRESS, 'Port': '2202', 'User': 'configured-user', 'ProxyJump': JUMP}
    if source == 'store':
        store = InventoryStore(tmp_path / 'inventory.db')
        try:
            group = store.create_group(None, 'Example')
            store.add_host(NewHost(group.id, 'destination', hostname=ADDRESS, port=2202, user='configured-user',
                                   options={'ProxyJump': JUMP}))
        finally:
            store.close()
        store = InventoryStore(tmp_path / 'inventory.db')
        manager = StoreConfigManager(store)
    else:
        store = None
        file = tmp_path / 'inventory.conf'
        file.write_text('Host destination\n' + ''.join(f'  {k} {v}\n' for k, v in options.items()))
        manager = ConfigManager(file)
    try:
        win = SimpleNamespace(manager=manager, _settings=SimpleNamespace(use_paramiko_vte=prefer_paramiko),
                              _notify=Mock(), _credential_store=registry, _secure_store=SimpleNamespace(get=Mock()))
        creds = win.creds = CredentialController(win)
        host, = [row for group in manager.tree.values() for child in group.values() for row in child.hosts]
        if source.startswith('temporary'):
            host = temporary_connection.temporary_host(creds, host, credential.id if source == 'temporary-saved' else None)
            assert host.id == ''
        else:
            registry.bind_host(creds.credential_key(host), credential.id)
        read = Mock(return_value=None)
        monkeypatch.setattr(registry, 'get_password', read)
        bind = Mock(wraps=linked_session.bind)
        monkeypatch.setattr(linked_session, 'bind', bind)
        owner = SessionController(win)
        owner.bind_tab_status = Mock()
        owner.open_host_paramiko = Mock(return_value=None)
        owner.start_session_tunnels = Mock()
        begins = []

        def new_terminal(resolved, *, autostart, password_provider, **kwargs):
            tab = SimpleNamespace(_host=resolved, _paramiko_mode=not autostart)
            def begin():
                assert not tab._paramiko_mode and callable(tab._connection_failure_presenter)
                owner.bind_tab_status.assert_called_once_with(tab, resolved)
                assert password_provider.deferred_linked_start
                begins.append(resolved)
            tab._begin_connect = begin
            return tab

        win.terminal_tabs = SimpleNamespace(new_terminal=Mock(side_effect=new_terminal))
        assert owner.open_ssh_host(host) == host.alias
        owner.open_host_paramiko.assert_not_called()
        read.assert_not_called()
        win._secure_store.get.assert_not_called()
        assert len(begins) == 1
        resolved = begins[0]
        assert win.terminal_tabs.new_terminal.call_args.kwargs['autostart'] is False
        if source == 'temporary-saved':
            assert bind.call_args.args[:2] == (owner, host)
            assert resolved.credential_reference == credential.id and resolved.id == ''
        expected_user = 'configured-user' if source == 'temporary-manual' else 'bound-user'
        assert resolved.option('user') == expected_user
        args = TabSpawn(SimpleNamespace(_host=resolved), SimpleNamespace(build_ssh_command=build_ssh_command))._ssh_arguments()
        assert args == ['ssh', '-p', '2202', '-J', JUMP, f'{expected_user}@{ADDRESS}']
    finally:
        if store is not None:
            store.close()


@pytest.mark.parametrize('route,expected', [
    ({'ProxyJump': JUMP}, ['-J', JUMP]),
    ({'proxy_jump': JUMP}, ['-J', JUMP]),
    ({'ProxyCommand': None, 'proxyjump': JUMP}, ['-J', JUMP]),
    ({'jump_host': JUMP}, ['-J', JUMP]),
    ({'ProxyJump': JUMP, 'ProxyCommand': '/synthetic/manual-proxy %h %p'}, ['-o', 'ProxyCommand=/synthetic/manual-proxy %h %p']),
    ({'ProxyJump': JUMP, 'ProxyCommand': 'none'}, ['-o', 'ProxyCommand=none']),
    ({'ProxyJump': 'none'}, ['-J', 'none']),
])
def test_native_effective_route_argv(tmp_path, route, expected):
    # -G with an empty config evaluates the options locally. No child SSH,
    # DNS canonicalization, proxy program, key lookup or transport is launched.
    host = HostEntry('display-alias', options={'hostname': ADDRESS, 'user': 'destination-user', 'port': '2202', **route})
    command = build_ssh_command(host)
    assert command == ['ssh', '-p', '2202', *expected, 'destination-user@target.invalid']
    check = subprocess.run([command[0], '-G', '-F', os.devnull, *command[1:]], capture_output=True, text=True,
                           timeout=5, check=True, env={'PATH': os.defpath, 'LC_ALL': 'C', 'HOME': str(tmp_path)})
    config = dict(line.split(' ', 1) for line in check.stdout.splitlines())
    assert (config['hostname'], config['port'], config['user']) == (ADDRESS, '2202', 'destination-user')
    active_jump = expected == ['-J', JUMP]
    assert (manual_jump(host) == JUMP) is active_jump
    assert has_proxy_route(host) is (active_jump or bool(config.get('proxycommand')))
    assert config.get('proxyjump') == (JUMP if active_jump else None)
    assert config.get('proxycommand') == ('/synthetic/manual-proxy %h %p' if '/synthetic/manual-proxy %h %p' in expected[-1] else None)
