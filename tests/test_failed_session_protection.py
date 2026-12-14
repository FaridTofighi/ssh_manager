"""Failure finalization must not weaken live-session close protection.

Real mapped GTK/VTE owners and production close preflights; only process creation,
authentication polling and confirmation responses are synthetic. No SSH is run.
"""
import signal
import unittest
from types import SimpleNamespace
from unittest import mock

from tests.gtk_window_fixture import display_available
from tests.refactor.test_task_sites import pump


@unittest.skipUnless(display_available(), "needs a display")
class FailedSessionProtectionTests(unittest.TestCase):
    def setUp(self):
        from gi.repository import Gtk
        from ophion.gtk_terminal import TerminalNotebook, TerminalTab

        # Keep patches alive through native widget destruction and queued cleanup.
        for name in ("_watch_authentication", "_start_password_prompt_poll", "_start_stats_updates"):
            patch = mock.patch.object(TerminalTab, name)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch("ophion.gtk_terminal.os.kill")
        self.kill = patch.start()
        self.addCleanup(patch.stop)
        self.logs = []
        self.notebook = TerminalNotebook(lambda *args: self.logs.append(args))
        self.window = Gtk.Window()
        self.window.set_default_size(1000, 650)
        self.window.add(self.notebook)
        self.addCleanup(self.window.destroy)
        self.window.show_all()
        self.tab = self.page("synthetic-primary")

    def page(self, alias):
        from ophion.config import HostEntry
        tab = self.notebook.new_terminal(HostEntry(alias), autostart=False)
        self.assertTrue(pump(tab._terminal.get_mapped, timeout=2))
        return tab

    def spawn(self, tab):
        with mock.patch.object(tab._terminal, "spawn_async") as spawn:
            tab._start_child(["synthetic-never-executed-ssh"], [])
        spawn.assert_called_once()
        return spawn.call_args.args[9]

    def fail_spawn(self, tab):
        callback = self.spawn(tab)
        callback(tab._terminal, -1, SimpleNamespace(message="synthetic spawn failure"), None)
        from ophion.gtkui.theme.tokens import ConnectionStatus
        self.assertIs(tab.status, ConnectionStatus.FAILED)
        self.assertFalse(tab.is_session_active())
        self.assertIsNone(tab._child_pid)
        self.assertIsNone(tab._bridge)
        self.assertTrue(pump(lambda: True, timeout=2))

    def split(self):
        from ophion.gtk_terminal import TerminalTab
        # Exercise actual adoption/mounting; defer all transport work to spawn().
        with mock.patch.object(TerminalTab, "_begin_connect") as begin:
            self.tab._duplicate_pane_once()
            connection = self.tab._secondary_connection
            self.assertTrue(pump(lambda: connection._start_source == 0, timeout=2))
            begin.assert_called_once()
        self.assertTrue(connection._terminal.get_mapped())
        self.assertIs(connection._terminal, self.tab._secondary_terminal)
        return connection

    def shutdown_window(self):
        return SimpleNamespace(terminal_tabs=self.notebook, closing=False,
                               _save_ui_state=mock.Mock(), _notify_warning=mock.Mock())

    def test_connecting_and_connected_primary_require_consent(self):
        from ophion.gtkui.session_close import active_terminal, confirm_terminals
        from ophion.gtkui.controllers.shutdown import request_close
        callback = self.spawn(self.tab)
        for phase in ("pending", "started", "authenticated"):
            with self.subTest(phase=phase):
                if phase == "started":
                    callback(self.tab._terminal, 42420, None, None)
                elif phase == "authenticated":
                    self.tab._on_authenticated("sentinel")
                    self.assertTrue(self.tab._authenticated)
                self.assertTrue(active_terminal(self.tab))
                with mock.patch("ophion.gtkui.session_close.confirm", return_value=False) as ask:
                    self.assertFalse(confirm_terminals(self.window, [self.tab]))
                    self.notebook.close_tab(self.tab)
                self.assertEqual(ask.call_count, 2)
                win, quit_ask = self.shutdown_window(), mock.Mock(return_value=False)
                self.assertTrue(request_close(win, quit_ask))
                quit_ask.assert_called_once()
                win._save_ui_state.assert_not_called()
                self.assertFalse(win.closing)
                self.assertIn(self.tab, self.notebook.tabs())

    def test_finalized_failed_primary_needs_no_close_or_shutdown_warning(self):
        from ophion.gtkui.session_close import active_terminal, confirm_terminals, CloseSnapshot
        from ophion.gtkui.controllers.shutdown import request_close
        self.fail_spawn(self.tab)
        self.assertFalse(active_terminal(self.tab))
        with CloseSnapshot([self.tab]) as snapshot:
            self.assertTrue(snapshot.valid([self.tab]))
            self.assertTrue(snapshot.valid_page(self.tab))
        win, quit_ask = self.shutdown_window(), mock.Mock(return_value=False)
        self.assertFalse(request_close(win, quit_ask))
        quit_ask.assert_not_called()
        win._save_ui_state.assert_called_once()
        with mock.patch("ophion.gtkui.session_close.confirm", return_value=False) as ask:
            self.assertTrue(confirm_terminals(self.window, [self.tab]))
            self.notebook.close_tab(self.tab)
        ask.assert_not_called()
        self.assertTrue(self.tab._destroyed)
        self.assertEqual(self.notebook.tabs(), [])

    def test_failed_status_with_retained_resource_is_still_protected(self):
        from ophion.gtkui.session_close import active_terminal
        self.fail_spawn(self.tab)
        for name, value in (("_child_pid", 42421), ("_bridge", object()),
                            ("_secondary_pid", 42422), ("_secondary_active", True)):
            with self.subTest(resource=name), mock.patch.object(self.tab, name, value, create=True):
                self.assertTrue(active_terminal(self.tab))
                with mock.patch("ophion.gtkui.session_close.confirm", return_value=False) as ask:
                    self.notebook.close_tab(self.tab)
                ask.assert_called_once()
                self.assertIn(self.tab, self.notebook.tabs())

    def test_failed_primary_keeps_connecting_then_connected_split_protected(self):
        from ophion.gtkui.session_close import active_terminal, close_split
        from ophion.gtkui.controllers.shutdown import request_close
        child = self.split()
        callback = self.spawn(child)
        terminal = child._terminal
        self.fail_spawn(self.tab)
        for phase in ("pending", "started", "authenticated"):
            with self.subTest(phase=phase):
                if phase == "started":
                    callback(terminal, 42423, None, None)
                elif phase == "authenticated":
                    child._on_authenticated("sentinel")
                    self.assertTrue(child._authenticated)
                self.assertTrue(active_terminal(self.tab))
                with mock.patch("ophion.gtkui.session_close.confirm", return_value=False) as ask:
                    self.notebook.close_tab(self.tab)
                    close_split(self.tab)
                self.assertEqual(ask.call_count, 2)
                win, quit_ask = self.shutdown_window(), mock.Mock(return_value=False)
                self.assertTrue(request_close(win, quit_ask))
                quit_ask.assert_called_once()
                self.assertIs(self.tab._secondary_terminal, terminal)
                self.assertIs(self.tab._secondary_connection, child)
                self.assertTrue(terminal.get_mapped())
                self.assertFalse(child._destroyed)
                self.assertIn(self.tab, self.notebook.tabs())

    def test_finalized_failed_split_is_unprotected_but_primary_remains_live(self):
        from ophion.gtkui.session_close import active_terminal, close_split
        self.spawn(self.tab)(self.tab._terminal, 42424, None, None)
        primary = self.tab._terminal
        child = self.split()
        self.fail_spawn(child)
        self.assertFalse(self.tab._secondary_active)
        self.assertIsNone(self.tab._secondary_pid)
        self.assertTrue(active_terminal(self.tab))
        with mock.patch("ophion.gtkui.session_close.confirm", return_value=False) as ask:
            close_split(self.tab)
        ask.assert_not_called()
        self.assertIsNone(self.tab._secondary_terminal)
        self.assertIs(self.tab._terminal, primary)
        self.assertEqual(self.tab._child_pid, 42424)
        self.assertTrue(self.tab.is_session_active())

    def test_both_failed_panes_close_without_warning(self):
        from ophion.gtkui.session_close import active_terminal
        child = self.split()
        self.fail_spawn(child)
        self.fail_spawn(self.tab)
        self.assertFalse(active_terminal(self.tab))
        with mock.patch("ophion.gtkui.session_close.confirm", return_value=False) as ask:
            self.notebook.close_tab(self.tab)
        ask.assert_not_called()
        self.assertTrue(child._destroyed)
        self.assertEqual(self.notebook.tabs(), [])

    def test_failed_tab_does_not_hide_another_live_tab_from_shutdown(self):
        from ophion.gtkui.controllers.shutdown import request_close
        self.fail_spawn(self.tab)
        other = self.page("synthetic-other")
        self.spawn(other)(other._terminal, 42434, None, None)
        with mock.patch("ophion.gtkui.session_close.confirm", return_value=False) as ask:
            self.notebook.close_tab(self.tab)
        ask.assert_not_called()
        self.assertEqual(self.notebook.tabs(), [other])
        win, quit_ask = self.shutdown_window(), mock.Mock(return_value=False)
        self.assertTrue(request_close(win, quit_ask))
        quit_ask.assert_called_once()
        win._save_ui_state.assert_not_called()
        self.assertTrue(other.is_session_active())
        self.assertFalse(other._destroyed)

    def test_split_replacement_during_consent_is_kept_open(self):
        from ophion.gtkui.session_close import close_split
        old = self.split()
        self.spawn(old)(old._terminal, 42435, None, None)
        replacements = []
        def answer(*_args, **_kwargs):
            self.tab._close_duplicate_pane()
            new = self.split()
            self.spawn(new)(new._terminal, 42436, None, None)
            replacements.append(new)
            return True
        with mock.patch("ophion.gtkui.session_close.confirm", side_effect=answer) as ask:
            close_split(self.tab)
        ask.assert_called_once()
        self.assertIs(self.tab._secondary_connection, replacements[0])
        self.assertEqual(self.tab._secondary_pid, 42436)
        self.assertTrue(self.tab._secondary_active)
        self.assertFalse(replacements[0]._destroyed)

    def test_current_spawn_failure_emits_one_failed_close_after_finalization(self):
        from ophion.gtkui.session_close import active_terminal
        from ophion.gtkui.theme.tokens import ConnectionStatus
        observed = []
        self.tab.connect("session-closed", lambda tab, _alias, normal:
                         observed.append((normal, tab.status, active_terminal(tab))))
        callback = self.spawn(self.tab)
        error = SimpleNamespace(message="synthetic spawn failure")
        callback(self.tab._terminal, -1, error, None)
        callback(self.tab._terminal, -1, error, None)
        self.assertTrue(pump(lambda: len(observed) == 1, timeout=2))
        self.assertEqual(observed, [(False, ConnectionStatus.FAILED, False)])

    def test_failure_during_consent_invalidates_snapshot_and_shutdown(self):
        from ophion.gtkui.session_close import CloseSnapshot
        from ophion.gtkui.controllers.shutdown import request_close
        callback = self.spawn(self.tab)
        with CloseSnapshot([self.tab]) as snapshot:
            win = self.shutdown_window()
            def answer(*_args, **_kwargs):
                callback(self.tab._terminal, -1, SimpleNamespace(message="synthetic failure"), None)
                return True
            self.assertTrue(request_close(win, answer))
            self.assertFalse(snapshot.valid([self.tab]))
            self.assertFalse(snapshot.valid_page(self.tab))
        win._save_ui_state.assert_not_called()
        win._notify_warning.assert_called_once()
        self.assertFalse(win.closing)
        self.assertIn(self.tab, self.notebook.tabs())

    def test_retry_during_consent_cannot_close_replacement_attempt(self):
        from ophion.gtkui.session_close import CloseSnapshot
        self.spawn(self.tab)
        with CloseSnapshot([self.tab]) as snapshot:
            def answer(*_args, **_kwargs):
                self.fail_spawn(self.tab)
                self.spawn(self.tab)
                return True
            with mock.patch("ophion.gtkui.session_close.confirm", side_effect=answer):
                self.notebook.close_tab(self.tab)
            self.assertIn(self.tab, self.notebook.tabs())
            self.assertFalse(self.tab._destroyed)
            self.assertFalse(snapshot.valid([self.tab]))
        self.assertIn(self.tab, self.notebook.tabs())
        self.assertFalse(self.tab._destroyed)

    def test_stale_failed_spawn_does_not_end_new_primary(self):
        old = self.spawn(self.tab)
        current = self.spawn(self.tab)
        seen = []
        self.tab.connect("session-closed", lambda *_args: seen.append(True))
        current(self.tab._terminal, 42425, None, None)
        old(self.tab._terminal, -1, SimpleNamespace(message="obsolete failure"), None)
        self.assertTrue(pump(lambda: True, timeout=2))
        self.assertEqual(seen, [])
        self.assertEqual(self.tab._child_pid, 42425)
        self.assertTrue(self.tab.is_session_active())

    def test_old_split_completion_and_deferred_close_keep_replacement(self):
        old = self.split()
        callback = self.spawn(old)
        old._authenticated = True
        old._set_status("Disconnected", False)
        self.tab._close_duplicate_pane()
        new = self.split()
        self.spawn(new)(new._terminal, 42426, None, None)
        old._close_ended()
        callback(old._terminal, 42427, None, None)
        self.kill.assert_called_once_with(42427, signal.SIGTERM)
        self.assertIs(self.tab._secondary_connection, new)
        self.assertEqual(self.tab._secondary_pid, 42426)
        self.assertTrue(self.tab._secondary_active)

    def test_deferred_primary_exit_cannot_publish_into_restarted_attempt(self):
        self.spawn(self.tab)(self.tab._terminal, 42432, None, None)
        self.tab._authenticated = True
        seen = []
        self.tab.connect("session-closed", lambda *_args: seen.append(True))
        with mock.patch("ophion.gtk_terminal.GLib.idle_add", return_value=0) as idle:
            self.tab._terminal.emit("child-exited", 0)
        deferred, *args = idle.call_args.args
        self.spawn(self.tab)(self.tab._terminal, 42433, None, None)
        deferred(*args)
        self.assertEqual(seen, [])
        self.assertEqual(self.tab._child_pid, 42433)
        self.assertTrue(self.tab.is_session_active())

    def test_authenticated_split_normal_exit_closes_only_ended_child(self):
        self.spawn(self.tab)(self.tab._terminal, 42428, None, None)
        child = self.split()
        self.spawn(child)(child._terminal, 42429, None, None)
        child._authenticated = True
        with mock.patch("ophion.gtkui.session_close.confirm", return_value=False) as ask:
            child._terminal.emit("child-exited", 0)
            self.assertTrue(pump(lambda: self.tab._secondary_terminal is None, timeout=2))
        ask.assert_not_called()
        self.assertTrue(self.tab.is_session_active())
        self.assertEqual(self.tab._child_pid, 42428)
        self.assertFalse(self.tab._destroyed)

    def test_authenticated_split_failed_exit_retains_pane_until_manual_close(self):
        from ophion.gtkui.session_close import active_terminal, close_split
        from ophion.gtkui.theme.tokens import ConnectionStatus
        self.spawn(self.tab)(self.tab._terminal, 42437, None, None)
        self.tab._on_authenticated("sentinel")
        child = self.split()
        terminal = child._terminal
        self.spawn(child)(terminal, 42438, None, None)
        child._on_authenticated("sentinel")
        closed = []
        child.connect("session-closed", lambda *_args: closed.append(True))
        terminal.emit("child-exited", 7 << 8)
        self.assertTrue(pump(lambda: bool(closed), timeout=2))
        self.assertIs(child.status, ConnectionStatus.FAILED)
        self.assertIsNotNone(child._connection_failure)
        self.assertIsNone(child._child_pid)
        self.assertFalse(child.is_session_active())
        self.assertFalse(self.tab._secondary_active)
        self.assertIsNone(self.tab._secondary_pid)
        self.assertIs(self.tab._secondary_connection, child)
        self.assertIs(self.tab._secondary_terminal, terminal)
        self.assertTrue(terminal.get_mapped())
        self.assertFalse(child._destroyed)
        self.assertTrue(active_terminal(self.tab))
        with mock.patch("ophion.gtkui.session_close.confirm", return_value=False) as ask:
            close_split(self.tab)
        ask.assert_not_called()
        self.assertTrue(child._destroyed)
        self.assertIsNone(self.tab._secondary_terminal)
        self.assertTrue(self.tab.is_session_active())
        self.assertEqual(self.tab._child_pid, 42437)
        self.assertIn(self.tab, self.notebook.tabs())

    def test_confirmed_normal_close_destroys_primary_and_split_once(self):
        self.spawn(self.tab)(self.tab._terminal, 42430, None, None)
        child = self.split()
        self.spawn(child)(child._terminal, 42431, None, None)
        destroyed = []
        self.tab.connect("destroy", lambda *_args: destroyed.append("primary"))
        child.connect("destroy", lambda *_args: destroyed.append("split"))
        with mock.patch("ophion.gtkui.session_close.confirm", return_value=True) as ask:
            self.notebook.close_tab(self.tab)
            self.notebook.close_tab(self.tab)
        ask.assert_called_once()
        self.assertCountEqual(destroyed, ["primary", "split"])
        self.assertEqual(self.notebook.tabs(), [])
