"""Fail-closed compatibility boundaries; not an implemented password-change protocol."""
from types import SimpleNamespace
from unittest import mock

import pytest

from ophion.config import HostEntry
from ophion.credentials import CredentialStore
from ophion.password_change import PasswordChangeTracker
from ophion.secure_store import InMemoryKeyring, SecureStore
from ophion.gtkui.controllers.credentials_controller import CredentialController
from ophion.gtkui.terminal.auth import TabAuth


@pytest.mark.parametrize('prompt', [
    'You are required to change your password immediately (administrator enforced).',
    'WARNING: Your password has expired.\nChanging password for debian.\nCurrent password:',
    'New password:', 'Retype new password:', 'New UNIX password:',
    '[sudo] password for user:', 'Verification code:', 'Enter passphrase for key:',
    'Master password:', 'passwd: password updated successfully',
])
def test_untrusted_prompts_never_collect_input(prompt):
    tracker = PasswordChangeTracker()
    candidate = 'synthetic-candidate-not-retained'
    for text in (candidate[:10], candidate[10:], '\r', candidate + '\r'):
        assert tracker.observe_input(prompt, text) is None
        assert tracker.observe_output(prompt) is None
        assert tracker.pending_candidate is None
        assert not tracker.watching_output
        assert tracker.state == 'idle'
        assert tracker._buffer == ''
        assert tracker._pending_new is None
        assert tracker._inferred_entries is None
        assert candidate not in repr(tracker)


def test_legacy_state_is_not_exposed_or_accepted():
    secret = 'synthetic-stale-secret'
    tracker = PasswordChangeTracker('await_success', secret, secret, secret, [secret])
    assert secret not in repr(tracker)
    assert tracker.pending_candidate is None
    assert tracker.observe_output('password updated successfully') is None
    assert tracker._candidate is None
    assert tracker._buffer == ''
    assert tracker._inferred_entries is None


@pytest.mark.parametrize('condition', ['shared', 'rebound', 'deleted', 'modified', 'unsaved', 'locked'])
def test_legacy_update_cannot_mutate_credentials(condition, tmp_path):
    secure = SecureStore(InMemoryKeyring())
    store = CredentialStore(secure, tmp_path / 'credentials.json')
    first = store.add('Same name', 'same-user', 'synthetic-first')
    second = store.add('Same name', 'same-user', 'synthetic-second')
    store.bind_many({'host-one': first.id, 'host-two': first.id})
    host = HostEntry('one', {'hostname': 'synthetic.invalid'}, id='host-one')
    controller = CredentialController(SimpleNamespace(_credential_store=store, _secure_store=secure))
    if condition == 'rebound':
        store.bind_many({'host-one': second.id})
    elif condition == 'deleted':
        store.delete(first.id)
    elif condition == 'modified':
        store.set_password(first.id, 'synthetic-newer')
    elif condition == 'unsaved':
        host = HostEntry('manual', {'hostname': 'synthetic.invalid'})
    before = {path.name: path.read_bytes() for path in tmp_path.iterdir()}
    passwords = (store.get_password(first.id), store.get_password(second.id))
    # Even a locked/failing provider must not be entered by inferred input.
    with mock.patch.object(secure.backend, 'set_password', side_effect=AssertionError('unexpected write')) as write:
        for candidate in ('synthetic-candidate-one', 'synthetic-candidate-two'):
            assert not controller.save_detected_password_change(host, candidate)
        write.assert_not_called()
    assert (store.get_password(first.id), store.get_password(second.id)) == passwords
    assert {path.name: path.read_bytes() for path in tmp_path.iterdir()} == before


def test_commit_and_key_observation_never_read_or_forward_secrets():
    tab = mock.Mock()
    auth = TabAuth(tab, mock.Mock())
    terminal = object()
    auth._observe_terminal_input(terminal, 'synthetic-secret')
    auth._on_terminal_commit(terminal, 'synthetic-secret', 16)
    assert tab.mock_calls == []


@pytest.mark.parametrize('method', ['_save_password_secret', '_stage_detected_password_change',
                                  '_finalize_detected_password_change',
                                  '_persist_detected_password_change'])
def test_stale_callbacks_clear_without_dispatch(method):
    tab = SimpleNamespace(
        _password_change_tracker=PasswordChangeTracker(), _last_key_input=('old', 'synthetic-secret'),
        _password_change_source_id=42, _pending_detected_password_change='synthetic-secret',
        _password_change_terminal=object(), _password_update_handler=mock.Mock(),
        _save_password_secret=mock.Mock(), _log=mock.Mock(),
    )
    globals_ = SimpleNamespace(GLib=SimpleNamespace(source_remove=mock.Mock(), SOURCE_REMOVE=False))
    auth = TabAuth(tab, globals_)
    tab._clear_detected_password_change = auth._clear_detected_password_change
    args = {'_save_password_secret': ('synthetic-secret',),
            '_stage_detected_password_change': ('synthetic-secret', object()),
            '_finalize_detected_password_change': (),
            '_persist_detected_password_change': ('synthetic-secret',)}[method]
    getattr(auth, method)(*args)
    globals_.GLib.source_remove.assert_called_once_with(42)
    assert tab._pending_detected_password_change is None
    assert tab._password_change_terminal is None
    assert tab._last_key_input is None
    assert tab._password_change_source_id == 0
    tab._password_update_handler.assert_not_called()
    tab._save_password_secret.assert_not_called()
    tab._log.assert_not_called()
