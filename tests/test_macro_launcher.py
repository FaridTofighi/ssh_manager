"""Mapped launcher integration against actual VTE PTYs, without remote connections."""
import unittest
from unittest import mock

from tests.gtk_window_fixture import display_available
from tests import test_broadcast_input_policy as broadcast_fixture
from tests.test_broadcast_input_policy import wait_for


@unittest.skipUnless(display_available(), "needs a display")
class MacroLauncherIntegrationTests(unittest.TestCase):
    # Reuse the established native PTY/key delivery fixture, not its test methods.
    focus = broadcast_fixture.BroadcastInputPolicyTests.focus
    read = broadcast_fixture.BroadcastInputPolicyTests.read
    expect = broadcast_fixture.BroadcastInputPolicyTests.expect
    key = broadcast_fixture.BroadcastInputPolicyTests.key

    def setUp(self):
        from ophion.macros import Macro

        broadcast_fixture.BroadcastInputPolicyTests.setUp(self)
        self.sandbox.use_keybox("synthetic-launcher-only")
        self.macros = self.win.macros
        self.macros.start()
        self.assertEqual(self.macros.state, "ready")
        self.win._settings.macros.confirm_multi_session = False
        self.macro = self.macros.store.add(Macro(name="Alpha harmless λ", steps=[
            {"type": "text", "text": "SAFE-λ"}]))
        self.macros.store.save()
        self.macros.sync()
        self.focus(self.tabs[0])

    def open(self):
        self.win.activate_action("macro-launcher", None)
        launcher = self.macros._quick_launcher
        self.assertIsNotNone(launcher)
        self.assertTrue(wait_for(lambda: launcher.widget.get_mapped()))
        self.assertIs(self.win.get_focus(), launcher.widget.list.entry)
        return launcher

    def execute_first(self, launcher):
        self.key(self.Gdk.KEY_Return)
        self.assertIsNone(self.macros._quick_launcher)
        self.assertTrue(wait_for(lambda: not self.macros.playbacks))
        # A second activation signal from the same GTK event cannot rerun it.
        launcher.activate(self.macro.id)

    def test_search_escape_and_repeat_open_do_not_leak_terminal_input(self):
        launcher = self.open()
        self.win.activate_action("macro-launcher", None)
        self.assertIs(self.macros._quick_launcher, launcher)
        self.key(self.Gdk.KEY_z)
        self.assertEqual(launcher.widget.list.entry.get_text(), "z")
        self.key(self.Gdk.KEY_Escape)
        self.assertIsNone(self.macros._quick_launcher)
        self.assertIs(self.win.get_focus(), self.tabs[0].active_terminal)
        self.assertEqual(self.read(), [b"", b"", b""])
        self.key(self.Gdk.KEY_x)
        self.expect([b"x"] * 3)

    def test_enter_runs_existing_engine_once_across_broadcast_targets(self):
        launcher = self.open()
        self.assertIn("Broadcast", launcher.context.scope)
        self.execute_first(launcher)
        self.expect(["SAFE-λ".encode()] * 3)
        self.assertIs(self.win.get_focus(), self.tabs[0].active_terminal)

    def test_single_session_and_isolation_preserve_membership_and_zero_peer_input(self):
        self.notebook.set_broadcast_mode(False)
        self.execute_first(self.open())
        self.expect(["SAFE-λ".encode(), b"", b""])
        self.notebook.set_broadcast_mode(True)
        members = dict(self.notebook._broadcast_included)
        self.notebook.toggle_tile_zoom(self.tabs[0])
        self.focus(self.tabs[0])
        launcher = self.open()
        self.assertIn("Broadcast paused", launcher.context.scope)
        self.execute_first(launcher)
        self.expect(["SAFE-λSAFE-λ".encode(), b"", b""])
        self.assertEqual(members, self.notebook._broadcast_included)
        self.notebook.toggle_tile_zoom(self.tabs[0])
        self.focus(self.tabs[0])
        self.execute_first(self.open())
        self.expect(["SAFE-λSAFE-λSAFE-λ".encode(), "SAFE-λ".encode(), "SAFE-λ".encode()])

    def test_policy_change_closes_and_old_callback_cannot_deliver(self):
        launcher = self.open()
        self.notebook.set_broadcast_mode(False)
        self.assertIsNone(self.macros._quick_launcher)
        launcher.activate(self.macro.id)
        self.assertEqual(self.read(), [b"", b"", b""])
        self.assertEqual(launcher.connections, [])

    def test_disconnect_and_focus_change_cancel_original_source(self):
        launcher = self.open()
        self.tabs[0]._set_status("Disconnected", False)
        self.assertIsNone(self.macros._quick_launcher)
        self.tabs[0]._set_status("Connected", True)
        launcher.activate(self.macro.id)
        self.assertEqual(self.read(), [b"", b"", b""])
        self.focus(self.tabs[0])
        launcher = self.open()
        self.focus(self.tabs[1])
        self.assertIsNone(self.macros._quick_launcher)
        launcher.activate(self.macro.id)
        self.assertEqual(self.read(), [b"", b"", b""])
        self.assertIs(self.win.get_focus(), self.tabs[1].active_terminal)

    def test_catalog_refresh_preserves_query_and_uses_current_identity(self):
        from ophion.macros import Macro

        launcher = self.open()
        launcher.widget.list.entry.set_text("Beta")
        added = self.macros.store.add(Macro(name="Beta 新", steps=[{"type": "text", "text": "BETA"}]))
        self.macros.sync()
        self.assertIs(self.macros._quick_launcher, launcher)
        self.assertEqual(launcher.widget.list.entry.get_text(), "Beta")
        self.assertEqual(launcher.widget.list.selected()[0], added.id)
        self.key(self.Gdk.KEY_Return)
        self.assertTrue(wait_for(lambda: not self.macros.playbacks))
        self.expect([b"BETA"] * 3)

    def test_deleted_or_modified_macro_is_not_executed_without_registry_refresh(self):
        launcher = self.open()
        updated = self.macro.copy()
        updated.name = "Changed since opening"
        self.macros.store.update(updated)
        self.key(self.Gdk.KEY_Return)
        self.assertFalse(self.macros.playbacks)
        self.assertEqual(self.read(), [b"", b"", b""])
        self.assertTrue(launcher.invoked)
        launcher = self.open()
        self.macros.store.delete(self.macro.id)
        self.key(self.Gdk.KEY_Return)
        self.assertFalse(self.macros.playbacks)
        self.assertEqual(self.read(), [b"", b"", b""])

    def test_window_destruction_releases_popup_observers(self):
        launcher = self.open()
        self.win.destroy()
        self.assertFalse(launcher.active)
        self.assertEqual(launcher.connections, [])
        self.assertIsNone(self.macros._quick_launcher)

    def test_session_menu_and_dismiss_preserve_terminal_identity_grid_and_contents(self):
        from ophion.gtk_terminal import terminal_text
        from ophion.gtkui.widgets.menus import build_menu

        term = self.tabs[0].active_terminal
        term.feed(b"SYNTHETIC SCROLLBACK\r\n")
        self.assertTrue(wait_for(lambda: "SYNTHETIC SCROLLBACK" in terminal_text(term)))
        before = (term.get_column_count(), term.get_row_count(), terminal_text(term))
        menu = build_menu(self.macros.menu_sections())
        self.addCleanup(menu.destroy)
        item = next(item for item in menu.get_children()
                    if isinstance(item.get_child(), self.Gtk.Box)
                    and any(isinstance(child, self.Gtk.Label) and child.get_label() == "Run macro…"
                            for child in item.get_child().get_children()))
        item.activate()
        launcher = self.macros._quick_launcher
        self.assertIsNotNone(launcher)
        self.assertTrue(wait_for(launcher.widget.get_mapped))
        self.assertIs(self.tabs[0].active_terminal, term)
        self.assertEqual((term.get_column_count(), term.get_row_count(), terminal_text(term)), before)
        self.key(self.Gdk.KEY_Escape)
        self.assertEqual(self.read(), [b"", b"", b""])

    def test_closed_source_cannot_receive_delayed_activation(self):
        launcher = self.open()
        with mock.patch("ophion.gtkui.session_close.confirm", return_value=True):
            self.notebook.close_tab(self.tabs[0])
        self.assertIsNone(self.macros._quick_launcher)
        launcher.activate(self.macro.id)
        self.assertFalse(self.macros.playbacks)
        self.assertEqual(self.read(), [b"", b"", b""])
