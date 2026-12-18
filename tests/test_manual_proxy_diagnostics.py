"""Manual ProxyJump setup failures through native exit handling, without a GTK display."""
from contextlib import ExitStack
import os
import socket
import signal
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pexpect
import pytest

from ophion.config import HostEntry
from ophion.connection_failure import manual_native_route, manual_route_failure
from ophion.gtkui import gtk_terminal
from ophion.gtkui.controllers.connection_errors import metadata
from ophion.gtkui.dialogs.connection_error import ConnectionErrorDialog
from ophion.gtkui.terminal import connection_lifecycle
from ophion.gtkui.terminal.auth import TabAuth
from ophion.gtkui.terminal.spawn import TabSpawn
from tests import test_manual_saved_transport as manual_transport
from tests.test_linked_saved_transport import _pump_until
from tests.test_proxyjump_route import Route


manual_scenario = manual_transport.scenario
shell_requests = manual_transport.shell_requests


def exited(output, code, *, wait_status=None, timeout=None, authenticated=False):
    host = HostEntry('requested-destination', {'proxyjump': 'private-jump-alias', 'port': '22'})
    tab = SimpleNamespace(
        host=host, _host=host, _authenticated=authenticated, _interactive_ssh_route=True, _connection_timeout=timeout,
        _child_pid=123, _auth_retry_pending=False, _connection_generation=object(),
        _terminal=object(), _check_marker_now=Mock(), _stop_auth_sources=Mock(),
        _handle_auth_failure_retry=Mock(return_value=False), _terminal_tail=Mock(return_value=output),
        _auth_failure_output=Mock(side_effect=AssertionError('Full terminal output requested')),
        _log=Mock(), _set_status=Mock(), emit=Mock(),
    )
    status = code << 8 if wait_status is None else wait_status
    TabAuth(tab, gtk_terminal)._on_child_exited(tab._terminal, status)
    while gtk_terminal.GLib.MainContext.default().pending():
        gtk_terminal.GLib.MainContext.default().iteration(False)
    tab.emit.assert_called_once_with('session-closed', host.alias, os.WIFEXITED(status))
    if authenticated:
        tab._terminal_tail.assert_not_called()
    else:
        tab._terminal_tail.assert_called_once_with(tab._terminal)
    failure = tab._connection_failure
    tab._log.assert_called_once_with(failure.title, gtk_terminal.Level.ERROR)
    assert 'affected hop unknown' in dict(metadata(tab, failure))['Route']
    assert 'private-jump-alias' not in str(metadata(tab, failure))
    return failure


@pytest.mark.parametrize('mode, kind, reason', [
    ('jump-refused', 'refused', 'TCP connection was refused'),
    ('forward-denied', 'proxy', 'denied the TCP forwarding request'),
])
def test_real_proxyjump_exit(tmp_path, mode, kind, reason):
    with ExitStack() as stack:
        stack.enter_context(patch.dict(os.environ, {"HOME": str(tmp_path), "PATH": os.defpath,
                                                    "SHELL": "/bin/sh", "LC_ALL": "C"}, clear=True))
        route = Route(tmp_path, stack, aliases=True)
        route.seed(0)
        route.seed(1)
        jump, target = [node[1] for node in route.nodes]
        if mode == 'jump-refused':
            # Reserve an unused loopback port without listening on it.
            unused = stack.enter_context(socket.socket())
            unused.bind(('127.0.0.1', 0))
            route.config.write_text(route.config.read_text().replace(
                f' Port {jump.port}\n', f' Port {unused.getsockname()[1]}\n'))
        else:
            jump.allow_forward = False
        process = route.start()
        if mode == 'forward-denied':
            route.authenticate(process, 0)
        process.expect(pexpect.EOF)
        process.close()
        assert process.exitstatus == 255
        assert jump.password_attempts == (mode == 'forward-denied')
        assert not target._transports and not jump.forwards
        failure = exited(process.before, process.exitstatus)
        assert failure.kind == kind and reason in failure.details and reason in failure.description
        assert 'SSH exit status: 255' in failure.details and 'Affected hop: unknown' in failure.details
        for private in ('127.0.0.1', str(tmp_path), 'route_user_', 'synthetic-key-', 'UNKNOWN port 65535'):
            assert private not in repr(failure)


@pytest.mark.parametrize('tail,kind,detail', [
    ('channel 31: open failed: connect failed: Connection refused\r\nstdio forwarding failed',
     'refused', 'forwarding channel'),
    ('channel 0: open failed: connect failed: private-cause\nstdio forwarding failed',
     'proxy', 'could not establish the forwarding channel'),
    ('kex_exchange_identification: read: Connection reset by peer', 'proxy', 'during key exchange'),
    ('ssh: connect to host secret-host port 22: Connection timed out', 'timeout', 'timed out'),
    ('ssh: connect to host secret-host port 22: Network is unreachable', 'network', 'unreachable'),
    ('ssh: Could not resolve hostname secret-host: secret-message', 'dns', 'name resolution failure'),
    ('secret-user@secret-host: Permission denied (publickey,password).', 'authentication', 'authentication failure'),
    ('Host key verification failed.\nstdio forwarding failed', 'trust', 'host key verification failure'),
    ('Connection closed by UNKNOWN port 65535', 'proxy', 'underlying cause is unknown'),
    ('old refused banner\nsecret-message', 'unknown', 'No recognized OpenSSH cause'),
    ('ssh: connect to host synthetic port 22: Connection refused\n' + 'x' * 5000,
     'unknown', 'No recognized OpenSSH cause'),
    ('', 'unknown', 'No recognized OpenSSH cause'),
])
def test_only_allowlisted_reason_survives(tail, kind, detail):
    failure = exited(tail, 255)
    assert failure.kind == kind and detail in failure.details
    if kind == 'trust':
        assert failure.description == 'SSH host key verification failed somewhere in the configured connection route.'
        assert 'Identify and verify the affected hop' in failure.guidance
    else:
        assert detail in failure.description
    assert failure.retry_allowed == (kind != 'trust')
    assert 'SSH exit status: 255' in failure.details
    assert len(failure.details) < 256
    for private in ('secret-', 'private-cause', 'channel 31', 'xxxx'):
        assert private not in repr(failure)


def test_unavailable_status_is_distinct_from_a_native_exit_code():
    assert 'SSH exit status: unavailable' in manual_route_failure('', -1).details


def test_copy_uses_the_same_safe_details_without_a_display(monkeypatch):
    failure = exited('\x1b[31mssh: connect to host secret-host port 23456: Connection refused\x1b[0m', 255, timeout=17)
    clipboard = Mock()
    monkeypatch.setattr(gtk_terminal.Gtk.Clipboard, 'get', lambda *_: clipboard)
    view = SimpleNamespace(_closed=False, _details=failure.details)
    assert ConnectionErrorDialog.copy_details(view) == failure.details
    clipboard.set_text.assert_called_once_with(failure.details, -1)
    assert 'Configured destination connect timeout: 17 s' in failure.details
    assert 'TCP connection was refused' in failure.details and 'secret-host' not in failure.details


@pytest.mark.parametrize('code', [1, 5, 6, 127, 255])
def test_native_exit_without_text_does_not_infer_an_sshpass_error(code):
    failure = exited('', code)
    assert failure.kind == 'unknown'
    assert f'SSH exit status: {code}' in failure.details


@pytest.mark.parametrize('options,manual', [
    ({'ProxyJump': 'gateway'}, True),
    ({'proxy_jump': 'gateway'}, True),
    ({'jump_host': 'gateway'}, True),
    ({'ProxyJump': 'none'}, False),
    ({'ProxyCommand': 'none', 'ProxyJump': 'gateway'}, False),
    ({'ProxyCommand': 'synthetic'}, False),
    ({'ProxyCommand': '/usr/bin/false'}, False),
    ({}, False),
])
def test_manual_attribution_follows_original_host_not_private_lease(options, manual):
    tab = SimpleNamespace(host=HostEntry('requested-destination', options),
                          _interactive_ssh_route=True, _linked_attempt=object(),
                          _linked_destination=('requested-destination', 'synthetic', 22, 'user'))
    assert manual_native_route(tab) is manual
    tab._interactive_ssh_route = False
    assert not manual_native_route(tab)


@pytest.mark.parametrize('invalid', [None, 0, -4, 'secret-timeout-text', True, float('inf'), float('nan')])
def test_only_effective_positive_numeric_timeout_is_copied(invalid):
    failure = exited('', 255, timeout=invalid)
    assert 'Configured destination connect timeout' not in failure.details
    assert 'secret-timeout-text' not in repr(failure)


@pytest.mark.parametrize('text', ['SSH process failed to start', 'SSH process exited immediately',
                                  'The local SSH process was terminated by signal 9 (SIGKILL).'])
def test_terminal_text_cannot_supply_launcher_or_signal_outcome(text):
    failure = exited(text, 255)
    assert failure.kind == 'unknown' and text not in failure.details


@pytest.mark.parametrize('missing_pid', [False, True], ids=['real-vte-launch-error', 'missing-pid-callback'])
def test_guarded_spawn_completion_provides_launcher_fact(tmp_path, missing_pid):
    term = Mock()
    host = HostEntry('destination', {'ProxyJump': 'jump'})
    tab = SimpleNamespace(_terminal=term, _host=host, _set_status=Mock(), _reveal_banner=Mock(),
                          _reconnect_button=Mock(), _stop_auth_sources=Mock(), _log=Mock(),
                          emit=Mock(), _interactive_ssh_route=True, _connection_timeout=4)
    command = [str(tmp_path / 'private-unavailable-ssh')]
    TabSpawn(tab, gtk_terminal)._start_child(command, ['LC_ALL=C'])
    callback = term.spawn_async.call_args.args[9]
    if missing_pid:
        callback(term, -1, None, None)
    else:
        pty = gtk_terminal.Vte.Pty.new_sync(gtk_terminal.Vte.PtyFlags.DEFAULT)

        def ready(pty, result, _data):
            try:
                pty.spawn_finish(result)
            except gtk_terminal.GLib.Error as error:
                callback(term, -1, error, None)

        pty.spawn_async(None, command, ['LC_ALL=C'], gtk_terminal._SSH_SPAWN_FLAGS,
                        None, None, 3000, None, ready, None)
    _pump_until(lambda: tab.emit.called, 'Launcher did not publish the failed attempt')
    failure = tab._connection_failure
    reason = 'no SSH process ID' if missing_pid else 'could not start the local SSH process'
    assert failure.kind == 'launcher' and reason in failure.description and reason in failure.details
    assert 'SSH exit status: unavailable' in failure.details
    assert 'Configured destination connect timeout: 4 s' in failure.details
    assert 'private-unavailable-ssh' not in repr(failure) and str(tmp_path) not in repr(failure)
    tab._log.assert_called_once_with(failure.title, gtk_terminal.Level.ERROR)
    tab.emit.assert_called_once_with('session-closed', host.alias, False)


def test_real_manual_ssh_signal_before_login(tmp_path):
    with ExitStack() as stack:
        stack.enter_context(patch.dict(os.environ, {'HOME': str(tmp_path), 'PATH': os.defpath,
                                                   'SHELL': '/bin/sh', 'LC_ALL': 'C'}, clear=True))
        route = Route(tmp_path, stack, aliases=True)
        process = route.start()
        process.expect_exact('Are you sure you want to continue connecting')
        # pexpect owns this private PTY session, including the SSH proxy child.
        assert os.getpgid(process.pid) == process.pid
        os.killpg(process.pid, signal.SIGKILL)
        process.expect(pexpect.EOF)
        process.close()
        assert process.signalstatus == signal.SIGKILL and process.exitstatus is None
        failure = exited('', None, wait_status=process.status, timeout=3)
        assert failure.kind == 'signal' and 'SIGKILL' in failure.description
        assert 'SIGKILL' in failure.details and 'SSH exit status: unavailable' in failure.details
        assert 'Configured destination connect timeout: 3 s' in failure.details


def test_signal_keeps_blocking_host_key_guidance():
    failure = exited('Host key verification failed.', None, wait_status=signal.SIGTERM)
    assert failure.kind == 'trust' and not failure.retry_allowed
    assert 'Identify and verify the affected hop' in failure.guidance
    assert 'SIGTERM' in failure.details


def test_signal_after_login_never_inspects_remote_shell_output():
    failure = exited('private-shell-content', None, wait_status=signal.SIGHUP, authenticated=True)
    assert failure.kind == 'signal' and 'SIGHUP' in failure.description
    assert 'after SSH login' in failure.details and 'private-shell-content' not in repr(failure)


@pytest.mark.parametrize('manual_scenario', ['refused'], indirect=True)
def test_controller_lease_reports_the_effective_destination_timeout(manual_scenario, monkeypatch):
    case = manual_scenario
    hop_alias = case.route.nodes[0][0]
    config = case.route.config
    source = config.read_text()
    assert source.count(' ConnectTimeout 3\n') == 1
    config.write_text(f'Host {hop_alias}\n ConnectTimeout 7\n' +
                      source.replace(' ConnectTimeout 3\n', ' ConnectTimeout 17\n'))

    case.win.sessions.connect_selected()
    tab, = case.pages
    terminal = case.terminal
    terminal.expect(b'Connection refused')
    case.check_transport(terminal, automatic=True)
    assert tab._connection_timeout == 17
    # Adapt the VTE widget's bounded text port to the live headless PTY.
    tab._terminal_tail = lambda term: bytes(term.output[-4096:]).decode('utf-8', 'replace')
    auth = TabAuth(tab, gtk_terminal)
    tab._check_marker_now = auth._check_marker_now
    tab._auth_retry_pending = tab._authenticated = False
    auth._on_child_exited(terminal, terminal.status << 8)
    failure = tab._connection_failure
    assert failure.kind == 'refused' and 'TCP connection was refused' in failure.description
    clipboard = Mock()
    monkeypatch.setattr(gtk_terminal.Gtk.Clipboard, 'get', lambda *_: clipboard)
    copied = ConnectionErrorDialog.copy_details(SimpleNamespace(_closed=False, _details=failure.details))
    clipboard.set_text.assert_called_once_with(copied, -1)
    assert 'Configured destination connect timeout: 17 s' in copied.splitlines()
    assert 'Configured destination connect timeout: 7 s' not in copied.splitlines()
    assert 'SSH exit status: 255' in copied and case.specification not in copied
    assert dict(metadata(tab, failure))['Configured destination connect timeout'] == '17 s'
    assert not case.events
    while gtk_terminal.GLib.MainContext.default().pending():
        gtk_terminal.GLib.MainContext.default().iteration(False)
    connection_lifecycle.begin(tab)
    assert tab._connection_timeout is None


@pytest.mark.parametrize("requested,resolved", [({"ProxyJump": "jump"}, False), ({}, True)])
def test_reconnect_diagnostic_uses_the_resolved_attempt_mode(requested, resolved):
    tab = SimpleNamespace(host=HostEntry("destination", requested), _interactive_ssh_route=True,
                          _resolved_manual_jump=resolved)
    assert manual_native_route(tab) is resolved
