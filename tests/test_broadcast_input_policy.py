"""Mapped keyboard/menu paste and isolation against actual synthetic VTE PTYs."""
import os
import time
import tty
import unittest
from unittest import mock

from tests.gtk_window_fixture import WindowSandbox, display_available


def wait_for(predicate, timeout=3):
    from gi.repository import Gtk
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        if predicate():
            return True
        time.sleep(.005)
    return bool(predicate())


@unittest.skipUnless(display_available(), "needs a display")
class BroadcastInputPolicyTests(unittest.TestCase):
    def setUp(self):
        import gi
        gi.require_version("Vte", "2.91")
        from gi.repository import Gdk, Gtk, Vte
        self.Gdk, self.Gtk = Gdk, Gtk
        self.sandbox = WindowSandbox()
        self.addCleanup(self.sandbox.close)
        self.win = self.sandbox.window
        self.notebook = self.win.terminal_tabs
        self.tabs, self.slaves, self.data = [], [], [b"", b"", b""]
        for alias in ("web-01", "web-02", "db-primary"):
            tab = self.notebook.new_terminal(self.win.tree.find_host_by_alias(alias), autostart=False)
            master, slave = os.openpty()
            tty.setraw(slave)
            os.set_blocking(slave, False)
            tab.active_terminal.set_pty(Vte.Pty.new_foreign_sync(master, None))
            self.addCleanup(os.close, slave)
            self.slaves.append(slave)
            tab._set_status("Connected", True)
            self.tabs.append(tab)
        self.sandbox.show_patch.stop()
        self.win.show_all()
        self.win.present()
        self.notebook.set_broadcast_mode(True)
        self.assertTrue(wait_for(lambda: all(t.active_terminal.get_mapped() for t in self.tabs)))
        self.focus(self.tabs[0])
        self.assertTrue(self.win.get_mapped())

    def focus(self, tab):
        self.notebook.activate_pane(tab)
        self.assertTrue(wait_for(lambda: self.win.get_focus() is tab.active_terminal),
                        str((self.win.get_focus(), tab.active_terminal.get_mapped(), self.notebook.current_tab(), self.win.get_mapped())))

    def read(self):
        for index, fd in enumerate(self.slaves):
            while True:
                try:
                    chunk = os.read(fd, 65536)
                    if not chunk:
                        break
                    self.data[index] += chunk
                except (BlockingIOError, OSError):
                    break
        return self.data

    def expect(self, values):
        self.assertTrue(wait_for(lambda: self.read() == values), repr(self.data))
        self.assertEqual(self.read(), values)

    def key(self, keyval, modifiers=0):
        Gdk, Gtk = self.Gdk, self.Gtk
        found, keys = Gdk.Keymap.get_for_display(Gdk.Display.get_default()).get_entries_for_keyval(keyval)
        for kind in (Gdk.EventType.KEY_PRESS, Gdk.EventType.KEY_RELEASE):
            event = Gdk.Event.new(kind)
            event.key.window = self.win.get_window()
            event.key.keyval = keyval
            event.key.state = modifiers
            char = Gdk.keyval_to_unicode(keyval)
            event.key.string = chr(char) if char else ""
            event.key.hardware_keycode = keys[0].keycode if found else 0
            event.set_device(Gdk.Display.get_default().get_default_seat().get_keyboard())
            Gtk.main_do_event(event)

    def clipboard(self, text, primary=False):
        selection = self.Gdk.SELECTION_PRIMARY if primary else self.Gdk.SELECTION_CLIPBOARD
        self.Gtk.Clipboard.get(selection).set_text(text, -1)

    def test_mapped_clipboard_shortcut_exactly_once(self):
        self.clipboard("héllo\n世界")
        self.key(self.Gdk.KEY_v, self.Gdk.ModifierType.CONTROL_MASK | self.Gdk.ModifierType.SHIFT_MASK)
        self.expect(["héllo\r世界".encode()] * 3)

    def test_mapped_shift_insert_uses_primary(self):
        self.clipboard("wrong clipboard")
        self.clipboard("PRIMARY λ", primary=True)
        self.key(self.Gdk.KEY_Insert, self.Gdk.ModifierType.SHIFT_MASK)
        self.expect(["PRIMARY λ".encode()] * 3)

    def test_actual_context_menu_activation_and_application_paste(self):
        from ophion.gtkui.widgets.menus import build_context_menu
        self.clipboard("MENU")
        menu = build_context_menu(self.tabs[0].terminal_menu_spec(self.tabs[0].active_terminal), attach_to=self.tabs[0].active_terminal)
        self.addCleanup(menu.destroy)
        item = next(item for item in menu.get_children() if isinstance(item, self.Gtk.MenuItem) and isinstance(item.get_child(), self.Gtk.Box) and any(isinstance(child, self.Gtk.Label) and child.get_label() == "_Paste" for child in item.get_child().get_children()))
        item.activate()
        self.expect([b"MENU"] * 3)
        self.clipboard("ACTION")
        self.win.activate_action("paste", None)
        self.expect([b"MENUACTION"] * 3)

    def test_primary_middle_click(self):
        self.clipboard("MIDDLE", primary=True)
        term = self.tabs[0].active_terminal
        event = self.Gdk.Event.new(self.Gdk.EventType.BUTTON_PRESS)
        event.button.window = term.get_window()
        event.button.button = 2
        event.button.x, event.button.y = 10, 10
        event.set_device(self.Gdk.Display.get_default().get_default_seat().get_pointer())
        term.event(event)
        self.expect([b"MIDDLE"] * 3)

    def test_per_vte_bracketed_paste(self):
        from ophion.gtk_terminal import terminal_text
        term = self.tabs[1].active_terminal
        term.feed(b"\x1b[?2004hREADY")
        self.assertTrue(wait_for(lambda: "READY" in terminal_text(term)))
        self.clipboard("one\ntwo")
        self.notebook.paste_current()
        self.expect([b"one\rtwo", b"\x1b[200~one\rtwo\x1b[201~", b"one\rtwo"])

    def test_maximize_typing_paste_interrupt_and_restore(self):
        a, b, c = self.tabs
        included = dict(self.notebook._broadcast_included)
        self.notebook.toggle_tile_zoom(a)
        self.assertIn("Broadcast paused", self.notebook._broadcast_strip.get_accessible().get_name())
        self.key(self.Gdk.KEY_x)
        self.clipboard("PASTE")
        self.notebook.paste_current()
        self.expect([b"xPASTE", b"", b""])
        self.notebook.interrupt_current()
        self.expect([b"xPASTE\x03", b"", b""])
        self.assertEqual(self.notebook.macro_targets(a), [a])
        self.assertEqual(self.notebook.macro_targets(b), [])
        self.assertEqual(self.notebook._broadcast_included, included)
        self.notebook.toggle_tile_zoom(a)
        self.focus(a)
        self.key(self.Gdk.KEY_y)
        self.expect([b"xPASTE\x03y", b"y", b"y"])

    def test_explicit_disable_during_isolation_stays_disabled(self):
        a = self.tabs[0]
        self.notebook.toggle_tile_zoom(a)
        self.notebook.set_broadcast_mode(False)
        self.notebook.toggle_tile_zoom(a)
        self.key(self.Gdk.KEY_x)
        self.expect([b"x", b"", b""])
        self.assertFalse(self.notebook.broadcast_active)

    def test_async_policy_changes_cancel_without_leaking(self):
        callbacks = []
        with mock.patch.object(self.Gtk.Clipboard, "request_text", side_effect=lambda callback, data: callbacks.append(callback)):
            self.notebook.paste_current()
        self.notebook.toggle_tile_zoom(self.tabs[0])
        callbacks.pop()(None, "LATE", None)
        self.assertEqual(self.read(), [b"", b"", b""])
        with mock.patch.object(self.Gtk.Clipboard, "request_text", side_effect=lambda callback, data: callbacks.append(callback)):
            self.notebook.paste_current()
        self.notebook.toggle_tile_zoom(self.tabs[0])
        callbacks.pop()(None, "LATE", None)
        self.assertEqual(self.read(), [b"", b"", b""])

    def test_async_disconnect_reconnect_and_closed_target_cancel(self):
        callbacks = []
        with mock.patch.object(self.Gtk.Clipboard, "request_text", side_effect=lambda callback, data: callbacks.append(callback)):
            self.notebook.paste_current()
        self.tabs[1]._set_status("Disconnected", False)
        self.tabs[1]._set_status("Connected", True)
        callbacks.pop()(None, "STALE", None)
        self.assertEqual(self.read(), [b"", b"", b""])

    def test_excluded_and_disconnected_targets(self):
        self.notebook._on_broadcast_include_toggled(self.tabs[1], False)
        self.tabs[2]._set_status("Disconnected", False)
        self.clipboard("ONLY")
        self.notebook.paste_current()
        self.expect([b"ONLY", b"", b""])

    def test_empty_and_management_shortcuts_do_not_send_input(self):
        callbacks = []
        with mock.patch.object(self.Gtk.Clipboard, "request_text", side_effect=lambda callback, data: callbacks.append(callback)):
            self.notebook.paste_current()
        callbacks.pop()(None, "", None)
        self.key(self.Gdk.KEY_c, self.Gdk.ModifierType.CONTROL_MASK | self.Gdk.ModifierType.SHIFT_MASK)
        self.assertEqual(self.read(), [b"", b"", b""])

    def test_rebuild_keeps_original_zoom_and_hidden_macro_cannot_send(self):
        a, b, c = self.tabs
        self.notebook.toggle_tile_zoom(a)
        with mock.patch("ophion.gtkui.session_close.confirm", return_value=True):
            self.notebook.close_tab(c)
        self.assertIs(self.notebook._zoomed_tile, a)
        b.macro_send(b.active_terminal, paste="HIDDEN")
        self.assertEqual(self.read(), [b"", b"", b""])
        self.assertFalse(self.notebook._tile_wrappers[b].get_visible())

    def test_async_transition_matrix_never_broadens_targets(self):
        from ophion.gtkui.terminal import input_targets
        a, b, c = self.tabs
        transitions = {
            "disable": lambda: self.notebook.set_broadcast_mode(False),
            "exclude": lambda: self.notebook._on_broadcast_include_toggled(b, False),
            "zoom_restore_cycle": lambda: (self.notebook.toggle_tile_zoom(a), self.notebook.toggle_tile_zoom(a)),
            "leave_tiles": lambda: self.notebook.set_tile_mode(False),
        }
        for name, transition in transitions.items():
            with self.subTest(transition=name):
                self.notebook.set_broadcast_mode(True)
                self.notebook._on_broadcast_include_toggled(b, True)
                callbacks = []
                with mock.patch.object(self.Gtk.Clipboard, "request_text", side_effect=lambda cb, data: callbacks.append(cb)):
                    a.paste_clipboard()
                transition()
                callbacks.pop()(None, "LATE", None)
                self.assertEqual(self.read(), [b"", b"", b""])
        self.notebook.set_broadcast_mode(False)
        callbacks = []
        with mock.patch.object(self.Gtk.Clipboard, "request_text", side_effect=lambda cb, data: callbacks.append(cb)):
            a.paste_clipboard()
        self.notebook.set_broadcast_mode(True)
        callbacks.pop()(None, "LATE", None)
        self.assertEqual(self.read(), [b"", b"", b""])
        self.assertTrue(input_targets.allowed(a))

    def test_closed_source_or_target_invalidates_pending_paste(self):
        callbacks = []
        with mock.patch.object(self.Gtk.Clipboard, "request_text", side_effect=lambda cb, data: callbacks.append(cb)):
            self.tabs[0].paste_clipboard()
        with mock.patch("ophion.gtkui.session_close.confirm", return_value=True):
            self.notebook.close_tab(self.tabs[1])
        callbacks.pop()(None, "LATE", None)
        self.assertEqual(self.read(), [b"", b"", b""])
        with mock.patch.object(self.Gtk.Clipboard, "request_text", side_effect=lambda cb, data: callbacks.append(cb)):
            self.tabs[0].paste_clipboard()
        with mock.patch("ophion.gtkui.session_close.confirm", return_value=True):
            self.notebook.close_tab(self.tabs[0])
        callbacks.pop()(None, "LATE", None)
        self.assertEqual(self.read(), [b"", b"", b""])

    def test_standalone_disconnected_or_reconnected_request_is_rejected(self):
        from ophion.config import HostEntry
        from ophion.gtk_terminal import TerminalTab
        standalone = TerminalTab(HostEntry("isolated-synthetic"), lambda *_args: None, autostart=False)
        self.addCleanup(standalone.destroy)
        callbacks = []
        with mock.patch.object(self.Gtk.Clipboard, "request_text", side_effect=lambda cb, data: callbacks.append(cb)):
            standalone.paste_clipboard()
            self.assertEqual(callbacks, [])
            standalone._set_status("Connected", True)
            standalone.paste_clipboard()
        standalone._set_status("Disconnected", False)
        standalone._set_status("Connected", True)
        with mock.patch.object(standalone.active_terminal, "paste_text") as delivered:
            callbacks.pop()(None, "LATE", None)
        delivered.assert_not_called()

    def test_running_macro_sink_stops_when_peer_is_isolated(self):
        from ophion.gtkui.controllers.macro_controller import _Playback, _Sink
        a, b, c = self.tabs
        playback = _Playback(b, b.active_terminal, "synthetic")
        playback.player = mock.Mock()
        self.notebook.toggle_tile_zoom(a)
        _Sink(playback).paste("MUST NOT SEND")
        self.assertEqual(self.read(), [b"", b"", b""])
        playback.player.stop.assert_called_once()
        self.assertEqual(playback.reason, "stopped")

    def test_native_vte_paste_action_exactly_once(self):
        self.clipboard("VTE-ACTION")
        self.tabs[0].active_terminal.emit("paste-clipboard")
        self.expect([b"VTE-ACTION"] * 3)

    def test_isolated_focus_changes_and_disconnect_never_broaden(self):
        a, b, c = self.tabs
        self.notebook.toggle_tile_zoom(a)
        self.assertFalse(self.notebook.activate_pane(b))
        self.notebook.next_tab()
        self.assertIs(self.notebook.current_tab(), a)
        self.win.maximize()  # window-level maximize does not restore or change isolation
        self.assertEqual(self.notebook.macro_targets(a), [a])
        a._set_status("Disconnected", False)
        self.clipboard("NO DELIVERY")
        self.notebook.paste_current()
        self.key(self.Gdk.KEY_x)
        self.assertEqual(self.read(), [b"", b"", b""])
        self.assertEqual(self.notebook.macro_targets(a), [])

    def test_ctrl_k_and_ctrl_i_passthrough_use_effective_targets(self):
        self.key(self.Gdk.KEY_k, self.Gdk.ModifierType.CONTROL_MASK)
        self.key(self.Gdk.KEY_i, self.Gdk.ModifierType.CONTROL_MASK)
        self.expect([b"\x0b\x09"] * 3)
        self.notebook.toggle_tile_zoom(self.tabs[0])
        self.key(self.Gdk.KEY_k, self.Gdk.ModifierType.CONTROL_MASK)
        self.key(self.Gdk.KEY_i, self.Gdk.ModifierType.CONTROL_MASK)
        self.expect([b"\x0b\x09\x0b\x09", b"\x0b\x09", b"\x0b\x09"])
        self.assertIs(self.win.get_focus(), self.tabs[0].active_terminal)
        self.notebook.toggle_tile_zoom(self.tabs[0])
        self.key(self.Gdk.KEY_k, self.Gdk.ModifierType.CONTROL_MASK)
        self.expect([b"\x0b\x09\x0b\x09\x0b", b"\x0b\x09\x0b", b"\x0b\x09\x0b"])
