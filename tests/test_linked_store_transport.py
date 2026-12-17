"""A saved Store route, its bound identities and real OpenSSH, without a GTK window."""
from contextlib import ExitStack
from functools import partial
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pexpect
import pytest

from ophion.auth_flow import PasswordFlow
from ophion.config import HostEntry
from ophion.gtkui import gtk_terminal
from ophion.gtkui.controllers import linked_session, split_connection
from ophion.gtkui.controllers.credentials_controller import CredentialController
from ophion.gtkui.terminal.spawn import TabSpawn
from ophion.inventory.linked_routes import with_links
from ophion.inventory.manager import StoreConfigManager
from ophion.inventory.route_save import capture, save
from ophion.inventory.store import InventoryStore, NewHost
from ophion.linked_ssh import prepare
from tests.fake_sftp import FakeSftpServer
from tests.test_credentials import make_store
from tests.test_proxyjump_route import Route


@pytest.fixture
def session(tmp_path, monkeypatch):
    env = {"HOME": str(tmp_path), "XDG_RUNTIME_DIR": str(tmp_path), "LC_ALL": "C",
           "PATH": os.defpath, "SSHPASS": "synthetic-must-be-removed"}
    with ExitStack() as stack:
        stack.enter_context(patch.dict(os.environ, env, clear=True))
        route = Route(tmp_path, stack, aliases=True)
        # Host-specific address, port and user must come exclusively from the
        # Store/credential records. Retain only the isolated fixture trust policy.
        route.config.write_text("Host *\n" + route.config.read_text().split("Host *\n", 1)[1])
        route.config.chmod(0o600)
        hop_name, hop, hop_user, hop_password, hop_key = route.nodes[0]
        dest_name, destination, dest_user, dest_password, dest_key = route.nodes[1]

        store = InventoryStore(tmp_path / "inventory.db")
        stack.callback(store.close)
        group = store.create_group(None, "Synthetic")
        jump = store.add_host(NewHost(group.id, hop_name, hostname="127.0.0.1", port=hop.port,
                                     user="unbound-hop-user", options={"hostkeyalias": hop_key}))
        manager = StoreConfigManager(store)
        draft = HostEntry(dest_name, options={"hostname": "127.0.0.1", "port": str(destination.port),
                                             "user": "unbound-destination-user", "hostkeyalias": dest_key})
        target = with_links(draft, [jump.id])
        saved, message = save(manager, capture(manager, group.name, ""), target)
        assert saved, message
        assert target.id and store.get_host(target.id).metadata == target.metadata

        registry = make_store(tmp_path)
        hop_credential = registry.add("Fixture jump", hop_user, hop_password)
        dest_credential = registry.add("Fixture destination", dest_user, dest_password)
        registry.bind_many({jump.id: hop_credential.id, target.id: dest_credential.id})
        win = SimpleNamespace(manager=manager, _credential_store=registry)
        win.creds = CredentialController(win)
        # Manual native prompts receive independent answers. No password read
        # or automatic shared-terminal feed is authorized by this route.
        read_password = Mock(side_effect=AssertionError("unexpected automatic credential read"))
        monkeypatch.setattr(registry, "get_password", read_password)
        owner = SimpleNamespace(win=win)
        provider = linked_session.bind(owner, target, read_password)

        def make_tab(host, bound_provider, profile=None):
            tab = SimpleNamespace(host=host, _host=host, _password_provider=bound_provider, _terminal=object(),
                                  _profile=profile, _flow=PasswordFlow(host.alias), _preflight_generation=0,
                                  _set_status=Mock(), _stop_auth_sources=Mock(), _destroyed=False,
                                  _reset_attempt_state=Mock(), _password_for_attempt=read_password,
                                  _connection_failure_presenter=Mock(), emit=Mock())
            stack.callback(linked_session.release, tab)
            return tab

        tab = make_tab(target, provider)
        monkeypatch.setattr(linked_session, "prepare", partial(prepare, user_config=route.config,
                                                                system_config=tmp_path / "unused-global"))
        tasks = []
        idles = []
        monkeypatch.setattr(linked_session, "run_task", lambda fn, **callbacks: tasks.append((fn, callbacks)))
        monkeypatch.setattr(linked_session.connection_lifecycle.GLib, "idle_add",
                            lambda fn: idles.append(fn) or len(idles))
        children = []
        configs = []

        def spawn(command, argv, envv):
            child_env = dict(item.split("=", 1) for item in envv)
            assert "SSHPASS" not in child_env and child_env["SSH_ASKPASS_REQUIRE"] == "never"
            config = Path(argv[argv.index("-F") + 1])
            assert config.is_file()
            for secret in (hop_password, dest_password):
                assert not any(secret in arg for arg in (*argv, *envv))
                assert not any(secret in leg.read_text() for leg in config.parent.glob("leg-*.conf"))
            configs.append(config)
            child = pexpect.spawn(argv[0], [*argv[1:], command], env=child_env,
                                  encoding="utf-8", timeout=8, echo=False)
            stack.callback(child.close, force=True)
            children.append(child)

        def connect(page, command="printf OPHION_ROUTE_OK"):
            page._start_child = partial(spawn, command)
            TabSpawn(page, gtk_terminal)._spawn()
            assert len(tasks) == 1
            fn, callbacks = tasks.pop()
            callbacks["on_result"](fn())
            assert page._connection_failure is None and page._auth_method == "sentinel"
            return children[-1]

        def move_jump():
            moved_dir = tmp_path / "moved"
            moved_dir.mkdir()
            moved = stack.enter_context(FakeSftpServer(moved_dir, users={hop_user: hop_password}, host_key=hop.host_key))
            store.update_host(jump.id, port=moved.port, alias="renamed-jump")
            return moved

        yield SimpleNamespace(route=route, connect=connect, tab=tab, move_jump=move_jump, owner=owner,
                              target=target, make_tab=make_tab, configs=configs, children=children,
                              store=store, jump=jump, tasks=tasks, idles=idles)
        read_password.assert_not_called()


def test_store_link_real_ssh_reconnect_and_missing_hop(session):
    route, tab = session.route, session.tab
    hop, destination = route.nodes[0][1], route.nodes[1][1]
    configs = session.configs
    first = session.connect(tab)
    for index in (0, 1):
        route.trust(first, index)
        route.authenticate(first, index)
    route.success(first)
    route.keys([0, 1])
    assert tab._marker.is_file()

    # Simulate the same bastion moving ports, keeping its real host key.
    # The original endpoint remains live so use of stale settings is observable.
    known_before = route.known.read_bytes()
    moved = session.move_jump()
    second = session.connect(tab)
    assert configs[1] != configs[0] and not configs[0].exists()
    route.authenticate(second, 0)
    route.authenticate(second, 1)
    second.expect_exact("OPHION_ROUTE_OK")
    second.expect(pexpect.EOF)
    second.close()
    assert second.exitstatus == 0 and tab._marker.is_file()
    assert (hop.password_attempts, moved.password_attempts, destination.password_attempts) == (1, 1, 2)
    assert set(moved.forwards.values()) == {("127.0.0.1", destination.port)}
    assert not moved.sessions_opened and destination.exec_commands == ["printf OPHION_ROUTE_OK"] * 2
    assert route.known.read_bytes() == known_before

    store, jump = session.store, session.jump
    store.delete_hosts([jump.id])
    replacement = store.add_host(NewHost(jump.group_id, "renamed-jump", hostname="127.0.0.1", port=moved.port))
    assert replacement.id != jump.id
    TabSpawn(tab, gtk_terminal)._spawn()
    assert not configs[1].exists() and not session.tasks and len(session.children) == 2
    tab._connection_failure_presenter.assert_called_once()
    assert tab._connection_failure.kind == "route"
    assert len(session.idles) == 1
    session.idles.pop()()
    tab.emit.assert_called_once_with("session-closed", session.target.alias, False)


def test_split_reads_changed_store_with_its_own_provider_and_leaves_parent_live(session):
    route, parent = session.route, session.tab
    split_connection.bind_split_connection(session.owner, parent, session.target, parent._password_provider,
                                           Mock(side_effect=AssertionError("unexpected permission override")))
    parent_command = 'printf PARENT_READY; IFS= read -r answer && printf "PARENT_ACK_%s" "$answer"'
    first = session.connect(parent, parent_command)
    for index in (0, 1):
        route.trust(first, index)
        route.authenticate(first, index)
    first.expect_exact("PARENT_READY")
    parent_attempt, parent_generation = parent._linked_attempt, parent._connection_generation

    moved = session.move_jump()
    session.store.update_host(session.target.id, alias="renamed-destination")
    host, provider, profile = parent._prepare_split_connection()
    assert host.id == parent.host.id and host.alias == "renamed-destination" != parent.host.alias
    assert provider is not parent._password_provider
    assert provider.inventory_route is not parent._password_provider.inventory_route
    child = session.make_tab(host, provider, profile)
    second = session.connect(child)
    assert child._linked_attempt is not parent_attempt
    route.authenticate(second, 0)
    route.authenticate(second, 1)
    second.expect_exact("OPHION_ROUTE_OK")
    second.expect(pexpect.EOF)
    second.close()
    assert second.exitstatus == 0 and child._marker.is_file()
    assert (route.nodes[0][1].password_attempts, moved.password_attempts, route.nodes[1][1].password_attempts) == (1, 1, 2)
    assert set(moved.forwards.values()) == {("127.0.0.1", route.nodes[1][1].port)}

    linked_session.release(child)
    assert not session.configs[1].exists() and session.configs[0].is_file()
    assert parent._linked_attempt is parent_attempt and parent._connection_generation is parent_generation
    assert first.isalive()
    first.sendline("still-live")
    first.expect_exact("PARENT_ACK_still-live")
    first.expect(pexpect.EOF)
    first.close()
    assert first.exitstatus == 0
