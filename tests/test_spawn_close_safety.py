"""Native spawn completion remains owned by its original live tab and pane."""

import signal
import subprocess
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

from tests.gtk_window_fixture import display_available
from tests.refactor.test_task_sites import pump


@unittest.skipUnless(display_available(), "needs a display")
class SpawnCloseSafetyTests(unittest.TestCase):
    def setUp(self):
        from ophion.config import HostEntry
        from ophion.gtk_terminal import TerminalTab

        self.tab = TerminalTab(HostEntry("synthetic-spawn"), lambda *_args: None, autostart=False)
        from gi.repository import Gtk

        self.window = Gtk.OffscreenWindow()
        self.window.add(self.tab)
        self.addCleanup(self.window.destroy)
        self.window.show_all()
        # No authentication probe or external command runs during these callback tests.
        which = mock.patch("ophion.gtk_terminal.shutil.which", return_value=None)
        which.start()
        self.addCleanup(which.stop)
        watcher = mock.patch.object(self.tab, "_watch_authentication")
        self.watch = watcher.start()
        self.addCleanup(watcher.stop)

    def primary(self):
        with mock.patch.object(self.tab._terminal, "spawn_async") as spawn:
            self.tab._start_child(["synthetic-ssh"], [])
        return spawn.call_args.args[9]

    def secondary(self):
        self.tab._duplicate_pane_once()  # VTE spawn is patched by each caller.
        connection = self.tab._secondary_connection
        self.assertTrue(pump(lambda: connection._start_source == 0, timeout=2), "split start stayed queued")
        self.assertTrue(self.tab._secondary_terminal.get_mapped())
        self.assertIs(connection._terminal, self.tab._secondary_terminal)
        return self.tab._secondary_terminal

    def test_live_primary_completion_is_published_once(self):
        callback = self.primary()
        with mock.patch.object(self.tab, "focus_terminal") as focus:
            callback(self.tab._terminal, 42420, None, None)
            callback(self.tab._terminal, 42420, None, None)
        self.assertEqual(self.tab._child_pid, 42420)
        self.assertTrue(self.tab.is_session_active())
        self.watch.assert_called_once()
        focus.assert_called_once()

    def test_destroyed_primary_completion_stops_returned_child_once_without_ui(self):
        callback = self.primary()
        self.tab.destroy()
        with mock.patch("ophion.gtk_terminal.os.kill") as kill, \
                mock.patch.object(self.tab, "_set_status") as status, \
                mock.patch.object(self.tab, "focus_terminal") as focus:
            callback(self.tab._terminal, 42421, None, None)
            callback(self.tab._terminal, 42421, None, None)
        kill.assert_called_once_with(42421, signal.SIGTERM)
        status.assert_not_called()
        focus.assert_not_called()
        self.watch.assert_not_called()
        self.assertIsNone(self.tab._child_pid)

    def test_stale_primary_completion_cannot_replace_new_attempt(self):
        old, current = self.primary(), self.primary()
        with mock.patch("ophion.gtk_terminal.os.kill") as kill:
            current(self.tab._terminal, 42422, None, None)
            old(self.tab._terminal, 42423, None, None)
        self.assertEqual(self.tab._child_pid, 42422)
        kill.assert_called_once_with(42423, signal.SIGTERM)
        self.watch.assert_called_once()

    def test_destroyed_error_completion_does_not_publish_or_queue_closed_signal(self):
        callback = self.primary()
        self.tab.destroy()
        with mock.patch.object(self.tab, "_set_status") as status, \
                mock.patch("ophion.gtk_terminal.GLib.idle_add") as idle, \
                mock.patch("ophion.gtk_terminal.os.kill") as kill:
            callback(self.tab._terminal, -1, SimpleNamespace(message="synthetic failure"), None)
        status.assert_not_called()
        idle.assert_not_called()
        kill.assert_not_called()

    def test_child_exit_before_completion_does_not_resurrect_or_signal_reaped_pid(self):
        callback = self.primary()
        self.tab._terminal.emit("child-exited", 0)
        with mock.patch.object(self.tab, "_set_status") as status, \
                mock.patch("ophion.gtk_terminal.os.kill") as kill:
            callback(self.tab._terminal, 42424, None, None)
        status.assert_not_called()
        kill.assert_not_called()
        self.assertIsNone(self.tab._child_pid)

    def test_failed_completion_deferred_signal_is_discarded_after_destroy(self):
        callback = self.primary()
        with mock.patch("ophion.gtk_terminal.GLib.idle_add") as idle, \
                mock.patch.object(self.tab, "_log") as log:
            callback(self.tab._terminal, -1, SimpleNamespace(message="synthetic error"), None)
        log.assert_called_once()
        deferred = idle.call_args.args[0]
        self.tab.destroy()
        with mock.patch.object(self.tab, "emit") as emit:
            deferred()
        emit.assert_not_called()

    def test_negative_pid_deferred_signal_does_not_close_restarted_session(self):
        callback = self.primary()
        with mock.patch("ophion.gtk_terminal.GLib.idle_add") as idle, \
                mock.patch.object(self.tab, "_log") as log:
            callback(self.tab._terminal, -1, None, None)
        log.assert_called_once()
        deferred = idle.call_args.args[0]
        current = self.primary()
        current(self.tab._terminal, 42428, None, None)
        with mock.patch.object(self.tab, "emit") as emit:
            deferred()
        emit.assert_not_called()
        self.assertEqual(self.tab._child_pid, 42428)
        self.assertTrue(self.tab.is_session_active())

    def test_secondary_pid_and_activity_survive_primary_exit_then_clear_on_exit(self):
        with mock.patch("ophion.gtk_terminal.Vte.Terminal.spawn_async") as spawn:
            term = self.secondary()
        self.assertTrue(self.tab._secondary_active)
        self.assertIsNone(self.tab._secondary_pid)
        spawn.call_args.args[9](term, 42425, None, None)
        self.tab._on_child_exited(self.tab._terminal, 0)
        self.assertFalse(self.tab.is_session_active())
        self.assertTrue(self.tab._secondary_active)
        self.assertEqual(self.tab._secondary_pid, 42425)
        with mock.patch("ophion.gtk_terminal.GLib.idle_add"):
            term.emit("child-exited", 0)
        self.assertFalse(self.tab._secondary_active)
        self.assertIsNone(self.tab._secondary_pid)

    def test_secondary_error_and_negative_pid_are_not_live(self):
        with mock.patch("ophion.gtk_terminal.Vte.Terminal.spawn_async") as spawn:
            term = self.secondary()
        callback = spawn.call_args.args[9]
        callback(term, -1, SimpleNamespace(message="synthetic failure"), None)
        self.assertFalse(self.tab._secondary_active)
        self.assertIsNone(self.tab._secondary_pid)
        self.tab._close_duplicate_pane()
        with mock.patch("ophion.gtk_terminal.Vte.Terminal.spawn_async") as spawn:
            term = self.secondary()
        with mock.patch("ophion.gtk_terminal.os.kill") as kill:
            spawn.call_args.args[9](term, -1, None, None)
        self.assertFalse(self.tab._secondary_active)
        self.assertIsNone(self.tab._secondary_pid)
        kill.assert_not_called()

    def test_removed_secondary_completion_cannot_bind_to_replacement(self):
        with mock.patch("ophion.gtk_terminal.Vte.Terminal.spawn_async") as spawn:
            old = self.secondary()
        callback = spawn.call_args.args[9]
        self.tab._close_duplicate_pane()
        self.assertFalse(self.tab._secondary_active)
        with mock.patch("ophion.gtk_terminal.Vte.Terminal.spawn_async") as spawn:
            new = self.secondary()
        spawn.call_args.args[9](new, 42426, None, None)
        with mock.patch("ophion.gtk_terminal.os.kill") as kill:
            callback(old, 42427, None, None)
            callback(old, 42427, None, None)
        self.assertIs(self.tab._secondary_terminal, new)
        self.assertEqual(self.tab._secondary_pid, 42426)
        self.assertTrue(self.tab._secondary_active)
        kill.assert_called_once_with(42427, signal.SIGTERM)

    def test_deferred_secondary_exit_cannot_close_replacement_pane(self):
        with mock.patch("ophion.gtk_terminal.Vte.Terminal.spawn_async"):
            old = self.secondary()
        with mock.patch("ophion.gtk_terminal.GLib.idle_add") as idle:
            self.tab._on_secondary_child_exited(old, 0)
        callback = idle.call_args.args[0]
        self.tab._close_duplicate_pane()
        with mock.patch("ophion.gtk_terminal.Vte.Terminal.spawn_async"):
            new = self.secondary()
        callback()
        self.assertIs(self.tab._secondary_terminal, new)
        self.assertTrue(self.tab._secondary_active)
        with mock.patch("ophion.gtk_terminal.GLib.idle_add") as idle:
            self.tab._on_secondary_child_exited(old, 0)
        idle.assert_not_called()
        self.assertTrue(self.tab._secondary_active)

    def test_authenticated_secondary_deferred_close_cannot_remove_replacement(self):
        with mock.patch("ophion.gtk_terminal.Vte.Terminal.spawn_async") as spawn:
            old = self.secondary()
        connection = self.tab._secondary_connection
        spawn.call_args.args[9](old, 42431, None, None)
        connection._authenticated = True
        # Deliver the real child signal, then the two queued lifecycle stages.
        with mock.patch("ophion.gtk_terminal.GLib.idle_add", return_value=0) as idle:
            old.emit("child-exited", 0)
            emit, *args = idle.call_args.args
            emit(*args)
            deferred_close = idle.call_args.args[0]
        self.tab._close_duplicate_pane()
        with mock.patch("ophion.gtk_terminal.Vte.Terminal.spawn_async") as spawn:
            new = self.secondary()
        spawn.call_args.args[9](new, 42432, None, None)
        deferred_close()
        self.assertIs(self.tab._secondary_terminal, new)
        self.assertEqual(self.tab._secondary_pid, 42432)
        self.assertTrue(self.tab._secondary_active)

    def test_secondary_child_exit_before_completion_does_not_resurrect_or_kill_reaped_pid(self):
        with mock.patch("ophion.gtk_terminal.Vte.Terminal.spawn_async") as spawn:
            term = self.secondary()
        callback = spawn.call_args.args[9]
        term.emit("child-exited", 0)
        with mock.patch("ophion.gtk_terminal.os.kill") as kill:
            callback(term, 42429, None, None)
        kill.assert_not_called()
        self.assertFalse(self.tab._secondary_active)
        self.assertIsNone(self.tab._secondary_pid)
        self.assertIsNone(self.tab._secondary_connection._child_pid)

    def test_destroyed_secondary_before_idle_start_never_spawns(self):
        with mock.patch("ophion.gtk_terminal.Vte.Terminal.spawn_async") as spawn:
            self.tab._duplicate_pane_once()
            connection = self.tab._secondary_connection
            self.assertNotEqual(connection._start_source, 0)
            self.tab._close_duplicate_pane()
            self.assertEqual(connection._start_source, 0)
            self.assertTrue(pump(lambda: not connection._start_source, timeout=2))
        spawn.assert_not_called()
        self.assertIsNone(self.tab._secondary_terminal)
        self.assertFalse(self.tab._secondary_active)

    def test_destroyed_completion_stops_real_harmless_local_child(self):
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        def cleanup():
            if child.poll() is None:
                child.terminate()
            child.wait(timeout=5)
        self.addCleanup(cleanup)
        callback = self.primary()
        self.tab.destroy()
        callback(self.tab._terminal, child.pid, None, None)
        self.assertEqual(child.wait(timeout=5), -signal.SIGTERM)
        with mock.patch("ophion.gtk_terminal.os.kill") as kill:
            callback(self.tab._terminal, child.pid, None, None)
        kill.assert_not_called()


@unittest.skipUnless(display_available(), "needs a display")
class LocalSpawnCloseSafetyTests(unittest.TestCase):
    def setUp(self):
        from ophion.gtkui.local_terminal import LocalTerminalTab
        from ophion.settings import LocalShellSettings

        self.logs = []
        with mock.patch("ophion.gtkui.local_terminal.Vte.Terminal.spawn_async") as spawn:
            self.tab = LocalTerminalTab(lambda *args: self.logs.append(args),
                                        settings=LocalShellSettings(command="/bin/sh", on_exit="hold"))
        self.callback = spawn.call_args.args[9]
        self.addCleanup(self.tab.destroy)

    def test_destroyed_local_completion_cannot_resurrect_shell(self):
        self.tab.destroy()
        with mock.patch("ophion.gtk_terminal.os.kill") as kill, \
                mock.patch.object(self.tab, "_set_status") as status, \
                mock.patch.object(self.tab, "focus_terminal") as focus:
            self.callback(self.tab._terminal, 42501, None, None)
            self.callback(self.tab._terminal, 42501, None, None)
        kill.assert_called_once_with(42501, signal.SIGTERM)
        status.assert_not_called()
        focus.assert_not_called()
        self.assertIsNone(self.tab._shell_pid)
        self.assertIsNone(self.tab._child_pid)

    def test_local_secondary_pending_and_live_state_clear_on_exit(self):
        self.callback(self.tab._terminal, 42502, None, None)
        with mock.patch("ophion.gtkui.local_terminal.Vte.Terminal.spawn_async") as spawn:
            self.tab._duplicate_pane_once()
        term = self.tab._secondary_terminal
        self.assertTrue(self.tab._secondary_active)
        self.assertIsNone(self.tab._secondary_pid)
        spawn.call_args.args[9](term, 42503, None, None)
        self.assertTrue(self.tab._secondary_active)
        self.assertEqual(self.tab._secondary_pid, 42503)
        with mock.patch("ophion.gtk_terminal.GLib.idle_add"):
            self.tab._on_secondary_child_exited(term, 0)
        self.assertFalse(self.tab._secondary_active)
        self.assertIsNone(self.tab._secondary_pid)
        self.assertEqual(self.tab._shell_pid, 42502)
        self.assertTrue(self.tab.is_session_active())

    def test_secondary_failure_preserves_live_primary(self):
        self.callback(self.tab._terminal, 42504, None, None)
        with mock.patch("ophion.gtkui.local_terminal.Vte.Terminal.spawn_async") as spawn:
            self.tab._duplicate_pane_once()
        spawn.call_args.args[9](self.tab._secondary_terminal, -1, SimpleNamespace(message="synthetic error"), None)
        self.assertFalse(self.tab._secondary_active)
        self.assertIsNone(self.tab._secondary_pid)
        self.assertEqual(self.tab._shell_pid, 42504)
        self.assertEqual(self.tab._child_pid, 42504)
        self.assertTrue(self.tab.is_session_active())
        self.assertTrue(any("secondary shell" in message for message, _level in self.logs))

    def test_superseded_local_completion_preserves_current_shell(self):
        with mock.patch("ophion.gtkui.local_terminal.Vte.Terminal.spawn_async") as spawn:
            self.tab._spawn_local(self.tab._terminal, None)
        spawn.call_args.args[9](self.tab._terminal, 42505, None, None)
        with mock.patch("ophion.gtk_terminal.os.kill") as kill:
            self.callback(self.tab._terminal, 42506, None, None)
        kill.assert_called_once_with(42506, signal.SIGTERM)
        self.assertEqual(self.tab._shell_pid, 42505)
        self.assertEqual(self.tab._child_pid, 42505)

    def test_destroyed_local_error_and_new_spawn_do_not_touch_widgets(self):
        self.tab.destroy()
        with mock.patch.object(self.tab, "_spawn_failed") as failed, \
                mock.patch("ophion.gtkui.local_terminal.Vte.Terminal.spawn_async") as spawn:
            self.callback(self.tab._terminal, -1, SimpleNamespace(message="synthetic error"), None)
            self.tab._spawn_local(self.tab._terminal, None)
        failed.assert_not_called()
        spawn.assert_not_called()
