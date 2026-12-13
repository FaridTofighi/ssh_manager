"""Characterization (phase 3.0): the terminal methods that move to components and had no test before.

Recorded on the code before the split (``docs/refactor/terminal-inventory.md`` lists them as **untested**):
what each one calls, shows and logs. Extraction preserves these contracts; the
2026-12-13 security amendment retires inferred password capture and writes.
"""

import unittest
from unittest import mock

from ophion.config import HostEntry
from tests.gtk_window_fixture import display_available


def pump(seconds: float = 0.1) -> None:
    import time

    from gi.repository import Gtk  # type: ignore

    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        time.sleep(0.005)


@unittest.skipUnless(display_available(), "needs a display")
class TabTestCase(unittest.TestCase):
    def setUp(self) -> None:
        from ophion.gtk_terminal import TerminalTab

        patch = mock.patch("ophion.gtk_terminal.TerminalTab._spawn")
        patch.start()
        self.addCleanup(patch.stop)
        self.logs = []
        self.tab = TerminalTab(HostEntry(alias="web", options={"hostname": "10.0.0.1"}, parent_group="p",
                                         child_group="c"),
                               lambda message, level=None: self.logs.append((message, getattr(level, "value", level))),
                               autostart=False)
        self.addCleanup(self.tab.destroy)


class InputTests(TabTestCase):
    def test_clear_reset_paste_interrupt_act_on_the_active_terminal(self) -> None:
        with mock.patch.object(self.tab, '_start_stats_updates'):
            self.tab._set_status('Connected', True)
        term = self.tab._terminal
        from gi.repository import Gdk, Gtk
        Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text("synthetic paste", -1)
        with mock.patch.object(term, "feed") as feed, mock.patch.object(term, "reset") as reset, \
                mock.patch.object(term, "paste_text") as paste, \
                mock.patch.object(term, "feed_child") as inject:
            self.tab.clear_scrollback()
            self.tab.reset_terminal()
            self.tab.paste_clipboard()
            self.tab.send_interrupt()
            pump()
        feed.assert_called_once_with(b"\x1b[3J")
        reset.assert_called_once_with(True, False)
        paste.assert_called_once_with("synthetic paste")
        inject.assert_called_once_with(b"\x03")

    def test_an_explicit_terminal_and_none_active(self) -> None:
        with mock.patch.object(self.tab, '_start_stats_updates'):
            self.tab._set_status('Connected', True)
        other = mock.Mock()
        self.tab.clear_scrollback(other)
        self.tab.reset_terminal(other)
        from gi.repository import Gdk, Gtk
        Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text("explicit pane", -1)
        with mock.patch.object(self.tab, "_terminals", return_value=[other]), \
                mock.patch.object(self.tab, '_secondary_terminal', other):
            self.tab.paste_clipboard(other)
            pump()
        self.assertEqual([c[0] for c in other.mock_calls], ["feed", "reset", "paste_text"])
        other.paste_text.assert_called_once_with("explicit pane")
        with mock.patch.object(self.tab, "_active_terminal", return_value=None):
            self.tab.clear_scrollback()
            self.tab.reset_terminal()
            self.tab.paste_clipboard()
            self.tab.send_interrupt()  # nothing to act on: no error


class StatsTests(TabTestCase):
    def test_set_stats_visible(self) -> None:
        with mock.patch.object(self.tab, "_show_stats_once") as show, \
                mock.patch.object(self.tab, "_stop_stats_updates") as stop:
            self.tab.set_stats_visible(1)
            self.assertIs(self.tab._stats_enabled, True)
            show.assert_called_once_with()
            stop.assert_not_called()
            self.tab.set_stats_visible(0)
            self.assertIs(self.tab._stats_enabled, False)
            stop.assert_called_once_with()

    def test_show_stats_once(self) -> None:
        with mock.patch.object(self.tab, "_start_stats_updates") as start:
            self.tab._session_active = False
            self.tab._show_stats_once()
            start.assert_not_called()
            self.assertEqual(self.logs[-1], ("Remote stats require an active session.", "info"))
            self.tab._session_active = True
            self.tab._show_stats_once()
            start.assert_called_once_with()

    def test_host_key_untrusted_is_shown_and_logged_once(self) -> None:
        from ophion import gtk_terminal, host_key_preflight

        gtk_terminal._HOST_KEY_UNTRUSTED_WARNED.discard("web")
        self.addCleanup(gtk_terminal._HOST_KEY_UNTRUSTED_WARNED.discard, "web")
        self.tab._stats_host_key_untrusted()
        self.tab._stats_host_key_untrusted()
        self.assertEqual(self.tab._cpu_label.get_text(), "Host key not trusted")
        self.assertEqual(self.tab._cpu_label.get_tooltip_text(), host_key_preflight.untrusted_text())
        self.assertEqual(self.tab._mem_label.get_text(), "Mem: —")
        self.assertEqual(self.tab._disk_label.get_text(), "Disk: —")
        warnings = [entry for entry in self.logs if entry[1] == "warning"]
        self.assertEqual(warnings, [(f"web: remote stats: {host_key_preflight.untrusted_text()}", "warning")])


class SpawnTests(TabTestCase):
    def test_attach_session(self) -> None:
        from ophion import gtk_terminal

        session = mock.Mock()
        with mock.patch("ophion.gtk_terminal.VTEBridge") as bridge, \
                mock.patch.object(self.tab, "_start_stats_updates") as stats, \
                mock.patch.object(self.tab, "focus_terminal") as focus:
            self.tab.attach_session(session)
        bridge.assert_called_once_with(self.tab._terminal, session, gtk_terminal.LOGGER,
                                       on_remote_closed=mock.ANY)
        closed_callback = bridge.call_args.kwargs['on_remote_closed']
        with mock.patch.object(self.tab, '_on_paramiko_remote_closed') as closed:
            closed_callback()
            closed.assert_called_once_with()
            self.tab._session_client = mock.Mock()
            closed_callback()
            closed.assert_called_once_with()  # a replaced transport rejects the old callback
            self.tab._session_client = session
        bridge.return_value.start.assert_called_once_with()
        self.assertIs(self.tab._session_client, session)
        self.assertIs(self.tab._bridge, bridge.return_value)
        self.assertEqual(self.tab.status.value, "connected")
        self.assertEqual(stats.call_count, 2)  # once from _set_status("Connected"), once from attach_session
        focus.assert_called_once_with()

    def test_attach_session_failure_cleans_up(self) -> None:
        session = mock.Mock()
        with mock.patch("ophion.gtk_terminal.VTEBridge", side_effect=RuntimeError("no pty")), \
                self.assertLogs("ophion.gtk_terminal", level="WARNING") as logs:
            self.tab.attach_session(session)
        self.assertIn(("Failed to attach terminal session.", "error"), self.logs)
        self.assertIn("attach_session failed: RuntimeError", logs.output[0])
        self.assertNotIn("no pty", logs.output[0])  # arbitrary exception text may contain secrets
        session.close.assert_called_once_with()
        self.assertIsNone(self.tab._session_client)
        self.assertIsNone(self.tab._bridge)

    def test_secondary_child_exited(self) -> None:
        from tests.refactor.test_task_sites import pump as until

        with mock.patch("ophion.gtk_terminal.Vte.Terminal.spawn_async"):
            self.tab._duplicate_pane_once()
            self.assertTrue(until(lambda: self.tab._secondary_connection._start_source == 0, timeout=2))
        with mock.patch.object(self.tab, "_close_duplicate_pane", return_value=False) as close:
            self.tab._on_secondary_child_exited(self.tab._secondary_terminal, 0)
            self.assertEqual(self.logs[-1], ("web: Secondary session ended.", "info"))
            close.assert_not_called()  # on the idle queue
            pump()
        close.assert_called_once_with()

    def test_authenticated_secondary_exit_uses_its_owner_and_defers_close(self) -> None:
        from gi.repository import Gtk
        from tests.refactor.test_task_sites import pump as until

        window = Gtk.OffscreenWindow()
        window.add(self.tab)
        self.addCleanup(window.destroy)
        window.show_all()
        self.tab._duplicate_pane_once()  # _spawn is already patched by TabTestCase.
        connection = self.tab._secondary_connection
        self.assertTrue(until(lambda: connection._start_source == 0, timeout=2))
        self.assertTrue(connection._terminal.get_mapped())
        connection._authenticated = True
        connection._child_pid = 42430
        connection._set_status("Connected", True)
        with mock.patch.object(self.tab, "_close_duplicate_pane", return_value=False) as close:
            connection._terminal.emit("child-exited", 0)
            self.assertIsNone(connection._child_pid)
            self.assertIsNone(self.tab._secondary_pid)
            self.assertFalse(self.tab._secondary_active)
            close.assert_not_called()
            self.assertTrue(until(lambda: close.called, timeout=2))
        close.assert_called_once_with()

    def test_unverified_secondary_exit_keeps_recovery_pane(self) -> None:
        from tests.refactor.test_task_sites import pump as until

        self.tab._duplicate_pane_once()
        connection = self.tab._secondary_connection
        self.assertTrue(until(lambda: connection._start_source == 0, timeout=2))
        with mock.patch.object(self.tab, "_close_duplicate_pane") as close:
            connection._terminal.emit("child-exited", 0)
            pump()
        self.assertFalse(connection._authenticated)
        self.assertFalse(self.tab._secondary_active)
        self.assertIs(self.tab._secondary_terminal, connection._terminal)
        close.assert_not_called()


class AuthTests(TabTestCase):
    def test_reconnect_button(self) -> None:
        with mock.patch.object(self.tab, "reconnect") as reconnect:
            self.tab._on_reconnect_clicked(mock.Mock())
        reconnect.assert_called_once_with()

    def test_confirm_host_key(self) -> None:
        with mock.patch("ophion.gtkui.dialogs.trust.trust_host_key", return_value=True) as trust, \
                mock.patch.object(self.tab, "_parent_window", return_value="parent"):
            self.assertIs(self.tab.confirm_host_key("web", "ssh-ed25519", "SHA256:abc"), True)
        trust.assert_called_once_with("parent", "web", "ssh-ed25519", "SHA256:abc")

    def test_poll_heuristic(self) -> None:
        from gi.repository import GLib  # type: ignore

        self.tab._child_pid = None
        self.tab._auth_watch_source_id = 7
        self.assertIs(self.tab._poll_heuristic(), GLib.SOURCE_REMOVE)
        self.assertEqual(self.tab._auth_watch_source_id, 0)
        self.tab._child_pid, self.tab._authenticated, self.tab._auth_watch_source_id = 123, False, 7
        with mock.patch("ophion.gtk_terminal.probably_authenticated", return_value=False) as probable, \
                mock.patch.object(self.tab, "_on_authenticated") as done:
            self.assertIs(self.tab._poll_heuristic(), GLib.SOURCE_CONTINUE)
            self.assertEqual(self.tab._auth_watch_source_id, 7)
            probable.return_value = True
            self.assertIs(self.tab._poll_heuristic(), GLib.SOURCE_REMOVE)
        done.assert_called_once_with("heuristic")
        self.assertEqual(self.tab._auth_watch_source_id, 0)
        self.assertEqual(sorted(probable.call_args.kwargs), ["alive_s", "output_after_password"])

    def test_detected_password_change_stage_finalize_persist(self) -> None:
        from gi.repository import GLib  # type: ignore

        self.assertEqual(self.tab._input_commit_handlers, {})
        with mock.patch.object(self.tab, "_observe_terminal_input") as observe:
            self.tab._terminal.emit("commit", "synthetic-input", 15)
        observe.assert_not_called()
        handler = mock.Mock(return_value=True)
        self.tab._password_update_handler = handler
        term = self.tab._terminal
        with mock.patch.object(GLib, "timeout_add_seconds", return_value=42) as timeout:
            self.tab._stage_detected_password_change("n3w", term)
        timeout.assert_not_called()
        self.assertEqual((self.tab._pending_detected_password_change, self.tab._password_change_terminal,
                          self.tab._password_change_source_id), (None, None, 0))
        tracker = mock.Mock()
        tracker.pending_candidate = "n3w"
        self.tab._password_change_tracker = tracker
        self.assertIs(self.tab._finalize_detected_password_change(), GLib.SOURCE_REMOVE)
        handler.assert_not_called()
        tracker.reset.assert_called_once_with()
        tracker.observe_output.assert_not_called()
        self.assertEqual(self.logs, [])
        self.assertIsNone(self.tab._pending_detected_password_change)
        self.assertEqual(self.tab._password_change_source_id, 0)

    def test_persist_failures_and_the_store_path(self) -> None:
        self.tab._password_change_tracker = mock.Mock()
        handler = mock.Mock(side_effect=RuntimeError("synthetic-secret-must-not-be-logged"))
        self.tab._password_update_handler = handler
        with mock.patch("ophion.gtk_terminal.LOGGER.warning") as warning:
            self.tab._persist_detected_password_change("x")
        handler.assert_not_called()
        warning.assert_not_called()
        self.assertEqual(self.logs, [])
        self.tab._password_update_handler = None
        store = mock.Mock()
        self.tab._secure_store = store
        with mock.patch.object(self.tab, "_credential_components", return_value=("10.0.0.1", 22, "root")):
            self.assertIs(self.tab._save_password_secret("pw"), False)
            self.tab._persist_detected_password_change("pw2")
        # This helper belonged only to inference; ordinary consent uses save_host_password.
        store.set.assert_not_called()
        self.assertEqual(self.logs, [])
        with mock.patch.object(self.tab, "_credential_components", return_value=None):
            self.assertIs(self.tab._save_password_secret("pw"), False)
        self.tab._secure_store = None
        self.assertIs(self.tab._save_password_secret("pw"), False)


@unittest.skipUnless(display_available(), "needs a display")
class NotebookTests(unittest.TestCase):
    def setUp(self) -> None:
        from ophion.gtk_terminal import TerminalNotebook

        patch = mock.patch("ophion.gtk_terminal.TerminalTab._spawn")
        patch.start()
        self.addCleanup(patch.stop)
        self.notebook = TerminalNotebook(lambda *_a, **_k: None)
        self.addCleanup(self.notebook.destroy)
        self.tab = self.notebook.new_terminal(HostEntry(alias="web", parent_group="p", child_group="c"),
                                              autostart=False)

    def test_label_mode_and_label_text(self) -> None:
        from ophion.gtkui.tab_labels import TabLabelMode

        self.assertIsInstance(self.notebook.label_mode, TabLabelMode)
        self.assertEqual(self.notebook._tab_label_text(self.tab), "○ web")
        self.tab._set_status("Connected", True)
        self.assertEqual(self.notebook._tab_label_text(self.tab), "● web")

    def test_toolbar_toggles(self) -> None:
        button = mock.Mock()
        button.get_active.return_value = True
        with mock.patch.object(self.tab, "toggle_split") as split, mock.patch.object(self.notebook, "_sync_toolbar") \
                as sync:
            self.notebook._on_split_toggled(button)
        split.assert_called_once_with()
        sync.assert_called_once_with()
        with mock.patch.object(self.notebook, "set_tile_mode") as tiles:
            self.notebook._on_tile_toggled(button)
        tiles.assert_called_once_with(True)
        with mock.patch.object(self.tab, "set_stats_visible") as stats:
            self.notebook._on_stats_toggled(button)
        stats.assert_called_once_with(True)


if __name__ == "__main__":
    unittest.main()
