"""Mapped native macro chooser: display-only identity, keyboard and activation contracts."""

import ctypes
import ctypes.util
import shutil
import time
import unittest
from dataclasses import FrozenInstanceError, fields
from unittest import mock

from tests.gtk_window_fixture import display_available


def settle(predicate=lambda: True, timeout=2):
    from gi.repository import Gtk

    end = time.monotonic() + timeout
    while time.monotonic() < end:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        if predicate():
            return True
        time.sleep(.005)
    return False


@unittest.skipUnless(display_available(), "GTK display required")
class MacroLauncherWidgetTests(unittest.TestCase):
    def setUp(self):
        from gi.repository import Gdk, Gtk
        from ophion.gtkui.widgets.macro_launcher import MacroLauncher, MacroLauncherRow

        self.Gdk, self.Gtk = Gdk, Gtk
        self.Row = MacroLauncherRow
        self.window = Gtk.Window()
        self.window.set_default_size(646, 510)
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.anchor = Gtk.Button(label="Macros")
        self.anchor.set_halign(Gtk.Align.END)
        self.box.pack_start(self.anchor, False, False, 0)
        self.default = Gtk.Button(label="Apply")
        self.default.set_can_default(True)
        self.default_calls = []
        self.default.connect("clicked", lambda *_: self.default_calls.append(True))
        self.box.pack_end(self.default, False, False, 0)
        self.window.add(self.box)
        self.window.set_default(self.default)
        self.window.show_all()
        self.window.present()
        self.assertTrue(settle(self.window.get_mapped))
        self.calls, self.closed = [], []
        self.launcher = MacroLauncher(self.anchor, [], "This session", self.calls.append,
                                      lambda: self.closed.append(True))
        self.addCleanup(self.cleanup)

    def cleanup(self):
        self.launcher.destroy()
        self.window.destroy()
        settle()

    def open(self, rows):
        self.launcher.set_items(rows)
        self.launcher.popup()
        self.assertTrue(settle(lambda: self.launcher.get_mapped() and self.launcher.list.entry.has_focus()))

    def key(self, keyval):
        Gdk, Gtk = self.Gdk, self.Gtk
        found, entries = Gdk.Keymap.get_for_display(Gdk.Display.get_default()).get_entries_for_keyval(keyval)
        for kind in (Gdk.EventType.KEY_PRESS, Gdk.EventType.KEY_RELEASE):
            event = Gdk.Event.new(kind)
            event.key.window = self.window.get_window()
            event.key.keyval = keyval
            event.key.hardware_keycode = entries[0].keycode if found else 0
            event.set_device(Gdk.Display.get_default().get_default_seat().get_keyboard())
            Gtk.main_do_event(event)
        settle()

    def test_display_rows_are_immutable_and_never_contain_commands(self):
        row = self.Row("stable", "Name", "Ctrl+1")
        self.assertEqual([field.name for field in fields(row)], ["id", "name", "shortcut_label"])
        with self.assertRaises(FrozenInstanceError):
            row.name = "changed"

    def test_alphabetical_unicode_search_uses_names_only(self):
        self.open([self.Row("secret-id", "Zulu"), self.Row("b", "beta"), self.Row("a", "Alpha"),
                   self.Row("u", "Straße 世界", "Ctrl+9")])
        self.assertEqual(self.launcher.list.visible_values(), ["a", "b", "u", "secret-id"])
        self.assertEqual(self.launcher.list.selected(), ("a", False))
        self.launcher.list.entry.set_text("STRASSE")
        self.assertEqual(self.launcher.list.visible_values(), ["u"])
        self.assertEqual(self.launcher.list.selected(), ("u", False))
        self.launcher.list.entry.set_text("secret-id")
        self.assertEqual(self.launcher.list.visible_values(), [])
        self.assertIsNone(self.launcher.list.selected())
        self.assertEqual(self.launcher.list.count.get_text(), "No matching macros")
        self.key(self.Gdk.KEY_Return)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.default_calls, [])

    def test_empty_then_one_then_hundreds_have_bounded_viewport(self):
        self.open([])
        self.assertEqual(self.launcher.list.count.get_text(), "No macros configured")
        self.assertIsNone(self.launcher.list.selected())
        self.launcher.set_items([self.Row("one", "One")])
        self.assertEqual(self.launcher.list.selected(), ("one", False))
        self.launcher.set_items([self.Row(str(i), f"Macro {i:04}") for i in range(1000)])
        self.assertTrue(settle(lambda: self.launcher.list.scroller.get_vadjustment().get_upper() > 1000))
        self.assertLess(self.launcher.get_allocated_height(), self.window.get_allocated_height())
        self.assertLess(self.launcher.get_allocated_width(), self.window.get_allocated_width())
        self.assertEqual(len(self.launcher.list.store), 1000)
        self.assertEqual(self.calls, [])

    def test_refresh_keeps_query_and_selected_identity_not_row_position(self):
        self.open([self.Row("a", "Macro A"), self.Row("b", "Macro B")])
        self.launcher.list.entry.set_text("Macro")
        self.key(self.Gdk.KEY_Down)
        self.assertEqual(self.launcher.list.selected(), ("b", False))
        self.launcher.list.entry.emit("search-changed")
        self.assertEqual(self.launcher.list.selected(), ("b", False))
        self.launcher.set_items([self.Row("b", "Macro 0", "Ctrl+2"), self.Row("a", "Macro Z")])
        self.assertEqual(self.launcher.list.entry.get_text(), "Macro")
        self.assertEqual(self.launcher.list.selected(), ("b", False))
        self.assertEqual(self.calls, [])
        self.key(self.Gdk.KEY_Return)
        self.assertEqual(self.calls, ["b"])
        self.assertEqual(self.closed, [True])
        self.assertEqual(self.default_calls, [])

    def test_large_catalog_first_selection_is_visible_after_native_mapping(self):
        self.open([self.Row(str(i), f"Macro {i:04}") for i in range(200)])
        view = self.launcher.list.view
        first = self.Gtk.TreePath.new_from_indices([0])
        frames = []
        clock = self.launcher.get_frame_clock()
        def after_paint(*_args):
            cell = view.get_cell_area(first, view.get_column(0))
            frames.append((cell.y, cell.height, self.launcher.list.scroller.get_vadjustment().get_value()))
        handler = clock.connect("after-paint", after_paint)
        self.launcher.queue_draw()
        try:
            self.assertTrue(settle(lambda: len(frames) >= 2))
        finally:
            clock.disconnect(handler)
        for y, height, offset in frames:
            self.assertGreaterEqual(y, 0, frames)
            self.assertGreater(height, 0)
            self.assertLessEqual(y + height, self.launcher.list.scroller.get_allocated_height())
            self.assertEqual(offset, 0)
        self.assertEqual(self.launcher.list.selected(), ("0", False))
        self.assertEqual(self.calls, [])
        # No sticky scroll pin: ordinary navigation can reveal a distant item.
        self.launcher.list.select_value("199")
        self.assertTrue(settle(lambda: self.launcher.list.scroller.get_vadjustment().get_value() > 0))
        self.assertEqual(self.launcher.list.selected(), ("199", False))

    def test_return_first_result_once_even_during_callback_refresh(self):
        self.open([self.Row("a", "Alpha"), self.Row("b", "Beta")])
        def activate(identity):
            self.calls.append(identity)
            self.launcher.set_items([self.Row("b", "Beta")])
            self.launcher.list.entry.emit("activate")
        self.launcher._on_activate = activate
        self.launcher.list.entry.set_text("bet")
        self.key(self.Gdk.KEY_Return)
        self.assertEqual(self.calls, ["b"])
        self.assertEqual(self.closed, [True])
        self.assertEqual(self.default_calls, [])

    def test_escape_closes_once_without_default_action_and_reopen_resets_guard(self):
        self.open([self.Row("a", "Alpha")])
        self.key(self.Gdk.KEY_Escape)
        self.launcher.close()
        self.assertEqual(self.closed, [True])
        self.assertEqual(self.calls, [])
        self.assertEqual(self.default_calls, [])
        self.launcher.popup()
        self.assertTrue(settle(lambda: self.launcher.list.entry.has_focus()))
        self.key(self.Gdk.KEY_Return)
        self.assertEqual(self.calls, ["a"])
        self.assertEqual(self.closed, [True, True])

    def test_up_down_and_tree_focus_return(self):
        self.open([self.Row("a", "Alpha"), self.Row("b", "Beta")])
        self.key(self.Gdk.KEY_Down)
        self.assertEqual(self.launcher.list.selected(), ("b", False))
        self.key(self.Gdk.KEY_Up)
        self.assertEqual(self.launcher.list.selected(), ("a", False))
        self.launcher.list.view.grab_focus()
        self.key(self.Gdk.KEY_Return)
        self.assertEqual(self.calls, ["a"])

    def test_selection_and_hover_never_activate_explicit_row_does(self):
        self.open([self.Row("a", "Alpha"), self.Row("b", "Beta")])
        self.launcher.list.select_value("b")
        self.assertFalse(self.launcher.list.view.get_hover_selection())
        self.assertEqual(self.calls, [])
        self.launcher.list.view.row_activated(self.Gtk.TreePath.new_from_indices([1]),
                                             self.launcher.list.view.get_column(0))
        self.launcher.list.view.row_activated(self.Gtk.TreePath.new_from_indices([1]),
                                             self.launcher.list.view.get_column(0))
        self.assertEqual(self.calls, ["b"])

    @unittest.skipUnless((shutil.which("Xvfb") or shutil.which("Xephyr"))
                         and ctypes.util.find_library("X11") and ctypes.util.find_library("Xtst"),
                         "needs Xvfb or Xephyr, libX11 and libXtst for native pointer input")
    def test_mapped_mouse_click_activates_once(self):
        self.open([self.Row("a", "Alpha"), self.Row("b", "Beta")])
        view = self.launcher.list.view
        path = self.Gtk.TreePath.new_from_indices([1])
        self.assertTrue(settle(lambda: view.get_cell_area(path, view.get_column(0)).height > 0))
        painted = []
        clock = self.launcher.get_frame_clock()
        signal = clock.connect("after-paint", lambda *_: painted.append(clock.get_frame_counter()))
        self.launcher.queue_draw()
        try:
            self.assertTrue(settle(lambda: len(painted) >= 2))
        finally:
            clock.disconnect(signal)
        rect = view.get_cell_area(path, view.get_column(0))
        origin = view.get_bin_window().get_origin()[-2:]
        # Native XTest input on the private X server. Gdk.test_simulate_button
        # returns True but delivers no button event through a modal popover grab.
        x = ctypes.CDLL(ctypes.util.find_library("X11"))
        xt = ctypes.CDLL(ctypes.util.find_library("Xtst"))
        x.XOpenDisplay.argtypes = [ctypes.c_char_p]
        x.XOpenDisplay.restype = ctypes.c_void_p
        x.XFlush.argtypes = [ctypes.c_void_p]
        x.XCloseDisplay.argtypes = [ctypes.c_void_p]
        xt.XTestFakeMotionEvent.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_ulong]
        xt.XTestFakeButtonEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
        display = x.XOpenDisplay(self.Gdk.Display.get_default().get_name().encode())
        self.assertTrue(display, "native pointer regression requires an X11 display")
        try:
            xt.XTestFakeMotionEvent(display, -1, origin[0] + rect.x + 10, origin[1] + rect.y + rect.height // 2, 0)
            xt.XTestFakeButtonEvent(display, 1, 1, 0)
            xt.XTestFakeButtonEvent(display, 1, 0, 0)
            x.XFlush(display)
        finally:
            x.XCloseDisplay(display)
        self.assertTrue(settle(lambda: bool(self.calls)))
        self.assertEqual(self.calls, ["b"])
        self.assertEqual(self.closed, [True])

    def test_all_themes_densities_bounded_at_top_right_anchor(self):
        from ophion.gtkui.theme.density import using
        from ophion.gtkui.theme.stylesheet import build_css
        from ophion.gtkui.theme.tokens import palette_for
        from ophion.gtkui.widgets.macro_launcher import MacroLauncher

        screen = self.Gdk.Screen.get_default()
        self.window.get_style_context().add_class("sm-window")
        for density in ("compact", "comfortable"):
            for dark in (False, True):
                with self.subTest(density=density, dark=dark), using(density):
                    provider = self.Gtk.CssProvider()
                    provider.load_from_data(build_css(palette_for(dark), animations=False).encode())
                    self.Gtk.StyleContext.add_provider_for_screen(screen, provider, self.Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
                    popover = MacroLauncher(self.anchor, [self.Row(str(i), "Macro " + str(i)) for i in range(100)],
                                            "This session", self.calls.append, lambda: None)
                    try:
                        popover.popup()
                        self.assertTrue(settle(lambda: popover.get_mapped() and popover.get_allocated_width() > 100))
                        self.assertLessEqual(popover.get_allocated_width(), self.window.get_allocated_width())
                        self.assertLessEqual(popover.get_allocated_height(), self.window.get_allocated_height())
                        self.assertTrue(popover.list.entry.has_focus())
                        self.assertEqual(self.calls, [])
                    finally:
                        popover.destroy()
                        self.Gtk.StyleContext.remove_provider_for_screen(screen, provider)

    def test_removed_ids_cannot_activate_and_invalid_refresh_is_atomic(self):
        self.open([self.Row("a", "Alpha")])
        with self.assertRaises(ValueError):
            self.launcher.set_items([self.Row("a", "A"), self.Row("a", "B")])
        self.assertEqual(self.launcher.list.visible_values(), ["a"])
        self.launcher.set_items([])
        self.key(self.Gdk.KEY_Return)
        self.assertEqual(self.calls, [])

    def test_long_name_tooltip_scope_and_shortcut_stay_display_only(self):
        name = "<b>世界 & نمونه</b> " * 80
        self.open([self.Row("a", name, "Ctrl+Shift+1")])
        self.launcher.set_scope("Broadcast paused — Single session mode")
        self.assertEqual(self.launcher.scope_label.get_text(), "Broadcast paused — Single session mode")
        view = self.launcher.list.view
        self.assertEqual(view.get_tooltip_column(), -1)  # raw names must never enter GTK markup
        view.set_cursor(self.Gtk.TreePath.new_from_indices([0]))
        tooltip = self.Gtk.Tooltip()
        captured = []
        set_text = self.Gtk.Tooltip.set_text

        def plain_text(tooltip, value):
            captured.append(value)
            set_text(tooltip, value)

        with mock.patch.object(self.Gtk.Tooltip, "set_text", plain_text), \
                mock.patch.object(self.Gtk.Tooltip, "set_markup") as markup:
            self.assertTrue(view.emit("query-tooltip", 0, 0, True, tooltip))
        self.assertEqual(captured, [name])
        markup.assert_not_called()
        self.assertEqual(self.launcher.list.selected(), ("a", False))
        self.assertEqual(self.calls, [])
        self.assertLess(self.launcher.get_allocated_width(), self.window.get_allocated_width())
        self.assertTrue(self.launcher.get_modal())
        self.assertFalse(self.launcher.list.entry.get_activates_default())

    def test_full_height_vte_and_narrow_right_tile_stay_inside_parent(self):
        import gi
        gi.require_version("Vte", "2.91")
        from gi.repository import Vte
        from ophion.gtkui.widgets.macro_launcher import MacroLauncher

        window = self.Gtk.Window()
        window.set_default_size(760, 600)
        grid = self.Gtk.Grid()
        grid.set_column_homogeneous(True)
        window.add(grid)
        terminals = [Vte.Terminal(), Vte.Terminal()]
        for index, terminal in enumerate(terminals):
            terminal.set_hexpand(True)
            terminal.set_vexpand(True)
            terminal.set_size(10, 5)
            grid.attach(terminal, index, 0, 1, 1)
        self.addCleanup(window.destroy)
        window.show_all()
        window.present()
        self.assertTrue(settle(window.get_mapped))
        for tiles in (False, True):
            terminals[1].set_visible(tiles)
            for target in (terminals if tiles else terminals[:1]):
                with self.subTest(tiles=tiles, index=terminals.index(target)):
                    popover = MacroLauncher(target, [self.Row("a", "Alpha")], "Current session",
                                            self.calls.append, lambda: None)
                    try:
                        popover.popup()
                        painted = []
                        clock = popover.get_frame_clock()
                        handler = clock.connect("after-paint", lambda *_: painted.append(True))
                        popover.queue_draw()
                        try:
                            self.assertTrue(settle(lambda: len(painted) >= 2))
                        finally:
                            clock.disconnect(handler)
                        x, y = popover.translate_coordinates(window, 0, 0)
                        self.assertGreaterEqual(x, 0)
                        self.assertGreaterEqual(y, 0)
                        self.assertLessEqual(x + popover.get_allocated_width(), window.get_allocated_width())
                        self.assertLessEqual(y + popover.get_allocated_height(), window.get_allocated_height())
                        self.assertIs(popover.get_relative_to(), target)
                    finally:
                        popover.destroy()
        self.assertEqual(self.calls, [])

    def test_anchor_tracks_deferred_tile_resize_and_disconnects_on_destroy(self):
        import gi
        gi.require_version("Vte", "2.91")
        from gi.repository import Vte
        from ophion.gtkui.widgets.macro_launcher import MacroLauncher

        window = self.Gtk.Window()
        window.set_default_size(1100, 650)
        grid = self.Gtk.Grid(column_homogeneous=True)
        window.add(grid)
        source, peer = Vte.Terminal(), Vte.Terminal()
        for i, terminal in enumerate((source, peer)):
            terminal.set_size(10, 5)
            terminal.set_hexpand(True)
            terminal.set_vexpand(True)
            grid.attach(terminal, i, 0, 1, 1)
        self.addCleanup(window.destroy)
        window.show_all()
        peer.hide()
        window.present()
        self.assertTrue(settle(lambda: source.get_allocated_width() > 900))
        popover = MacroLauncher(source, [self.Row("a", "Alpha")], "Current session",
                                self.calls.append, lambda: self.closed.append(True))
        self.addCleanup(popover.destroy)
        # Request the tile change, then open before GTK allocates the narrower source.
        peer.show()
        popover.popup()
        self.assertTrue(settle(lambda: source.get_allocated_width() < 600))
        self.assertTrue(settle(popover.get_mapped))
        present, point = popover.get_pointing_to()
        self.assertTrue(present)
        self.assertEqual(point.x, source.get_allocated_width() // 2)
        self.assertLess(point.x, source.get_allocated_width())
        self.assertTrue(popover.list.entry.has_focus())
        self.assertEqual(self.closed, [])
        handler = popover._anchor_handler
        popover.destroy()
        self.assertFalse(source.handler_is_connected(handler))
        self.assertEqual(self.closed, [True])
        self.assertEqual(self.calls, [])
