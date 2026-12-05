"""Settings → Environments in the real window: Apply updates the registry and settings, renames can rewrite the
hosts (both backends), Cancel changes nothing."""

import unittest
from unittest import mock

from tests.gtk_window_fixture import WindowSandbox, display_available


@unittest.skipUnless(display_available(), "needs a display")
class EnvironmentsSettingsTests(unittest.TestCase):
    store = False

    def setUp(self) -> None:
        self.sandbox = WindowSandbox(store=self.store)
        self.addCleanup(self.sandbox.close)
        self.win = self.sandbox.window
        host = self.host("web-01")
        host.metadata["environment"] = "prod"
        ok, message = self.win.manager.update_host(host.parent_group, host.child_group, host.alias, host)
        self.assertTrue(ok, message)

    def host(self, alias):
        from ophion.inventory.openssh import iter_hosts

        return next(h for h in iter_hosts(self.win.manager.tree) if h.alias == alias)

    def run_settings(self, act, response):
        from ophion.gtkui.dialogs.preferences import PreferencesDialog

        notifications = []

        def run(dialog):
            act(self.win.app_dialogs._environments_page)
            return response

        with mock.patch.object(PreferencesDialog, "run", run), \
                mock.patch.object(type(self.win.app_dialogs), "notify", lambda _s, *a, **k: notifications.append(a)):
            self.win.app_dialogs.open_settings()
        return notifications

    def rename(self, page) -> None:
        from ophion.environments import Environment

        old = page.settings.items[0]
        page.apply_edit(old, Environment("Live", old.color, old.badge, True, old.aliases), update_hosts=True)

    def test_cancel_changes_nothing(self) -> None:
        from gi.repository import Gtk

        self.run_settings(self.rename, Gtk.ResponseType.CANCEL)
        self.assertEqual(self.win.environments.registry.items[0].name, "Production")
        self.assertEqual(self.host("web-01").metadata["environment"], "prod")

    def test_apply_renames_and_rewrites_the_hosts(self) -> None:
        from gi.repository import Gtk

        from ophion.settings import AppSettings

        seen = []
        self.win.environments.registry.subscribe(seen.append)
        self.run_settings(self.rename, Gtk.ResponseType.OK)
        registry = self.win.environments.registry
        self.assertEqual(registry.items[0].name, "Live")
        self.assertEqual(len(seen), 1)  # subscribers were told once
        self.assertEqual(self.host("web-01").metadata["environment"], "Live")
        saved = AppSettings.load(self.win.app_dialogs.settings.config_path).environments
        self.assertEqual(saved.items[0].name, "Live")
        self.assertEqual(registry.resolve("Production").name, "Live")  # the old name is an alias

    def test_page_is_after_appearance(self) -> None:
        from gi.repository import Gtk

        from ophion.gtkui.dialogs.preferences import PreferencesDialog

        captured = []
        with mock.patch.object(PreferencesDialog, "run", lambda d: captured.append(d.layout.page_ids) or
                               Gtk.ResponseType.CANCEL):
            self.win.app_dialogs.open_settings()
        self.assertEqual(captured[0][:2], ["appearance", "environments"])


class EnvironmentsSettingsStoreTests(EnvironmentsSettingsTests):
    store = True


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(display_available(), "needs a display")
class EnvironmentFilterWindowTests(unittest.TestCase):
    def test_the_tree_filter_resolves_through_the_window_registry(self) -> None:
        sandbox = WindowSandbox()
        self.addCleanup(sandbox.close)
        tree = sandbox.window.tree
        self.assertEqual(tree._environment_key("live"), "production")
        self.assertEqual(tree._environment_key("Lab"), "")


@unittest.skipUnless(display_available(), "needs a display")
class EnvironmentFilterRebuildTests(unittest.TestCase):
    def test_registry_filter_rebuild_reveals_and_restores_user_expansion(self) -> None:
        from ophion.inventory.openssh import iter_hosts

        for store in (False, True):
            with self.subTest(store=store):
                sandbox = WindowSandbox(store=store)
                try:
                    win = sandbox.window
                    host = next(h for h in iter_hosts(win.manager.tree) if h.alias == "db-primary")
                    host.metadata["environment"] = "live"
                    ok, message = win.manager.update_host(host.parent_group, host.child_group, host.alias, host)
                    self.assertTrue(ok, message)
                    win.tree.rebuild(refresh=True)
                    win.tree_view.set_row_expanded("parent", "staging")
                    expanded = set(win.tree_view.expanded_keys)
                    win.tree.on_filter_text_changed("environment:Production")
                    self.assertEqual([h.alias for h in win.tree.host_lookup.values()], ["db-primary"])
                    path = win.tree_view.store.get_path(next(iter(win.tree.host_iters.values())))
                    self.assertTrue(win.tree_view.is_row_visible(path))
                    self.assertEqual(win.tree_view.expanded_keys, expanded)  # reveal is temporary
                    win.tree.on_filter_text_changed("")
                    self.assertEqual(win.tree_view.expanded_keys, expanded)
                    self.assertEqual(len(win.tree.host_lookup), 4)
                finally:
                    sandbox.close()

    def test_smart_group_search_composition_preserves_matching_selection_and_session(self) -> None:
        from ophion.inventory.openssh import iter_hosts
        from ophion.smart_groups import SmartGroup

        sandbox = WindowSandbox(store=True)
        self.addCleanup(sandbox.close)
        win = sandbox.window
        host = next(h for h in iter_hosts(win.manager.tree) if h.alias == "web-01")
        host.metadata["environment"] = "prod"
        ok, message = win.manager.update_host(host.parent_group, host.child_group, host.alias, host)
        self.assertTrue(ok, message)
        win.tree.rebuild(refresh=True)
        win.tree.select_host(host.parent_group, host.child_group, host.alias)
        selected = win.tree.current_item()
        expanded = set(win.tree_view.expanded_keys)
        with mock.patch("ophion.gtk_terminal.TerminalTab._spawn"), \
                mock.patch("ophion.gtk_terminal.TerminalTab._spawn_secondary"):
            tab = win.terminal_tabs.new_terminal(host, autostart=False)
            terminal = tab._terminal
            win.tree.smart_groups = [SmartGroup("Production web", "environment:live AND tag:web")]
            win.tree.on_smart_group_activated(0)
            win._sidebar.search_entry.set_text("web-01")
            win.tree.rebuild(refresh=False)
            self.assertEqual([h.alias for h in win.tree.host_lookup.values()], ["web-01"])
            self.assertEqual(win.tree.current_item(), selected)
            win._sidebar.search_entry.set_text("")
            win.tree.on_filter_text_changed("")
            self.assertEqual(win.tree.current_item(), selected)
            self.assertEqual(win.tree_view.expanded_keys, expanded)
            self.assertIs(win.terminal_tabs.current_tab(), tab)
            self.assertIs(tab._terminal, terminal)


@unittest.skipUnless(display_available(), "needs a display")
class TreeViewPreservationTests(unittest.TestCase):
    """Mapped view history stays separate from the tree's actionable selection."""

    def setUp(self) -> None:
        self.open_window(store=True)

    def open_window(self, *, store):
        from tests import gtk_window_fixture as fixture

        extra = ''.join(f'\nHost sample-{i:03}\n Hostname sample-{i:03}.invalid\n' for i in range(96))
        with mock.patch.dict(fixture.SAMPLE, {"prod/web.conf": fixture.SAMPLE["prod/web.conf"] + extra}):
            self.sandbox = WindowSandbox(store=store)
        self.addCleanup(self.sandbox.close)
        self.win = self.sandbox.window
        self.sandbox.show_patch.stop()
        for alias in ("web-01", "web-02"):
            host = self.host(alias)
            host.metadata["environment"] = "Production"
            ok, message = self.win.manager.update_host(host.parent_group, host.child_group, alias, host)
            self.assertTrue(ok, message)
        self.win.tree.rebuild(refresh=True)
        self.win.resize(1280, 850)
        self.win.show_all()
        self.settle()

    def host(self, alias):
        from ophion.inventory.openssh import iter_hosts

        return next(h for h in iter_hosts(self.win.manager.tree) if h.alias == alias)

    @property
    def adjustment(self):
        return self.win.tree_view.get_property("vadjustment")

    def settle(self):
        """Wait for stable frame allocations, bounded by a diagnostic timeout; never sleep."""
        from gi.repository import GLib

        loop = GLib.MainLoop()
        samples = []
        timed_out = []
        clock = self.win.get_frame_clock()

        def painted(_clock):
            adjustment = self.adjustment
            samples.append((adjustment.get_value(), adjustment.get_upper(), adjustment.get_page_size()))
            if len(samples) >= 4 and samples[-1] == samples[-2] == samples[-3]:
                loop.quit()

        def timeout():
            timed_out.append(True)
            loop.quit()
            return False

        handler = clock.connect("after-paint", painted)
        tick = self.win.add_tick_callback(lambda widget, _clock: (widget.queue_draw(), True)[1])
        deadline = GLib.timeout_add(2000, timeout)
        try:
            self.win.queue_resize()
            loop.run()
        finally:
            clock.disconnect(handler)
            self.win.remove_tick_callback(tick)
            if GLib.MainContext.default().find_source_by_id(deadline):
                GLib.source_remove(deadline)
        self.assertFalse(timed_out, samples)

    def select(self, alias):
        host = self.host(alias)
        self.win.tree.select_host(host.parent_group, host.child_group, host.alias)
        self.settle()

    def scrolled_selection(self):
        self.select("sample-050")
        self.adjustment.set_value(1235)
        self.settle()
        return self.win.tree.current_item(), self.adjustment.get_value()

    def constrain(self, *, search=None, environment=None):
        if search is not None:
            self.win._sidebar.search_entry.set_text(search)
            self.win._sidebar.search_entry.emit("search-changed")
        if environment is not None:
            self.win._sidebar.filter_entry.set_text(environment)
        self.settle()

    def test_unchanged_rebuild_preserves_selected_and_unselected_viewports(self):
        selected, scroll = self.scrolled_selection()
        for selection in (True, False):
            with self.subTest(selection=selection):
                if not selection:
                    self.win.tree_view.get_selection().unselect_all()
                self.win.tree.rebuild(refresh=False)
                self.settle()
                self.assertEqual(self.win.tree.current_item(), selected if selection else ("", {}))
                self.assertAlmostEqual(self.adjustment.get_value(), scroll, delta=0.5)

    def test_excluded_selection_is_not_actionable_and_returns_after_clear(self):
        selected, scroll = self.scrolled_selection()
        expanded = set(self.win.tree_view.expanded_keys)
        self.constrain(environment="environment:prod")
        self.assertEqual(self.win.tree.current_item(), ("", {}))
        self.assertEqual(self.win.tree.selected_hosts(), [])
        self.assertIsNone(self.win.tree.selected_host())
        for action in ("host-edit", "host-delete", "host-move"):
            self.assertFalse(self.win.lookup_action(action).get_enabled())
        self.constrain(environment="")
        self.assertEqual(self.win.tree.current_item(), selected)
        self.assertEqual(self.win.tree_view.expanded_keys, expanded)
        self.assertAlmostEqual(self.adjustment.get_value(), scroll, delta=0.5)

    def test_explicit_new_selection_and_deselection_supersede_history(self):
        from gi.repository import Gdk

        for deselect in (False, True):
            with self.subTest(deselect=deselect):
                self.scrolled_selection()
                self.constrain(environment="environment:prod")
                if deselect:
                    event = Gdk.Event.new(Gdk.EventType.KEY_PRESS)
                    event.keyval, event.state = Gdk.KEY_Escape, Gdk.ModifierType(0)
                    self.assertTrue(self.win.tree.on_key_press(self.win.tree_view, event))
                else:
                    self.select("web-01")
                self.constrain(environment="")
                self.assertEqual(self.win.tree.current_item()[1].get("alias"), None if deselect else "web-01")

    def test_repeated_and_combined_constraints_restore_only_after_all_clear(self):
        selected, scroll = self.scrolled_selection()
        self.constrain(search="sample")
        self.assertEqual(self.win.tree.current_item(), selected)
        self.constrain(environment="environment:prod")
        for query in ("environment:staging", "environment:missing", "environment:live"):
            self.constrain(environment=query)
            self.assertEqual(self.win.tree.selected_hosts(), [])
        self.constrain(search="")
        self.assertEqual(self.win.tree.selected_hosts(), [])
        self.constrain(environment="")
        self.assertEqual(self.win.tree.current_item(), selected)
        self.assertAlmostEqual(self.adjustment.get_value(), scroll, delta=0.5)

    def test_no_results_clearing_and_visible_matching_selection(self):
        selected, scroll = self.scrolled_selection()
        self.constrain(search="sample-050")
        self.assertEqual(self.win.tree.current_item(), selected)
        self.constrain(search="does-not-exist")
        self.assertEqual(self.win.tree.selected_hosts(), [])
        self.constrain(search="")
        self.assertEqual(self.win.tree.current_item(), selected)
        self.assertAlmostEqual(self.adjustment.get_value(), scroll, delta=0.5)

    def test_deleted_or_renamed_identity_is_not_restored(self):
        from copy import deepcopy

        for rename in (False, True):
            alias = "sample-050" if not rename else "sample-051"
            with self.subTest(rename=rename):
                self.select(alias)
                old = self.host(alias)
                self.constrain(environment="environment:prod")
                if rename:
                    updated = deepcopy(old)
                    updated.alias = "renamed"
                    ok, message = self.win.manager.update_host(old.parent_group, old.child_group, alias, updated)
                else:
                    ok, message = self.win.manager.delete_host(old.parent_group, old.child_group, alias)
                self.assertTrue(ok, message)
                self.win.tree.rebuild(refresh=True)
                self.constrain(environment="")
                self.assertEqual(self.win.tree.current_item(), ("", {}))

    def test_closed_ancestor_stays_closed(self):
        self.scrolled_selection()
        self.constrain(environment="environment:prod")
        self.win.tree_view.set_row_collapsed("parent", "prod")
        self.constrain(environment="")
        self.assertNotIn(("parent", "prod", ""), self.win.tree_view.expanded_keys)
        self.assertIsNone(self.win.tree.selected_host())

    def test_shorter_content_clamps_and_explicit_scroll_wins(self):
        from gi.repository import Gdk, Gtk

        self.scrolled_selection()
        self.constrain(search="sample")
        scroller = self.win.tree_view.get_ancestor(Gtk.ScrolledWindow)
        event = Gdk.Event.new(Gdk.EventType.SCROLL)
        event.direction = Gdk.ScrollDirection.DOWN
        event.set_device(Gdk.Display.get_default().get_default_seat().get_pointer())
        # Physical scrolling invalidates the old anchor before GTK changes the adjustment.
        scroller.emit("scroll-event", event)
        self.adjustment.set_value(400)
        self.settle()
        self.constrain(search="")
        self.assertAlmostEqual(self.adjustment.get_value(), 400, delta=0.5)
        self.win.tree_view.collapse_all_rows()
        self.win.tree.rebuild(refresh=False)
        self.settle()
        self.assertGreaterEqual(self.adjustment.get_value(), self.adjustment.get_lower())
        self.assertLessEqual(self.adjustment.get_value(), max(0, self.adjustment.get_upper() - self.adjustment.get_page_size()))

    def test_rapid_rebuilds_and_new_navigation_cancel_stale_restoration(self):
        selected, scroll = self.scrolled_selection()
        for query in ("environment:prod", "environment:staging", ""):
            self.win._sidebar.filter_entry.set_text(query)
        self.settle()
        self.assertEqual(self.win.tree.current_item(), selected)
        self.assertAlmostEqual(self.adjustment.get_value(), scroll, delta=0.5)
        self.win.tree.rebuild(refresh=False)
        self.win.tree.select_host("prod", "web.conf", "web-01")
        self.settle()
        self.assertEqual(self.win.tree.current_item()[1].get("alias"), "web-01")
        self.assertIsNone(self.win.tree._restoration.pending_scroll)

    def test_destroy_disconnects_pending_restoration(self):
        from tests.test_sidebar_collapsed import _pump

        self.scrolled_selection()
        self.win.tree.rebuild(refresh=False)
        state = self.win.tree._restoration
        self.win.destroy()
        _pump()
        self.assertTrue(state.destroyed)
        self.assertEqual(state.handlers, [])
        self.assertIsNone(state.selected)
        self.assertIsNone(state.pending_scroll)

    def test_user_scroll_before_allocation_supersedes_pending_restore(self):
        from gi.repository import Gdk, Gtk

        self.scrolled_selection()
        self.win.tree.rebuild(refresh=False)
        event = Gdk.Event.new(Gdk.EventType.SCROLL)
        event.direction = Gdk.ScrollDirection.DOWN
        event.set_device(Gdk.Display.get_default().get_default_seat().get_pointer())
        self.win.tree_view.get_ancestor(Gtk.ScrolledWindow).emit("scroll-event", event)
        self.adjustment.set_value(400)
        self.settle()
        self.assertAlmostEqual(self.adjustment.get_value(), 400, delta=0.5)

    def test_new_rebuild_and_destruction_cancel_user_scroll_tick(self):
        from gi.repository import Gdk, Gtk

        for destroy in (False, True):
            with self.subTest(destroy=destroy):
                self.scrolled_selection()
                self.win.tree.rebuild(refresh=False)
                event = Gdk.Event.new(Gdk.EventType.SCROLL)
                event.direction = Gdk.ScrollDirection.DOWN
                event.set_device(Gdk.Display.get_default().get_default_seat().get_pointer())
                self.win.tree_view.get_ancestor(Gtk.ScrolledWindow).emit("scroll-event", event)
                self.adjustment.set_value(400)
                state = self.win.tree._restoration
                self.assertNotEqual(state.scroll_tick, 0)
                if destroy:
                    self.win.destroy()
                else:
                    self.win.tree.rebuild(refresh=False)
                    self.settle()
                    self.assertAlmostEqual(self.adjustment.get_value(), 400, delta=0.5)
                self.assertEqual(state.scroll_tick, 0)

    def test_failed_rebuild_does_not_latch_programmatic_selection(self):
        self.scrolled_selection()
        with mock.patch.object(self.win.tree_view, "populate", side_effect=RuntimeError("synthetic failure")):
            with self.assertRaisesRegex(RuntimeError, "synthetic failure"):
                self.win.tree.rebuild(refresh=False)
        self.assertFalse(self.win.tree._restoration.rebuilding)
        self.win.tree.rebuild(refresh=False)
        self.settle()
        self.win.tree_view.get_selection().unselect_all()
        self.assertIsNone(self.win.tree._restoration.selected)

    def test_layout_scroll_after_allocation_does_not_replace_the_saved_viewport(self):
        selected, scroll = self.scrolled_selection()
        self.constrain(environment="environment:prod")
        view = self.win.tree_view
        adjusted = []

        def late_layout(_view, _allocation):
            if not adjusted:
                adjusted.append(True)
                # Fault injection at the observed late-layout boundary, before paint.
                self.adjustment.set_value(scroll + 60)

        handler = view.connect_after("size-allocate", late_layout)
        try:
            self.constrain(environment="")
        finally:
            view.disconnect(handler)
        self.assertTrue(adjusted)
        self.assertEqual(self.win.tree.current_item(), selected)
        self.assertAlmostEqual(self.adjustment.get_value(), scroll, delta=0.5)
        self.assertIsNone(self.win.tree._restoration.paint_handler)

    def test_new_selection_after_allocation_cancels_pending_paint(self):
        self.scrolled_selection()
        view = self.win.tree_view
        navigated = []

        def navigate(_view, _allocation):
            if not navigated:
                navigated.append(True)
                self.win.tree.select_host("prod", "web.conf", "web-01")

        handler = view.connect_after("size-allocate", navigate)
        try:
            self.win.tree.rebuild(refresh=False)
            self.settle()
        finally:
            view.disconnect(handler)
        self.assertTrue(navigated)
        self.assertEqual(self.win.tree.current_item()[1].get("alias"), "web-01")
        self.assertIsNone(self.win.tree._restoration.paint_handler)
        path = view.get_cursor()[0]
        rectangle = view.get_background_area(path, None)
        self.assertGreaterEqual(rectangle.y, 0)
        self.assertLess(rectangle.y, self.adjustment.get_page_size())

    def test_destroy_after_allocation_disconnects_pending_paint(self):
        from tests.test_sidebar_collapsed import _pump

        self.scrolled_selection()
        view = self.win.tree_view
        self.win.tree.rebuild(refresh=False)
        view.size_allocate(view.get_allocation())
        state = self.win.tree._restoration
        self.assertIsNotNone(state.paint_handler)
        self.win.destroy()
        _pump()
        self.assertIsNone(state.paint_handler)
        self.assertEqual(state.handlers, [])

    def test_moved_identity_is_not_restored_at_the_obsolete_path(self):
        selected, _scroll = self.scrolled_selection()
        self.constrain(environment="environment:prod")
        data = selected[1]
        ok, message = self.win.manager.move_hosts(
            [(data["parent"], data["child"], data["alias"])], "prod", "moved.conf", create_child=True)
        self.assertTrue(ok, message)
        self.win.tree.rebuild(refresh=True)
        self.constrain(environment="")
        self.assertEqual(self.win.tree.current_item(), ("", {}))
        self.assertNotIn(("child", "prod", "moved.conf"), self.win.tree_view.expanded_keys)

    def test_explicit_deselection_of_visible_match_wins(self):
        self.select("web-01")
        self.constrain(environment="environment:prod")
        self.win.tree_view.get_selection().unselect_all()
        self.constrain(environment="")
        self.assertEqual(self.win.tree.current_item(), ("", {}))

    def test_new_selection_then_another_exclusion_restores_the_new_identity(self):
        self.scrolled_selection()
        self.constrain(environment="environment:prod")
        self.select("web-01")
        newer = self.win.tree.current_item()
        self.constrain(environment="environment:staging")
        self.assertEqual(self.win.tree.selected_hosts(), [])
        self.constrain(environment="")
        self.assertEqual(self.win.tree.current_item(), newer)

    def test_legacy_backend_restores_the_same_view_history(self):
        self.sandbox.close()
        self.open_window(store=False)
        self.test_excluded_selection_is_not_actionable_and_returns_after_clear()

    def test_keyboard_focus_and_session_survive_restore(self):
        from gi.repository import Vte

        with mock.patch("ophion.gtk_terminal.TerminalTab._spawn"), \
                mock.patch("ophion.gtk_terminal.TerminalTab._spawn_secondary"):
            tab = self.win.terminal_tabs.new_terminal(self.host("web-01"), autostart=False)
        terminal = tab._terminal
        terminal.feed(('marker\r\n' + ''.join(f'line {i}\r\n' for i in range(120))).encode())
        self.scrolled_selection()
        self.win._sidebar.search_entry.grab_focus()
        self.settle()
        text = terminal.get_text_range_format(Vte.Format.TEXT, 0, 0, 10000, -1)[0]
        self.assertIn("marker", text)
        self.assertIn("line 119", text)
        grid = terminal.get_column_count(), terminal.get_row_count()
        self.constrain(environment="environment:prod")
        self.constrain(environment="")
        self.assertIs(self.win.get_focus(), self.win._sidebar.search_entry)
        self.assertIs(self.win.terminal_tabs.current_tab(), tab)
        self.assertIs(tab._terminal, terminal)
        self.assertEqual((terminal.get_column_count(), terminal.get_row_count()), grid)
        self.assertEqual(terminal.get_text_range_format(Vte.Format.TEXT, 0, 0, 10000, -1)[0], text)
        path = self.win.tree_view.get_cursor()[0]
        self.assertIsNotNone(path)  # keyboard cursor still tracks the restored host
