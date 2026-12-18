"""Routed diagnostics cannot authorize destination trust changes from SSH text."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from ophion.config import HostEntry
from ophion.connection_failure import classify, routed, route_trust_message


@pytest.mark.parametrize('option', ['proxyjump', 'proxy_jump', 'jump_host', 'proxycommand', 'proxy_command'])
@pytest.mark.parametrize('value,expected', [('jump.invalid', True), ('none', False), (' NONE ', False), ('', False)])
def test_supported_route_options(option, value, expected):
    tab = SimpleNamespace(host=HostEntry('destination', {option: value}))
    assert routed(tab) is expected
    tab._interactive_ssh_route = True
    assert routed(tab)  # Effective ssh_config routing also counts without an explicit option.


def test_disabled_option_does_not_mask_another_route():
    assert routed(SimpleNamespace(host=HostEntry('destination', {'proxyjump': 'none', 'proxy_command': 'synthetic'})))


@pytest.mark.parametrize('message', ['Host key changed', 'Host key verification failed', 'Host key revoked'])
def test_route_trust_attribution_never_names_destination(message):
    failure = classify(message, route=True, exit_code=255)
    assert failure.description == 'SSH host key verification failed somewhere in the configured connection route.'
    assert failure.kind == 'trust' and not failure.retry_allowed
    assert 'destination may not be the failing host' in failure.guidance
    assert '255' in failure.details
    assert classify(message).description != failure.description


@pytest.mark.parametrize('message', ['Connection refused', 'Connection timed out', 'Permission denied',
                                     'The server does not accept password login for this account', 'DNS failure'])
def test_other_route_failure_does_not_blame_destination(message):
    failure = classify(message, route=True)
    assert 'affected hop is not established' in failure.description
    assert 'server does not accept' not in failure.title


@pytest.fixture
def tab(monkeypatch, tmp_path):
    from tests.gtk_window_fixture import display_available
    if not display_available():
        pytest.skip('GTK display unavailable')
    from ophion.gtk_terminal import TerminalTab
    for name in ('HOME', 'XDG_CONFIG_HOME', 'XDG_DATA_HOME', 'XDG_STATE_HOME'):
        folder = tmp_path / name
        folder.mkdir()
        monkeypatch.setenv(name, str(folder))
    page = TerminalTab(HostEntry('destination', {'hostname': 'destination.invalid'}), lambda *_: None, autostart=False)
    yield page
    page.destroy()


def test_effective_route_native_failure_and_metadata(tab):
    from ophion.gtkui.terminal.connection_lifecycle import native_failure
    from ophion.gtkui.controllers.connection_errors import metadata
    tab._interactive_ssh_route = True
    native_failure(tab, 'Host key changed', 255)
    assert tab._connection_failure.description == route_trust_message()
    assert dict(metadata(tab, tab._connection_failure))['Route'] == 'Configured SSH proxy route; affected hop unknown'


def test_routed_changed_warning_and_stale_remove_cannot_mutate_trust(tab, monkeypatch, tmp_path):
    from ophion import gtk_terminal as GT
    original = (Path(__file__).parent / 'fixtures/ssh_output/changed_ecdsa.txt').read_bytes().decode()
    known = tmp_path / 'known_hosts'
    known.write_text('synthetic destination trust record\n')
    before = known.read_bytes()
    monkeypatch.setattr(tab, '_terminal_tail', lambda *_: original)
    # First construct a legitimate direct-path descriptor, then change effective routing.
    assert tab._check_host_key_changed(tab._terminal)
    direct = tab._host_key_change
    assert direct is not None
    tab._interactive_ssh_route = True
    remove = Mock(side_effect=AssertionError('No destination-key removal for ambiguous route'))
    reconnect = Mock(side_effect=AssertionError('No automatic retry'))
    monkeypatch.setattr(GT, 'remove_old_key', remove)
    monkeypatch.setattr(tab, 'reconnect', reconnect)
    assert not tab.remove_host_key(None, direct)  # Stale descriptor is also refused.
    tab._on_host_key_response(tab._host_key_bar, GT._RESPONSE_HOST_KEY_REMOVE)
    assert tab._check_host_key_changed(tab._terminal)
    assert tab._host_key_change is None and tab._host_key_prompt is None
    assert route_trust_message() in tab._host_key_label.get_text()
    assert 'destination.invalid' not in tab._host_key_label.get_text()
    assert {key for key, button in tab._host_key_buttons.items() if button.get_visible()} == {'manage', 'dismiss'}
    tab._on_host_key_response(tab._host_key_bar, GT._RESPONSE_HOST_KEY_REMOVE)
    remove.assert_not_called()
    reconnect.assert_not_called()
    assert known.read_bytes() == before


def test_unknown_route_prompt_does_not_claim_destination(tab, monkeypatch):
    from ophion import gtk_terminal as GT
    prompt = SimpleNamespace(host='[jump.invalid]:2222', key_type='ED25519', fingerprint='SHA256:synthetic')
    detector = Mock()
    detector.unknown.return_value = prompt
    monkeypatch.setattr(GT, 'HostKeyOutputDetector', Mock(return_value=detector, LIMIT=4096))
    monkeypatch.setattr(tab, '_terminal_tail', lambda *_: '')
    tab._interactive_ssh_route, tab._child_pid = True, 123
    try:
        tab._check_host_key_prompt()
        text = tab._host_key_label.get_text()
        assert 'An SSH host in the configured route' in text
        assert '[jump.invalid]:2222' in text
        assert 'destination' not in text
        assert not tab._host_key_buttons['remove'].get_visible()
    finally:
        tab._child_pid = None  # No actual child was spawned by this fixture.


@pytest.mark.parametrize('effective', [True, False])
def test_route_never_submits_saved_key_passphrase_to_shared_tty(tab, monkeypatch, effective):
    tab._interactive_ssh_route = effective
    if not effective:
        tab.host.options['proxy_command'] = 'synthetic route'
    tab._child_pid = 123
    tab._passphrase_fill = Mock()
    tab._passphrase_fill.should_fill.return_value = True
    tab.passphrase_provider = Mock(return_value='synthetic-private-passphrase')
    monkeypatch.setattr(tab, '_terminal_tail', Mock(return_value="Enter passphrase for key '/synthetic/id': "))
    feed = Mock(side_effect=AssertionError('No automatic secret sent to shared route'))
    monkeypatch.setattr(tab._terminal, 'feed_child', feed)
    try:
        tab._check_passphrase_prompt()
        tab.passphrase_provider.assert_not_called()
        tab._terminal_tail.assert_not_called()
        feed.assert_not_called()
    finally:
        tab._child_pid = None


def test_real_routed_trust_presentation_does_not_blame_destination(tab, monkeypatch):
    from ophion.gtkui.controllers import connection_errors
    from tests.gtk_window_fixture import WindowSandbox
    from gi.repository import Gtk

    sandbox = WindowSandbox(store=True)
    try:
        win = sandbox.window
        tab._interactive_ssh_route = True
        tab._connection_failure = classify('Host key changed', route=True)
        monkeypatch.setattr(win.terminal_tabs, 'current_tab', lambda: tab)
        notify = Mock()
        monkeypatch.setattr(win.sessions, 'notify', notify)
        connection_errors.present(win.sessions, tab, tab._connection_failure)
        notify.assert_called_once()
        assert notify.call_args.args[0] == route_trust_message()
        assert tab.host.alias not in notify.call_args.args[0]
        dialog = tab._connection_error_dialog
        assert dialog.get_transient_for() is win
        assert 'Destination' in dialog.metadata_label.get_text()
        assert 'affected hop unknown' in dialog.metadata_label.get_text()
        assert dialog.get_default_widget() is dialog.dismiss_button
        dialog.response(Gtk.ResponseType.CANCEL)
        assert tab._connection_error_dialog is None
    finally:
        sandbox.close()


@pytest.mark.parametrize('verified_destination', [False, True])
def test_paramiko_route_attribution_requires_destination_handshake_evidence(tab, verified_destination):
    from ophion.gtkui.controllers.connection_errors import aborted, metadata

    tab.host.options['ProxyJump'] = 'synthetic-gateway'
    connector = SimpleNamespace(destination_key_mismatch=verified_destination, _verified_callbacks=[])
    controller = SimpleNamespace(paramiko_connectors={tab: connector})
    aborted(controller, tab, 'Host key verification failed')
    failure = tab._connection_failure
    assert failure.kind == 'trust' and not failure.retry_allowed
    if verified_destination:
        assert 'destination.invalid' in failure.description
        assert 'destination verification failed' in dict(metadata(tab, failure))['Route']
    else:
        assert failure.description == route_trust_message()


@pytest.mark.parametrize('action', ['COPY', 'DISMISS'])
@pytest.mark.parametrize('live_prompt', [True, False])
def test_unknown_key_banner_returns_focus_to_its_waiting_terminal(monkeypatch, action, live_prompt):
    from ophion.gtkui import gtk_terminal as gt
    from ophion.gtkui.terminal.hostkeys import TabHostKeys

    clipboard = Mock()
    monkeypatch.setattr(gt.Gtk.Clipboard, 'get', lambda _selection: clipboard)
    tab = SimpleNamespace(_terminal=Mock(), _child_pid=123 if live_prompt else None,
                          _authenticated=False, _host_key_change=None, get_toplevel=lambda: None,
                          _host_key_prompt=SimpleNamespace(fingerprint='SHA256:synthetic'))

    def dismiss():
        tab._host_key_prompt = None

    tab._hide_host_key_bar = dismiss
    TabHostKeys(tab, gt)._on_host_key_response(None, getattr(gt, '_RESPONSE_HOST_KEY_' + action))
    if action == 'COPY':
        clipboard.set_text.assert_called_once_with('SHA256:synthetic', -1)
    assert tab._terminal.grab_focus.call_count == int(live_prompt)
    tab._terminal.feed_child.assert_not_called()


def test_answer_in_terminal_is_offered_only_for_the_pending_question():
    from ophion.gtkui.terminal.hostkeys import TabHostKeys

    module = Mock()
    module._ = lambda text: text
    dismiss = Mock()
    tab = SimpleNamespace(_host_key_bar=Mock(), _host_key_label=Mock(), _host_key_icon=Mock(),
                          _host_key_buttons={'dismiss': dismiss})
    view = TabHostKeys(tab, module)
    view._show_host_key_bar('unknown', 'synthetic first-use question')
    dismiss.set_label.assert_called_once_with('_Answer in Terminal')
    view._show_host_key_bar('route-changed', 'synthetic changed key')
    dismiss.set_label.assert_called_with('D_ismiss')
