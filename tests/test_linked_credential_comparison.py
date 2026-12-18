"""Compare native password ownership across a checked route edit on one Store UUID.

Real CredentialStore with an in-memory keyring, CredentialController, session
preparation, TabSpawn and OpenSSH. Both keys are pretrusted. The headless
ports run private route preparation synchronously. Automatic direct and
linked login uses a real VTE PTY and the GLib owner context. A fixed remote printf proves login.
"""
from contextlib import ExitStack
from functools import partial
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pexpect
import pytest

from ophion.gtkui.controllers import linked_session
from ophion.gtkui.controllers.credentials_controller import CredentialController
from ophion.inventory.linked_routes import with_links
from ophion.inventory.manager import StoreConfigManager
from ophion.inventory.route_save import capture, save
from ophion.inventory.route_validation import host_entry
from ophion.inventory.store import InventoryStore, NewHost
from ophion.linked_ssh import password_client_supported, prepare, prepare_direct
from tests.test_credentials import make_store
from tests.test_linked_saved_transport import TerminalPort, attach_terminal, make_page
from tests.test_proxyjump_route import Route


@pytest.mark.parametrize("automatic", [False, True], ids=["unreviewed-client-manual", "saved-password"])
def test_bound_destination_direct_and_through_inventory_jump(tmp_path, monkeypatch, automatic):
    with ExitStack() as stack:
        stack.enter_context(patch.dict(os.environ, {"HOME": str(tmp_path), "PATH": os.defpath,
                            "LC_ALL": "C", "XDG_RUNTIME_DIR": str(tmp_path)}, clear=True))
        route = Route(tmp_path, stack, aliases=True)
        route.config.chmod(0o600)
        store = InventoryStore(tmp_path / "inventory.db")
        stack.callback(store.close)
        group = store.create_group(None, "Comparison")
        registry = make_store(tmp_path)
        hosts = []
        for index, (name, server, user, secret, key_alias) in enumerate(route.nodes):
            route.seed(index)
            row = store.add_host(NewHost(group.id, name, hostname="127.0.0.1", port=server.port,
                                         user="unbound", options={"hostkeyalias": key_alias}))
            registry.bind_host(row.id, registry.add(name, user, secret).id)
            hosts.append(host_entry(row))
        hop, destination = hosts
        manager = StoreConfigManager(store)
        win = SimpleNamespace(manager=manager, _credential_store=registry)
        win.creds = CredentialController(win)
        owner = SimpleNamespace(win=win)
        known_before = route.known.read_bytes()
        credential_id = registry.binding_for_host(destination.id)
        get_password = Mock(wraps=registry.get_password)
        monkeypatch.setattr(registry, "get_password", get_password)
        direct, spawn = make_page(owner, destination)

        class CommandPort(TerminalPort):
            def spawn_async(self, flags, cwd, argv, envv, *rest):
                super().spawn_async(flags, cwd, [*argv, "printf LOGIN_OK"], envv, *rest)

        # The direct half explicitly exercises the reviewed private-channel path.
        # The linked half below retains its independent unreviewed-client control.
        assert password_client_supported("/usr/bin/ssh") is not None
        monkeypatch.setattr(linked_session, "prepare_direct", partial(prepare_direct, user_config=route.config,
                                                                      system_config=tmp_path / "unused-system"))
        monkeypatch.setattr(linked_session, "run_task", lambda fn, **kw: kw["on_result"](fn()))
        direct_terminal = CommandPort([node[3] for node in route.nodes])
        stack.callback(direct_terminal.close)
        stack.callback(linked_session.release, direct)
        attach_terminal(direct, spawn, direct_terminal)
        spawn._spawn()
        direct_terminal.await_exit()
        assert direct_terminal.status == 0 and b"LOGIN_OK" in direct_terminal.output
        assert direct._password_source == "credential" and direct._marker.is_file()
        assert get_password.called and all(call.args == (credential_id,) for call in get_password.call_args_list)
        jump_server, target_server = (node[1] for node in route.nodes)
        assert (jump_server.password_attempts, target_server.password_attempts) == (0, 1)

        linked = with_links(destination, [hop.id])
        saved, message = save(manager, capture(manager, group.name, "", destination), linked)
        assert saved, message
        assert linked.id == destination.id and registry.binding_for_host(linked.id) == credential_id
        if automatic:
            get_password.reset_mock()
        else:
            # An unreviewed SSH client keeps native per-leg manual authentication.
            monkeypatch.setattr("ophion.linked_ssh.password_client_supported", lambda program: False)
            forbidden = Mock(side_effect=AssertionError("manual path requested an automatic password"))
            monkeypatch.setattr(registry, "get_password", forbidden)
        page, linked_spawn = make_page(owner, host_entry(store.get_host(linked.id)))
        stack.callback(linked_session.release, page)
        monkeypatch.setattr(linked_session, "prepare", partial(prepare, user_config=route.config,
                                                               system_config=tmp_path / "unused-system"))
        monkeypatch.setattr(linked_session, "run_task", lambda fn, **kw: kw["on_result"](fn()))

        def linked_child(argv, envv):
            assert Path(argv[0]).name == "ssh"
            env = dict(item.split("=", 1) for item in envv)
            manual_environment = "SSHPASS" not in env and env.get("SSH_ASKPASS_REQUIRE") == "never"
            assert manual_environment
            child = pexpect.spawn(argv[0], [*argv[1:], "printf LOGIN_OK"], env=env,
                                  encoding="utf-8", echo=False, timeout=8)
            stack.callback(child.close, force=True)
            for index in range(2):
                route.authenticate(child, index)
            child.expect_exact("LOGIN_OK")
            child.expect(pexpect.EOF)
            child.close()
            assert child.exitstatus == 0

        if automatic:
            terminal = CommandPort([node[3] for node in route.nodes])
            stack.callback(terminal.close)
            attach_terminal(page, linked_spawn, terminal)
            linked_spawn._spawn()
            terminal.await_exit()
            assert terminal.status == 0 and b"LOGIN_OK" in terminal.output
            assert [call.args for call in get_password.call_args_list] == [
                (registry.binding_for_host(hop.id),), (credential_id,)]
        else:
            page._start_child = linked_child
            linked_spawn._spawn()
            forbidden.assert_not_called()
            assert page._password_source == "manual"
        assert page._marker.is_file()
        assert (jump_server.password_attempts, target_server.password_attempts) == (1, 2)
        assert set(jump_server.forwards.values()) == {("127.0.0.1", target_server.port)}
        assert jump_server.sessions_opened == 0 and target_server.exec_commands == ["printf LOGIN_OK"] * 2
        assert route.known.read_bytes() == known_before
