"""Macro intent stays bound across launcher focus and nested native confirmation."""
import tempfile
import unittest
import weakref
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from ophion.macros import Macro, MacroStore
from tests.gtk_window_fixture import display_available


class _Tab:
    is_terminal = True
    _session_active = True
    _destroyed = False
    _input_revision = 0

    def __init__(self, name):
        self.name = name
        self.active_terminal = object()
        self.terminals = [self.active_terminal]

    def _terminals(self):
        return list(self.terminals)

    def is_session_active(self):
        return self._session_active


class InvocationGuardsTests(unittest.TestCase):
    def setUp(self):
        from tests.test_macro_targets import fake_notebook
        from ophion.gtkui.controllers.macro_invocation import capture

        self.capture = capture
        self.a, self.b = _Tab('a'), _Tab('b')
        self.tabs = fake_notebook([self.a, self.b], broadcast=True)
        self.tabs._input_revision = 0
        self.tabs.current = self.a
        self.tabs.current_tab = lambda: self.tabs.current
        type(self.tabs).broadcast_active = property(lambda notebook: notebook._broadcast_mode)
        for tab in (self.a, self.b):
            tab._input_owner = weakref.ref(self.tabs)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.store = MacroStore(Path(temporary.name) / 'synthetic-macros.enc')
        self.macro = self.store.add(Macro(name='Synthetic', steps=[{'type': 'text', 'text': 'harmless'}]))
        self.busy = set()
        self.owner = SimpleNamespace(win=SimpleNamespace(terminal_tabs=self.tabs, closing=False), store=self.store,
                                     state='ready', recording=None, _busy=lambda tab: tab in self.busy,
                                     _current_terminal=lambda: (self.a, self.a.active_terminal),
                                     _confirm_run=mock.Mock(return_value=True), _run_prepared=mock.Mock(return_value=True),
                                     notify=mock.Mock(), _ensure_unlocked=mock.Mock())

    def test_capture_does_not_copy_macro_bodies_and_executes_existing_engine(self):
        with mock.patch.object(self.macro, 'copy', side_effect=AssertionError('No eager body copies')):
            context = self.capture(self.owner)
        self.assertTrue(context.valid())
        self.assertEqual(context.targets, ((self.a, self.a.active_terminal), (self.b, self.b.active_terminal)))
        self.assertIn('2', context.scope)
        self.assertTrue(context.execute(self.macro.id))
        self.owner._run_prepared.assert_called_once()
        prepared = self.owner._run_prepared.call_args.args
        self.assertEqual(prepared[0].to_dict(), self.macro.to_dict())
        self.assertIsNot(prepared[0], self.macro)
        self.assertEqual(prepared[3], context.targets)

    def test_policy_round_trip_and_reconnected_session_reject(self):
        from ophion.gtkui.terminal.input_targets import invalidate

        for state in (self.tabs, self.a, self.b):
            with self.subTest(state=state):
                context = self.capture(self.owner)
                invalidate(state)
                self.assertFalse(context.valid())
                self.assertFalse(context.execute(self.macro.id))
        self.owner._run_prepared.assert_not_called()

    def test_original_terminal_and_current_session_are_required(self):
        context = self.capture(self.owner)
        self.tabs.current = self.b
        self.assertFalse(context.valid())
        self.tabs.current = self.a
        self.a.terminals = []
        self.assertFalse(context.valid())
        self.a.terminals = [context.term]
        self.a.active_terminal = object()
        self.assertFalse(context.valid())

    def test_changed_peer_terminal_never_retargets(self):
        context = self.capture(self.owner)
        self.b.active_terminal = object()
        self.b.terminals.append(self.b.active_terminal)
        self.assertFalse(context.execute(self.macro.id))
        self.owner._run_prepared.assert_not_called()

    def test_macro_update_delete_and_replacement_reject_original_version(self):
        for change in ('update', 'delete', 'replace'):
            with self.subTest(change=change):
                if self.store.get(self.macro.id) is None:
                    self.store.add(self.macro)
                context = self.capture(self.owner)
                if change == 'update':
                    changed = self.macro.copy()
                    changed.name = 'Renamed'
                    self.store.update(changed)
                    self.macro = changed
                elif change == 'delete':
                    self.store.delete(self.macro.id)
                else:
                    self.store.restore(self.macro.copy())
                self.assertTrue(context.valid())  # catalog refresh is separate from target validity
                self.assertFalse(context.execute(self.macro.id))
        self.owner._run_prepared.assert_not_called()

    def test_busy_counts_cannot_broaden_after_capture(self):
        self.busy.add(self.b)
        context = self.capture(self.owner)
        self.assertIn('1 session ready', context.scope)
        self.assertIn('1 busy', context.scope)
        self.busy.clear()
        self.assertFalse(context.valid())
        self.assertFalse(context.execute(self.macro.id))
        self.owner._run_prepared.assert_not_called()

    def test_confirmation_rechecks_targets_lifetimes_and_selected_macro(self):
        from ophion.gtkui.terminal.input_targets import invalidate

        mutations = [lambda: invalidate(self.tabs), lambda: invalidate(self.b),
                     lambda: self.busy.add(self.b), lambda: self.store.delete(self.macro.id),
                     lambda: self.macro.steps.append({'type': 'text', 'text': 'changed'})]
        for mutate in mutations:
            with self.subTest(mutate=mutate):
                self.busy.clear()
                if self.store.get(self.macro.id) is None:
                    self.store.add(self.macro)
                context = self.capture(self.owner)
                self.owner._confirm_run.side_effect = lambda *_args: (mutate(), True)[1]
                self.assertFalse(context.execute(self.macro.id))
        self.owner._run_prepared.assert_not_called()

    def test_cancel_runs_nothing(self):
        self.owner._confirm_run.return_value = False
        self.assertFalse(self.capture(self.owner).execute(self.macro.id))
        self.owner._run_prepared.assert_not_called()

    def test_closed_owner_locked_store_and_recording_invalidate(self):
        for field, value in [('closing', True), ('state', 'locked'), ('recording', object())]:
            context = self.capture(self.owner)
            target = self.owner.win if field == 'closing' else self.owner
            old = getattr(target, field)
            setattr(target, field, value)
            self.assertFalse(context.valid())
            setattr(target, field, old)

    def test_scope_isolated_and_excluded_source_are_truthful(self):
        self.tabs._tile_mode = True
        self.tabs._zoomed_tile = self.a
        context = self.capture(self.owner)
        self.assertEqual(context.targets, ((self.a, self.a.active_terminal),))
        self.assertEqual(context.scope, 'Single session · Broadcast paused')
        self.tabs._tile_mode = False
        self.tabs._broadcast_included[self.a] = False
        self.assertEqual(self.capture(self.owner).scope, 'Current session')

    def test_direct_explicit_source_keeps_legacy_current_tab_independence(self):
        from ophion.gtkui.controllers.macro_invocation import invoke

        self.tabs.current = self.b
        self.assertIsNone(self.capture(self.owner, tab=self.a, term=self.a.active_terminal))
        self.assertTrue(invoke(self.owner, self.macro.id, tab=self.a, term=self.a.active_terminal))
        self.owner._run_prepared.assert_called_once()

    def test_policy_observer_cleanup_and_failure_do_not_block_other_observers(self):
        from ophion.gtkui.terminal.input_targets import invalidate, subscribe

        seen = []
        cleanup = subscribe(self.tabs, lambda: seen.append('first'))
        failing = subscribe(self.tabs, mock.Mock(side_effect=RuntimeError('synthetic observer error')))
        last = subscribe(self.tabs, lambda: seen.append('last'))
        with self.assertLogs('ophion.gtkui.terminal.input_targets', level='ERROR'):
            invalidate(self.tabs)
        self.assertEqual(seen, ['first', 'last'])
        cleanup(); cleanup(); failing(); last()
        invalidate(self.tabs)
        self.assertEqual(seen, ['first', 'last'])
        self.assertEqual(self.tabs._input_policy_listeners, [])

    def test_policy_observer_cleanup_owns_only_its_registration(self):
        from ophion.gtkui.terminal.input_targets import invalidate, subscribe

        callback = mock.Mock()
        first, second = subscribe(self.tabs, callback), subscribe(self.tabs, callback)
        first()
        first()
        invalidate(self.tabs)
        callback.assert_called_once_with()
        second()
        self.assertEqual(self.tabs._input_policy_listeners, [])


@unittest.skipUnless(display_available(), 'needs a display')
class InvocationNativeTests(unittest.TestCase):
    def setUp(self):
        from tests.test_macro_ui import MacroWindowTests

        self.fixture = MacroWindowTests('test_playback_is_not_user_input')
        # Use its actual encrypted store/session setup, not its test methods.
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.addCleanup(self.fixture.tearDown)
        self.macros, self.tabs = self.fixture.macros, self.fixture.tabs
        self.a = self.fixture.shell()
        self.fixture.sandbox.show_patch.stop()
        self.fixture.win.show_all()
        self.macro = self.macros.store.add(Macro(name='Guarded', confirm_before_run=True,
                                                steps=[{'type': 'text', 'text': 'printf SAFE-GUARD\\n\r'}]))

    def test_native_confirmation_policy_change_delivers_no_input(self):
        import time
        from gi.repository import GLib, Gtk
        from ophion.gtkui.controllers.macro_invocation import capture
        from ophion.gtkui.dialogs.confirm import ConfirmDialog
        from tests.test_macro_ui import pump

        self.fixture.shell()  # Broadcast legitimately requires two actual terminal sessions.
        self.tabs._focus_tab(self.a)
        self.assertTrue(pump(2, until=lambda: self.fixture.win.get_mapped()))
        context = capture(self.macros)
        seen, errors = [], []
        deadline = time.monotonic() + 3

        def confirm_when_mapped():
            dialogs = [w for w in Gtk.Window.list_toplevels() if isinstance(w, ConfirmDialog) and w.get_mapped()]
            if dialogs:
                seen.append(dialogs[0])
                self.tabs.set_broadcast_mode(True)
                dialogs[0].confirm_button.clicked()
                return False
            if time.monotonic() > deadline:
                errors.append('Native confirmation did not map')
                for window in Gtk.Window.list_toplevels():
                    if isinstance(window, ConfirmDialog):
                        window.response(Gtk.ResponseType.CANCEL)
                return False
            return True

        source = GLib.timeout_add(20, confirm_when_mapped)
        try:
            self.assertFalse(context.execute(self.macro.id))
        finally:
            if GLib.MainContext.default().find_source_by_id(source):
                GLib.source_remove(source)
        self.assertEqual(errors, [])
        self.assertEqual(len(seen), 1)
        pump(0.1)
        self.assertNotIn('SAFE-GUARD', self.fixture.text(self.a))
        self.assertFalse(self.macros.playbacks)

    def test_captured_context_delegates_same_players_and_preserves_terminal(self):
        from ophion.gtkui.controllers.macro_invocation import capture
        from tests.test_macro_ui import pump

        terminal = self.a.active_terminal
        context = capture(self.macros)
        with mock.patch.object(self.macros, 'confirm', return_value=True):
            self.assertTrue(context.execute(self.macro.id))
        self.assertTrue(pump(3, until=lambda: not self.macros.playbacks))
        pump(0.1)
        self.assertIs(self.a.active_terminal, terminal)
        self.assertIn('SAFE-GUARD', self.fixture.text(self.a))

    def test_real_notebook_isolation_scope_and_targets(self):
        from ophion.gtkui.controllers.macro_invocation import capture

        other = self.fixture.shell()
        for tab in (self.a, other):
            self.tabs._on_broadcast_include_toggled(tab, True)
        self.tabs.set_broadcast_mode(True)
        self.tabs._focus_tab(self.a)
        before = capture(self.macros)
        self.assertEqual(len(before.targets), 2)
        self.assertIn('Broadcast', before.scope)
        self.tabs.toggle_tile_zoom(self.a)
        self.assertFalse(before.valid())
        isolated = capture(self.macros)
        self.assertEqual(isolated.targets, ((self.a, self.a.active_terminal),))
        self.assertEqual(isolated.scope, 'Single session · Broadcast paused')
        self.assertTrue(self.tabs.broadcast_active)
        self.tabs.toggle_tile_zoom(self.a)
        self.assertFalse(isolated.valid())
        self.assertEqual(len(capture(self.macros).targets), 2)


@unittest.skipUnless(display_available(), 'needs a display')
class InvocationIsolationPlaybackTests(unittest.TestCase):
    def test_running_group_stops_isolated_peer_and_never_adds_new_target(self):
        from tests.test_broadcast_input_policy import BroadcastInputPolicyTests, wait_for
        from ophion.gtkui.controllers.macro_invocation import capture

        fixture = BroadcastInputPolicyTests('test_running_macro_sink_stops_when_peer_is_isolated')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        owner, notebook = fixture.win.macros, fixture.notebook
        fixture.sandbox.use_keybox('synthetic-invocation-key')
        owner.start()
        a, b, c = fixture.tabs
        notebook._on_broadcast_include_toggled(c, False)
        macro = owner.store.add(Macro(name='Two harmless steps', steps=[{'type': 'text', 'text': 'FIRST'},
                                                                      {'type': 'text', 'text': 'SECOND'}]))
        context = capture(owner)
        self.assertEqual(tuple(tab for tab, _term in context.targets), (a, b))
        states = []
        progress = owner._progress

        def isolate_at_second_step(playback, index, total):
            progress(playback, index, total)
            if playback.tab is a and index == 2:
                states.append(owner.playbacks[b].player.index)
                notebook.toggle_tile_zoom(a)
                notebook._on_broadcast_include_toggled(c, True)

        with mock.patch.object(owner, '_progress', side_effect=isolate_at_second_step), \
                mock.patch.object(owner, 'ask_run_on_sessions', return_value=(True, False)):
            self.assertTrue(context.execute(macro.id))
            group = owner.playbacks[a].group
            self.assertTrue(wait_for(lambda: not owner.playbacks))
        self.assertEqual(states, [1])  # Both actual PTYs received step one before isolation.
        fixture.expect([b'FIRSTSECOND', b'FIRST', b''])
        self.assertEqual(group.results[a], 'done')
        self.assertEqual(group.results[b], 'stopped')
        self.assertNotIn(c, group.results)
        notebook.toggle_tile_zoom(a)
        self.assertTrue(notebook.broadcast_active)
        self.assertEqual(fixture.read(), [b'FIRSTSECOND', b'FIRST', b''])
        self.assertFalse(owner.playbacks)
