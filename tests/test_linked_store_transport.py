"""A saved Store route, its bound identities and real OpenSSH, without a GTK window."""
from contextlib import ExitStack
from functools import partial
import os
from pathlib import Path
from types import SimpleNamespace
from threading import Thread
from unittest.mock import Mock, patch

import pexpect
import pytest

from ophion.auth_flow import PasswordFlow
from ophion.config import HostEntry
from ophion.gtkui import gtk_terminal
from ophion.gtkui.controllers import connection_errors, linked_session, split_connection
from ophion.gtkui.controllers.credentials_controller import CredentialController
from ophion.gtkui.controllers.session_controller import SessionController
from ophion.gtkui.controllers.tree import TreeController
from ophion.gtkui.terminal.auth import TabAuth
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
def session(tmp_path, monkeypatch, request):
    # An unreviewed client permits already trusted keys and native password
    # entry only. Reviewed-client trust decisions have separate transport tests.
    monkeypatch.setattr("ophion.linked_ssh.password_client_supported", lambda _program: None)
    env = {"HOME": str(tmp_path), "XDG_RUNTIME_DIR": str(tmp_path), "LC_ALL": "C",
           "PATH": os.defpath, "SSHPASS": "synthetic-must-be-removed"}
    with ExitStack() as stack:
        stack.enter_context(patch.dict(os.environ, env, clear=True))
        scenario = getattr(request, "param", 1)
        hash_names = scenario == "quoted-hash"
        route = Route(tmp_path, stack, hops=1 if hash_names else scenario, aliases=True)
        # Host-specific address, port and user must come exclusively from the
        # Store/credential records. Retain only the isolated fixture trust policy.
        route.config.write_text("Host *\n" + route.config.read_text().split("Host *\n", 1)[1])
        route.config.chmod(0o600)
        hop_name, hop, hop_user, hop_password, hop_key = route.nodes[0]
        dest_name, destination, dest_user, dest_password, dest_key = route.nodes[-1]

        store = InventoryStore(tmp_path / "inventory.db")
        stack.callback(store.close)
        group = store.create_group(None, "Synthetic #1" if hash_names else "Synthetic")
        jump = store.add_host(NewHost(group.id, hop_name, hostname="127.0.0.1", port=hop.port,
                                     user="unbound-hop-user", options={"hostkeyalias": hop_key}))
        manager = StoreConfigManager(store)
        draft = HostEntry("Destination #2" if hash_names else dest_name, options={"hostname": "127.0.0.1", "port": str(destination.port),
                                             "user": "unbound-destination-user", "hostkeyalias": dest_key})
        previous_id = jump.id
        binding_rows = [(jump.id, hop_user, hop_password)]
        for alias, server, user, password, key in route.nodes[1:-1]:
            middle = with_links(HostEntry(alias, options={"hostname": "127.0.0.1", "port": str(server.port),
                                                          "hostkeyalias": key}), [previous_id])
            saved, message = save(manager, capture(manager, group.name, ""), middle)
            assert saved, message
            previous_id = middle.id
            binding_rows.append((middle.id, user, password))
        target = with_links(draft, [previous_id])
        saved, message = save(manager, capture(manager, group.name, ""), target)
        assert saved, message
        assert target.id and store.get_host(target.id).metadata == target.metadata

        registry = make_store(tmp_path)
        binding_rows.append((target.id, dest_user, dest_password))
        for host_id, user, password in binding_rows:
            registry.bind_host(host_id, registry.add(f"Fixture {user}", user, password).id)
        win = SimpleNamespace(manager=manager, _credential_store=registry)
        win.creds = CredentialController(win)
        # Manual native prompts receive independent answers. No password read
        # or automatic shared-terminal feed is authorized by this route.
        read_password = Mock(side_effect=AssertionError("unexpected automatic credential read"))
        monkeypatch.setattr(registry, "get_password", read_password)
        owner = SimpleNamespace(win=win)
        provider = linked_session.bind(owner, target, read_password)

        class HeadlessPage(SimpleNamespace):
            # Real GObjects use object identity for the controller's connector map.
            __hash__ = object.__hash__
            __eq__ = object.__eq__

        def make_tab(host, bound_provider, profile=None):
            tab = HeadlessPage(host=host, _host=host, _password_provider=bound_provider, _terminal=object(),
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
            for _, _, secret in binding_rows:
                assert not any(secret in arg for arg in (*argv, *envv))
                assert not any(secret in leg.read_text() for leg in config.parent.glob("leg-*.conf"))
            configs.append(config)
            args = argv[1:] if command is None else [*argv[1:], command]
            child = pexpect.spawn(argv[0], args, env=child_env,
                                  encoding="utf-8", timeout=8, echo=False)
            stack.callback(child.close, force=True)
            children.append(child)
            return child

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
                              target=target, make_tab=make_tab, spawn=spawn, configs=configs, children=children,
                              store=store, jump=jump, tasks=tasks, idles=idles)
        read_password.assert_not_called()


def seed_exact_route_keys(route):
    """Establish fixture trust before launching a known-only legacy client."""
    for index in range(len(route.nodes)):
        route.seed(index)
    route.keys(range(len(route.nodes)))
    return route.known.read_bytes()


def test_store_link_real_ssh_reconnect_and_missing_hop(session):
    route, tab = session.route, session.tab
    hop, destination = route.nodes[0][1], route.nodes[1][1]
    configs = session.configs
    known_before = seed_exact_route_keys(route)
    first = session.connect(tab)
    for index in (0, 1):
        route.authenticate(first, index)
    route.success(first)
    route.keys([0, 1])
    assert tab._marker.is_file()
    assert route.known.read_bytes() == known_before

    # Simulate the same bastion moving ports, keeping its real host key.
    # The original endpoint remains live so use of stale settings is observable.
    moved = session.move_jump()
    assert moved.host_key == hop.host_key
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
    known_before = seed_exact_route_keys(route)
    split_connection.bind_split_connection(session.owner, parent, session.target, parent._password_provider,
                                           Mock(side_effect=AssertionError("unexpected permission override")))
    parent_command = 'printf PARENT_READY; IFS= read -r answer && printf "PARENT_ACK_%s" "$answer"'
    first = session.connect(parent, parent_command)
    for index in (0, 1):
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
    assert route.known.read_bytes() == known_before


@pytest.fixture
def selected(session, monkeypatch, tmp_path):
    """Use the production Connect action with headless selection and notebook ports."""
    store = InventoryStore(tmp_path / "inventory.db")
    win = session.owner.win
    try:
        win.manager = StoreConfigManager(store)
        host = next(h for groups in win.manager.tree.values() for group in groups.values()
                    for h in group.hosts if h.id == session.target.id)
        win.sessions = SessionController(win)
        win._settings = SimpleNamespace(use_paramiko_vte=True)
        win.closing = False
        win._notify = Mock()
        win.tree = SimpleNamespace(current_item_is_read_only=lambda: False, selected_hosts=lambda: [host],
                                   coerce_host=partial(TreeController.coerce_host, None))
        pages = []
        presented = Mock()
        monkeypatch.setattr(connection_errors, "present", presented)

        def new_terminal(resolved, *, autostart, profile, password_provider, password_service):
            assert password_service is win.creds
            page = session.make_tab(resolved, password_provider, profile)
            page.connect = Mock()
            page._paramiko_mode = not autostart
            page._retry_timeout_id = 0
            page._close_password_dialog = Mock()
            spawn = TabSpawn(page, gtk_terminal)
            page._spawn = spawn._spawn
            page._begin_connect = TabAuth(page, gtk_terminal)._begin_connect
            page._start_child = spawn._start_child
            page._reveal_banner = Mock()
            page.focus_terminal = Mock()
            page._reconnect_button = Mock()
            page._start_password_prompt_poll = Mock()
            page._watch_authentication = Mock()
            page._terminal = Mock()

            def spawn_async(pty_flags, cwd, argv, envv, flags, setup, setup_data, timeout,
                            cancellable, completed, data):
                # Substitute only the VTE launch port. Pass its actual argument
                # vector and environment through to the OpenSSH process.
                assert cwd is None and flags == gtk_terminal._SSH_SPAWN_FLAGS
                child = session.spawn(None, argv, envv)
                completed(page._terminal, child.pid, None, data)

            page._terminal.spawn_async.side_effect = spawn_async
            pages.append(page)
            if autostart:
                page._begin_connect()
            return page

        win.terminal_tabs = SimpleNamespace(new_terminal=new_terminal)
        yield SimpleNamespace(win=win, host=host, pages=pages, store=store, presented=presented)
    finally:
        store.close()


@pytest.fixture
def shell_requests(monkeypatch):
    from tests.fake_sftp import _Server

    shell_requests = []

    def shell(server, channel):
        shell_requests.append(server.owner)

        def respond():
            channel.settimeout(6)
            channel.sendall(b"FIXTURE SHELL READY\r\n")
            with channel.makefile("rb") as stream:
                if stream.readline().strip() == b"synthetic-session-check":
                    channel.sendall(b"SESSION CHECK OK\r\n")
            channel.send_exit_status(0)
            channel.close()

        Thread(target=respond, daemon=True).start()
        return True

    monkeypatch.setattr(_Server, "check_channel_shell_request", shell)
    return shell_requests


def finish_shell(child):
    child.expect_exact("FIXTURE SHELL READY")
    child.sendline("synthetic-session-check")
    child.expect_exact("SESSION CHECK OK")
    child.expect(pexpect.EOF)
    child.close()
    assert child.exitstatus == 0


@pytest.mark.parametrize("session", [2], indirect=True)
@pytest.mark.parametrize("prefer_paramiko", [True, False])
def test_selected_saved_inherited_route_opens_native_interactive_shell(session, selected, shell_requests,
                                                                      prefer_paramiko):
    route = session.route
    known_before = seed_exact_route_keys(route)
    selected.win._settings.use_paramiko_vte = prefer_paramiko
    assert selected.host is not session.target
    selected.win.sessions.connect_selected()
    assert len(selected.pages) == 1
    page = selected.pages[0]
    assert len(session.tasks) == 1, getattr(page, "_connection_failure", None)
    configure, callbacks = session.tasks.pop()
    callbacks["on_result"](configure())
    assert len(session.children) == 1
    process = session.children[0]
    assert page._child_pid == process.pid and page._session_active
    for index in range(3):
        route.authenticate(process, index)
    finish_shell(process)
    route.keys(range(3))
    assert route.known.read_bytes() == known_before
    servers = [node[1] for node in route.nodes]
    assert shell_requests == [servers[-1]] and servers[-1].pty_requests == 1
    assert [server.password_attempts for server in servers] == [1, 1, 1]
    assert [server.sessions_opened for server in servers] == [0, 0, 1]
    for origin, target in zip(servers, servers[1:]):
        assert set(origin.forwards.values()) == {("127.0.0.1", target.port)}
    assert page._marker.is_file()
    if prefer_paramiko:
        moved = session.move_jump()
        old_attempt = page._linked_attempt
        # The PTY process has exited. Supply the idle VTE resource state to
        # the real tab reconnect entry point on the same selected page.
        page._session_active = False
        page._child_pid = 0
        page._paramiko_reconnect = Mock(side_effect=AssertionError("unexpected Paramiko reconnect"))
        gtk_terminal.TerminalTab.reconnect(page)
        configure, callbacks = session.tasks.pop()
        callbacks["on_result"](configure())
        assert page._linked_attempt is not old_attempt
        assert len(session.children) == 2 and not session.configs[0].exists()
        process = session.children[-1]
        for index in range(3):
            route.authenticate(process, index)
        finish_shell(process)
        assert shell_requests == [servers[-1]] * 2 and servers[-1].pty_requests == 2
        assert [server.password_attempts for server in servers] == [1, 2, 2]
        assert moved.password_attempts == 1 and moved.sessions_opened == 0
        assert set(moved.forwards.values()) == {("127.0.0.1", servers[1].port)}
        assert route.known.read_bytes() == known_before and page._marker.is_file()
        page._paramiko_reconnect.assert_not_called()
    selected.presented.assert_not_called()


def test_explicit_paramiko_consumer_rejects_link_before_any_connection(session, selected):
    tab = selected.win.sessions.open_host_paramiko(selected.host)
    assert tab._connection_failure.kind == "route"
    assert not session.tasks and not session.children
    assert not selected.win.sessions.paramiko_connectors
    assert all(node[1].password_attempts == node[1].sessions_opened == 0 for node in session.route.nodes)
    selected.presented.assert_called_once()


@pytest.mark.parametrize("change", ["new-attempt", "missing-hop"])
def test_selected_attempt_rechecks_original_generation_and_reachable_hop(session, selected, change):
    selected.win._settings.use_paramiko_vte = False
    selected.win.sessions.connect_selected()
    page, = selected.pages
    configure, callbacks = session.tasks.pop()
    result = configure()
    directory = page._linked_attempt.lease.directory
    assert directory.is_dir()
    if change == "new-attempt":
        linked_session.connection_lifecycle.begin(page)
    else:
        selected.store.delete_hosts([session.jump.id])
    callbacks["on_result"](result)
    assert not directory.exists() and not session.children
    assert all(node[1].password_attempts == node[1].sessions_opened == 0 for node in session.route.nodes)
    if change == "new-attempt":
        assert page._connection_failure is None
        selected.presented.assert_not_called()
    else:
        assert page._connection_failure.kind == "route"
        selected.presented.assert_called_once()


@pytest.mark.parametrize("session", ["quoted-hash"], indirect=True)
@pytest.mark.parametrize("deny_jump", [False, True], ids=["accepted", "jump-denied"])
def test_selected_route_uses_literal_hash_in_included_trust_path(session, selected, shell_requests, deny_jump):
    route = session.route
    assert selected.host.alias == "Destination #2"
    assert selected.store.get_group(session.jump.group_id).name == "Synthetic #1"
    default_known = route.known
    route.known = route.root / "known#hosts"
    included = route.root / "trust.conf"
    included.touch(mode=0o600)
    included.write_text(f'UserKnownHostsFile "{route.known}" # fixture trust file\n')
    original = route.config.read_text()
    rule = f'UserKnownHostsFile "{default_known}"'
    assert original.count(rule) == 1
    route.config.write_text(original.replace(rule, f'Include "{included}"'))
    known_before = seed_exact_route_keys(route)
    selected.win.sessions.connect_selected()
    page, = selected.pages
    configure, callbacks = session.tasks.pop()
    try:
        result = configure()
    except Exception as exc:
        callbacks["on_error"](exc)
    else:
        callbacks["on_result"](result)
    assert page._connection_failure is None, page._connection_failure
    child, = session.children
    jump, destination = (node[1] for node in route.nodes)
    if deny_jump:
        child.expect_exact(f"{route.nodes[0][2]}@{route.nodes[0][4]}'s password:")
        assert "Are you sure you want to continue connecting" not in child.before
        child.sendline("synthetic-denied")
        child.expect_exact("Permission denied")
        child.expect(pexpect.EOF)
        child.close()
        assert child.exitstatus == 255 and jump.password_attempts == 1
        assert not jump.forwards and not destination._transports
        assert destination.password_attempts == destination.sessions_opened == 0
        assert not shell_requests and not page._marker.exists()
    else:
        route.authenticate(child, 0)
        route.authenticate(child, 1)
        finish_shell(child)
        assert set(jump.forwards.values()) == {("127.0.0.1", destination.port)}
        assert jump.password_attempts == destination.password_attempts == 1
        assert shell_requests == [destination] and destination.pty_requests == 1
        assert page._marker.is_file()
    route.keys([0, 1])
    assert route.known.read_bytes() == known_before
    assert not default_known.exists() and not (route.root / "known").exists()
