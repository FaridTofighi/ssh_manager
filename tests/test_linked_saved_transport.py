"""Saved Store passwords through OpenSSH's own askpass requests and a real headless VTE PTY."""
from contextlib import ExitStack
import errno
from functools import partial
import os
from pathlib import Path
import signal
from tempfile import TemporaryDirectory
from threading import get_ident
import time
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from ophion.auth_flow import PasswordFlow
from ophion.gtkui import gtk_terminal
from ophion.gtkui.controllers import linked_session, session_initialization
from ophion.gtkui.controllers.credentials_controller import CredentialController
from ophion.gtkui.controllers.session_controller import SessionController
from ophion.gtkui.controllers.tree import TreeController
from ophion.gtkui.terminal.auth import TabAuth
from ophion.gtkui.terminal.spawn import TabSpawn
from ophion.inventory.linked_routes import with_links
from ophion.inventory.manager import StoreConfigManager
from ophion.inventory.route_save import capture, save
from ophion.inventory.route_validation import host_entry
from ophion.inventory.store import InventoryStore, NewHost
from ophion.linked_ssh import prepare
from tests.fake_sftp import _Server
from tests.test_credentials import make_store
from tests.test_linked_store_transport import shell_requests as shell_requests
from tests.test_proxyjump_route import Route, fingerprint

GLib = gtk_terminal.GLib


def make_page(owner, host):
    resolved, provider = session_initialization.prepare(owner, host)
    return _prepared_page(resolved, provider)


def _prepared_page(resolved, provider):
    page = SimpleNamespace(_host=resolved, _password_provider=provider, _profile=None,
                           _terminal=object(), _flow=PasswordFlow(resolved.alias), _destroyed=False,
                           _session_password=None, _preflight_generation=0, _reset_attempt_state=Mock(),
                           _set_status=Mock())
    auth = TabAuth(page, gtk_terminal)
    spawn = TabSpawn(page, gtk_terminal)
    page._resolve_password = auth._resolve_password
    page._password_for_attempt = auth._password_for_attempt
    page._spawn_command = spawn._spawn_command
    return page, spawn


def _pump_until(predicate, message):
    context = GLib.MainContext.default()
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        context.iteration(False)
        if predicate():
            return
        time.sleep(.002)
    pytest.fail(message)


class TerminalPort:
    """Adapt only the widget-facing VTE API. Never answer authentication prompts."""
    reset = connect = disconnect = staticmethod(lambda *args: None)

    def __init__(self, secrets):
        self.secrets = secrets
        self.pid = self.status = self.pty = None
        self.output = bytearray()
        self.error = None

    def spawn_async(self, pty_flags, cwd, argv, envv, flags, setup, data, timeout, cancel, completed, user):
        self.pid = self.status = self.error = None
        self.output.clear()
        self.config = Path(argv[argv.index("-F") + 1])
        self.private_files_clean()
        assert Path(argv[0]).name == "ssh"
        assert all(key.partition("=")[0] != "SSHPASS" for key in envv)
        self.check_private("\0".join((*argv, *envv)).encode())
        self.pty = gtk_terminal.Vte.Pty.new_sync(pty_flags)
        os.set_blocking(self.pty.get_fd(), False)

        def ready(pty, result, _):
            try:
                success, self.pid = pty.spawn_finish(result)
                assert success and self.pid > 0
                GLib.child_watch_add(GLib.PRIORITY_DEFAULT, self.pid, self.exited)
                completed(self, self.pid, None, user)
            except Exception as exc:
                self.error = exc

        self.pty.spawn_async(cwd, argv, envv, flags, setup, data, timeout, cancel, ready, None)

    def check_private(self, data):
        leaked = any(secret.encode() in data for secret in self.secrets)
        assert not leaked, "Saved credential material escaped the request channel"

    def private_files_clean(self):
        for path in self.config.parent.rglob("*"):
            if path.is_file():
                self.check_private(path.read_bytes())

    def exited(self, _pid, status):
        self.status = os.waitstatus_to_exitcode(status)

    def drain(self):
        if self.error is not None:
            raise self.error
        if self.pty:
            try:
                # Vte.Pty enables TIOCPKT. A zero header precedes data packets.
                packet = os.read(self.pty.get_fd(), 65536)
                if packet.startswith(b"\0"):
                    self.output.extend(packet[1:])
            except BlockingIOError:
                pass
            except OSError as exc:
                if exc.errno != errno.EIO:
                    raise
        self.check_private(self.output)

    def await_shell(self, *, keep_open=False):
        def ready():
            self.drain()
            if b"FIXTURE SHELL READY" in self.output:
                return True
            assert self.status is None, "SSH exited before the shell opened"
            assert b"'s password:" not in self.output, "SSH requested manual terminal password input"
            return False

        _pump_until(ready, "Timed out waiting for the authenticated SSH shell")
        self.private_files_clean()
        if not keep_open:
            self.finish_shell()

    def finish_shell(self):
        os.write(self.pty.get_fd(), b"synthetic-session-check\n")
        self.expect(b"SESSION CHECK OK")

    def expect(self, text):
        def received():
            self.drain()
            return text in self.output
        _pump_until(received, "Timed out waiting for expected native PTY output")

    def await_exit(self):
        _pump_until(lambda: self.status is not None, "SSH did not exit")
        self.drain()

    def close(self):
        if self.pid and self.status is None:
            try:
                os.kill(self.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            self.await_exit()
        self.pty = None


def attach_terminal(tab, spawn, terminal):
    tab._terminal = terminal
    tab._start_child = spawn._start_child
    tab._spawn = spawn._spawn
    tab._begin_connect = TabAuth(tab, gtk_terminal)._begin_connect
    tab._child_pid = tab._retry_timeout_id = 0
    tab._paramiko_mode = False
    tab.host = tab._host
    for port in ("_start_password_prompt_poll", "_watch_authentication", "focus_terminal", "_reveal_banner",
                 "_reconnect_button", "_close_password_dialog", "_stop_auth_sources", "_log", "emit"):
        setattr(tab, port, Mock())


@pytest.fixture
def saved_route(request, monkeypatch):
    with ExitStack() as stack:
        # A short private runtime directory also fits Unix socket pathname limits.
        root = Path(stack.enter_context(TemporaryDirectory(prefix="ophion-auth-")))
        env = {"HOME": str(root), "XDG_RUNTIME_DIR": str(root), "LC_ALL": "C", "PATH": os.defpath}
        stack.enter_context(patch.dict(os.environ, env, clear=True))
        hops = 2 if request.param in ("multi", "changed-middle") else 1
        route = Route(root, stack, hops=hops, aliases=True)
        if request.param == "default":
            config = route.config.read_text()
            assert config.count(" PreferredAuthentications password\n") == 1
            route.config.write_text(config.replace(" PreferredAuthentications password\n", ""))
        route.config.chmod(0o600)
        store = InventoryStore(root / "inventory.db")
        stack.callback(store.close)
        group = store.create_group(None, "Saved credential test")
        manager = StoreConfigManager(store)
        registry = make_store(root)
        shared = request.param == "shared"
        wrong_jump = request.param == "denied"
        credentials, hosts, secrets, events = [], [], [], []
        for index, (name, server, user, secret, key_alias) in enumerate(route.nodes):
            if request.param != "unknown":
                route.seed(index, wrong=request.param == "changed-middle" and index == 1)
            if shared and index:
                user, secret = route.nodes[0][2:4]
                server.users = {user: secret}
            if wrong_jump and not index:
                secret = "synthetic-intentionally-incorrect"
            secrets.append(secret)
            row = store.add_host(NewHost(group.id, name, hostname="127.0.0.1", port=server.port,
                                         user="unused", options={"hostkeyalias": key_alias}))
            cred = credentials[0] if shared and index else registry.add(name, user, secret)
            registry.bind_host(row.id, cred.id)
            credentials.append(cred)
            hosts.append(host_entry(row))

        *jumps, destination = hosts
        linked = with_links(destination, [jump.id for jump in jumps])
        ok, msg = save(manager, capture(manager, group.name, "", destination), linked)
        assert ok, msg
        win = SimpleNamespace(manager=manager, _credential_store=registry)
        win.creds = CredentialController(win)
        win._settings = SimpleNamespace(use_paramiko_vte=True)
        win._notify = Mock()
        win.sessions = SessionController(win)
        pages = []

        def new_page(resolved, *, profile, password_provider, password_service, autostart):
            assert not autostart and password_service is win.creds
            page, spawn = _prepared_page(resolved, password_provider)
            page.connect = Mock()
            page._profile = profile
            terminal = TerminalPort(secrets)
            stack.callback(linked_session.release, page)
            stack.callback(terminal.close)
            attach_terminal(page, spawn, terminal)
            pages.append(page)
            return page

        def new_terminal(*args, **kwargs):
            page = new_page(*args, **kwargs)
            if request.param == "distinct":
                # Isolation scenarios using this fixture install observers before start.
                page._begin_connect = Mock()
            return page

        win.terminal_tabs = SimpleNamespace(new_terminal=new_terminal)
        selected = host_entry(store.get_host(destination.id))
        win.tree = SimpleNamespace(current_item_is_read_only=lambda: False, selected_hosts=lambda: [selected],
                                   coerce_host=partial(TreeController.coerce_host, None))
        monkeypatch.setattr(linked_session, "prepare", partial(prepare, user_config=route.config,
                                                               system_config=root / "unused-system"))
        owner_thread = get_ident()
        get_password = registry.get_password

        def read(credential_id):
            assert get_ident() == owner_thread
            # Inspect the waiting SSH/helpers while the owner is servicing a request.
            live = [page for page in pages if page._terminal.pid and page._terminal.status is None]
            assert live
            for page in live:
                terminal = page._terminal
                assert page._child_pid == terminal.pid
                pending = [terminal.pid]
                while pending:
                    pid = pending.pop()
                    proc = Path("/proc") / str(pid)
                    terminal.check_private((proc / "cmdline").read_bytes())
                    terminal.check_private((proc / "environ").read_bytes())
                    children = (proc / "task" / str(pid) / "children").read_text().split()
                    pending.extend(map(int, children))
            events.append(("read", credential_id))
            return get_password(credential_id)

        monkeypatch.setattr(registry, "get_password", read)
        authenticate = _Server.check_auth_password
        servers = [node[1] for node in route.nodes]

        def observe(server, username, password):
            index = servers.index(server.owner)
            # Record only the leg and the comparison result, never the submitted value.
            events.append(("submit", index, username == credentials[index].username and password == secrets[index]))
            return authenticate(server, username, password)

        monkeypatch.setattr(_Server, "check_auth_password", observe)
        shells = request.getfixturevalue("shell_requests")
        win.sessions.connect_selected()
        tab, = pages
        deferred = request.param == "distinct"
        if deferred:
            tab._begin_connect.assert_called_once_with()
            tab._begin_connect = TabAuth(tab, gtk_terminal)._begin_connect

        def split():
            host, provider, profile = tab._prepare_split_connection()
            page = new_page(host, profile=profile, password_provider=provider, password_service=win.creds,
                            autostart=False)
            page._begin_connect()
            return page

        def correct_jump():
            credential = credentials[0]
            password = route.nodes[0][3]
            # The Credential editor reads the prior value as part of the update.
            with patch.object(registry, "get_password", get_password):
                assert registry.update(credential.id, credential.name, credential.username, password=password)
            secrets[0] = password

        yield SimpleNamespace(shells=shells, tab=tab, terminal=tab._terminal, route=route, servers=servers,
                              credentials=credentials, secrets=secrets, events=events, deferred=deferred, correct_jump=correct_jump, split=split)


@pytest.mark.parametrize("saved_route", ["distinct", "shared", "default"], indirect=True)
def test_saved_route_authenticates_each_leg_and_opens_shell(saved_route):
    case = saved_route
    jump, target = case.servers
    known = case.route.known.read_bytes()
    if case.deferred:
        case.tab._begin_connect()
    case.terminal.await_shell()
    case.terminal.await_exit()
    assert case.terminal.status == 0 and b"SESSION CHECK OK" in case.terminal.output
    assert case.tab._marker.is_file()
    assert case.events == [("read", case.credentials[0].id), ("submit", 0, True),
                           ("read", case.credentials[1].id), ("submit", 1, True)]
    assert jump.password_attempts == target.password_attempts == 1
    assert set(jump.forwards.values()) == {("127.0.0.1", target.port)}
    assert jump.sessions_opened == 0 and case.shells == [target] and target.pty_requests == 1
    assert case.route.known.read_bytes() == known


@pytest.mark.parametrize("saved_route", ["denied"], indirect=True)
def test_rejected_saved_jump_stops_before_destination_and_reconnect_reads_update(saved_route):
    case = saved_route
    jump, target = case.servers
    known = case.route.known.read_bytes()
    case.terminal.await_exit()
    assert case.terminal.status == 255
    assert case.events == [("read", case.credentials[0].id), ("submit", 0, True)]
    assert jump.password_attempts == 1 and not jump.forwards
    assert not target._transports and not case.shells and not case.tab._marker.exists()

    # Simulate the VTE child-exit bookkeeping after its real process exited.
    case.tab._session_active = False
    case.tab._child_pid = 0
    original_config = case.terminal.config
    first_attempt = case.tab._linked_attempt
    credential = case.credentials[0]
    case.correct_jump()
    case.events.clear()
    gtk_terminal.TerminalTab.reconnect(case.tab)
    _pump_until(lambda: case.tab._child_pid > 0, "The reconnected VTE child did not start")
    case.terminal.await_shell()
    case.terminal.await_exit()
    assert case.terminal.status == 0 and b"SESSION CHECK OK" in case.terminal.output
    assert case.tab._linked_attempt is not first_attempt and not original_config.exists()
    assert case.events == [("read", credential.id), ("submit", 0, True),
                           ("read", case.credentials[1].id), ("submit", 1, True)]
    assert case.shells == [target] and case.tab._marker.is_file()
    assert (jump.password_attempts, target.password_attempts) == (2, 1)
    assert set(jump.forwards.values()) == {("127.0.0.1", target.port)}
    assert case.route.known.read_bytes() == known


@pytest.mark.parametrize("saved_route", ["unknown"], indirect=True)
def test_native_trust_approval_precedes_saved_password_for_each_leg(saved_route):
    case = saved_route
    for index, server in enumerate(case.servers):
        terminal = case.terminal
        terminal.expect(b"Are you sure you want to continue connecting")
        terminal.expect(b"(yes/no/[fingerprint])?")
        assert fingerprint(server.host_key).encode() in terminal.output
        assert server.password_attempts == 0
        assert len(case.events) == 2 * index
        terminal.output.clear()
        os.write(terminal.pty.get_fd(), b"yes\n")
    terminal.await_shell()
    terminal.await_exit()
    assert terminal.status == 0 and case.tab._marker.exists()
    assert case.events == [("read", case.credentials[0].id), ("submit", 0, True),
                           ("read", case.credentials[1].id), ("submit", 1, True)]
    case.route.keys([0, 1])


@pytest.mark.parametrize("saved_route", ["changed-middle"], indirect=True)
def test_changed_intermediate_key_stops_before_credential_release(saved_route):
    case = saved_route
    first, middle, target = case.servers
    original_keys = case.route.known.read_bytes()
    case.terminal.expect(b"REMOTE HOST IDENTIFICATION HAS CHANGED")
    case.terminal.await_exit()
    assert case.terminal.status == 255 and not case.tab._marker.exists()
    assert case.route.known.read_bytes() == original_keys
    assert case.events == [("read", case.credentials[0].id), ("submit", 0, True)]
    assert set(first.forwards.values()) == {("127.0.0.1", middle.port)}
    assert middle.password_attempts == 0 and not middle.forwards
    assert not target._transports and not case.shells


@pytest.mark.parametrize("saved_route", ["multi"], indirect=True)
def test_split_authenticates_all_three_legs_independently(saved_route):
    case = saved_route
    case.terminal.await_shell(keep_open=True)
    parent_attempt = case.tab._linked_attempt
    split = case.split()
    split._terminal.await_shell()
    split._terminal.await_exit()
    assert split._terminal.status == 0 and split._marker.is_file()
    assert split._linked_attempt is not parent_attempt
    linked_session.release(split)
    assert not split._terminal.config.exists() and case.terminal.config.is_file()
    assert case.tab._linked_attempt is parent_attempt
    case.terminal.finish_shell()
    case.terminal.await_exit()
    assert case.terminal.status == 0 and case.tab._marker.is_file()
    once = []
    for index, credential in enumerate(case.credentials):
        once.extend([("read", credential.id), ("submit", index, True)])
    assert case.events == once * 2
    assert case.shells == [case.servers[-1]] * 2
    for server, following in zip(case.servers, case.servers[1:]):
        assert server.sessions_opened == 0 and set(server.forwards.values()) == {("127.0.0.1", following.port)}
