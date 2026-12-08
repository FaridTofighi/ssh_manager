"""Functional close protection: native GTK, synthetic sessions, no image capture."""
import unittest
from unittest import mock

from tests.gtk_window_fixture import display_available


@unittest.skipUnless(display_available(), "needs a display")
class SessionCloseProtectionTests(unittest.TestCase):
    def setUp(self):
        from gi.repository import Gtk
        from ophion.gtk_terminal import TerminalNotebook
        self.window = Gtk.Window()
        self.logs = []
        self.notebook = TerminalNotebook(lambda *args: self.logs.append(args))
        self.window.add(self.notebook)
        self.addCleanup(self.window.destroy)

    def page(self, name, active=True):
        from ophion.config import HostEntry
        tab = self.notebook.new_terminal(HostEntry(name), autostart=False)
        if active:
            tab._set_status("Connected", True)
        else:
            tab._set_status("Disconnected", False)
        return tab

    def test_active_cancel_keeps_every_session_and_membership(self):
        a, b = self.page("a"), self.page("b")
        self.notebook.set_broadcast_mode(True)
        before = dict(self.notebook._broadcast_included)
        with mock.patch("ophion.gtkui.session_close.confirm", return_value=False) as ask:
            self.notebook.close_tab(a)
        ask.assert_called_once()
        self.assertTrue(ask.call_args.kwargs["destructive"])
        self.assertEqual(self.notebook.tabs(), [a, b])
        self.assertEqual(self.notebook._broadcast_included, before)
        self.assertTrue(self.notebook.broadcast_active)
        self.assertFalse(self.notebook._session_close_pending)

    def test_confirmed_close_destroys_exactly_once(self):
        a = self.page("a")
        destroyed = []
        a.connect("destroy", lambda *_: destroyed.append(a))
        with mock.patch("ophion.gtkui.session_close.confirm", return_value=True) as ask:
            self.notebook.close_tab(a)
            self.notebook.close_tab(a)
        self.assertEqual(ask.call_count, 1)
        self.assertEqual(destroyed, [a])
        self.assertEqual(self.notebook.tabs(), [])

    def test_ended_session_closes_without_a_question(self):
        a = self.page("ended", active=False)
        with mock.patch("ophion.gtkui.session_close.confirm") as ask:
            self.notebook.close_tab(a)
        ask.assert_not_called()
        self.assertEqual(self.notebook.tabs(), [])

    def test_connecting_session_is_protected(self):
        a = self.page("connecting", active=False)
        a._set_status("Connecting…", False)
        with mock.patch("ophion.gtkui.session_close.confirm", return_value=False) as ask:
            self.notebook.close_tab(a)
        ask.assert_called_once()
        self.assertIn(a, self.notebook.tabs())

    def test_pending_nonterminal_connection_is_protected(self):
        from ophion.config import HostEntry
        from ophion.gtkui.rdp.tab import RdpSessionTab
        from ophion.gtkui.rdp.runtime import RdpRuntime
        page = RdpSessionTab(HostEntry('synthetic', {'hostname': 'rdp.invalid'}, protocol='rdp'),
                             lambda *_: None, runtime=RdpRuntime(reap=False), autostart=False)
        self.notebook.add_page(page)
        with mock.patch('ophion.gtkui.session_close.confirm', return_value=False) as ask:
            self.notebook.close_tab(page)
        ask.assert_called_once()
        self.assertIn(page, self.notebook.tabs())

    def test_pending_split_remains_protected_after_primary_ended(self):
        a = self.page('split', active=False)
        a._secondary_active = True
        with mock.patch('ophion.gtkui.session_close.confirm', return_value=False) as ask:
            self.notebook.close_tab(a)
        ask.assert_called_once()
        self.assertIn(a, self.notebook.tabs())

    def test_split_user_close_cancel_accept_and_context_change(self):
        from gi.repository import Vte
        from ophion.gtkui.session_close import close_split
        a = self.page('split')
        term = a._secondary_terminal = Vte.Terminal()
        self.addCleanup(term.destroy)
        a._secondary_active = True
        with mock.patch.object(a, '_close_duplicate_pane') as close:
            with mock.patch('ophion.gtkui.session_close.confirm', return_value=False):
                close_split(a)
            close.assert_not_called()
            def replace(*_args, **_kwargs):
                a._secondary_pid = 123
                return True
            with mock.patch('ophion.gtkui.session_close.confirm', side_effect=replace):
                close_split(a)
            close.assert_not_called()
            self.assertIn('split session was kept open', self.logs[-1][0])
            with mock.patch('ophion.gtkui.session_close.confirm', return_value=True):
                close_split(a)
            close.assert_called_once_with()
        self.assertFalse(self.notebook._session_close_pending)

    def test_split_user_close_is_blocked_inside_tab_confirmation(self):
        from gi.repository import Vte
        from ophion.gtkui.session_close import close_split
        a = self.page('split')
        term = a._secondary_terminal = Vte.Terminal()
        self.addCleanup(term.destroy)
        a._secondary_active = True
        def answer(*_args, **_kwargs):
            close_split(a)
            return False
        with mock.patch.object(a, '_close_duplicate_pane') as close, \
                mock.patch('ophion.gtkui.session_close.confirm', side_effect=answer) as ask:
            self.notebook.close_tab(a)
        close.assert_not_called()
        ask.assert_called_once()

    def test_bulk_cancel_after_specialized_question_removes_nothing(self):
        keep, a, b = self.page("keep"), self.page("ended", False), self.page("busy")
        with mock.patch("ophion.gtkui.session_close.confirm", return_value=True), \
                mock.patch.object(a, "confirm_close", return_value=True), \
                mock.patch.object(b, "confirm_close", return_value=False):
            self.notebook.close_others(keep)
        self.assertEqual(self.notebook.tabs(), [keep, a, b])
        self.assertFalse(a._destroyed)

    def test_broadcast_ended_group_does_not_close_peers_after_cancel(self):
        from gi.repository import GLib
        a, b = self.page('a', False), self.page('b', False)
        a._secondary_active = True
        with mock.patch.object(self.notebook, 'ended_broadcast_peers', return_value=[b]), \
                mock.patch('ophion.gtkui.session_close.confirm', return_value=False) as ask:
            self.notebook.close_with_broadcast_peers(a)
            context = GLib.MainContext.default()
            while context.pending():
                context.iteration(False)
        ask.assert_called_once()
        self.assertEqual(self.notebook.tabs(), [a, b])

    def test_close_to_right_asks_once_for_original_targets(self):
        keep, a, b = self.page("keep"), self.page("a"), self.page("b")
        with mock.patch("ophion.gtkui.session_close.confirm", return_value=True) as ask:
            self.notebook.close_to_right(keep)
        ask.assert_called_once()
        self.assertIn("2", ask.call_args.args[2])
        self.assertEqual(self.notebook.tabs(), [keep])
        self.assertTrue(a._destroyed and b._destroyed)

    def test_reentrant_close_does_not_remove_another_tab(self):
        a, b = self.page("a"), self.page("b")
        def answer(*_args, **_kw):
            self.notebook.close_tab(b)
            self.assertEqual(self.notebook.tabs(), [a, b])
            return True
        with mock.patch("ophion.gtkui.session_close.confirm", side_effect=answer) as ask:
            self.notebook.close_tab(a)
        self.assertEqual(ask.call_count, 1)
        self.assertEqual(self.notebook.tabs(), [b])

    def test_new_session_during_confirmation_aborts_original_close(self):
        a = self.page("a")
        def answer(*_args, **_kw):
            self.page("new")
            return True
        with mock.patch("ophion.gtkui.session_close.confirm", side_effect=answer):
            self.notebook.close_tab(a)
        self.assertEqual(len(self.notebook.tabs()), 2)
        self.assertFalse(a._destroyed)
        self.assertIn("Nothing was closed", self.logs[-1][0])

    def test_disconnect_reconnect_to_same_status_is_not_old_consent(self):
        a = self.page("a")
        def answer(*_args, **_kw):
            a._set_status("Disconnected", False)
            a._set_status("Connected", True)
            return True
        with mock.patch("ophion.gtkui.session_close.confirm", side_effect=answer):
            self.notebook.close_tab(a)
        self.assertEqual(self.notebook.tabs(), [a])

    def test_destroyed_target_during_question_is_not_destroyed_twice(self):
        a = self.page("a")
        destroyed = []
        a.connect("destroy", lambda *_: destroyed.append(a))
        with mock.patch("ophion.gtkui.session_close.confirm", side_effect=lambda *_a, **_kw: a.destroy() or True):
            self.notebook.close_tab(a)
        self.notebook.close_tab(a)  # safely discard remaining notebook bookkeeping
        self.assertEqual(destroyed, [a])
        self.assertEqual(self.notebook.tabs(), [])

    def test_exception_releases_request_and_snapshot_signals(self):
        a = self.page("a")
        with mock.patch("ophion.gtkui.session_close.confirm", side_effect=RuntimeError("synthetic")):
            with self.assertRaisesRegex(RuntimeError, "synthetic"):
                self.notebook.close_tab(a)
        self.assertFalse(self.notebook._session_close_pending)
        with mock.patch("ophion.gtkui.session_close.confirm", return_value=True):
            self.notebook.close_tab(a)
        self.assertEqual(self.notebook.tabs(), [])

    def test_snapshot_handlers_are_released_on_cancel_and_success(self):
        from ophion.gtkui.session_close import CloseSnapshot
        a = self.page("a")
        with CloseSnapshot([a]) as snapshot:
            handlers = list(snapshot._handlers)
            self.assertTrue(snapshot.valid([a]))
        self.assertEqual(snapshot._handlers, [])
        self.assertTrue(all(not page.handler_is_connected(handler) for page, handler in handlers))

    def test_close_callback_cannot_close_a_reconnected_remaining_target(self):
        keep, a, b = self.page("keep"), self.page("a"), self.page("b")
        def reconnect(*_args):
            b._set_status("Disconnected", False)
            b._set_status("Connected", True)
        a.connect("destroy", reconnect)
        with mock.patch("ophion.gtkui.session_close.confirm", return_value=True):
            self.notebook.close_others(keep)
        self.assertEqual(self.notebook.tabs(), [keep, b])
        self.assertTrue(a._destroyed)
        self.assertFalse(b._destroyed)
        self.assertIn("Remaining sessions", self.logs[-1][0])

    def test_replaced_transfer_with_same_count_invalidates_snapshot(self):
        from types import SimpleNamespace
        from ophion.gtkui.session_close import CloseSnapshot
        a = self.page("a")
        jobs = [SimpleNamespace(cancel=object())]
        a.queue = SimpleNamespace(running=lambda: jobs)
        with CloseSnapshot([a]) as snapshot:
            old_job = jobs[0]
            jobs[:] = [SimpleNamespace(cancel=object())]
            self.assertFalse(snapshot.valid([a]))
            self.assertIn(old_job, snapshot._resources)


@unittest.skipUnless(display_available(), "needs a display")
class NativeCloseProtectionTests(unittest.TestCase):
    def setUp(self):
        from tests import test_broadcast_input_policy as fixture
        self.focus = fixture.BroadcastInputPolicyTests.focus.__get__(self)
        self.read = fixture.BroadcastInputPolicyTests.read.__get__(self)
        self.key = fixture.BroadcastInputPolicyTests.key.__get__(self)
        fixture.BroadcastInputPolicyTests.setUp(self)

    def test_native_ctrl_w_cancel_does_not_leak_or_change_isolation(self):
        tab = self.tabs[0]
        self.notebook.toggle_tile_zoom(tab)
        self.focus(tab)
        before = dict(self.notebook._broadcast_included)
        with mock.patch("ophion.gtkui.session_close.confirm", return_value=False) as ask:
            self.key(self.Gdk.KEY_w, self.Gdk.ModifierType.CONTROL_MASK)
        ask.assert_called_once()
        self.assertEqual(self.read(), [b"", b"", b""])
        self.assertEqual(self.notebook.tabs(), self.tabs)
        self.assertIs(self.notebook._zoomed_tile, tab)
        self.assertEqual(self.notebook._broadcast_included, before)

    def test_native_close_button_cancel_then_confirm_only_its_session(self):
        from tests.test_broadcast_input_policy import wait_for
        self.notebook.set_tile_mode(False)
        tab = self.tabs[0]
        with mock.patch("ophion.gtkui.session_close.confirm", return_value=False):
            self.notebook._tab_labels[tab].close_button.clicked()
        self.assertEqual(self.notebook.tabs(), self.tabs)
        with mock.patch("ophion.gtkui.session_close.confirm", return_value=True):
            self.notebook._tab_labels[tab].close_button.clicked()
        self.assertTrue(wait_for(lambda: tab not in self.notebook.tabs()))
        self.assertEqual(self.notebook.tabs(), self.tabs[1:])
        self.assertEqual(self.read(), [b"", b"", b""])

    def test_actual_confirmation_defaults_to_cancel_then_accepts_click(self):
        from gi.repository import GLib, Gtk
        from ophion.gtkui.dialogs.confirm import ConfirmDialog
        from tests.test_broadcast_input_policy import wait_for
        answers = []
        def answer(accept):
            dialog = next((w for w in Gtk.Window.list_toplevels() if isinstance(w, ConfirmDialog)), None)
            if dialog is None:
                return GLib.SOURCE_CONTINUE
            answers.append(dialog.get_default_widget() is dialog.cancel_button)
            (dialog.confirm_button if accept else dialog.cancel_button).clicked()
            return GLib.SOURCE_REMOVE
        tab = self.tabs[0]
        source = GLib.idle_add(answer, False)
        self.notebook.close_tab(tab)
        self.assertIn(tab, self.notebook.tabs())
        self.assertEqual(answers, [True])
        self.assertEqual(self.read(), [b"", b"", b""])
        source = GLib.idle_add(answer, True)
        self.notebook.close_tab(tab)
        self.assertTrue(wait_for(lambda: tab not in self.notebook.tabs()))
        self.assertEqual(answers, [True, True])
        self.assertGreater(source, 0)
