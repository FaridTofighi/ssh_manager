"""Pure fake-based recorder lifetime, draft, persistence and quit contracts; no GTK objects."""
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from ophion.macros import Macro, MacroRecorder, MacroStore, MacroWriteError
from ophion.gtkui.controllers.macro_lifecycle import MacroLifecycle, RecordingTarget
from ophion.gtkui.controllers import macro_recording


class Tab:
    def __init__(self):
        self._terminal = object()
        self._primary_spawn_token = object()
        self._child_pid = 42
        self._session_active = True
        self._destroyed = False
        self._secondary_terminal = None
        self._secondary_connection = None

    def _terminals(self):
        return [term for term in (self._terminal, self._secondary_terminal) if term is not None]

    def is_session_active(self):
        return self._session_active


def recording(tab=None):
    tab = tab or Tab()
    recorder = MacroRecorder()
    recorder.add('synthetic harmless text')
    return SimpleNamespace(tab=tab, term=tab._terminal, recorder=recorder,
                           target=RecordingTarget(tab, tab._terminal), draft=None)


def controller(tmp_path):
    # Import is permitted, but no Gtk.init, widgets, main loop or display is used.
    from ophion.gtkui.controllers.macro_controller import MacroController

    win = SimpleNamespace(_notify=mock.Mock(), _notify_error=mock.Mock(), closing=False)
    owner = MacroController(win, MacroStore(Path(tmp_path) / 'synthetic.enc'))
    owner.state = 'ready'
    owner.sync = mock.Mock()
    owner.store.save = mock.Mock()
    return owner


def dialogs():
    return SimpleNamespace(MacroDialog=mock.Mock(return_value=SimpleNamespace(replace_owners=[])),
                           RESPONSE_KEEP_RECORDING=11)


def draft_owner():
    state = MacroLifecycle()
    owner = SimpleNamespace(_lifecycle=state, win=SimpleNamespace(closing=False), state='ready',
                            recording=None, _notify=mock.Mock(), _suggest_name=lambda: 'Synthetic',
                            name_error=lambda _id: None, conflicts=lambda _id: None, verify_master=mock.Mock(),
                            confirm=mock.Mock(return_value=False), _ensure_unlocked=mock.Mock(return_value=False),
                            _store_new=mock.Mock(return_value=True))
    # This fake provides the controller's dynamic property without any GTK ownership.
    class Owner(SimpleNamespace):
        @property
        def pending_recording(self):
            return self._lifecycle.pending

    return Owner(**owner.__dict__)


def test_observers_are_scoped_fail_independently_and_ticks_are_not_catalog():
    state = MacroLifecycle()
    events = []
    cleanup = state.subscribe(events.append)
    broken = state.subscribe(mock.Mock(side_effect=RuntimeError('synthetic')))
    other = []
    state.subscribe(other.append)
    state.notify('recording')
    assert events == other == ['recording']
    cleanup()
    cleanup()
    broken()
    state.notify('catalog')
    assert events == ['recording']
    assert other == ['recording', 'catalog']


def test_primary_lifetime_rejects_reconnect_same_terminal():
    tab = Tab()
    target = RecordingTarget(tab, tab._terminal)
    assert target.valid()
    tab._primary_spawn_token = object()
    assert not target.valid()


def test_secondary_lifetime_is_original_child_not_parent_activity():
    parent, child = Tab(), Tab()
    parent._secondary_terminal = child._terminal
    parent._secondary_connection = child
    target = RecordingTarget(parent, child._terminal)
    assert target.valid()
    parent._session_active = False
    assert target.valid()
    child._session_active = False
    assert not target.valid()


def test_secondary_replacement_same_vte_cannot_retarget():
    parent, child = Tab(), Tab()
    parent._secondary_terminal = child._terminal
    parent._secondary_connection = child
    target = RecordingTarget(parent, child._terminal)
    replacement = Tab()
    replacement._terminal = child._terminal
    parent._secondary_connection = replacement
    assert not target.valid()


def test_terminal_replacement_rejects_even_connected_original_owner():
    tab = Tab()
    target = RecordingTarget(tab, tab._terminal)
    tab._terminal = object()
    assert not target.valid()


def test_status_roundtrip_stays_invalid():
    tab = Tab()
    target = RecordingTarget(tab, tab._terminal)
    target.status_changed(False)
    target.status_changed(True)
    assert not target.valid()


def test_bridge_identity_uses_identity_even_when_objects_compare_equal():
    class Bridge:
        def __eq__(self, other):
            return True

    tab = Tab()
    tab._bridge = Bridge()
    target = RecordingTarget(tab, tab._terminal)
    tab._bridge = Bridge()
    assert not target.valid()


def test_stop_queues_once_and_stale_idle_does_not_reoffer():
    owner, item = draft_owner(), recording()
    owner._end_recording = mock.Mock(side_effect=[item, None])
    owner._offer_save = mock.Mock()
    scheduler = SimpleNamespace(idle_add=mock.Mock())
    macro_recording.stop(owner, scheduler)
    macro_recording.stop(owner, scheduler)
    scheduler.idle_add.assert_called_once()
    assert owner.pending_recording is item
    callback = scheduler.idle_add.call_args.args[0]
    owner._lifecycle.pending = None
    assert callback() is False
    owner._offer_save.assert_not_called()


def test_declined_unlock_preserves_recording_steps():
    owner, item = draft_owner(), recording()
    owner.state = 'locked'
    owner._lifecycle.pending = item
    macro_recording.offer_save(owner, item, dialogs(), -4)
    assert owner.pending_recording is item
    assert item.recorder.steps()


def test_declined_discard_preserves_pending_draft():
    owner, item = draft_owner(), recording()
    owner._lifecycle.pending = item
    owner.run_dialog = mock.Mock(return_value=(-4, None))
    macro_recording.offer_save(owner, item, dialogs(), -4)
    assert owner.pending_recording is item
    assert item.recorder.steps()


def test_save_failure_retains_same_draft_for_explicit_retry():
    owner, item = draft_owner(), recording()
    owner._lifecycle.pending = item
    draft = Macro(name='Synthetic', steps=item.recorder.steps())
    owner.run_dialog = mock.Mock(return_value=(1, draft))
    owner._store_new.return_value = False
    macro_recording.offer_save(owner, item, dialogs(), -4)
    assert owner.pending_recording is item
    assert item.draft is draft
    owner._store_new.return_value = True
    macro_recording.offer_save(owner, item, dialogs(), -4)
    assert owner.pending_recording is None
    assert item.recorder.steps() == []
    assert owner._store_new.call_count == 2
    assert owner._store_new.call_args_list[0].args[0].id == owner._store_new.call_args_list[1].args[0].id


def test_nested_save_does_not_offer_twice():
    owner, item, ui = draft_owner(), recording(), dialogs()
    owner._lifecycle.pending = item
    def run(_dialog):
        macro_recording.offer_save(owner, item, ui, -4)
        return -4, None
    owner.run_dialog = run
    macro_recording.offer_save(owner, item, ui, -4)
    ui.MacroDialog.assert_called_once()


def test_keep_recording_refuses_reconnected_target():
    owner, item = draft_owner(), recording()
    owner._lifecycle.pending = item
    item.tab._primary_spawn_token = object()
    owner.start_recording = mock.Mock()
    owner.run_dialog = mock.Mock(return_value=(11, None))
    macro_recording.offer_save(owner, item, dialogs(), -4)
    owner.start_recording.assert_not_called()
    assert owner.pending_recording is item


def test_failed_new_macro_is_not_reported_saved_and_same_id_retries(tmp_path):
    owner = controller(tmp_path)
    value = Macro(name='Synthetic', steps=[{'type': 'text', 'text': 'harmless'}])
    owner.store.save.side_effect = MacroWriteError('write')
    assert owner._store_new(value, []) is False
    assert owner.store.get(value.id) is value
    assert len(owner.store) == 1
    assert owner.last_save_error
    owner.win._notify.assert_not_called()
    owner.store.save.side_effect = None
    assert owner._store_new(value.copy(), []) is True
    assert len(owner.store) == 1
    assert not owner.last_save_error
    owner.win._notify.assert_called_once()


def test_failed_duplicate_retry_does_not_create_second_copy(tmp_path):
    owner = controller(tmp_path)
    source = owner.store.add(Macro(name='Source', steps=[{'type': 'text', 'text': 'harmless'}]))
    owner.store.save.side_effect = MacroWriteError('write')
    assert owner.duplicate_macro(source.id) is None
    assert len(owner.store) == 2
    first_ids = {macro.id for macro in owner.store.list_sorted()}
    owner.store.save.side_effect = None
    assert owner.duplicate_macro(source.id) is not None
    assert {macro.id for macro in owner.store.list_sorted()} == first_ids


def test_edit_rejects_registry_update_during_dialog(tmp_path):
    owner = controller(tmp_path)
    source = owner.store.add(Macro(name='Source', steps=[{'type': 'text', 'text': 'harmless'}]))
    old = source.copy()
    def run(_dialog):
        newer = source.copy()
        newer.name = 'Newer'
        owner.store.update(newer)
        return 1, old
    owner.run_dialog = run
    with mock.patch('ophion.gtkui.controllers.macro_controller.dialogs.MacroDialog'):
        assert owner.edit_macro(source.id) is False
    assert owner.store.get(source.id).name == 'Newer'
    owner.store.save.assert_not_called()


def test_delete_rejects_replacement_during_confirmation(tmp_path):
    owner = controller(tmp_path)
    source = owner.store.add(Macro(name='Source', steps=[{'type': 'text', 'text': 'harmless'}]))
    def confirm(*args, **kwargs):
        owner.store.restore(source.copy())
        return True
    owner.confirm = confirm
    assert owner.delete_macro(source.id) is False
    assert owner.store.get(source.id) is not None
    owner.store.save.assert_not_called()


def test_failed_edit_is_truthful_and_retained(tmp_path):
    owner = controller(tmp_path)
    source = owner.store.add(Macro(name='Source', steps=[{'type': 'text', 'text': 'harmless'}]))
    edited = source.copy()
    edited.name = 'Edited'
    owner.run_dialog = mock.Mock(return_value=(1, edited))
    owner.store.save.side_effect = MacroWriteError('write')
    ui = SimpleNamespace(replace_owners=[])
    with mock.patch('ophion.gtkui.controllers.macro_controller.dialogs.MacroDialog', return_value=ui):
        assert owner.edit_macro(source.id) is False
    assert owner.store.get(source.id).name == 'Edited'
    assert owner.last_save_error


def test_shutdown_cancel_does_not_stop_recording():
    owner = draft_owner()
    owner.recording = recording()
    owner.stop_recording = mock.Mock()
    assert not macro_recording.prepare_shutdown(owner)
    owner.stop_recording.assert_not_called()


def test_shutdown_nested_editor_or_failed_pending_save_refuses():
    owner = draft_owner()
    owner._lifecycle.offering = True
    assert not macro_recording.prepare_shutdown(owner)
    owner._lifecycle.offering = False
    owner._lifecycle.pending = recording()
    owner.save_pending_recording = mock.Mock(return_value=False)
    assert not macro_recording.prepare_shutdown(owner)


def test_shutdown_cannot_discard_unsaved_catalog_changes():
    owner = draft_owner()
    owner.last_save_error = 'synthetic failure'
    owner._save = mock.Mock(return_value=False)
    assert not macro_recording.prepare_shutdown(owner)
    owner._save.assert_called_once()


def test_keep_then_stop_includes_new_steps_without_mutating_retained_draft():
    owner, item = draft_owner(), recording()
    original = Macro(name='Synthetic', steps=item.recorder.steps())
    item.draft = original
    item.recorder.add('additional harmless text', at=10)
    owner._end_recording = mock.Mock(return_value=item)
    macro_recording.stop(owner, SimpleNamespace(idle_add=mock.Mock()))
    assert item.draft is not original
    assert item.draft.steps == item.recorder.steps()
    assert item.draft.steps != original.steps


def retained_recording(owner):
    item = recording()
    item.draft = Macro(name='Synthetic', steps=item.recorder.steps())
    owner._lifecycle.pending = item
    owner.store.save.side_effect = MacroWriteError('write')
    assert not owner._store_new(item.draft, [])
    return item


def test_discard_failed_new_recording_removes_only_its_retained_catalog_entry(tmp_path):
    owner = controller(tmp_path)
    other = owner.store.add(Macro(name='Other', steps=[{'type': 'text', 'text': 'safe'}]))
    item = retained_recording(owner)
    owner.run_dialog = mock.Mock(return_value=(12, None))  # native explicit confirmed Discard
    macro_recording.offer_save(owner, item, dialogs(), -4)
    assert owner.pending_recording is None
    assert owner.store.get(item.draft.id if item.draft else 'missing') is None
    assert owner.store.list_sorted() == [other]
    owner.store.save.side_effect = None
    assert owner._save()
    assert owner.store.list_sorted() == [other]  # later save cannot resurrect discarded steps


def test_discard_failed_new_recording_never_removes_newer_catalog_version(tmp_path):
    owner = controller(tmp_path)
    item = retained_recording(owner)
    newer = item.draft.copy()
    newer.name = 'Newer'
    owner.store.update(newer)
    owner.run_dialog = mock.Mock(return_value=(12, None))
    macro_recording.offer_save(owner, item, dialogs(), -4)
    assert owner.pending_recording is item
    assert owner.store.get(newer.id) is newer


def test_subsequent_successful_save_resolves_matching_retained_recording(tmp_path):
    owner = controller(tmp_path)
    item = retained_recording(owner)
    identifier = item.draft.id
    owner.store.save.side_effect = None
    assert owner._save()
    assert not owner._lifecycle.new_drafts
    assert owner.pending_recording is None
    assert owner.store.get(identifier) is not None
    ui = dialogs()
    macro_recording.offer_save(owner, item, ui, -4)
    ui.MacroDialog.assert_not_called()
    assert owner.store.get(identifier) is not None


def test_retry_new_macro_rejects_newer_retained_version(tmp_path):
    owner = controller(tmp_path)
    item = retained_recording(owner)
    newer = item.draft.copy()
    newer.name = 'Newer'
    owner.store.update(newer)
    owner.store.save.reset_mock()
    assert not owner._store_new(item.draft.copy(), [])
    assert owner.store.get(newer.id) is newer
    owner.store.save.assert_not_called()


def test_failed_delete_republishes_restored_catalog(tmp_path):
    owner = controller(tmp_path)
    source = owner.store.add(Macro(name='Source', steps=[{'type': 'text', 'text': 'harmless'}]))
    owner.store.save.side_effect = MacroWriteError('write')
    assert not owner.delete_macro(source.id, ask=False)
    assert owner.store.get(source.id) is source
    owner.sync.assert_called_once()


def test_new_editor_is_titled_new_macro_and_cancel_never_mutates(tmp_path):
    from ophion.gtkui.controllers import macro_editing

    owner, ui = controller(tmp_path), dialogs()
    dialog = mock.Mock(replace_owners=[])
    ui.MacroDialog.return_value = dialog
    owner.run_dialog = mock.Mock(return_value=(-4, None))
    assert not macro_editing.create_macro(owner, ui)
    dialog.set_title.assert_called_once_with('New Macro')
    assert len(owner.store) == 0
    owner.store.save.assert_not_called()


def test_commit_after_secondary_reconnect_stops_without_capturing(tmp_path):
    owner = controller(tmp_path)
    tab, child = Tab(), Tab()
    tab._secondary_connection, tab._secondary_terminal = child, child._terminal
    item = recording(tab)
    item.term = child._terminal
    item.target = RecordingTarget(tab, child._terminal)
    item.last_key = 0
    owner.recording = item
    previous = item.recorder.steps()
    owner._recording_target_gone = mock.Mock()
    child._primary_spawn_token = object()
    owner._on_commit(child._terminal, 'must not record other connection', 32)
    assert item.recorder.steps() == previous
    owner._recording_target_gone.assert_called_once()


def test_tick_stops_replaced_terminal_without_catalog_refresh(tmp_path):
    owner = controller(tmp_path)
    item = recording()
    owner.recording = item
    owner._recording_target_gone = mock.Mock()
    item.tab._terminal = object()
    assert not owner._tick_recording()
    owner._recording_target_gone.assert_called_once()
    owner.sync.assert_not_called()


def test_playback_completion_notifies_after_busy_membership_is_removed(tmp_path):
    owner = controller(tmp_path)
    tab = Tab()
    owner.win.terminal_tabs = SimpleNamespace(refresh_overflow_menu=mock.Mock())
    playback = SimpleNamespace(handlers=[], bar=None, tab=tab, group=None)
    owner.playbacks[tab] = playback
    observed = []
    owner.subscribe(lambda kind: observed.append((kind, tab in owner.playbacks)))
    owner._finished(playback, True)
    assert observed == [('context', False)]


def test_quit_with_pending_recording_or_reentrant_save_retains_window(tmp_path):
    from ophion.gtkui.controllers.shutdown import request_close

    owner = controller(tmp_path)
    win = owner.win
    win.macros = owner
    win.terminal_tabs = SimpleNamespace(tabs=lambda: [])
    win._save_ui_state = mock.Mock()
    owner._lifecycle.offering = True
    assert request_close(win, mock.Mock(return_value=True))
    assert not win.closing
    win._save_ui_state.assert_not_called()
    assert not win.terminal_tabs._session_close_pending


def test_quit_rechecks_recording_after_state_publication(tmp_path):
    from ophion.gtkui.controllers.shutdown import request_close

    owner = controller(tmp_path)
    win = owner.win
    win.macros = owner
    win.terminal_tabs = SimpleNamespace(tabs=lambda: [])
    win._notify_warning = mock.Mock()
    win._save_ui_state = lambda: setattr(owner._lifecycle, 'pending', recording())
    assert request_close(win, mock.Mock(return_value=True))
    assert not win.closing
    assert owner.pending_recording is not None
    win._notify_warning.assert_called_once()


def test_real_encrypted_retry_then_reopen_contains_one_macro(tmp_path):
    owner = controller(tmp_path)
    owner.store = MacroStore(Path(tmp_path) / 'synthetic.enc')
    key = b's' * 32
    owner.store.unlock_with_key(key, 'synthetic-key-id')
    draft = Macro(name='Synthetic', steps=[{'type': 'text', 'text': 'harmless'}])
    with mock.patch.object(owner.store, '_write', side_effect=MacroWriteError('write')):
        assert not owner._store_new(draft, [])
    assert not owner.store.path.exists()
    assert owner._store_new(draft.copy(), [])
    reopened = MacroStore(owner.store.path)
    reopened.unlock_with_key(key, 'synthetic-key-id')
    assert len(reopened) == 1
    assert reopened.get(draft.id).steps == draft.steps


def test_real_encrypted_save_after_discard_excludes_failed_recording(tmp_path):
    owner = controller(tmp_path)
    owner.store = MacroStore(Path(tmp_path) / 'synthetic.enc')
    key = b's' * 32
    owner.store.unlock_with_key(key, 'synthetic-key-id')
    other = owner.store.add(Macro(name='Other', steps=[{'type': 'text', 'text': 'harmless'}]))
    assert owner._save()
    item = recording()
    item.draft = Macro(name='Recorded', steps=item.recorder.steps())
    identifier = item.draft.id
    owner._lifecycle.pending = item
    with mock.patch.object(owner.store, '_write', side_effect=MacroWriteError('write')):
        assert not owner._store_new(item.draft, [])
    owner.run_dialog = mock.Mock(return_value=(12, None))
    macro_recording.offer_save(owner, item, dialogs(), -4)
    assert owner._save()
    reopened = MacroStore(owner.store.path)
    reopened.unlock_with_key(key, 'synthetic-key-id')
    assert reopened.get(identifier) is None
    assert reopened.get(other.id).steps == other.steps


def test_start_binds_secondary_signals_and_stop_disconnects_without_transport_calls(tmp_path):
    from ophion.gtkui.controllers import macro_controller

    class SignalObject:
        def __init__(self):
            self.handlers = {}
        def connect(self, signal, callback):
            handler = len(self.handlers) + 1
            self.handlers[handler] = (signal, callback)
            return handler
        def handler_disconnect(self, handler):
            self.handlers.pop(handler)
        def disconnect(self, *args):
            raise AssertionError('must never call a transport disconnect')

    class SignalTab(Tab, SignalObject):
        def __init__(self):
            Tab.__init__(self)
            SignalObject.__init__(self)
            self._terminal = SignalObject()
            self.attach_info_bar = mock.Mock()

    owner = controller(tmp_path)
    parent, child = SignalTab(), SignalTab()
    parent._secondary_connection, parent._secondary_terminal = child, child._terminal
    owner.win.terminal_tabs = SimpleNamespace(macro_targets=lambda tab: [tab], label_for=lambda tab: 'Synthetic',
                                             set_macro_recording=mock.Mock(), refresh_overflow_menu=mock.Mock())
    with mock.patch.object(macro_controller, '_info_bar', return_value=(mock.Mock(), mock.Mock())), \
            mock.patch.object(macro_controller.GLib, 'timeout_add', return_value=1), \
            mock.patch.object(macro_controller.GLib, 'source_remove'):
        assert owner.start_recording(tab=parent, term=child._terminal)
        assert {'status-changed', 'session-closed'} <= {name for name, _callback in child.handlers.values()}
        owner._end_recording()
    assert child.handlers == parent.handlers == child._terminal.handlers == {}
