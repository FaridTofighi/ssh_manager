"""Native local input stays with its connection attempt, never command peers."""
import os
import tty
import unittest
from unittest import mock

from tests.gtk_window_fixture import WindowSandbox, display_available
from tests.refactor.test_task_sites import pump


@unittest.skipUnless(display_available(), "needs a display")
class ConnectingSessionInputTests(unittest.TestCase):
    def setUp(self):
        from gi.repository import Gdk, Gtk
        from ophion.gtk_terminal import TerminalTab
        self.Gdk, self.Gtk = Gdk, Gtk
        for name in ("_watch_authentication", "_start_password_prompt_poll", "_start_stats_updates"):
            patch = mock.patch.object(TerminalTab, name)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch("ophion.gtk_terminal.os.kill")
        patch.start()
        self.addCleanup(patch.stop)
        self.sandbox = WindowSandbox()
        self.window = self.sandbox.window
        self.window.set_default_size(1100, 650)
        self.notebook = self.window.terminal_tabs
        self.slaves, self.data = {}, {}
        self.addCleanup(self.cleanup)
        self.sandbox.show_patch.stop()
        self.window.show_all()
        self.tab = self.page("synthetic-auth")
        self.peer = self.page("synthetic-peer")
        self.start(self.tab, 42501)
        self.start(self.peer, 42502)
        self.peer._on_authenticated("sentinel")
        self.notebook.set_broadcast_mode(True)
        self.window.present()
        self.window.get_window().focus(0)
        self.focus(self.tab)

    def cleanup(self):
        self.sandbox.close()
        for fd in self.slaves.values():
            os.close(fd)

    def page(self, alias):
        from ophion.config import HostEntry
        tab = self.notebook.new_terminal(HostEntry(alias), autostart=False)
        self.assertTrue(pump(tab._terminal.get_mapped, timeout=2))
        return tab

    def start(self, tab, pid):
        from ophion.gtkui.terminal import connection_lifecycle
        connection_lifecycle.begin(tab)
        with mock.patch.object(tab._terminal, "spawn_async") as spawn:
            tab._start_child(["synthetic-never-executed-ssh"], [])
        spawn.call_args.args[9](tab._terminal, pid, None, None)
        self.attach_pty(tab._terminal)

    def attach_pty(self, term):
        from gi.repository import Vte
        if term not in self.slaves:
            master, slave = os.openpty()
            tty.setraw(slave)
            os.set_blocking(slave, False)
            term.set_pty(Vte.Pty.new_foreign_sync(master, None))
            self.slaves[term] = slave
            self.data[term] = b""

    def focus(self, tab, term=None):
        self.notebook.activate_pane(tab)
        tab.focus_pane(term or tab._terminal)
        self.assertTrue(pump(lambda: self.window.get_focus() is (term or tab._terminal), timeout=2))

    def read(self, term):
        while True:
            try:
                chunk = os.read(self.slaves[term], 65536)
                if not chunk:
                    break
                self.data[term] += chunk
            except BlockingIOError:
                break
        return self.data[term]

    def keypress(self, keyval, modifiers=0):
        Gdk, Gtk = self.Gdk, self.Gtk
        found, keys = Gdk.Keymap.get_for_display(Gdk.Display.get_default()).get_entries_for_keyval(keyval)
        for kind in (Gdk.EventType.KEY_PRESS, Gdk.EventType.KEY_RELEASE):
            event = Gdk.Event.new(kind)
            event.key.window = self.window.get_window()
            event.key.keyval = keyval
            event.key.state = modifiers
            char = Gdk.keyval_to_unicode(keyval)
            event.key.string = chr(char) if char else ""
            event.key.hardware_keycode = keys[0].keycode if found else 0
            event.set_device(Gdk.Display.get_default().get_default_seat().get_keyboard())
            Gtk.main_do_event(event)

    def expect(self, term, data):
        self.assertTrue(pump(lambda: self.read(term) == data, timeout=1), repr(self.data[term]))

    def clipboard(self, text, *, primary=False):
        selection = self.Gdk.SELECTION_PRIMARY if primary else self.Gdk.SELECTION_CLIPBOARD
        self.Gtk.Clipboard.get(selection).set_text(text, -1)

    def pending_paste(self, term=None):
        callbacks = []
        with mock.patch.object(self.Gtk.Clipboard, "request_text",
                               side_effect=lambda callback, _data: callbacks.append(callback)):
            self.tab.paste_clipboard(term or self.tab._terminal)
        self.assertEqual(len(callbacks), 1)
        return callbacks[0]

    def split(self):
        from ophion.gtk_terminal import TerminalTab
        with mock.patch.object(TerminalTab, "_begin_connect") as begin:
            self.tab._duplicate_pane_once()
            child = self.tab._secondary_connection
            self.assertTrue(pump(lambda: child._start_source == 0, timeout=2))
            begin.assert_called_once()
        self.start(child, 42503)
        self.focus(self.tab, child._terminal)
        return child

    def test_connecting_native_key_goes_only_to_original_pty(self):
        from ophion.gtkui.theme.tokens import ConnectionStatus
        self.assertIs(self.tab.status, ConnectionStatus.CONNECTING)
        self.assertFalse(self.notebook._tab_status[self.tab])
        with mock.patch.object(self.tab, "_input_observer") as observer:
            self.keypress(self.Gdk.KEY_x)
            self.expect(self.tab._terminal, b"x")
        observer.assert_not_called()
        self.assertEqual(self.read(self.peer._terminal), b"")

    def test_connecting_r_q_and_control_c_are_native_not_session_actions(self):
        with mock.patch.object(self.tab, "_request_reconnect") as reconnect, \
                mock.patch.object(self.tab, "_request_close_ended") as close, \
                mock.patch.object(self.tab, "_input_observer") as observer:
            self.keypress(self.Gdk.KEY_r)
            self.keypress(self.Gdk.KEY_q)
            self.keypress(self.Gdk.KEY_c, self.Gdk.ModifierType.CONTROL_MASK)
            self.expect(self.tab._terminal, b"rq\x03")
        reconnect.assert_not_called()
        close.assert_not_called()
        observer.assert_not_called()
        self.assertEqual(self.read(self.peer._terminal), b"")

    def test_native_clipboard_shortcut_bracketed_paste_is_local(self):
        from ophion.gtk_terminal import terminal_text
        term = self.tab._terminal
        term.feed(b"\x1b[?2004hREADY")
        self.assertTrue(pump(lambda: "READY" in terminal_text(term), timeout=2))
        self.clipboard("one\ntwo")
        with mock.patch.object(self.tab, "_input_observer") as observer:
            self.keypress(self.Gdk.KEY_v, self.Gdk.ModifierType.CONTROL_MASK | self.Gdk.ModifierType.SHIFT_MASK)
            self.expect(term, b"\x1b[200~one\rtwo\x1b[201~")
        observer.assert_not_called()
        self.assertEqual(self.read(self.peer._terminal), b"")

    def test_primary_selection_and_explicit_interrupt_control_are_local(self):
        from ophion.gtkui.terminal import input_targets
        self.clipboard("PRIMARY", primary=True)
        self.tab.paste_primary()
        self.expect(self.tab._terminal, b"PRIMARY")
        self.tab.send_interrupt()
        input_targets.control(self.notebook, self.tab._terminal, b"\x04")
        self.expect(self.tab._terminal, b"PRIMARY\x03\x04")
        self.assertEqual(self.read(self.peer._terminal), b"")

    def test_pending_connection_without_pid_cannot_receive_or_reconnect(self):
        self.tab._child_pid = None
        self.tab._session_active = False
        with mock.patch.object(self.tab, "_request_reconnect") as reconnect, \
                mock.patch.object(self.Gtk.Clipboard, "request_text") as clipboard:
            self.keypress(self.Gdk.KEY_r)
            self.keypress(self.Gdk.KEY_x)
            self.tab.paste_clipboard()
            self.tab.send_interrupt()
        reconnect.assert_not_called()
        clipboard.assert_not_called()
        self.assertEqual(self.read(self.tab._terminal), b"")
        self.assertEqual(self.read(self.peer._terminal), b"")

    def test_connecting_child_keyboard_and_paste_never_observe_or_broadcast(self):
        self.tab._on_authenticated("sentinel")
        child = self.split()
        self.clipboard("AUTH")
        with mock.patch.object(self.tab, "_input_observer") as observer:
            self.keypress(self.Gdk.KEY_x)
            self.tab.paste_clipboard(child._terminal)
            self.expect(child._terminal, b"xAUTH")
        observer.assert_not_called()
        self.assertEqual(self.read(self.tab._terminal), b"")
        self.assertEqual(self.read(self.peer._terminal), b"")

    def test_broadcast_and_macro_cannot_feed_connecting_child_destination(self):
        self.tab._on_authenticated("sentinel")
        child = self.split()
        self.focus(self.peer)
        self.keypress(self.Gdk.KEY_x)
        self.expect(self.peer._terminal, b"x")
        self.tab.macro_send(child._terminal, b"MACRO")
        self.tab.macro_send(child._terminal, paste="PASTE")
        self.assertEqual(self.read(child._terminal), b"")
        self.assertEqual(self.read(self.tab._terminal), b"")
        # Explicit delivery to the authenticated primary still obeys the old port.
        self.tab.macro_send(self.tab._terminal, b"P")
        self.expect(self.tab._terminal, b"P")

    def test_connected_peer_paste_and_interrupt_skip_connecting_child(self):
        self.tab._on_authenticated("sentinel")
        child = self.split()
        self.focus(self.peer)
        self.clipboard("PEER")
        self.peer.paste_clipboard()
        self.expect(self.peer._terminal, b"PEER")
        self.peer.send_interrupt()
        self.expect(self.peer._terminal, b"PEER\x03")
        self.assertEqual(self.read(child._terminal), b"")
        self.assertEqual(self.read(self.tab._terminal), b"")

    def test_live_child_after_primary_failure_keeps_native_keys_and_paste(self):
        from ophion.gtkui.theme.tokens import ConnectionStatus
        self.tab._on_authenticated("sentinel")
        child = self.split()
        child._on_authenticated("sentinel")
        self.tab._terminal.emit("child-exited", 7 << 8)
        self.assertTrue(pump(lambda: self.tab.status is ConnectionStatus.FAILED, timeout=2))
        self.focus(self.tab, child._terminal)
        self.clipboard("LOCAL")
        with mock.patch.object(self.tab, "_request_reconnect") as reconnect, \
                mock.patch.object(self.tab, "_request_close_ended") as close, \
                mock.patch.object(self.tab, "_input_observer") as observer:
            self.keypress(self.Gdk.KEY_r)
            self.keypress(self.Gdk.KEY_q)
            self.tab.paste_clipboard(child._terminal)
            self.expect(child._terminal, b"rqLOCAL")
        reconnect.assert_not_called()
        close.assert_not_called()
        observer.assert_not_called()
        self.assertEqual(self.read(self.peer._terminal), b"")

    def test_ended_child_shortcuts_target_only_child_owner(self):
        self.tab._on_authenticated("sentinel")
        child = self.split()
        child._terminal.emit("child-exited", 7 << 8)
        self.assertTrue(pump(lambda: not child._session_active, timeout=2))
        with mock.patch.object(child, "_request_reconnect") as child_reconnect, \
                mock.patch.object(child, "_request_close_ended") as child_close, \
                mock.patch.object(self.tab, "_request_reconnect") as primary_reconnect, \
                mock.patch.object(self.tab, "_request_close_ended") as primary_close:
            self.keypress(self.Gdk.KEY_r)
            self.keypress(self.Gdk.KEY_q)
        child_reconnect.assert_called_once()
        child_close.assert_called_once()
        primary_reconnect.assert_not_called()
        primary_close.assert_not_called()
        self.assertTrue(self.tab._session_active)

    def test_delayed_paste_rejects_each_changed_attempt_identity(self):
        for owner, attribute, replacement in (
                (self.tab, "_connection_generation", object()),
                (self.tab, "_primary_spawn_token", object()),
                (self.tab, "_child_pid", 42599),
                (self.tab, "_input_revision", -1),
                (self.notebook, "_input_revision", -1)):
            with self.subTest(attribute=attribute, owner=owner is self.tab):
                callback = self.pending_paste()
                with mock.patch.object(owner, attribute, replacement), \
                        mock.patch.object(self.tab._terminal, "paste_text") as paste:
                    callback(None, "STALE", None)
                paste.assert_not_called()
        self.assertEqual(self.read(self.peer._terminal), b"")

    def test_auth_completion_drops_pending_paste_instead_of_broadcasting(self):
        callback = self.pending_paste()
        self.tab._on_authenticated("sentinel")
        with mock.patch.object(self.tab._terminal, "paste_text") as paste:
            callback(None, "STALE", None)
        paste.assert_not_called()
        self.assertEqual(self.read(self.peer._terminal), b"")

    def test_replaced_split_cannot_receive_old_clipboard(self):
        self.tab._on_authenticated("sentinel")
        old = self.split()
        callback = self.pending_paste(old._terminal)
        self.tab._close_duplicate_pane()
        current = self.split()
        with mock.patch.object(old._terminal, "paste_text") as paste:
            callback(None, "STALE", None)
        paste.assert_not_called()
        self.assertEqual(self.read(current._terminal), b"")
        self.assertEqual(self.read(self.peer._terminal), b"")

    def test_split_attempt_change_drops_clipboard_even_with_same_parent(self):
        self.tab._on_authenticated("sentinel")
        child = self.split()
        callback = self.pending_paste(child._terminal)
        child._connection_generation = object()
        with mock.patch.object(child._terminal, "paste_text") as paste:
            callback(None, "STALE", None)
        paste.assert_not_called()

    def test_isolation_and_destroy_deny_local_input_and_delayed_paste(self):
        callback = self.pending_paste()
        self.notebook.toggle_tile_zoom(self.peer)
        with mock.patch.object(self.tab._terminal, "paste_text") as paste, \
                mock.patch.object(self.tab._terminal, "feed_child") as feed:
            callback(None, "HIDDEN", None)
            self.tab.paste_clipboard()
            self.tab.send_interrupt()
        paste.assert_not_called()
        feed.assert_not_called()
        self.notebook.toggle_tile_zoom(self.peer)
        callback = self.pending_paste()
        with mock.patch("ophion.gtkui.session_close.confirm", return_value=True):
            self.notebook.close_tab(self.tab)
        with mock.patch.object(self.tab._terminal, "paste_text") as paste:
            callback(None, "CLOSED", None)
        paste.assert_not_called()
        self.assertEqual(self.read(self.peer._terminal), b"")

    def test_foreign_terminal_is_rejected_by_all_new_ports(self):
        from ophion.gtk_terminal import Gdk
        from ophion.gtkui import gtk_terminal
        from ophion.gtkui.terminal import connection_input, input_targets
        foreign = self.peer._terminal
        self.assertFalse(connection_input.ready(self.tab, foreign))
        self.assertTrue(connection_input.key(self.tab, foreign, Gdk.KEY_x, 0, gtk_terminal))
        with mock.patch.object(self.Gtk.Clipboard, "request_text") as clipboard:
            input_targets.request_paste(self.tab, foreign, Gdk.SELECTION_CLIPBOARD, gtk_terminal)
        clipboard.assert_not_called()
        self.assertEqual(self.read(foreign), b"")

    def test_authenticated_typing_and_paste_keep_existing_broadcast(self):
        self.tab._on_authenticated("sentinel")
        self.keypress(self.Gdk.KEY_x)
        self.expect(self.tab._terminal, b"x")
        self.expect(self.peer._terminal, b"x")
        self.clipboard("PASTE")
        self.tab.paste_clipboard()
        self.expect(self.tab._terminal, b"xPASTE")
        self.expect(self.peer._terminal, b"xPASTE")

    def test_local_connected_primary_and_legacy_split_keep_input_policy(self):
        from ophion.gtkui.local_terminal import LocalTerminalTab
        from ophion.gtkui.terminal import connection_input
        with mock.patch.object(LocalTerminalTab, "_spawn_local"):
            local = LocalTerminalTab(lambda *_args: None)
            self.notebook.add_page(local)
            local._set_status("Connected", True)
            local._duplicate_pane_once()
        self.attach_pty(local._terminal)
        self.attach_pty(local._secondary_terminal)
        self.assertIsNone(getattr(local, "_secondary_connection", None))
        self.assertTrue(connection_input.ready(local, local._terminal))
        self.assertTrue(connection_input.ready(local, local._secondary_terminal))
        self.focus(local, local._secondary_terminal)
        self.keypress(self.Gdk.KEY_x)
        self.expect(local._secondary_terminal, b"x")
        self.expect(self.peer._terminal, b"x")
        self.assertEqual(self.read(local._terminal), b"")
        self.assertEqual(self.read(self.tab._terminal), b"")
