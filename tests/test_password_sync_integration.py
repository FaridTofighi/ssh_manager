"""Real VTE/PTY lifecycle, simulated Debian conversation; no real SSH/PAM change."""
from __future__ import annotations

import os
import sys
from types import SimpleNamespace
from unittest import mock

import gi
import pytest

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk

from ophion.config import HostEntry
from ophion.credentials import CredentialStore
from ophion.keybox import Keybox
from ophion.secure_store import SecureStore
from ophion.gtkui.controllers.credentials_controller import CredentialController
from ophion.gtkui.gtk_terminal import TerminalTab
from ophion.gtkui.terminal.password_sync import reported_change
from ophion.gtkui.theme.tokens import ConnectionStatus
from tests.refactor.test_task_sites import pump

OLD = 'synthetic-old-password'
NEW = 'synthetic-new-password'

SCRIPT = r'''
import os, sys, termios
from pathlib import Path
fd = sys.stdin.fileno()
settings = termios.tcgetattr(fd)
settings[3] &= ~termios.ECHO
termios.tcsetattr(fd, termios.TCSANOW, settings)
Path(sys.argv[1]).touch()
def write(text):
    for chunk in (text[:len(text)//2], text[len(text)//2:]):
        os.write(1, chunk.encode())
warning = 'You are required to change your password immediately (administrator enforced).\r\n'
write(warning + warning + 'Debian login banner\r\nMOTD\r\n')
write('WARNING: Your password has expired.\r\nYou must change your password now and log in again!\r\nChanging password for debian.\r\nCurrent password:')
old = sys.stdin.readline().rstrip('\n')
if sys.argv[2] == 'wrong-current':
    write('\r\npasswd: Authentication token manipulation error\r\n')
    os._exit(1)
write('\r\nNew password:')
new = sys.stdin.readline().rstrip('\n')
if sys.argv[2] == 'policy':
    write('\r\nBAD PASSWORD: rejected by password policy\r\n')
    os._exit(1)
write('\r\nRetype new password:')
repeat = sys.stdin.readline().rstrip('\n')
if sys.argv[2] == 'disconnect':
    os._exit(0)
if sys.argv[2] == 'mismatch':
    write('\r\nSorry, passwords do not match\r\n')
    os._exit(1)
if sys.argv[2] == 'success' and old == 'synthetic-old-password' and new == repeat:
    write('\r\npasswd: password updated successfully\r\nConnection to synthetic.example closed.\r\n')
else:
    write('\r\npasswd: password unchanged\r\n')
os._exit(0)
'''


@pytest.fixture
def session(tmp_path, monkeypatch):
    box = Keybox.create('synthetic-master', tmp_path / 'keybox.json', scrypt_n=2**15)
    secure = SecureStore.for_keybox(box, tmp_path / 'passwords.json')
    store = CredentialStore(secure, tmp_path / 'credentials.json')
    credential = store.add('Shared Debian', 'debian', OLD)
    store.bind_many({'one': credential.id, 'two': credential.id})
    host = HostEntry('one', {'hostname': 'synthetic.example', 'user': 'debian'}, id='one')
    window = Gtk.Window()
    window.set_default_size(1000, 750)
    window._credential_store, window._secure_store = store, secure
    window.closing = False
    window.manager = SimpleNamespace(read_only=False, tree={"group": {"child": SimpleNamespace(hosts=[host])}})
    window.tree = SimpleNamespace(read_only_keys=set(), make_host_key=lambda *args: "::".join(args))
    window._settings = SimpleNamespace()
    controller = CredentialController(window)
    tab = TerminalTab(host, lambda *_: None, password_store=secure,
                      password_provider=lambda: controller.resolve_password(host),
                      password_service=controller, autostart=False)
    tab._stats_enabled = False
    window.terminal_tabs = SimpleNamespace(tabs=lambda: [tab])
    window.add(tab)
    window.show_all()
    script = tmp_path / 'conversation.py'
    script.write_text(SCRIPT)
    marker = tmp_path / 'authenticated'
    mode = ['success']

    def command(_password):
        tab._marker = marker
        tab._auth_method = 'sentinel'
        return [sys.executable, str(script), str(marker), mode[0]], [f'{k}={v}' for k, v in os.environ.items()]

    monkeypatch.setattr(tab, '_spawn_command', command)
    # The simulated PTY replaces SSH/preflight only; production spawn and child-exit handlers run.
    monkeypatch.setattr(tab, '_preflight_then_start', tab._start_child)
    monkeypatch.setattr('ophion.gtk_terminal.shutil.which', lambda name: '/synthetic/' + name)
    yield SimpleNamespace(tab=tab, window=window, store=store, credential=credential, controller=controller,
                          host=host, secure=secure, mode=mode, root=tmp_path)
    tab._terminate_current_child()
    window.destroy()
    pump(lambda: not Gtk.events_pending(), timeout=1)


def finish(session):
    tab = session.tab
    tab._spawn()
    for prompt, answer in [('Current password:', OLD), ('New password:', NEW), ('Retype new password:', NEW)]:
        assert pump(lambda: prompt in tab._terminal_tail(tab._terminal), timeout=3), prompt
        tab._terminal.feed_child((answer + '\n').encode())
        if ((session.mode[0] == 'wrong-current' and prompt == 'Current password:')
                or (session.mode[0] == 'policy' and prompt == 'New password:')):
            break
    expected = ConnectionStatus.FAILED if session.mode[0] in {'wrong-current', 'policy', 'mismatch'} else ConnectionStatus.UNKNOWN
    assert pump(lambda: tab.status is expected, timeout=3)
    assert pump(lambda: session.tab._credential_sync_state.button.get_visible(), timeout=2)


def enter(dialog):
    dialog.confirmed.set_active(True)
    dialog.secret.set_text(NEW)
    dialog.repeat.set_text(NEW)


def test_debian_pty_disconnect_manual_consent_and_new_resolution(session, caplog):
    before = (session.root / 'credentials.json').read_bytes()
    finish(session)
    tab = session.tab
    state = tab._credential_sync_state
    assert pump(lambda: reported_change(tab._terminal_tail(tab._terminal)), timeout=2)
    assert tab._child_pid is None
    assert tab._authenticated  # production marker processing, including final child exit
    assert state.dialog is None  # spoofable output cannot open a secret-entry dialog
    assert session.store.get_password(session.credential.id) == OLD
    state.button.clicked()  # explicit fallback action, not an injected success event
    dialog = state.dialog
    assert dialog.get_transient_for() is session.window
    assert dialog.get_title() == 'Update saved credential?'
    assert dialog.get_default_widget() is dialog.keep
    assert not dialog.update.get_sensitive()
    assert not dialog.secret.entry.get_visibility()
    tab._session_password = OLD  # a cached retry must not override the approved update
    with mock.patch.object(tab._terminal, 'feed_child') as feed, \
            mock.patch.object(tab, '_input_observer') as observer:
        enter(dialog)
        assert dialog.update.get_sensitive()
        dialog.response(Gtk.ResponseType.OK)
        feed.assert_not_called()
        observer.assert_not_called()
    assert state.dialog is None
    assert dialog.secret.get_text() == dialog.repeat.get_text() == ''
    assert session.store.get_password(session.credential.id) == NEW
    assert session.controller.resolve_password(session.host).password == NEW
    assert tab._session_password is None
    assert tab._password_for_attempt(None, 'prompt') == (True, NEW)
    assert session.store.binding_for_host('two') == session.credential.id
    assert (session.root / 'credentials.json').read_bytes() == before
    assert NEW.encode() not in (session.root / 'passwords.json').read_bytes()
    assert NEW not in caplog.text
    assert tab.status is ConnectionStatus.UNKNOWN  # no automatic reconnect


@pytest.mark.parametrize('response', [Gtk.ResponseType.CANCEL, Gtk.ResponseType.DELETE_EVENT])
def test_dismissal_preserves_store_and_clears_entries(session, response):
    finish(session)
    state = session.tab._credential_sync_state
    state.button.clicked()
    dialog = state.dialog
    enter(dialog)
    dialog.response(response)
    assert session.store.get_password(session.credential.id) == OLD
    assert dialog.secret.get_text() == dialog.repeat.get_text() == ''
    assert dialog._timeout == 0


@pytest.mark.parametrize('failure', ['no_ack', 'mismatch', 'missing', 'deleted', 'modified', 'reconnect', 'shutdown'])
def test_no_unauthorized_update(session, failure):
    finish(session)
    state = session.tab._credential_sync_state
    state.button.clicked()
    dialog = state.dialog
    enter(dialog)
    if failure == 'no_ack':
        dialog.confirmed.set_active(False)
    elif failure == 'mismatch':
        dialog.repeat.set_text('synthetic-different')
    elif failure == 'missing':
        dialog.secret.set_text('')
    elif failure == 'deleted':
        session.store.delete(session.credential.id)
    elif failure == 'modified':
        session.store.set_password(session.credential.id, 'synthetic-newer')
    elif failure == 'reconnect':
        state.begin()  # exact production start-of-attempt invalidation
    elif failure == 'shutdown':
        session.window.closing = True
    dialog.response(Gtk.ResponseType.OK)
    expected = None if failure == 'deleted' else 'synthetic-newer' if failure == 'modified' else OLD
    assert session.store.get_password(session.credential.id) == expected


def test_session_destroy_after_manual_dialog_preserves_app_owned_confirmation(session):
    finish(session)
    state = session.tab._credential_sync_state
    state.button.clicked()
    dialog = state.dialog
    session.tab.destroy()
    assert dialog.get_transient_for() is session.window
    enter(dialog)
    dialog.response(Gtk.ResponseType.OK)
    assert session.store.get_password(session.credential.id) == NEW


@pytest.mark.parametrize('mode', ['failure', 'wrong-current', 'policy', 'mismatch', 'disconnect'])
def test_failed_remote_conversation_does_not_offer_automatic_sync(session, mode):
    session.mode[0] = mode
    finish(session)
    assert not reported_change(session.tab._terminal_tail(session.tab._terminal))
    assert session.tab._credential_sync_state.dialog is None
    assert session.store.get_password(session.credential.id) == OLD


def test_manual_sync_remains_hidden_until_failed_child_has_really_exited(session):
    session.mode[0] = 'policy'
    finish(session)
    state = session.tab._credential_sync_state
    assert state.button.get_visible()
    with mock.patch.object(session.tab, '_child_pid', 42444):
        state.refresh()
        assert not state.button.get_visible()
        state.open()
        assert state.dialog is None
    assert session.store.get_password(session.credential.id) == OLD


def test_reconnect_with_changed_credential_username_cannot_capture_wrong_account(session):
    session.store.update(session.credential.id, 'Shared Debian', 'different-user')
    tab = session.tab
    assert tab.host.options['user'] == 'debian'  # the old tab retains its resolved account
    assert tab._password_for_attempt(None, 'prompt') == (True, OLD)
    tab._credential_sync_state.capture(OLD)
    assert tab._credential_sync_state.context is None
    tab._set_status('Disconnected', False)
    assert not tab._credential_sync_state.button.get_visible()
    assert session.store.get_password(session.credential.id) == OLD


def test_real_file_completion_cannot_recache_pre_update_password():
    from ophion.gtkui.credential_refresh import after_update
    from ophion.gtkui.file_browser.tab import FileBrowserTab
    from tests.test_credential_refresh import file_setup

    tab, creds = file_setup()
    backend = tab.backend
    endpoint = tab._endpoint
    tab._closed = False
    tab.worker = mock.Mock()
    tab.connection_log = []
    tab._update_security_badge = mock.Mock()
    tab._set_status = mock.Mock()
    tab.remote_pane = mock.Mock()
    tab._remember_dirs = lambda: False
    tab.settings = SimpleNamespace(initial_remote_dir='/synthetic')
    tab._start_keepalive = mock.Mock()
    tab._offer_save = mock.Mock()
    info = SimpleNamespace(seconds=0, tls_version=None, home='/synthetic')
    after_update(creds, 'selected')
    FileBrowserTab._connected(tab, backend, info, 'synthetic-stale-in-flight')
    assert tab._connected_password == 'synthetic-new'
    assert tab._typed_password is tab._flow.stored is None
    assert tab.backend is backend
    assert tab._endpoint is endpoint
    tab._offer_save.assert_not_called()
    tab.worker.submit.assert_not_called()
    tab.remote_pane.load.assert_called_once_with('/synthetic')


def test_secret_copy_cut_and_application_shutdown(session):
    finish(session)
    session.tab._credential_sync_state.button.clicked()
    dialog = session.tab._credential_sync_state.dialog
    clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
    clipboard.set_text('synthetic-clipboard-marker', -1)
    primary = Gtk.Clipboard.get(Gdk.SELECTION_PRIMARY)
    primary.set_text('synthetic-primary-marker', -1)
    enter(dialog)
    dialog.secret.entry.select_region(0, -1)
    dialog.secret.entry.emit('copy-clipboard')
    dialog.secret.entry.emit('cut-clipboard')
    assert clipboard.wait_for_text() == 'synthetic-clipboard-marker'
    # GTK PRIMARY may own masked bullets, but must never export the secret.
    assert NEW not in (primary.wait_for_text() or '')
    assert OLD not in (primary.wait_for_text() or '')
    session.window.destroy()
    assert dialog.secret.get_text() == dialog.repeat.get_text() == ''
    assert session.store.get_password(session.credential.id) == OLD


def test_two_completed_sessions_cannot_overwrite_each_other(session):
    finish(session)
    one = session.tab
    two = TerminalTab(session.host, lambda *_: None, password_store=session.secure,
                      password_service=session.controller, autostart=False)
    two._stats_enabled = False
    session.window.remove(one)
    container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    container.pack_start(one, True, True, 0)
    container.pack_start(two, True, True, 0)
    session.window.add(container)
    session.window.terminal_tabs = SimpleNamespace(tabs=lambda: [one, two])
    # The second owner captures its own original saved identity, not the selected tab.
    two._resolution = one._resolution
    two._password_source = 'credential'
    two._credential_sync_state.capture(OLD)
    two._set_status('Disconnected', False)
    container.show_all()
    first, second = one._credential_sync_state, two._credential_sync_state
    first.button.clicked()
    second.button.clicked()
    assert first.dialog is not second.dialog
    dialog_two = second.dialog
    enter(first.dialog)
    first.dialog.response(Gtk.ResponseType.OK)
    dialog_two.confirmed.set_active(True)
    dialog_two.secret.set_text('synthetic-stale-second')
    dialog_two.repeat.set_text('synthetic-stale-second')
    dialog_two.response(Gtk.ResponseType.OK)
    assert session.store.get_password(session.credential.id) == NEW
    assert dialog_two.error.get_visible()
    assert dialog_two.secret.get_text() == ''


@pytest.mark.parametrize('text', [
    'passwd: password updated successfully',
    'sudo password: New password: Retype new password:',
    'Verification code: Enter passphrase for key:',
    'WARNING: Your password has expired.\npasswd: password unchanged',
])
def test_output_without_secure_manual_action_cannot_write(session, text):
    finish(session)
    tab = session.tab
    tab._terminal.reset(True, True)
    tab._terminal.feed(text.encode())
    assert pump(lambda: text[:8] in tab._terminal_tail(tab._terminal), timeout=2)
    tab._credential_sync_state.refresh()
    assert tab._credential_sync_state.dialog is None
    assert tab._pending_detected_password_change is None
    assert session.store.get_password(session.credential.id) == OLD


def test_timeout_and_unexpected_error_release_secrets(session, caplog):
    from ophion.gtkui.dialogs.credential_sync import CredentialSyncDialog

    def failed(password):
        raise ValueError(password)

    dialog = CredentialSyncDialog(session.window, 'Shared', 'debian', 'synthetic', failed)
    enter(dialog)
    dialog.response(Gtk.ResponseType.OK)
    assert dialog.secret.get_text() == dialog.repeat.get_text() == ''
    assert NEW not in caplog.text
    assert 'could not be confirmed' in dialog.error.get_text()
    dialog.destroy()
    other = CredentialSyncDialog(session.window, 'Shared', 'debian', 'synthetic', mock.Mock())
    enter(other)
    callback = other._save
    # Exercise the real timeout callback without waiting five minutes.
    from gi.repository import GLib
    GLib.source_remove(other._timeout)
    other._expire()
    callback.assert_not_called()
    assert other.secret.get_text() == other.repeat.get_text() == ''
