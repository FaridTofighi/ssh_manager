"""Actual sidebar composition, view state, guarded drops and non-default UI persistence."""
import copy
import unittest
from unittest import mock

from ophion.environments import EnvironmentRegistry, EnvironmentSettings
from ophion.gtkui.constants import RowKind, TreeColumn
from ophion.gtkui.controllers.env_filters import current_filters, filter_rows, toggle_filter
from ophion.gtkui.controllers.tree_controller import build_tree_rows
from ophion.gtkui.controllers.ui_state import UiState
from tests.gtk_window_fixture import WindowSandbox, display_available
from tests.test_env_grouping import registry, sample


class EnvironmentFilterTests(unittest.TestCase):
    def test_default_ui_keys_remain_absent_and_invalid_values_coerce(self):
        state = UiState.from_dict({"group_by": "bogus", "env_filter": "Production"})
        self.assertEqual(state.group_by, "folders"); self.assertEqual(state.env_filter, [])
        self.assertNotIn("group_by", state.to_dict()); self.assertNotIn("env_filter", state.to_dict())

    def test_nondefault_roundtrip_including_no_environment(self):
        state = UiState.from_dict({"group_by": "environment", "env_filter": ["Production", "", "Production", False]})
        self.assertEqual(state.env_filter, ["Production", ""])
        restored = UiState.from_dict(state.to_dict())
        self.assertEqual((restored.group_by, restored.env_filter), ("environment", ["Production", ""]))

    def test_stale_names_drop_and_aliases_follow_registry(self):
        self.assertEqual(current_filters(["prod", "Production", "missing", ""], registry()), ["Production", ""])
        self.assertEqual(current_filters([""], EnvironmentRegistry(EnvironmentSettings(items=[]))), [])

    def test_single_multiple_active_and_all(self):
        self.assertEqual(toggle_filter([], "Production"), ["Production"])
        self.assertEqual(toggle_filter(["Production"], "Production"), [])
        self.assertEqual(toggle_filter(["Production"], "Staging", True), ["Production", "Staging"])
        self.assertEqual(toggle_filter(["Production", "Staging"], "Production", True), ["Staging"])
        self.assertEqual(toggle_filter(["Production"], None), [])

    def test_counts_ignore_chip_but_restricted_rows_prune_and_keep_identities(self):
        rows = build_tree_rows([(sample(), False)])
        selected, counts = filter_rows(rows, registry(), ["Production"])
        self.assertEqual(counts, {"Production": 1, "Staging": 1, "": 1, None: 1})
        self.assertEqual(selected[0].count, 1)
        source = next(r for top in rows for r in top.walk() if r.kind is RowKind.HOST)
        result = next(r for top in selected for r in top.walk() if r.kind is RowKind.HOST)
        self.assertIs(source, result)
        self.assertEqual(rows[0].count, 4)


@unittest.skipUnless(display_available(), "GTK display required")
class EnvironmentSidebarTests(unittest.TestCase):
    store = True

    def setUp(self):
        from ophion.inventory.openssh import iter_hosts
        self.sandbox = WindowSandbox(store=self.store)
        self.addCleanup(self.sandbox.close)
        self.win = self.sandbox.window
        self.controller = self.win.environments.sidebar
        self.controls = self.controller.controls
        for host in list(iter_hosts(self.win.manager.tree)):
            candidate = copy.deepcopy(host)
            candidate.metadata["environment"] = {"web-01": "prod", "web-02": "Staging", "db-primary": "Production"}.get(host.alias, "")
            ok, message = self.win.manager.update_host(host.parent_group, host.child_group, host.alias, candidate)
            self.assertTrue(ok, message)
        self.win.tree.rebuild(refresh=True)
        self.controller.set_mode("environment")
        self.win.tree_view.expand_all_rows()

    def host(self, alias):
        return self.win.tree.find_host_by_alias(alias)

    def visible(self):
        values = []
        self.win.tree_store.foreach(lambda model, _path, it: values.append(model.get_value(it, TreeColumn.ALIAS))
                                    if model.get_value(it, TreeColumn.KIND) == "host" else None)
        return set(values)

    def select(self, alias):
        host = self.host(alias)
        self.win.tree.select_host(host.parent_group, host.child_group, host.alias)
        return host

    def environment_path(self, name):
        return self.win.tree.find_tree_path(lambda model, it: model.get_value(it, TreeColumn.KIND) == "environment"
                                           and model.get_value(it, TreeColumn.TEXT) == name)

    def test_controls_visible_and_programmatic_render_never_changes_choice(self):
        self.assertTrue(self.controls.get_visible())
        self.assertIsNone(self.controls.mode_row.get_parent())
        self.assertFalse(self.controls.mode_buttons["environment"].get_can_focus())
        self.win._sidebar.rail.buttons["environment"].clicked()
        self.assertEqual(self.controller.mode, "environment")
        self.controller.render()
        self.assertEqual(self.controller.mode, "environment")
        self.assertEqual(self.win.tree_store[0][TreeColumn.KIND], "environment")

    def test_chips_filter_and_counts_ignore_selection(self):
        self.controls.buttons["Production"].clicked()
        self.assertEqual(self.visible(), {"web-01", "db-primary"})
        self.assertEqual(self.controller.counts, {"Production": 2, "Staging": 1, "": 1})
        self.assertTrue(self.controls.reset.get_visible())
        self.controls.buttons["Production"].clicked()
        self.assertEqual(len(self.visible()), 4)
        self.assertFalse(self.controls.reset.get_visible())

    def test_multiple_selection_and_no_environment(self):
        self.controller.set_filter("Production")
        self.controller.set_filter("Staging", True)
        self.assertEqual(self.visible(), {"web-01", "web-02", "db-primary"})
        self.controller.set_filter("")
        self.assertEqual(self.visible(), {"stage-app"})

    def test_combined_constraints_restore_only_when_every_constraint_clears(self):
        self.select("db-primary")
        self.win._sidebar.search_entry.set_text("web")
        self.controller.set_filter("Production")
        self.assertEqual(self.visible(), {"web-01"})
        self.assertEqual(self.win.tree.selected_hosts(), [])
        self.controller.clear()
        self.assertEqual(self.visible(), {"web-01", "web-02"})
        self.assertEqual(self.win.tree.selected_hosts(), [])
        self.win._sidebar.search_entry.set_text("")
        self.assertEqual([h.alias for h in self.win.tree.selected_hosts()], ["db-primary"])

    def test_explicit_new_selection_wins_over_excluded_history(self):
        self.select("web-01")
        self.controller.set_filter("Staging")
        self.select("web-02")
        self.controller.clear()
        self.assertEqual([h.alias for h in self.win.tree.selected_hosts()], ["web-02"])

    def test_smart_group_composition_and_no_results_reset(self):
        from ophion.smart_groups import SmartGroup
        self.win.tree.smart_groups = [SmartGroup("Production", "environment:prod")]
        self.win._sidebar.set_smart_groups(["Production"])
        self.win.tree.on_smart_group_activated(0)
        self.controller.set_filter("Staging")
        self.assertEqual(self.visible(), set())
        self.assertEqual(self.win._sidebar.stack.get_visible_child_name(), "no-results")
        self.assertIn("Staging", self.controls.buttons)
        self.win._sidebar.clear_all()
        self.assertEqual(len(self.visible()), 4)
        self.assertEqual(self.controller.ui.env_filter, [])

    def test_mode_expansion_is_separate_and_selected_host_survives(self):
        self.controller.set_mode("folders")
        self.win.tree_view.expand_all_rows()
        before = set(self.win.tree_view.expanded_keys)
        self.select("web-01")
        with mock.patch.object(self.win.sessions, "open_hosts") as opened:
            self.controller.set_mode("environment")
            self.assertEqual(self.win.tree.selected_hosts(), [])
            self.win.tree_view.expand_all_rows()
            self.select("web-02")
            grouped = set(self.win.tree_view.expanded_keys)
            self.assertTrue(grouped)
            self.assertNotEqual(before, grouped)
            self.controller.set_mode("folders")
            self.assertEqual(self.win.tree_view.expanded_keys, before)
            self.assertEqual([h.alias for h in self.win.tree.selected_hosts()], ["web-01"])
            self.controller.set_mode("environment")
            self.assertEqual(self.win.tree_view.expanded_keys, grouped)
            self.assertEqual([h.alias for h in self.win.tree.selected_hosts()], ["web-02"])
        opened.assert_not_called()

    def test_empty_registry_hides_controls_and_clears_invisible_filter(self):
        self.controller.set_filter("Production")
        self.win.environments.registry.set(EnvironmentSettings(items=[]))
        self.assertTrue(self.controls.get_visible())
        self.assertEqual(self.controller.ui.env_filter, [])
        self.assertEqual(self.controller.mode, "environment")
        self.assertEqual(set(self.controls.buttons), {None, ""})
        self.assertEqual(len(self.visible()), 4)
        self.controls.buttons[""].clicked()
        self.assertEqual(self.visible(), {"stage-app"})
        self.controller.set_mode("folders")
        self.assertFalse(self.controls.get_visible())
        self.assertEqual(len(self.visible()), 4)
        self.controller.set_mode("environment")
        self.assertEqual(self.visible(), {"stage-app"})

    def test_registry_changes_update_counts_and_drop_stale_chips(self):
        self.controller.set_filter("Production")
        settings = self.win.environments.registry.settings.copy()
        settings.items = [env for env in settings.items if env.name != "Production"]
        self.win.environments.registry.set(settings)
        self.assertEqual(self.controller.ui.env_filter, [])
        self.assertNotIn("Production", self.controls.buttons)
        self.assertEqual(len(self.visible()), 4)

    def test_accessible_names_tooltips_and_nonwrapping_container(self):
        from gi.repository import Gtk
        self.assertIsInstance(self.controls.chips, Gtk.Box)
        button = self.controls.buttons["Production"]
        self.assertEqual(button.get_accessible().get_name(), "Production, 2 hosts, filter")
        self.assertEqual(button.get_tooltip_text(), "Production, 2 hosts, filter")
        self.assertTrue(button.get_can_focus())
        self.assertEqual(self.controls.scroller.get_policy(), (Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER))

    def test_mapped_keyboard_activation_and_narrow_overflow(self):
        from gi.repository import Gdk
        from tests.test_native_ui import pump
        self.sandbox.show_patch.stop()
        self.win.show_all(); self.win.present()
        self.win._paned.set_position(220)
        button = self.controls.buttons["Production"]
        button.grab_focus()
        pump(2, until=lambda: button.get_mapped() and self.win.get_focus() is button)
        self.assertGreater(self.controls.chips.get_allocated_width(), self.controls.scroller.get_allocated_width())
        self.assertGreaterEqual(button.get_allocated_width(), button.get_preferred_width()[1])
        for key, expected in ((Gdk.KEY_space, {"web-01", "db-primary"}),
                              (Gdk.KEY_Return, {"web-01", "web-02", "db-primary", "stage-app"})):
            for kind in (Gdk.EventType.KEY_PRESS, Gdk.EventType.KEY_RELEASE):
                event = Gdk.Event.new(kind)
                event.window = self.win.get_window(); event.send_event = True
                event.time = Gdk.CURRENT_TIME; event.keyval = key; event.state = Gdk.ModifierType(0)
                event.hardware_keycode = Gdk.Keymap.get_for_display(self.win.get_display()).get_entries_for_keyval(key)[1][0].keycode
                event.group = 0
                event.set_device(self.win.get_display().get_default_seat().get_keyboard())
                self.win.event(event)  # GtkWindow owns focused-button keyboard activation.
            pump(2, until=lambda: self.visible() == expected)
            self.assertEqual(self.visible(), expected)
            self.assertIs(self.win.get_focus(), button)
            adjustment = self.controls.scroller.get_hadjustment()
            def fits():
                allocation = button.get_allocation()
                return allocation.x + allocation.width <= adjustment.get_value() + adjustment.get_page_size()
            pump(2, until=fits)
            self.assertTrue(fits())
        last = self.controls.buttons[""]
        last.grab_focus()
        adjustment = self.controls.scroller.get_hadjustment()
        pump(2, until=lambda: adjustment.get_value() > 0)
        self.assertGreater(adjustment.get_value(), 0)
        self.assertIs(self.win.get_focus(), last)

    def test_mapped_mode_buttons_support_space_and_enter(self):
        from gi.repository import Gdk
        from tests.test_native_ui import pump
        self.sandbox.show_patch.stop()
        self.win.show_all(); self.win.present()
        for mode, key in (("environment", Gdk.KEY_space), ("folders", Gdk.KEY_Return)):
            button = self.win._sidebar.rail.buttons[mode]
            button.grab_focus()
            pump(2, until=lambda: button.get_mapped() and self.win.get_focus() is button)
            for kind in (Gdk.EventType.KEY_PRESS, Gdk.EventType.KEY_RELEASE):
                event = Gdk.Event.new(kind)
                event.window = self.win.get_window(); event.send_event = True
                event.time = Gdk.CURRENT_TIME; event.keyval = key; event.state = Gdk.ModifierType(0)
                event.hardware_keycode = Gdk.Keymap.get_for_display(self.win.get_display()).get_entries_for_keyval(key)[1][0].keycode
                event.group = 0
                event.set_device(self.win.get_display().get_default_seat().get_keyboard())
                self.win.event(event)
            pump(2, until=lambda: self.controller.ui.group_by == mode)
            self.assertEqual(self.controller.ui.group_by, mode)
            self.assertTrue(button.get_active())
            self.assertIs(self.win.get_focus(), button)
            self.assertEqual(self.visible(), {"web-01", "web-02", "db-primary", "stage-app"})

    def test_rail_arrow_navigation_does_not_activate_or_change_selection(self):
        from gi.repository import Gdk
        from tests.test_native_ui import pump
        self.sandbox.show_patch.stop()
        self.win.show_all(); self.win.present()
        self.select("web-01")
        rail = self.win._sidebar.rail
        current = rail.buttons["environment"]
        current.grab_focus()
        pump(2, until=lambda: current.get_mapped() and self.win.get_focus() is current)
        for key, target in ((Gdk.KEY_Down, "favorites"), (Gdk.KEY_End, "macros"),
                            (Gdk.KEY_Home, "folders"), (Gdk.KEY_Up, "macros")):
            event = Gdk.Event.new(Gdk.EventType.KEY_PRESS)
            event.keyval, event.state = key, Gdk.ModifierType(0)
            self.assertTrue(rail._key_pressed(current, event))
            current = rail.buttons[target]
            self.assertIs(self.win.get_focus(), current)
            self.assertEqual(self.controller.mode, "environment")
            self.assertEqual([host.alias for host in self.win.tree.selected_hosts()], ["web-01"])

    def test_rail_disabled_state_keeps_name_and_restores_keyboard_focus(self):
        from gi.repository import Atk, Gdk, Gtk
        from ophion.gtkui.theme.tokens import PALETTES
        from tests.test_native_ui import pump
        self.sandbox.show_patch.stop()
        self.win.show_all(); self.win.present()
        button = self.win._sidebar.rail.buttons["favorites"]
        for theme in ("light", "dark"):
            self.win._apply_theme_mode(theme)
            for preset in ("compact", "comfortable"):
                with self.subTest(theme=theme, density=preset):
                    self.win.set_density(preset)
                    button.set_sensitive(False)
                    pump()
                    self.assertEqual(button.get_accessible().get_name(), "Favorites")
                    self.assertEqual(button.get_tooltip_text(), "Favorites")
                    self.assertFalse(button.get_accessible().ref_state_set().contains_state(Atk.StateType.SENSITIVE))
                    self.assertTrue(button.get_state_flags() & Gtk.StateFlags.INSENSITIVE)
                    expected = Gdk.RGBA()
                    self.assertTrue(expected.parse(PALETTES[theme].text_disabled))
                    def settled_color():
                        value = button.get_style_context().get_color(Gtk.StateFlags.INSENSITIVE)
                        return all(abs(getattr(value, channel) - getattr(expected, channel)) < 0.000001
                                   for channel in ("red", "green", "blue", "alpha"))
                    self.assertTrue(pump(2, until=settled_color), "disabled CSS transition did not settle")
                    actual = button.get_style_context().get_color(Gtk.StateFlags.INSENSITIVE)
                    for channel in ("red", "green", "blue", "alpha"):
                        self.assertAlmostEqual(getattr(actual, channel), getattr(expected, channel), places=5)
                    button.set_sensitive(True)
                    button.grab_focus()
                    pump(2, until=lambda: self.win.get_focus() is button)
                    self.assertIs(self.win.get_focus(), button)
                    self.assertTrue(button.get_accessible().ref_state_set().contains_state(Atk.StateType.SENSITIVE))
                    self.assertEqual(self.controller.mode, "environment")

    def test_separated_controls_keep_targets_and_restore_hidden_tree_spacing(self):
        from gi.repository import Gtk
        from ophion.gtkui.theme import density
        from ophion.gtkui.theme.tokens import Layout, Size, Space
        from tests.test_native_ui import pump
        self.sandbox.show_patch.stop()
        self.win.show_all()
        for preset in ("compact", "comfortable", "compact"):
            with self.subTest(density=preset):
                self.win.set_density(preset)
                self.win._paned.set_position(220 if preset == "compact" else 300)
                for _ in range(3):
                    self.win.check_resize(); pump()
                self.assertEqual(self.win._sidebar._scroller.get_margin_top(), Space.L)
                self.assertGreaterEqual(self.controls.get_margin_top(), Space.M)
                for button in (*self.win._sidebar.rail.buttons.values(), *self.controls.buttons.values()):
                    self.assertGreaterEqual(button.get_allocated_height(), density.MIN_TARGET_PX)
                    if button in self.controls.buttons.values():
                        self.assertGreaterEqual(button.get_allocated_height(), 30 if preset == "compact" else 38)
                    else:
                        self.assertGreaterEqual(button.get_allocated_height(), Size.ICON_BUTTON)
                        self.assertGreaterEqual(button.get_allocated_width(), Size.ICON_BUTTON)
                    self.assertGreaterEqual(button.get_allocated_width(), density.MIN_TARGET_PX)
                    label = button.get_child()
                    self.assertGreaterEqual(label.get_allocated_height(), label.get_preferred_height()[0])
                    self.assertTrue(button.get_can_focus())
                self.assertGreaterEqual(self.controls.get_spacing(), Space.M)
                self.assertIsNone(self.controls.mode_row.get_parent())
                self.assertFalse(self.controls.mode_row.get_mapped())
        settings = self.win.environments.registry.settings.copy()
        self.win.environments.registry.set(EnvironmentSettings(items=[]))
        pump()
        self.assertTrue(self.controls.get_visible())
        self.controller.set_mode("folders")
        self.assertFalse(self.controls.get_visible())
        self.assertEqual(self.win._sidebar._scroller.get_margin_top(), Layout.Sidebar.TREE_TOP_GAP)
        self.win.environments.registry.set(settings)
        self.controller.set_mode("environment")
        pump()
        self.assertEqual(self.win._sidebar._scroller.get_margin_top(), Space.L)
        self.assertEqual(self.controls.scroller.get_policy(), (Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER))

    def test_focus_clearance_and_long_chips_fit_at_supported_widths(self):
        from gi.repository import GLib, Gtk
        from ophion.environments import Environment
        def settled():
            loop = GLib.MainLoop()
            frames = []
            expired = []
            clock = self.win.get_frame_clock()
            def painted(_clock):
                frames.append(self.win.get_size())
                if len(frames) >= 5:
                    loop.quit()
            def timeout():
                expired.append(True)
                loop.quit()
                return False
            signal = clock.connect("after-paint", painted)
            tick = self.win.add_tick_callback(lambda widget, _clock: (widget.queue_draw(), True)[1])
            deadline = GLib.timeout_add_seconds(3, timeout)
            try:
                loop.run()
            finally:
                clock.disconnect(signal)
                self.win.remove_tick_callback(tick)
                if GLib.MainContext.default().find_source_by_id(deadline):
                    GLib.source_remove(deadline)
            self.assertFalse(expired, "mapped layout did not complete")
        self.sandbox.show_patch.stop()
        settings = EnvironmentSettings(items=[Environment("Production"), Environment("Staging"),
                                              Environment("Long environment label for recovery")])
        self.win.environments.registry.set(settings)
        self.controller.set_filter("Long environment label for recovery")
        self.win.show_all()
        self.win.present()
        settled()
        for theme in ("light", "dark"):
            self.win._apply_theme_mode(theme)
            for preset, minimum in (("compact", 257), ("comfortable", 300)):
                self.win.set_density(preset)
                for width in (minimum, 400, 480):
                    with self.subTest(theme=theme, density=preset, width=width):
                        self.win._paned.set_position(width)
                        settled()
                        self.assertEqual(self.win._sidebar.get_allocated_width(), width)
                        controls = self.controls
                        search = self.win._sidebar._search_row
                        search_y = search.translate_coordinates(self.win._sidebar, 0, 0)[1]
                        mode_y = controls.translate_coordinates(self.win._sidebar, 0, 0)[1]
                        self.assertGreaterEqual(mode_y - search_y - search.get_allocated_height(), 6)
                        # Two outward 2px outlines with 1px offset must not touch.
                        for button in controls.buttons.values():
                            button.grab_focus()
                            settled()
                            self.assertTrue(button.has_focus())
                            x, y = button.translate_coordinates(controls.scroller, 0, 0)
                            context = button.get_style_context()
                            flags = button.get_state_flags()
                            halo = context.get_property("outline-width", flags) + context.get_property("outline-offset", flags)
                            self.assertGreaterEqual(x, halo)
                            self.assertGreaterEqual(y, halo)
                            self.assertLessEqual(x + button.get_allocated_width() + halo,
                                                 controls.scroller.get_allocated_width())
                            self.assertLessEqual(y + button.get_allocated_height() + halo,
                                                 controls.scroller.get_allocated_height())
                            self.assertTrue(button.get_tooltip_text())
                        self.assertEqual(controls.scroller.get_policy(),
                                         (Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER))
        self.assertEqual(self.controller.ui.env_filter, ["Long environment label for recovery"])

    def test_direct_manage_navigation_cancel_preserves_settings(self):
        from gi.repository import Gtk
        from ophion.gtkui.dialogs.preferences import PreferencesDialog
        before = self.win.environments.registry.settings.copy()
        pages = []
        def run(dialog):
            pages.append(dialog.layout.current_page)
            return Gtk.ResponseType.CANCEL
        with mock.patch.object(PreferencesDialog, "run", run):
            self.win.app_dialogs.open_settings("environments")
        self.assertEqual(pages, ["environments"])
        self.assertEqual(self.win.environments.registry.settings, before)

    def test_destroy_unsubscribes_registry_and_theme(self):
        controller = self.controller
        controller.controls.destroy()
        self.assertNotIn(controller._changed, controller.registry._subscribers)
        self.assertNotIn(controller._theme_changed, controller._theme._listeners)

    def begin_drop(self, alias="web-01", destination="Staging"):
        from ophion.gtkui.controllers import environment_drop
        from gi.repository import Gtk
        self.controller.set_mode("environment")
        self.select(alias)
        environment_drop.begin(self.win.dnd)
        payload = copy.deepcopy(self.win.dnd._environment_payload)
        path = self.environment_path(destination)
        target = self.win.dnd.resolve_drop_target(path, Gtk.TreeViewDropPosition.INTO_OR_AFTER)
        return payload, target

    def test_drag_host_to_environment_uses_guarded_persistence(self):
        payload, target = self.begin_drop()
        self.assertTrue(self.win.dnd.handle_drop(payload, target))
        self.win.manager.refresh()
        self.assertEqual(self.host("web-01").metadata["environment"], "Staging")
        self.assertIsNone(self.win.dnd._environment_selection)

    def test_drag_stale_environment_is_rejected(self):
        payload, target = self.begin_drop()
        host = self.host("web-01"); candidate = copy.deepcopy(host); candidate.metadata["environment"] = "Development"
        self.assertTrue(self.win.manager.update_host(host.parent_group, host.child_group, host.alias, candidate)[0])
        self.assertFalse(self.win.dnd.handle_drop(payload, target))
        self.win.manager.refresh()
        self.assertEqual(self.host("web-01").metadata["environment"], "Development")

    def test_drag_deleted_replacement_is_not_retargeted(self):
        from ophion.config import HostEntry
        payload, target = self.begin_drop()
        host = self.host("web-01")
        replacement = HostEntry(host.alias, dict(host.options), metadata=dict(host.metadata))
        self.assertTrue(self.win.manager.delete_host(host.parent_group, host.child_group, host.alias)[0])
        self.assertTrue(self.win.manager.add_host(host.parent_group, host.child_group, replacement)[0])
        if self.store:
            self.assertNotEqual(self.host("web-01").id, host.id)
        self.assertFalse(self.win.dnd.handle_drop(payload, target))
        self.win.manager.refresh()
        self.assertEqual(self.host("web-01").metadata["environment"], "prod")

    def test_drag_readonly_target_is_skipped_truthfully(self):
        with mock.patch.object(self.win.creds, "host_is_read_only", return_value=True):
            payload, target = self.begin_drop()
            self.assertFalse(self.win.dnd.handle_drop(payload, target))
        self.win.manager.refresh()
        self.assertEqual(self.host("web-01").metadata["environment"], "prod")
        self.assertTrue(any("read-only" in item.text for item in self.win._toasts.history.items()))

    def test_drag_more_than_ten_requires_confirmation_and_cancel_keeps_rows(self):
        from ophion.config import HostEntry
        from ophion.gtkui.controllers import environment_drop
        from gi.repository import Gtk
        original = self.host("web-01")
        for index in range(11):
            entry = HostEntry(f"bulk-{index}", {"hostname": f"bulk-{index}.invalid"})
            self.assertTrue(self.win.manager.add_host(original.parent_group, original.child_group, entry)[0])
        self.win.tree.rebuild(refresh=True)
        self.controller.set_mode("environment")
        self.win.tree_view.expand_all_rows()
        selection = self.win.tree_view.get_selection(); selection.unselect_all()
        for alias in [f"bulk-{i}" for i in range(11)]:
            host = self.host(alias)
            selection.select_path(self.win.tree_view.row_path("host", host.parent_group, host.child_group, alias))
        environment_drop.begin(self.win.dnd)
        payload = copy.deepcopy(self.win.dnd._environment_payload)
        target = self.win.dnd.resolve_drop_target(self.environment_path("Staging"), Gtk.TreeViewDropPosition.INTO_OR_AFTER)
        with mock.patch("ophion.gtkui.controllers.environment_actions._confirm", return_value=False) as confirm:
            self.assertFalse(self.win.dnd.handle_drop(payload, target))
            self.assertEqual(confirm.call_args.args[1:], (11, "Staging"))
        self.win.manager.refresh()
        self.assertTrue(all(not self.host(f"bulk-{i}").metadata.get("environment") for i in range(11)))

    def test_folder_drop_moves_host_without_changing_environment(self):
        from gi.repository import Gtk
        self.controller.set_mode("environment")
        self.select("web-01")
        payload = self.win.dnd.serialize_payload()
        destination = self.host("stage-app")
        path = self.win.tree_view.row_path("child", destination.parent_group, destination.child_group)
        target = self.win.dnd.resolve_drop_target(path, Gtk.TreeViewDropPosition.INTO_OR_AFTER)
        self.assertTrue(self.win.dnd.handle_drop(payload, target))
        self.win.manager.refresh()
        moved = self.host("web-01")
        self.assertEqual((moved.parent_group, moved.child_group), (destination.parent_group, destination.child_group))
        self.assertEqual(moved.metadata["environment"], "prod")

    def test_row_badge_is_precomputed_and_grouped_hosts_do_not_duplicate_it(self):
        self.controller.set_mode("folders")
        view = self.win.tree_view; host = self.host("web-01")
        path = view.row_path("host", host.parent_group, host.child_group, host.alias)
        with mock.patch.object(self.win.environments.registry, "resolve", side_effect=AssertionError("render must not resolve")):
            view._row_data(None, view.row_renderer, view.store, view.store.get_iter(path))
        self.assertEqual(view.row_renderer.environment_badge, "PROD")
        self.assertIsNotNone(view.row_renderer.environment_style)
        self.controller.set_mode("environment")
        path = view.row_path("host", host.parent_group, host.child_group, host.alias)
        view._row_data(None, view.row_renderer, view.store, view.store.get_iter(path))
        self.assertEqual(view.row_renderer.environment_badge, "")

    def test_drag_folder_is_refused_without_inventory_mutation(self):
        from ophion.gtkui.controllers import environment_drop
        from gi.repository import Gtk
        self.controller.set_mode("environment")
        path = self.environment_path("Staging")
        target = self.win.dnd.resolve_drop_target(path, Gtk.TreeViewDropPosition.INTO_OR_AFTER)
        self.win.tree.select_child_group("prod", "web.conf")
        environment_drop.begin(self.win.dnd)
        payload = copy.deepcopy(self.win.dnd._environment_payload)
        self.assertFalse(environment_drop.allowed(self.win.dnd, (path, Gtk.TreeViewDropPosition.INTO_OR_AFTER)))
        self.assertFalse(self.win.dnd.handle_drop(payload, target))
        self.assertEqual(len(self.visible()), 4)


@unittest.skipUnless(display_available(), "GTK display required")
class FolderEnvironmentSidebarTests(EnvironmentSidebarTests):
    store = False
