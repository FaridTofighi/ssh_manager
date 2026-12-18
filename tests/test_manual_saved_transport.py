"""Compare ordinary OpenSSH -J to Inventory Connect for an explicitly typed jump route."""
from contextlib import ExitStack
from functools import partial
import os
from pathlib import Path
import socket
import subprocess
from tempfile import TemporaryDirectory
from threading import get_ident
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import paramiko
import pytest

from ophion import linked_ssh
from ophion.gtkui import gtk_terminal
from ophion.gtkui.controllers import connection_errors, linked_session
from ophion.gtkui.controllers.credentials_controller import CredentialController
from ophion.gtkui.controllers.session_controller import SessionController
from ophion.gtkui.controllers.tree import TreeController
from ophion.inventory.manager import StoreConfigManager
from ophion.inventory.route_validation import host_entry
from ophion.inventory.store import InventoryStore, NewHost
from tests import test_linked_saved_transport as transport
from tests.fake_sftp import _Server
from tests.test_credentials import make_store
from tests.test_proxyjump_route import Route, fingerprint
from tests.test_ssh_agent import private_agent

shell_requests = transport.shell_requests
trust_views = transport.trust_views


def _key_config(route, index, *, agent):
    name, server, _, _, _ = route.nodes[index]
    key = paramiko.ECDSAKey.generate()
    server.authorized_key = key
    identity = route.root / f"identity-{index}"
    identity.touch(mode=0o600)
    key.write_private_key_file(str(identity))
    agent_path = "none"
    if agent:
        cleanup = unittest.TestCase()
        route.stack.callback(cleanup.doCleanups)
        agent_path = private_agent(cleanup)
        subprocess.run(["ssh-add", str(identity)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, env=dict(os.environ, SSH_AUTH_SOCK=agent_path),
                       check=True, timeout=5)
        identity.unlink()
        identity = identity.with_suffix(".pub")
        identity.write_text(f"{key.get_name()} {key.get_base64()}\n")
    route.config.write_text(f"Host {name}\n IdentityFile {identity}\n IdentityAgent {agent_path}\n"
                            " IdentitiesOnly yes\n PubkeyAuthentication yes\n PreferredAuthentications publickey\n"
                            + route.config.read_text())


def _submit(terminal, node):
    _, server, user, secret, identity = node
    # Without HostKeyAlias, OpenSSH omits the port in its password prompt.
    address = "127.0.0.1" if identity == f"[127.0.0.1]:{server.port}" else identity
    terminal.expect(f"{user}@{address}'s password:".encode())
    terminal.output.clear()
    os.write(terminal.pty.get_fd(), secret.encode() + b"\n")


_FAILED = {"denied", "refused", "forward-refused"}


class ManualRoute:
    def __init__(self, route, mode, specification, terminal, pages, win, credential, secrets, events, shells):
        self.route, self.mode, self.specification = route, mode, specification
        self.terminal, self.pages, self.win = terminal, pages, win
        self.credential, self.secrets, self.events, self.shells = credential, secrets, events, shells

    def ordinary(self):
        # Use the same destination and literal -J value, without any Ophion launcher or askpass.
        _, target, username, _, alias = self.route.nodes[-1]
        argv = ["/usr/bin/ssh", "-F", str(self.route.config), "-J", self.specification,
                "-o", f"HostKeyAlias={alias}", "-p", str(target.port), f"{username}@127.0.0.1"]
        terminal = transport.TerminalPort(self.secrets)
        self.route.stack.callback(terminal.close)
        envv = [f"{k}={v}" for k, v in os.environ.items()] + ["SSH_ASKPASS_REQUIRE=never"]
        terminal.spawn_async(gtk_terminal.Vte.PtyFlags.DEFAULT, None, argv, envv, gtk_terminal._SSH_SPAWN_FLAGS,
                             None, None, -1, None, lambda *_: None, None)
        return terminal

    def check_transport(self, terminal, *, automatic):
        if self.mode in ("password", "literal", "reconnect", "mixed", "denied", "forward-refused"):
            _submit(terminal, self.route.nodes[0])
        if self.mode in _FAILED:
            terminal.await_exit()
            assert terminal.status == 255
            assert not self.route.nodes[-1][1]._transports and not self.shells
            return
        if not automatic:
            _submit(terminal, self.route.nodes[-1])
        terminal.await_shell()
        terminal.await_exit()
        assert terminal.status == 0
        assert self.shells[-1] is self.route.nodes[-1][1]

    def expected(self, *, automatic):
        expected = []
        # The first reconnect attempt omits the second, still-live jump.
        nodes = self.route.nodes if self.mode != "reconnect" else [self.route.nodes[0], self.route.nodes[-1]]
        for i, (_, _, user, _, _) in enumerate(nodes[:-1]):
            if self.mode == "refused":
                break
            key = self.mode in ("key", "agent") or (self.mode == "mixed" and i == 1)
            expected.append(("key" if key else "password", i, user, True))
            following = nodes[i + 1][1]
            if self.mode == "forward-refused":
                unused_port = int(self.specification.rsplit(":", 1)[1])
                expected.append(("forward", i, ("127.0.0.1", unused_port)))
                break
            expected.append(("forward", i, ("127.0.0.1", following.port)))
        if self.mode not in _FAILED:
            if automatic:
                expected.append(("read", self.credential.id))
            expected.append(("password", len(self.route.nodes) - 1, self.route.nodes[-1][2], True))
        return expected


@pytest.fixture
def scenario(request, monkeypatch):
    mode = request.param
    with ExitStack() as stack:
        root = Path(stack.enter_context(TemporaryDirectory(prefix="ophion-manual-")))
        env = dict(HOME=str(root), XDG_RUNTIME_DIR=str(root), PATH=os.defpath, LC_ALL="C")
        stack.enter_context(patch.dict(os.environ, env, clear=True))
        route = Route(root, stack, aliases=True, hops=2 if mode in ("mixed", "forward-refused", "reconnect") else 1)
        # OpenSSH resolves default key paths against passwd(5), independently of HOME.
        with route.config.open("a") as config:
            config.write(" IdentityFile none\n IdentitiesOnly yes\n")
        route.config.chmod(0o600)
        for index in range(len(route.nodes)):
            route.seed(index, wrong=(mode == "changed-jump" and index == 0))
        if mode in ("key", "agent", "mixed", "reconnect"):
            _key_config(route, 1 if mode in ("mixed", "reconnect") else 0, agent=mode == "agent")
        first_name, first, first_user, _, _ = route.nodes[0]
        first_port = first.port
        if mode == "denied":
            first.allow_forward = False
        if mode in ("refused", "forward-refused"):
            reserved = stack.enter_context(socket.socket())
            reserved.bind(("127.0.0.1", 0))
            if mode == "refused":
                first_port = reserved.getsockname()[1]
        specification = f"{first_user}@{first_name}:{first_port}"
        if mode == "literal":
            # Match the reported user@127.0.0.1 spelling, without binding port 22.
            route.config.write_text(route.config.read_text().replace(
                f"Host {first_name}\n", f"Host {first_name} 127.0.0.1\n", 1))
            specification = f"{first_user}@127.0.0.1"
        elif mode == "mixed":
            specification += "," + route.nodes[1][0]
        elif mode == "forward-refused":
            specification += f",{route.nodes[1][0]}:{reserved.getsockname()[1]}"

        store = InventoryStore(root / "inventory.db")
        stack.callback(store.close)
        group = store.create_group(None, "Manual route")
        _, target, user, password, alias = route.nodes[-1]
        row = store.add_host(NewHost(group.id, "Saved destination", hostname="127.0.0.1", port=target.port,
                                     user=user if mode == "unbound" else "overridden", options={"proxyjump": specification, "hostkeyalias": alias}))
        registry = make_store(root)
        credential = registry.add("Destination account", user, password)
        if mode != "unbound":
            registry.bind_host(row.id, credential.id)
        # A matching hop alias in Inventory does not authorize its saved Credential on a literal -J.
        decoy = store.add_host(NewHost(group.id, first_name, hostname="127.0.0.1", port=first_port, user=first_user))
        decoy_secret = "synthetic-unused-hop-credential"
        registry.bind_host(decoy.id, registry.add("Unselected account", first_user, decoy_secret).id)
        win = SimpleNamespace(manager=StoreConfigManager(store), _credential_store=registry, closing=False,
                              _notify=Mock(), _settings=SimpleNamespace(use_paramiko_vte=mode == "agent"))
        win.connect = win.disconnect = Mock()
        win.creds = CredentialController(win)
        win.sessions = SessionController(win)
        current = host_entry(store.get_host(row.id))
        assert "proxy_jump_ids" not in current.metadata
        win.tree = SimpleNamespace(current_item_is_read_only=lambda: False, selected_hosts=lambda: [current],
                                   coerce_host=partial(TreeController.coerce_host, None))
        secrets = [node[3] for node in route.nodes] + [decoy_secret]
        terminal = transport.TerminalPort(secrets)
        pages, events = [], []

        def new_terminal(host, *, password_provider, profile, password_service, autostart):
            assert password_service is win.creds
            tab, spawn = transport._prepared_page(host, password_provider)
            tab._profile = profile
            tab.connect = tab.disconnect = Mock()
            tab._parent_window = lambda: win
            transport.attach_terminal(tab, spawn, terminal)
            tab._ssh_arguments = spawn._ssh_arguments
            stack.callback(linked_session.release, tab)
            stack.callback(terminal.close)
            pages.append(tab)
            if autostart:
                tab._begin_connect()
            return tab

        win.terminal_tabs = SimpleNamespace(new_terminal=new_terminal)
        monkeypatch.setattr(connection_errors, "present", Mock())
        monkeypatch.setattr(linked_session, "prepare_manual",
                            partial(linked_ssh.prepare_manual, user_config=route.config,
                                    system_config=root / "empty-system"))
        lookup = registry.get_password
        owner = get_ident()

        def read(credential_id):
            assert get_ident() == owner
            events.append(("read", credential_id))
            return lookup(credential_id)

        monkeypatch.setattr(registry, "get_password", read)
        servers = [node[1] for node in route.nodes]
        auth_password = _Server.check_auth_password
        auth_key = _Server.check_auth_publickey
        forward = _Server.check_channel_direct_tcpip_request

        def authenticate(server, username, supplied):
            result = auth_password(server, username, supplied)
            events.append(("password", servers.index(server.owner), username, result == paramiko.AUTH_SUCCESSFUL))
            return result

        def publickey(server, username, offered):
            result = auth_key(server, username, offered)
            event = ("key", servers.index(server.owner), username, result == paramiko.AUTH_SUCCESSFUL)
            # OpenSSH may offer a public key before sending its signature.
            if not events or event != events[-1]:
                events.append(event)
            return result

        def direct_tcpip(server, channel, origin, destination):
            events.append(("forward", servers.index(server.owner), destination))
            return forward(server, channel, origin, destination)

        monkeypatch.setattr(_Server, "check_auth_password", authenticate)
        monkeypatch.setattr(_Server, "check_auth_publickey", publickey)
        monkeypatch.setattr(_Server, "check_channel_direct_tcpip_request", direct_tcpip)
        yield ManualRoute(route, mode, specification, terminal, pages, win, credential, secrets, events,
                          request.getfixturevalue("shell_requests"))


@pytest.mark.parametrize("scenario", ["password", "literal", "key", "agent", "mixed", "denied", "refused", "forward-refused"],
                         indirect=True)
def test_manual_jump_matches_openssh_and_reads_only_the_destination(scenario):
    case = scenario
    keys = case.route.known.read_bytes()
    reference = case.ordinary()
    case.check_transport(reference, automatic=False)
    assert case.events == case.expected(automatic=False)
    case.events.clear()
    case.win.sessions.connect_selected()
    tab, = case.pages
    case.check_transport(case.terminal, automatic=True)
    assert case.events == case.expected(automatic=True)
    assert tab._child_pid == case.terminal.pid
    success = case.mode not in _FAILED
    assert tab._marker.is_file() == success
    assert len(case.shells) == (2 if success else 0)
    assert case.route.known.read_bytes() == keys
    case.route.keys(range(len(case.route.nodes)))


@pytest.mark.parametrize("scenario", ["reconnect"], indirect=True)
def test_reconnect_rereads_manual_chain_and_updated_destination_credential(scenario):
    case = scenario
    known_before = case.route.known.read_bytes()
    case.win.sessions.connect_selected()
    tab, = case.pages
    case.check_transport(case.terminal, automatic=True)
    assert case.events == case.expected(automatic=True)
    marker = tab._marker
    assert marker.is_file()
    tab._session_active = False
    tab._child_pid = 0
    credential = case.credential
    updated = "synthetic-updated-manual-destination"
    registry = case.win.creds.credential_store
    assert registry.update(credential.id, credential.name, credential.username, password=updated)
    case.secrets.append(updated)
    target = case.route.nodes[-1][1]
    target.users[credential.username] = updated
    # Both old endpoints stay live. Only the revised -J can authenticate the new middle hop.
    store = case.win.manager.store
    row = store.get_host(tab.host.id)
    case.specification += "," + case.route.nodes[1][0]
    store.update_host(row.id, options={**row.options, "proxyjump": case.specification})
    case.mode = "mixed"
    case.events.clear()
    gtk_terminal.TerminalTab.reconnect(tab)
    transport._pump_until(lambda: bool(tab._child_pid), "Reconnected SSH did not spawn")
    case.check_transport(case.terminal, automatic=True)
    assert case.events == case.expected(automatic=True)
    assert tab._marker != marker and tab._marker.is_file()
    assert case.pages == [tab] and case.shells == [target, target]
    assert case.route.known.read_bytes() == known_before


@pytest.mark.parametrize("scenario", ["changed-jump"], indirect=True)
def test_changed_manual_jump_key_stops_before_password_or_forward(scenario):
    case = scenario
    known_before = case.route.known.read_bytes()
    jump, destination = (node[1] for node in case.route.nodes)
    for ordinary in (True, False):
        if ordinary:
            terminal = case.ordinary()
        else:
            case.win.sessions.connect_selected()
            terminal = case.terminal
        terminal.expect(b"REMOTE HOST IDENTIFICATION HAS CHANGED")
        terminal.await_exit()
        assert terminal.status == 255 and fingerprint(jump.host_key).encode() in terminal.output
        assert not case.events and not jump.forwards and not case.shells
        assert not destination._transports
        assert case.route.known.read_bytes() == known_before
    tab, = case.pages
    assert not tab._marker.exists()


@pytest.mark.parametrize("scenario", ["native-fallback"], indirect=True)
def test_unsupported_manual_policy_stops_before_ssh_trust_or_authentication(scenario, trust_views):
    case = scenario
    with case.route.config.open("a") as stream:
        stream.write(" PermitLocalCommand no\n")
    config_before = case.route.config.read_bytes()
    case.route.known.unlink()
    row, = case.win.tree.selected_hosts()
    assert case.win.creds.credential_store.binding_for_host(row.id) == case.credential.id
    case.win.sessions.connect_selected()
    tab, = case.pages
    transport._pump_until(lambda: tab._connection_failure is not None, "Unsupported policy was not rejected")
    assert "host verification" in tab._connection_failure.description
    assert not tab._connection_failure.retry_allowed
    assert not case.events and not case.shells and not trust_views.shown
    assert not any(node[1]._transports for node in case.route.nodes)
    assert case.terminal.pid is None and not case.route.known.exists()
    assert case.route.config.read_bytes() == config_before


@pytest.mark.parametrize("scenario", ["unbound"], indirect=True)
def test_manual_native_passwords_reach_shell_without_credential_lookup(scenario, monkeypatch):
    case = scenario
    row, = case.win.tree.selected_hosts()
    assert case.win.creds.credential_store.binding_for_host(row.id) is None
    legacy = Mock()
    case.win._secure_store = SimpleNamespace(get=legacy)
    launch = Mock(wraps=case.terminal.spawn_async)
    monkeypatch.setattr(case.terminal, "spawn_async", launch)
    case.win.sessions.connect_selected()
    tab, = case.pages
    for node in case.route.nodes:
        _submit(case.terminal, node)
    case.terminal.await_shell()
    case.terminal.await_exit()
    assert case.terminal.status == 0 and case.shells == [case.route.nodes[-1][1]]
    assert case.events == case.expected(automatic=False)
    legacy.assert_not_called()
    launch.assert_called_once()
    argv, envv = launch.call_args.args[2:4]
    env = dict(item.split("=", 1) for item in envv)
    assert env["SSH_ASKPASS_REQUIRE"] == "force" and env["SSH_ASKPASS"]
    assert "-J" not in argv
    assert case.terminal.config == tab._linked_attempt.lease.directory / "leg-1.conf"
    assert tab._marker.is_file() and tab._auth_method == "sentinel"


@pytest.mark.parametrize("scenario", ["key"], indirect=True)
def test_manual_split_authenticates_independently_and_keeps_parent_shell(scenario):
    case = scenario
    case.win.sessions.connect_selected()
    parent, = case.pages
    case.terminal.await_shell(keep_open=True)
    assert case.events == case.expected(automatic=True)
    parent_attempt = parent._linked_attempt

    host, provider, profile = parent._prepare_split_connection()
    child, spawn = transport._prepared_page(host, provider)
    child._profile = profile
    terminal = transport.TerminalPort(case.secrets)
    with ExitStack() as child_resources:
        child_resources.callback(linked_session.release, child)
        child_resources.callback(terminal.close)
        transport.attach_terminal(child, spawn, terminal)
        child._begin_connect()
        terminal.await_shell()
        terminal.await_exit()
        assert terminal.status == 0 and child._marker.is_file()
        assert child._linked_attempt is not parent_attempt
        assert child._linked_attempt.lease.directory != parent_attempt.lease.directory

    assert case.events == case.expected(automatic=True) * 2
    assert case.shells == [case.route.nodes[-1][1]] * 2
    assert parent._linked_attempt is parent_attempt and parent_attempt.lease.directory.is_dir()
    case.terminal.finish_shell()
    case.terminal.await_exit()
    assert case.terminal.status == 0


@pytest.mark.parametrize("scenario", ["literal"], indirect=True)
@pytest.mark.parametrize("accept", [True, False], ids=["accept", "reject"])
@pytest.mark.parametrize("use_alias", [False, True], ids=["literal-key-identity", "host-key-alias"])
def test_unknown_manual_loopback_bastion_uses_native_decision(scenario, accept, trust_views, use_alias):
    case = scenario
    # The jump is already listening but has accepted no clients. Give it a
    # fresh ED25519 identity before starting either SSH attempt.
    key_path = case.route.root / "bastion_host_key"
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key_path)],
                   stdin=subprocess.DEVNULL, check=True, timeout=5)
    jump = case.route.nodes[0][1]
    jump.host_key = paramiko.Ed25519Key.from_private_key_file(str(key_path))
    if not use_alias:
        *node, alias = case.route.nodes[0]
        directive = f" HostKeyAlias {alias}\n"
        config = case.route.config.read_text()
        assert config.count(directive) == 1
        case.route.config.write_text(config.replace(directive, ""))
        case.route.nodes[0] = (*node, f"[127.0.0.1]:{jump.port}")
    case.route.known.unlink()
    case.route.seed(1)
    known = case.route.known.read_bytes()
    case.win.sessions.connect_selected()
    tab, = case.pages
    view = trust_views.next(case, 0)
    assert view.challenge.algorithm == "ED25519"
    assert view.route[0] == ("127.0.0.1", jump.port, case.route.nodes[0][2])
    assert view.parent is tab._parent_window()
    assert view.display_name is None
    assert case.events == [] and case.route.known.read_bytes() == known
    view.respond(accept)
    if not accept:
        case.terminal.await_exit()
        assert case.terminal.status == 255 and not case.shells and not case.events
        assert tab._connection_failure.kind == "trust" and not tab._connection_failure.retry_allowed
        assert not case.route.nodes[-1][1]._transports and not tab._marker.exists()
        assert case.route.known.read_bytes() == known
    else:
        case.check_transport(case.terminal, automatic=True)
        assert case.events == case.expected(automatic=True) and tab._marker.is_file()
        case.route.keys([0, 1])
        persisted = case.route.known.read_bytes()
        tab._child_pid, tab._session_active = 0, False
        gtk_terminal.TerminalTab.reconnect(tab)
        transport._pump_until(lambda: bool(tab._child_pid), "Reconnected SSH did not start")
        case.check_transport(case.terminal, automatic=True)
        assert case.events == case.expected(automatic=True) * 2
        assert case.route.known.read_bytes() == persisted
    assert len(trust_views.shown) == 1
