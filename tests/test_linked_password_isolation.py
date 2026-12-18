"""Native keyboard-interactive input and isolation of simultaneous saved-route attempts."""
import os
import termios

import pytest
from paramiko import AUTH_SUCCESSFUL

from ophion.gtkui.controllers import linked_session
from ophion.gtkui.terminal.linked_password import PasswordRequests
from ophion.inventory.linked_routes import with_links
from ophion.inventory.route_save import capture, save
from ophion.inventory.route_validation import host_entry
from ophion.inventory.store import NewHost
from ophion.linked_auth_channel import Channel
from tests import test_linked_saved_transport as transport
from tests.fake_sftp import _Server

saved_route = transport.saved_route
shell_requests = transport.shell_requests


@pytest.fixture
def binding_reads(monkeypatch):
    reads = []
    read = linked_session.read_bound_password

    def observed(registry, host_id, binding):
        reads.append(binding)
        return read(registry, host_id, binding)

    monkeypatch.setattr(linked_session, "read_bound_password", observed)
    return reads


@pytest.mark.parametrize("saved_route", ["default"], indirect=True)
@pytest.mark.parametrize("leg", [0, 1], ids=["jump", "destination"])
def test_native_keyboard_interactive_is_manual(saved_route, leg, binding_reads, monkeypatch):
    case = saved_route
    case.servers[leg].otp_only = True
    user, key_alias = case.route.nodes[leg][2], case.route.nodes[leg][4]
    prompt = f"({user}@{key_alias}) Verification code: ".encode()
    typed = b"synthetic-disposable-code"
    # Preserve the fixture's rejection policy. Observe only whether the input
    # is exactly what the test operator submitted, never record its value.
    received = []
    reject = _Server.check_auth_interactive_response

    def observe(server, responses):
        received.append(server.owner is case.servers[leg] and responses == [typed.decode()])
        return reject(server, responses)

    monkeypatch.setattr(_Server, "check_auth_interactive_response", observe)
    manual_replies = []
    reply = Channel._reply

    def observe_manual(channel, peer):
        packet = reply(channel, peer)
        if packet == b"M":
            manual_replies.append(True)
        return packet

    monkeypatch.setattr(Channel, "_reply", observe_manual)
    terminal = case.terminal

    def pending():
        terminal.drain()
        assert terminal.status is None, "SSH exited before the native challenge"
        return prompt in terminal.output

    transport._pump_until(pending, "Native keyboard-interactive prompt did not arrive")
    requests = case.tab._linked_attempt.password_requests
    assert requests is not None and requests.socket_path.is_socket()
    expected = [("read", case.credentials[0].id), ("submit", 0, True)] if leg else []
    assert case.events == expected and not received
    fd = terminal.pty.get_fd()
    assert not termios.tcgetattr(fd)[3] & (termios.ECHO | termios.ECHONL)
    os.write(fd, typed + b"\n")
    terminal.await_exit()
    assert terminal.status == 255
    assert binding_reads == ([case.credentials[0].id] if leg else [])
    assert manual_replies == [True]
    assert received == [True] and case.events == expected
    assert typed not in terminal.output
    assert case.servers[leg].password_attempts == 0 and not case.shells
    if not leg:
        assert not case.servers[1]._transports and not case.servers[0].forwards


@pytest.fixture
def pending_channels(monkeypatch):
    queued = set()
    dispatch = PasswordRequests._serve

    def gated(requests, source, condition):
        if condition & transport.GLib.IO_IN:
            queued.add(requests.socket_path)
        # Remove the ready watch so the second tab's idle-priority spawn
        # completion can run. The real helper stays queued on its own socket.
        requests.watch = 0
        return transport.GLib.SOURCE_REMOVE

    def resume(requests, *, one=False):
        queued.remove(requests.socket_path)
        served = False

        def serve(source, condition):
            nonlocal served
            if one and served:
                return gated(requests, source, condition)
            served = True
            return dispatch(requests, source, condition)

        requests.watch = transport.GLib.io_add_watch(
            requests.channel.fileno(), transport.GLib.PRIORITY_DEFAULT, transport.GLib.IO_IN, serve,
        )
        if one:
            transport._pump_until(lambda: requests.socket_path in queued, "Next leg did not request authentication")

    monkeypatch.setattr(PasswordRequests, "_serve", gated)
    def wait(first, second):
        transport._pump_until(lambda: len(queued) == 2, "Both native askpass channels must have pending requests")
        active = first._linked_attempt.password_requests
        other = second._linked_attempt.password_requests
        assert queued == {active.socket_path, other.socket_path}
        assert active.socket_path != other.socket_path
        assert first._terminal.pid != second._terminal.pid
        return active, other

    return wait, resume


@pytest.mark.parametrize("saved_route", ["distinct"], indirect=True)
@pytest.mark.parametrize("invalidate", ["cancel", "generation"])
def test_pending_native_requests_are_attempt_local(saved_route, invalidate, binding_reads, pending_channels, monkeypatch):
    case = saved_route
    # Two real SSH process trees, same host UUIDs and bindings, distinct tabs.
    # Hold only GLib dispatch until BOTH real helpers have queued socket work.
    # Process proof, protocol, resolver and credential retrieval run normally.
    submitted_empty = []
    authenticate = _Server.check_auth_password

    def observe(server, username, password):
        submitted_empty.append(password == "")
        return authenticate(server, username, password)

    monkeypatch.setattr(_Server, "check_auth_password", observe)
    if case.deferred:
        case.tab._begin_connect()
    other = case.split()
    terminal = other._terminal
    try:
        wait, resume = pending_channels
        active, obsolete = wait(case.tab, other)
        assert not binding_reads and not case.events
        if invalidate == "cancel":
            linked_session.release(other)
            assert not obsolete.socket_path.exists()
        else:
            other._connection_generation = object()
            resume(obsolete)
        terminal.await_exit()
        assert terminal.status == 255
        # OpenSSH 10.0p2 may send an empty response on helper cancellation.
        # While the survivor is paused, any read or nonempty submission here
        # could only have come from the invalidated request.
        assert not binding_reads and all(submitted_empty)
        assert case.events == [("submit", 0, False)] * len(submitted_empty)
        assert not case.servers[0].forwards and not case.servers[1]._transports
        case.events.clear()
        resume(active)
        case.terminal.await_shell()
        case.terminal.await_exit()
        assert case.terminal.status == 0
        assert case.events == [("read", case.credentials[0].id), ("submit", 0, True),
                               ("read", case.credentials[1].id), ("submit", 1, True)]
        assert binding_reads == [credential.id for credential in case.credentials]
        assert case.shells == [case.servers[1]]
        assert case.tab._marker.is_file() and not other._marker.exists()
    finally:
        linked_session.release(other)
        terminal.close()


@pytest.mark.parametrize("saved_route", ["distinct"], indirect=True)
def test_wrong_saved_destination_password_is_submitted_once(saved_route, binding_reads):
    case = saved_route
    jump, target = case.servers
    # Change only the loopback server's expected password. The Store still
    # holds the original one, which the fixture compares on actual submission.
    target.users[case.credentials[1].username] = "synthetic-rotated-destination-password"
    case.tab._begin_connect()
    case.terminal.await_exit()
    assert case.events == [("read", case.credentials[0].id), ("submit", 0, True),
                           ("read", case.credentials[1].id), ("submit", 1, True)]
    assert binding_reads == [credential.id for credential in case.credentials]
    assert jump.password_attempts == target.password_attempts == 1
    assert set(jump.forwards.values()) == {("127.0.0.1", target.port)}
    assert b"Permission denied" in case.terminal.output and case.terminal.status == 255
    assert jump.sessions_opened == target.sessions_opened == target.pty_requests == 0
    assert not case.shells and not case.tab._marker.exists()


def _open_separate_route(case, monkeypatch):
    """Second saved route to the same servers with independent accounts and bindings."""
    authority = case.tab._password_provider.inventory_route
    group = authority.store.get_group(authority.store.get_host(case.tab._host.id).group_id)
    hosts, bindings = [], []
    for index, (name, server, _, _, key_alias) in enumerate(case.route.nodes):
        account = f"second_user_{index}"
        secret = f"synthetic-second-route-password-{index}"
        server.users[account] = secret
        case.secrets.append(secret)  # Include this password in the fixture's leak checks.
        row = authority.store.add_host(NewHost(group.id, f"second-{name}", hostname="127.0.0.1",
                                               port=server.port, options={"hostkeyalias": key_alias}))
        credential = authority.registry.add(row.alias, account, secret)
        authority.registry.bind_host(row.id, credential.id)
        hosts.append(host_entry(row))
        bindings.append(credential)
    jump, destination = hosts
    manager = authority.manager
    ok, message = save(manager, capture(manager, group.name, "", destination), with_links(destination, [jump.id]))
    assert ok, message
    tabs = authority.win.terminal_tabs
    new_terminal = tabs.new_terminal
    pages = []

    def create(*args, **kwargs):
        page = new_terminal(*args, **kwargs)
        pages.append(page)
        return page

    monkeypatch.setattr(tabs, "new_terminal", create)
    assert authority.win.sessions.open_ssh_host(host_entry(authority.store.get_host(destination.id))) == destination.alias
    page, = pages
    return page, bindings


@pytest.mark.parametrize(("saved_route", "shared"), [("shared", True), ("default", False)],
                         indirect=["saved_route"], ids=["shared-binding", "four-bindings"])
def test_simultaneous_valid_routes_open_independent_shells(saved_route, shared, binding_reads,
                                                          pending_channels, monkeypatch):
    case = saved_route
    jump, target = case.servers
    # Observe the actual account and acceptance decision. The fixture's
    # single-route submission observer only recognizes its original accounts.
    accepted = []
    authenticate = _Server.check_auth_password

    def observe(server, username, password):
        result = authenticate(server, username, password)
        accepted.append((server.owner, username, result))
        return result

    monkeypatch.setattr(_Server, "check_auth_password", observe)
    if shared:
        second, bindings = case.split(), case.credentials
    else:
        second, bindings = _open_separate_route(case, monkeypatch)
    wait, resume = pending_channels
    first_channel, second_channel = wait(case.tab, second)
    assert not binding_reads and not accepted
    # Park both destination helpers after the jump logins and before either
    # destination can read its password.
    resume(first_channel, one=True)
    resume(second_channel, one=True)
    assert binding_reads == [case.credentials[0].id, bindings[0].id]
    assert jump.password_attempts == 2 and target.password_attempts == 0
    assert not case.shells
    for channel, terminal in [(first_channel, case.terminal), (second_channel, second._terminal)]:
        resume(channel)
        terminal.await_shell(keep_open=True)

    credentials = [case.credentials[0], bindings[0], case.credentials[1], bindings[1]]
    assert len({item.id for item in credentials}) == (1 if shared else 4)
    assert binding_reads == [item.id for item in credentials]
    assert [event[1] for event in case.events if event[0] == "read"] == binding_reads
    assert accepted == [(server, item.username, AUTH_SUCCESSFUL)
                        for server, item in zip([jump, jump, target, target], credentials)]
    assert jump.password_attempts == target.password_attempts == 2
    assert set(jump.forwards.values()) == {("127.0.0.1", target.port)}
    assert case.shells == [target, target] and target.pty_requests == 2 and jump.sessions_opened == 0
    assert case.tab._marker.is_file() and second._marker.is_file() and case.tab._marker != second._marker
    assert case.terminal.status is None and second._terminal.status is None
    for terminal in (case.terminal, second._terminal):
        terminal.finish_shell()
        terminal.await_exit()
        assert terminal.status == 0 and b"SESSION CHECK OK" in terminal.output
