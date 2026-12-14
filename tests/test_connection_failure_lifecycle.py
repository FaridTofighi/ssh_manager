"""Actual controller/connector/VTE failure boundaries with synthetic transports."""
from __future__ import annotations

import errno
import gc
import socket
from weakref import ref
from unittest import mock

import gi
import paramiko
import pytest

gi.require_version('Gtk', '3.0')
from gi.repository import Gtk

from ophion.auth_flow import PasswordResolution
from ophion.connection_failure import classify
from ophion.connection_state import ConnectionState
from ophion.gtkui.controllers import connection_errors
from ophion.gtkui.session_close import active_terminal
from ophion.gtkui.theme.tokens import ConnectionStatus
from tests.gtk_window_fixture import WindowSandbox
from tests.refactor.test_task_sites import pump


@pytest.fixture
def window():
    sandbox = WindowSandbox(store=True)
    win = sandbox.window
    win.show_all()
    yield win
    for tab in win.terminal_tabs.tabs():
        win.sessions.cleanup_paramiko_connector(tab)
    sandbox.close()


def pending(win):
    host = win.tree.find_host_by_alias('web-01')
    with mock.patch('ophion.gtkui.controllers.session_controller.Connector.connect_to_host'):
        tab = win.sessions.open_host_paramiko(host, password_provider=lambda: PasswordResolution('synthetic', 'credential'))
    return tab, win.sessions.paramiko_connectors[tab]


def abort(connector, message='Connection timed out to synthetic.example:22'):
    # Production connector queues both notifications independently.
    connector._notify_error(message)
    connector._emit_aborted(message)
    assert pump(lambda: getattr(connector, '_cancelled', False), timeout=2)


def errors(win):
    return [m for m in win._toasts.history.items() if 'Connection timed out' in m.text]


def test_real_paramiko_timeout_finalizes_without_close_confirmation(window):
    win = window
    client = mock.Mock()
    client.connect.side_effect = socket.timeout('synthetic timeout')
    host = win.tree.find_host_by_alias('web-01')
    with mock.patch('ophion.gtkui.connector.paramiko.SSHClient', return_value=client), \
            mock.patch('ophion.gtkui.session_close.confirm', return_value=False) as close, \
            mock.patch.object(win.sessions, 'notify_connection_success') as success:
        tab = win.sessions.open_host_paramiko(host, password_provider=lambda: PasswordResolution('synthetic', 'credential'))
        connector = win.sessions.paramiko_connectors[tab]
        assert pump(lambda: getattr(tab, '_connection_failure', None) is not None, timeout=3)
        assert connector.state_machine.state is ConnectionState.ABORTED
        close.assert_not_called()
        success.assert_not_called()
    assert tab in win.terminal_tabs.tabs()
    assert not active_terminal(tab)
    assert tab.status is ConnectionStatus.FAILED
    assert tab._status_label.get_text() == tab.statusbar.status_label.get_text() == 'Connection timed out'
    assert not tab.is_session_active() and tab._child_pid is None and tab._bridge is None
    assert tab._reconnect_button.get_sensitive()
    assert win.terminal_tabs._tab_status[tab] is False
    assert win.tree.host_status[win.creds.host_key(host)] == 'failed'
    dialog = tab._connection_error_dialog
    assert dialog.get_title() == 'Connection timed out'
    assert dialog.get_default_widget() is dialog.dismiss_button
    assert 'Configured connect timeout' in dialog.metadata_label.get_text()
    assert len(errors(win)) == 1
    client.close.assert_called_once()
    dialog.response(Gtk.ResponseType.CANCEL)
    assert tab in win.terminal_tabs.tabs() and tab._connection_error_dialog is None


def test_error_abort_duplicates_and_details_are_one_attempt(window):
    tab, connector = pending(window)
    abort(connector)
    original = tab._connection_error_dialog
    connector._notify_error('Connection timed out to synthetic.example:22')
    connector._emit_aborted('Connection timed out to synthetic.example:22')
    assert pump(lambda: not Gtk.events_pending(), timeout=1)
    assert len(errors(window)) == 1
    assert tab._connection_error_dialog is original
    with mock.patch('ophion.gtkui.session_close.confirm', return_value=False) as ask:
        original.response(Gtk.ResponseType.CLOSE)
    ask.assert_not_called()
    assert tab not in window.terminal_tabs.tabs()
    errors(window)[0].action()
    assert window.sessions._connection_error_dialog is None


def test_notification_history_does_not_own_expired_connection(window):
    class BackgroundConnection:
        host = window.tree.find_host_by_alias('web-01')
        _connection_generation = object()
        _connection_failure = classify('Connection timed out')

    source = BackgroundConnection()
    connection_errors.present(window.sessions, source, source._connection_failure)
    note = errors(window)[0]
    weak = ref(source)
    del source
    gc.collect()
    assert weak() is None
    with mock.patch.object(connection_errors, 'ConnectionErrorDialog') as dialog:
        note.action()
    dialog.assert_not_called()


def test_retry_once_and_old_callbacks_cannot_affect_replacement(window):
    tab, old = pending(window)
    old_error, old_abort, old_success = old._error_callbacks[0], old._aborted_callbacks[0], old._success_callbacks[0]
    abort(old)
    dialog = tab._connection_error_dialog
    with mock.patch('ophion.gtkui.controllers.session_controller.Connector.connect_to_host') as connect:
        dialog.response(Gtk.ResponseType.APPLY)
        dialog.response(Gtk.ResponseType.APPLY)
    connect.assert_called_once()
    new = window.sessions.paramiko_connectors[tab]
    assert new is not old
    assert tab.status is ConnectionStatus.CONNECTING
    old_error('Connection timed out')
    old_abort('Connection timed out')
    session = mock.Mock()
    old_success(session)
    session.close.assert_called_once()
    assert window.sessions.paramiko_connectors[tab] is new
    assert tab.status is ConnectionStatus.CONNECTING and tab._connection_failure is None
    assert len(errors(window)) == 1
    abort(new)
    assert len(errors(window)) == 2


@pytest.mark.parametrize('message,kind,retry', [
    ('Connection refused', 'refused', True),
    ('DNS lookup failed', 'dns', True),
    ('Network is unreachable', 'network', True),
    ('Authentication failed after 3 attempts', 'authentication', True),
    ('Host key mismatch', 'trust', False),
    ('Host key revoked', 'trust', False),
    ('Failed to start proxy', 'proxy', True),
    ('SSH transport terminated unexpectedly', 'transport', True),
    ('Unknown transport error token=synthetic-sensitive', 'unknown', True),
])
def test_classified_abort_and_safe_actions(window, message, kind, retry):
    tab, connector = pending(window)
    abort(connector, message)
    failure = tab._connection_failure
    assert failure.kind == kind and failure.retry_allowed is retry
    dialog = tab._connection_error_dialog
    assert 'synthetic-sensitive' not in dialog.copy_details()
    assert dialog.retry_button.get_visible() is retry
    if not retry:
        with mock.patch.object(tab, 'reconnect') as connect:
            dialog.response(Gtk.ResponseType.APPLY)
        connect.assert_not_called()
        assert tab._connection_error_dialog is dialog


def test_concurrent_failures_one_dialog_and_each_details_available(window):
    first, a = pending(window)
    second, b = pending(window)
    window.terminal_tabs.focus_tab(first)
    abort(a)
    shown = first._connection_error_dialog
    abort(b)
    assert window.sessions._connection_error_dialog is shown
    assert getattr(second, '_connection_error_dialog', None) is None
    assert len(errors(window)) == 2
    second_note = next(m for m in errors(window) if m.action is not None and m.id == max(x.id for x in errors(window)))
    second_note.action()
    assert window.sessions._connection_error_dialog is second._connection_error_dialog
    assert first._connection_error_dialog is None


def test_bulk_failures_use_notifications_without_automatic_dialog(window):
    window.sessions._opening_bulk = True
    tab, connector = pending(window)
    window.sessions._opening_bulk = False
    abort(connector)
    assert getattr(tab, '_connection_error_dialog', None) is None
    assert len(errors(window)) == 1
    errors(window)[0].action()
    assert tab._connection_error_dialog is not None


def test_closed_pending_tab_rejects_success_and_does_not_open_error(window):
    tab, connector = pending(window)
    with mock.patch('ophion.gtkui.session_close.confirm', return_value=True) as ask:
        window.terminal_tabs.close_tab(tab)
    ask.assert_called_once()
    client = mock.Mock()
    connector._success_callbacks[0](client)
    connector._aborted_callbacks[0]('Connection timed out')
    client.close.assert_called_once()
    assert not errors(window)
    assert getattr(window.sessions, '_connection_error_dialog', None) is None


@pytest.mark.parametrize('text,kind', [
    ('ssh: connect to host synthetic port 22: Connection timed out', 'timeout'),
    ('ssh: connect to host synthetic port 22: Connection refused', 'refused'),
    ('ssh: Could not resolve hostname synthetic: Name or service not known', 'dns'),
    ('synthetic unrelated exit', 'unknown'),
])
def test_native_vte_exit_uses_same_failure_state(window, text, kind):
    host = window.tree.find_host_by_alias('web-01')
    tab = window.terminal_tabs.new_terminal(host, autostart=False)
    tab._paramiko_mode = False
    tab._stats_enabled = False
    window.sessions.bind_tab_status(tab, host)
    connection_errors.install(window.sessions, tab)
    tab._terminal.feed(text.encode())
    assert pump(lambda: text[:10] in tab._terminal_tail(tab._terminal), timeout=2)
    with mock.patch.object(tab, '_check_host_key_changed', return_value=False):
        tab._terminal.emit('child-exited', 255 << 8)
    assert tab._connection_failure.kind == kind
    assert tab.status is ConnectionStatus.FAILED
    assert tab.statusbar.status_label.get_text() == tab._status_label.get_text()
    assert not active_terminal(tab)
    assert tab._connection_error_dialog is not None


def test_proxy_timeout_does_not_attribute_unknown_hop_or_leak_command(window):
    tab, connector = pending(window)
    tab.host.options['ProxyCommand'] = 'synthetic-command --token=synthetic-sensitive'
    abort(connector)
    dialog = tab._connection_error_dialog
    assert 'affected hop' in dialog.description.get_text()
    assert 'synthetic-sensitive' not in dialog.metadata_label.get_text() + dialog.copy_details()
    assert 'Configured SSH proxy route' in dialog.metadata_label.get_text()


def test_255_alone_is_not_timeout_or_authentication():
    assert classify('', exit_code=255).kind == 'unknown'


def test_refused_exception_classification_keeps_per_address_evidence():
    from ophion.gtkui.connector import _network_message
    error = paramiko.ssh_exception.NoValidConnectionsError({('synthetic', 22): OSError(errno.ECONNREFUSED, 'refused')})
    assert classify(_network_message(error)).kind == 'refused'


def test_duplicate_success_does_not_close_adopted_transport(window):
    tab, connector = pending(window)
    client, bridge = mock.Mock(), mock.Mock()
    with mock.patch('ophion.gtk_terminal.VTEBridge', return_value=bridge), \
            mock.patch.object(tab, '_start_stats_updates'):
        connector._success_callbacks[0](client)
        connector._success_callbacks[0](client)
    assert tab.status is ConnectionStatus.CONNECTED
    assert tab._session_client is client
    client.close.assert_not_called()
    bridge.start.assert_called_once()


def test_transport_attachment_failure_is_not_reported_as_connected(window, caplog):
    tab, connector = pending(window)
    client = mock.Mock()
    with mock.patch('ophion.gtk_terminal.VTEBridge', side_effect=RuntimeError('synthetic-secret-value')), \
            mock.patch.object(window.sessions, 'notify_connection_success') as success:
        connector._success_callbacks[0](client)
    success.assert_not_called()
    assert tab.status is ConnectionStatus.FAILED
    assert window.tree.host_status[window.creds.host_key(tab.host)] == 'failed'
    assert not active_terminal(tab)
    client.close.assert_called_once()
    assert 'synthetic-secret-value' not in caplog.text


def test_retired_bridge_completion_cannot_close_new_transport(window):
    tab, connector = pending(window)
    old_client, new_client = mock.Mock(), mock.Mock()
    old_bridge, new_bridge = mock.Mock(), mock.Mock()
    with mock.patch('ophion.gtk_terminal.VTEBridge', side_effect=[old_bridge, new_bridge]) as bridge, \
            mock.patch.object(tab, '_start_stats_updates'):
        connector._success_callbacks[0](old_client)
        old_closed = bridge.call_args.kwargs['on_remote_closed']
        old_closed()
        assert tab.status is ConnectionStatus.UNKNOWN
        with mock.patch('ophion.gtkui.controllers.session_controller.Connector.connect_to_host'):
            tab.reconnect()
        window.sessions.paramiko_connectors[tab]._success_callbacks[0](new_client)
        old_closed()
    assert tab.status is ConnectionStatus.CONNECTED
    assert tab._session_client is new_client and tab._bridge is new_bridge
    new_client.close.assert_not_called()
    new_bridge.stop.assert_not_called()


def test_native_spawn_requires_authentication_before_connected_presentation(window):
    host = window.tree.find_host_by_alias('web-01')
    tab = window.terminal_tabs.new_terminal(host, autostart=False)
    window.sessions.bind_tab_status(tab, host)
    with mock.patch.object(tab._terminal, 'spawn_async') as spawn, \
            mock.patch.object(tab, '_watch_authentication'), \
            mock.patch.object(tab, '_start_stats_updates'), \
            mock.patch.object(window.sessions, 'notify_connection_success') as success, \
            mock.patch('ophion.gtk_terminal.os.kill'):
        tab._start_child(['synthetic-ssh'], [])
        spawn.call_args.args[9](tab._terminal, 42455, None, None)
        assert tab.status is ConnectionStatus.CONNECTING
        assert active_terminal(tab) and tab._child_pid == 42455
        assert window.tree.host_status[window.creds.host_key(host)] == 'connecting'
        success.assert_not_called()
        tab._on_authenticated('sentinel')
        assert tab.status is ConnectionStatus.CONNECTED
        success.assert_called_once()
        tab._child_pid = None


def test_native_authentication_budget_finalizes_once_without_extra_prompt(window):
    from ophion.gtk_terminal import MAX_ATTEMPTS
    host = window.tree.find_host_by_alias('web-01')
    tab = window.terminal_tabs.new_terminal(host, autostart=False)
    window.sessions.bind_tab_status(tab, host)
    connection_errors.install(window.sessions, tab)
    tab._password_source = 'credential'
    tab._attempts = MAX_ATTEMPTS
    tab._terminal.feed(b'Permission denied (publickey,password).')
    assert pump(lambda: 'Permission denied' in tab._terminal_tail(tab._terminal), timeout=2)
    with mock.patch.object(tab, '_check_host_key_changed', return_value=False), \
            mock.patch.object(tab, '_ask_password') as ask:
        tab._terminal.emit('child-exited', 255 << 8)
        assert pump(lambda: not Gtk.events_pending(), timeout=1)
    ask.assert_not_called()
    assert tab._retry_timeout_id == 0
    assert tab.status is ConnectionStatus.FAILED and not active_terminal(tab)
    assert tab._connection_failure.kind == 'authentication'
    assert tab._connection_error_dialog is not None
    assert len([m for m in window._toasts.history.items() if 'Authentication failed' in m.text]) == 1


def test_localized_failure_uses_semantic_state(window):
    tab, connector = pending(window)
    with mock.patch('ophion.connection_failure._', side_effect=lambda text: 'خطا' if text == 'Connection timed out' else text):
        abort(connector)
    assert tab.status is ConnectionStatus.FAILED
    assert tab.statusbar.status_label.get_text() == 'خطا'
    assert window.tree.host_status[window.creds.host_key(tab.host)] == 'failed'


def test_modal_password_completion_after_cancel_never_authenticates(window):
    tab, connector = pending(window)
    connector._password_provider = lambda: PasswordResolution(None, 'none')
    cfg = window.sessions.build_host_config(tab.host)
    def cancelled_answer(_prompt):
        window.sessions.cleanup_paramiko_connector(tab)
        return 'synthetic-late-password', False
    with mock.patch.object(connector, '_call_on_main_thread', side_effect=cancelled_answer), \
            mock.patch.object(connector, '_try_paramiko') as authenticate:
        connector._run_connection(cfg)
    authenticate.assert_not_called()
    assert getattr(tab, '_connection_failure', None) is None


def test_failed_split_dialog_closes_with_actual_terminal_and_preserves_live_primary(window):
    from ophion.gtk_terminal import TerminalTab
    from ophion.gtkui.terminal import connection_lifecycle
    host = window.tree.find_host_by_alias('web-01')
    tab = window.terminal_tabs.new_terminal(host, autostart=False)
    window.sessions.bind_tab_status(tab, host)
    connection_errors.install(window.sessions, tab)
    with mock.patch.object(tab, '_start_stats_updates'):
        tab._set_status('Connected', True)
    with mock.patch.object(TerminalTab, '_begin_connect'):
        tab._duplicate_pane_once()
        child = tab._secondary_connection
        assert pump(lambda: child._start_source == 0, timeout=2)
    connection_lifecycle.failed(child, classify('Connection timed out'))
    dialog = child._connection_error_dialog
    assert dialog is not None and tab.status is ConnectionStatus.CONNECTED
    assert window.tree.host_status[window.creds.host_key(host)] == 'connected'
    with mock.patch('ophion.gtkui.session_close.confirm', return_value=False) as confirm:
        dialog.response(Gtk.ResponseType.CLOSE)
    confirm.assert_not_called()
    assert tab._secondary_connection is None
    assert getattr(child, '_connection_error_dialog', None) is None
    assert window.sessions._connection_error_dialog is None
    assert tab in window.terminal_tabs.tabs() and active_terminal(tab)


def test_changed_host_key_retains_specialized_banner_and_one_failure_notification(window):
    from tests.test_host_key_output import fixture
    from ophion.gtkui.theme.tokens import Level
    host = window.tree.find_host_by_alias('web-01')
    tab = window.terminal_tabs.new_terminal(host, autostart=False)
    window.sessions.bind_tab_status(tab, host)
    connection_errors.install(window.sessions, tab)
    tab._terminal.feed(fixture('changed_ecdsa.txt'))
    assert pump(lambda: 'Host key verification failed.' in tab._terminal_tail(tab._terminal), timeout=2)
    tab._terminal.emit('child-exited', 255 << 8)
    assert pump(lambda: not Gtk.events_pending(), timeout=1)
    assert tab.host_key_banner == 'changed' and tab._host_key_bar.get_visible()
    assert tab._host_key_change.line_no == 3
    assert tab._connection_failure.kind == 'trust'
    assert not tab._connection_error_dialog.retry_button.get_visible()
    assert len([m for m in window._toasts.history.items() if m.level is Level.ERROR]) == 1


def test_native_preflight_timeout_has_one_dialog_and_cannot_start_or_close(window):
    from ophion import host_key_preflight
    host = window.tree.find_host_by_alias('web-01')
    tab = window.terminal_tabs.new_terminal(host, autostart=False)
    connection_errors.install(window.sessions, tab)
    result = host_key_preflight.Preflight(host_key_preflight.UNREADABLE, error='Connection timed out')
    with mock.patch.object(tab, '_start_child') as spawn, \
            mock.patch('ophion.gtkui.session_close.confirm') as ask:
        tab._on_preflight(tab._preflight_generation, result, ['ssh'], [])
        assert pump(lambda: not Gtk.events_pending(), timeout=1)
    spawn.assert_not_called()
    ask.assert_not_called()
    assert tab.status is ConnectionStatus.FAILED and not active_terminal(tab)
    assert len(errors(window)) == 1
    assert 'nothing was sent' in tab._connection_error_dialog.description.get_text()
    assert tab._connection_error_dialog.get_title() == 'Connection timed out'


@pytest.mark.parametrize('replaced', [False, True])
def test_declined_native_trust_cannot_publish_into_a_new_attempt(window, replaced):
    from ophion import host_key_preflight
    from ophion.gtkui.terminal import connection_lifecycle
    from ophion.gtkui.theme.tokens import Level
    tab = window.terminal_tabs.new_terminal(window.tree.find_host_by_alias('web-01'), autostart=False)
    connection_errors.install(window.sessions, tab)
    result = host_key_preflight.Preflight(host_key_preflight.UNKNOWN)
    def decline(*_args):
        if replaced:
            connection_lifecycle.begin(tab)
            tab._set_status('Connecting…', False)
        return False
    with mock.patch.object(tab, 'confirm_host_key', side_effect=decline), \
            mock.patch.object(tab, '_start_child') as spawn, \
            mock.patch('ophion.host_key_preflight.trust') as trust:
        tab._on_preflight(tab._preflight_generation, result, ['ssh'], [])
        assert pump(lambda: not Gtk.events_pending(), timeout=1)
    trust.assert_not_called()
    spawn.assert_not_called()
    assert not [m for m in window._toasts.history.items() if m.level is Level.ERROR]
    if replaced:
        assert tab.status is ConnectionStatus.CONNECTING and tab._connection_failure is None
    else:
        assert tab.status is ConnectionStatus.UNKNOWN and not active_terminal(tab)
        assert tab._connection_failure.kind == 'cancelled'
