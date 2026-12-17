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
                mock.patch("ophion.gtkui.dialogs.preferences_lifecycle.confirm_discard", return_value=True), \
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

    def test_deferred_row_validation_preserves_requested_scroll(self):
        import hashlib

        selected, scroll = self.scrolled_selection()
        self.constrain(search="sample-050")
        self.constrain(search="does-not-exist")
        view = self.win.tree_view
        column = view.get_column(0)
        clock = view.get_frame_clock()
        painted, late_extents = [], []

        def paced(*args):
            # Preserve the real rows/renderer while exceeding GTK's incremental
            # validation budget with deterministic CPU work, never a sleep.
            hashlib.pbkdf2_hmac('sha256', b'synthetic-row-cost', b'fixture', 4000)
            view._row_data(*args)

        def extent_changed(adjustment):
            if painted:
                late_extents.append(adjustment.get_upper())

        handlers = [(clock, clock.connect('after-paint', lambda *_: painted.append(True))),
                    (self.adjustment, self.adjustment.connect('changed', extent_changed))]
        column.set_cell_data_func(view.row_renderer, paced)
        try:
            self.constrain(search="")
        finally:
            column.set_cell_data_func(view.row_renderer, view._row_data)
            for obj, handler in handlers:
                obj.disconnect(handler)
        self.assertTrue(late_extents, 'Probe must exercise validation after the first paint')
        self.assertGreater(late_extents[-1], late_extents[0])
        self.assertEqual(self.win.tree.current_item(), selected)
        self.assertAlmostEqual(self.adjustment.get_value(), scroll, delta=0.5)

    def test_late_extent_restores_anchor_but_user_scroll_relinquishes_it(self):
        from gi.repository import Gdk, Gtk

        _, scroll = self.scrolled_selection()
        self.win.tree.rebuild(refresh=False)
        self.settle()
        state = self.win.tree._restoration
        self.assertIsNone(state.pending_scroll)
        self.assertEqual(state.requested_scroll, scroll)
        self.adjustment.set_upper(self.adjustment.get_upper() + 90)
        self.adjustment.set_value(scroll + 60)
        self.settle()
        self.assertAlmostEqual(self.adjustment.get_value(), scroll, delta=0.5)
        event = Gdk.Event.new(Gdk.EventType.SCROLL)
        event.direction = Gdk.ScrollDirection.DOWN
        event.set_device(Gdk.Display.get_default().get_default_seat().get_pointer())
        self.win.tree_view.get_ancestor(Gtk.ScrolledWindow).emit('scroll-event', event)
        self.assertIsNone(state.requested_scroll)
        self.adjustment.set_value(400)
        self.adjustment.set_upper(self.adjustment.get_upper() + 90)
        self.settle()
        self.assertAlmostEqual(self.adjustment.get_value(), 400, delta=0.5)
        self.assertIsNone(state.paint_handler)

    def test_keyboard_and_expansion_invalidate_retained_anchor(self):
        from gi.repository import Gdk

        for navigation in ('keyboard', 'collapse'):
            with self.subTest(navigation=navigation):
                self.scrolled_selection()
                self.win.tree.rebuild(refresh=False)
                self.settle()
                state = self.win.tree._restoration
                self.assertIsNotNone(state.requested_scroll)
                if navigation == 'keyboard':
                    event = Gdk.Event.new(Gdk.EventType.KEY_PRESS)
                    event.keyval, event.state = Gdk.KEY_Down, Gdk.ModifierType(0)
                    view = self.win.tree_view
                    event.window = view.get_bin_window()
                    event.set_device(view.get_display().get_default_seat().get_keyboard())
                    key = Gdk.Keymap.get_for_display(view.get_display()).get_entries_for_keyval(Gdk.KEY_Down)[1][0]
                    event.hardware_keycode, event.group = key.keycode, key.group
                    self.win.tree_view.emit('key-press-event', event)
                else:
                    self.win.tree_view.set_row_collapsed('parent', 'prod')
                self.assertIsNone(state.requested_scroll)

    def test_keyboard_navigation_before_restore_keeps_new_cursor(self):
        from gi.repository import Gdk

        self.scrolled_selection()
        view = self.win.tree_view
        view.grab_focus()
        self.win.tree.rebuild(refresh=False)
        state = self.win.tree._restoration
        self.assertIsNotNone(state.pending_scroll)
        event = Gdk.Event.new(Gdk.EventType.KEY_PRESS)
        event.keyval, event.state = Gdk.KEY_Down, Gdk.ModifierType(0)
        entries = Gdk.Keymap.get_for_display(view.get_display()).get_entries_for_keyval(Gdk.KEY_Down)[1]
        event.hardware_keycode, event.group = entries[0].keycode, entries[0].group
        event.window = view.get_bin_window()
        event.set_device(Gdk.Display.get_default().get_default_seat().get_keyboard())
        view.event(event)
        self.assertEqual(self.win.tree.current_item()[1].get('alias'), 'sample-051')
        self.settle()
        self.assertEqual(self.win.tree.current_item()[1].get('alias'), 'sample-051')
        self.assertIsNone(state.pending_scroll)
        self.assertIsNone(state.requested_scroll)
        self.assertIsNone(state.paint_handler)
        self.assertEqual(state.scroll_tick, 0)
        rectangle = view.get_background_area(view.get_cursor()[0], None)
        self.assertGreaterEqual(rectangle.y, 0)
        self.assertLess(rectangle.y, self.adjustment.get_page_size())

    def test_new_rebuild_replaces_anchor_and_destroy_disconnects_extent(self):
        self.scrolled_selection()
        self.win.tree.rebuild(refresh=False)
        self.settle()
        self.adjustment.set_value(400)
        self.win.tree.rebuild(refresh=False)
        self.settle()
        state, adjustment = self.win.tree._restoration, self.adjustment
        self.assertEqual(state.requested_scroll, 400)
        self.assertAlmostEqual(adjustment.get_value(), 400, delta=0.5)
        self.win.destroy()
        self.assertIsNone(state.requested_scroll)
        self.assertEqual(state.handlers, [])
        adjustment.set_upper(adjustment.get_upper() + 90)
        self.assertIsNone(state.pending_scroll)
        self.assertIsNone(state.paint_handler)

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
                if rename:
                    selected = self.win.tree.selected_host()
                    self.assertIsNotNone(selected)
                    self.assertEqual((selected.id, selected.alias), (old.id, "renamed"))
                else:
                    self.assertEqual(self.win.tree.current_item(), ("", {}))
                    # A reused alias is not the deleted UUID-backed identity.
                    from dataclasses import replace
                    replacement = replace(old, id="", options=dict(old.options), metadata=dict(old.metadata))
                    self.assertTrue(self.win.manager.add_host(old.parent_group, old.child_group, replacement)[0])
                    self.win.tree.rebuild(refresh=True)
                    self.settle()
                    self.assertNotEqual(self.host(alias).id, old.id)
                    self.assertIsNone(self.win.tree.selected_host())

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
        self.constrain(environment="protocol:ssh")
        scroller = self.win.tree_view.get_ancestor(Gtk.ScrolledWindow)
        event = Gdk.Event.new(Gdk.EventType.SCROLL)
        event.direction = Gdk.ScrollDirection.DOWN
        event.set_device(Gdk.Display.get_default().get_default_seat().get_pointer())
        # Physical scrolling invalidates the old anchor before GTK changes the adjustment.
        scroller.emit("scroll-event", event)
        self.adjustment.set_value(400)
        self.settle()
        self.constrain(environment="")
        self.assertAlmostEqual(self.adjustment.get_value(), 400, delta=0.5)
        self.win.tree_view.collapse_all_rows()
        self.win.tree.rebuild(refresh=False)
        self.settle()
        self.assertGreaterEqual(self.adjustment.get_value(), self.adjustment.get_lower())
        self.assertLessEqual(self.adjustment.get_value(), max(0, self.adjustment.get_upper() - self.adjustment.get_page_size()))

    def test_flat_search_scroll_is_independent_from_browsing_scroll(self):
        from gi.repository import Gdk, Gtk

        selected, anchor = self.scrolled_selection()
        self.constrain(search="sample")
        scroller = self.win.tree_view.get_ancestor(Gtk.ScrolledWindow)
        event = Gdk.Event.new(Gdk.EventType.SCROLL)
        event.direction = Gdk.ScrollDirection.DOWN
        event.set_device(Gdk.Display.get_default().get_default_seat().get_pointer())
        scroller.emit("scroll-event", event)
        self.adjustment.set_value(400)
        self.settle()
        self.assertAlmostEqual(self.adjustment.get_value(), 400, delta=0.5)
        self.constrain(search="")
        self.assertAlmostEqual(self.adjustment.get_value(), anchor, delta=0.5)
        self.assertEqual(self.win.tree.current_item(), selected)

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


@unittest.skipUnless(display_available(), "needs a display")
class StoreEnvironmentPlanUiTests(unittest.TestCase):
    """Actual Settings entry points retain original guards and report Store outcomes."""
    store = True
    setUp = EnvironmentsSettingsTests.setUp
    host = EnvironmentsSettingsTests.host
    run_settings = EnvironmentsSettingsTests.run_settings
    rename = EnvironmentsSettingsTests.rename

    def test_accumulated_renames_keep_original_guard_and_reject_intervening_write(self):
        from gi.repository import Gtk
        from ophion.environments import Environment
        host_id = self.host('web-01').id
        guards = []
        def act(page):
            self.rename(page)
            first = next(c for c in page.host_changes() if c.key[2] == 'web-01')
            guards.append(first.guard)
            old = page.settings.items[0]
            page.apply_edit(old, Environment('Release', old.color, old.badge, True, old.aliases), update_hosts=True)
            second = next(c for c in page.host_changes() if c.key[2] == 'web-01')
            self.assertIs(second.guard, guards[0])
            self.assertEqual(second.old, 'prod')
            self.win.manager.store.update_host(host_id, metadata={'environment': 'Staging', 'notes': 'newer'})
        notifications = self.run_settings(act, Gtk.ResponseType.OK)
        self.assertEqual(self.win.manager.store.get_host(host_id).metadata,
                         {'environment': 'Staging', 'notes': 'newer'})
        self.assertTrue(any('1 stale' in str(n[0]) for n in notifications), notifications)

    def test_cancel_discards_guarded_plan_without_database_writes(self):
        from gi.repository import Gtk
        original = self.win.manager.store.get_host(self.host('web-01').id)
        self.run_settings(self.rename, Gtk.ResponseType.CANCEL)
        self.assertEqual(self.win.manager.store.get_host(original.id), original)

    def test_publication_failure_reports_commit_and_reopen_without_double_counting(self):
        from gi.repository import Gtk
        host_id = self.host('web-01').id
        with mock.patch.object(self.win.manager, 'refresh', side_effect=RuntimeError('synthetic publication')):
            notifications = self.run_settings(self.rename, Gtk.ResponseType.OK)
        self.assertEqual(self.win.manager.store.get_host(host_id).metadata['environment'], 'Live')
        messages = [str(n[0]) for n in notifications]
        self.assertTrue(any('committed' in m and 'could not be refreshed' in m for m in messages), messages)
        self.assertTrue(any('Reopen this inventory' in m for m in messages), messages)
        self.assertFalse(any('1 failed' in m for m in messages), messages)

    def test_bulk_confirmation_does_not_rebase_original_environment_precondition(self):
        from ophion.config import HostEntry
        from ophion.gtkui.controllers import environment_actions
        from ophion.inventory.openssh import iter_hosts
        from types import SimpleNamespace
        for index in range(12):
            self.assertTrue(self.win.manager.add_host('prod', 'web.conf', HostEntry(
                f'b1-{index}', {'hostname': f'b1-{index}.invalid'}, metadata={'environment': 'Production'}))[0])
        hosts = [h for h in iter_hosts(self.win.manager.tree) if h.alias.startswith('b1-')]
        self.assertEqual(len(hosts), 12)
        notifications = []
        owner = SimpleNamespace(win=self.win, notify=lambda *args: notifications.append(args))
        def confirm(_win, _count, _name):
            self.win.manager.store.update_host(hosts[0].id, metadata={'environment': 'Staging'})
            return True
        with mock.patch.object(environment_actions, '_confirm', confirm):
            written = environment_actions.write(owner, hosts, 'Development')
        self.assertEqual(written, 11)
        self.assertEqual(self.win.manager.store.get_host(hosts[0].id).metadata['environment'], 'Staging')
        self.assertTrue(any('1 stale' in str(n[0]) for n in notifications), notifications)

    def test_read_only_feedback_and_terminal_identity_survive_rejection(self):
        from ophion.gtkui.controllers import environment_actions
        from types import SimpleNamespace
        host = self.host('web-01')
        with mock.patch('ophion.gtk_terminal.TerminalTab._spawn'), \
                mock.patch('ophion.gtk_terminal.TerminalTab._spawn_secondary'):
            tab = self.win.terminal_tabs.new_terminal(host, autostart=False)
            terminal = tab._terminal
            notifications = []
            owner = SimpleNamespace(win=self.win, notify=lambda *args: notifications.append(args))
            with mock.patch.object(self.win.creds, 'host_is_read_only', return_value=True):
                self.assertEqual(environment_actions.write(owner, [host], 'Development', confirm=False), 0)
            self.assertIs(self.win.terminal_tabs.current_tab(), tab)
            self.assertIs(tab._terminal, terminal)
            self.assertEqual(self.win.manager.store.get_host(host.id).metadata['environment'], 'prod')
            self.assertTrue(any('1 read-only' in str(n[0]) for n in notifications), notifications)


@unittest.skipUnless(display_available(), "needs a display")
class CombinedEnvironmentBulkTests(unittest.TestCase):
    """B1 completion: real bulk controller/dialog with deterministic persistence hooks."""
    store = True
    setUp = EnvironmentsSettingsTests.setUp
    host = EnvironmentsSettingsTests.host

    def run_bulk(self, *, cancel=False, during_modal=None, after_tags=None):
        from gi.repository import Gtk
        from ophion.gtkui.controllers import environment_actions
        from ophion.gtkui.dialogs.bulk_tag import BulkTagDialog
        selected = [self.host('web-01'), self.host('web-02')]
        notifications, results, captures, events = [], [], [], []
        original_update = environment_actions.persist_tags
        original_apply = environment_actions.write
        original_capture = environment_actions.capture_selection
        def capture(win):
            result = original_capture(win)
            captures.append(result)
            return result
        def run(dialog):
            dialog.tags_entry.set_text('b1-combined')
            dialog.set_environment_check.set_active(True)
            dialog.environment_combo.set_text('Development')
            if during_modal:
                during_modal(selected)
            return Gtk.ResponseType.CANCEL if cancel else Gtk.ResponseType.OK
        def update(*args):
            result = original_update(*args)
            if after_tags:
                after_tags(args[2], result)
            return result
        def write(*args, **kwargs):
            result = original_apply(*args, **kwargs)
            results.append(result)
            return result
        with mock.patch.object(self.win.tree, 'selected_hosts', return_value=selected), \
                mock.patch.object(BulkTagDialog, 'run', run), \
                mock.patch.object(environment_actions, 'persist_tags', update), \
                mock.patch.object(environment_actions, 'capture_selection', capture), \
                mock.patch.object(environment_actions, 'write', write), \
                mock.patch.object(self.win.hosts, 'notify', side_effect=lambda *a: notifications.append(a)), \
                mock.patch.object(self.win.hosts, 'log_event', side_effect=lambda *a: events.append(a)):
            self.win.hosts.bulk_tag_selected()
        return selected, captures, results, notifications, events

    def test_combined_tags_environment_preserve_original_guards_across_refresh(self):
        selected, captures, results, notifications, _ = self.run_bulk()
        self.assertEqual(results, [2])
        self.assertEqual(notifications, [])
        self.assertIsNot(captures[0][0], self.host('web-01'))
        self.assertEqual(captures[0].values[0].guard.expected.value, 'prod')
        for host in selected:
            row = self.win.manager.store.get_host(host.id)
            self.assertEqual(row.metadata['environment'], 'Development')
            self.assertIn('b1-combined', row.options['tags'])
        self.assertIn('prod', self.win.manager.store.get_host(selected[0].id).options['tags'])

    def test_cancel_writes_neither_tags_nor_environment(self):
        before = [self.win.manager.store.get_host(self.host(a).id) for a in ('web-01', 'web-02')]
        _, _, results, notices, events = self.run_bulk(cancel=True)
        self.assertEqual(results, [])
        self.assertEqual(notices, [])
        self.assertEqual(events, [])
        self.assertEqual([self.win.manager.store.get_host(h.id) for h in before], before)

    def test_intervening_environment_after_tag_write_is_stale_with_truthful_partial_result(self):
        target = self.host('web-01').id
        def intervene(host, result):
            if host.id == target:
                self.assertTrue(result[0])
                row = self.win.manager.store.get_host(target)
                self.win.manager.store.update_host(target, metadata={**row.metadata, 'environment': 'Staging'})
        selected, _, results, notices, _ = self.run_bulk(after_tags=intervene)
        self.assertEqual(results, [1])
        self.assertTrue(any('1 written, 1 stale' in str(n[0]) for n in notices), notices)
        row = self.win.manager.store.get_host(target)
        self.assertEqual(row.metadata['environment'], 'Staging')
        self.assertIn('b1-combined', row.options['tags'])
        self.assertEqual(self.win.manager.store.get_host(selected[1].id).metadata['environment'], 'Development')

    def test_intervening_environment_during_modal_is_not_overwritten_by_tag_write(self):
        target = self.host('web-01').id
        def intervene(_selected):
            self.win.manager.store.update_host(target, metadata={'environment': 'Staging', 'notes': 'newer'})
        _, _, results, notices, _ = self.run_bulk(during_modal=intervene)
        row = self.win.manager.store.get_host(target)
        self.assertEqual(row.metadata['environment'], 'Staging')
        self.assertEqual(row.metadata['notes'], 'newer')
        self.assertEqual(results, [1])
        self.assertTrue(any('1 written, 1 stale' in str(n[0]) for n in notices), notices)

    def test_modal_tags_merge_preserves_new_tags_options_and_metadata(self):
        target = self.host('web-01').id
        def intervene(_selected):
            self.win.manager.store.update_host(target, options={'tags': 'concurrent', 'compression': 'yes'},
                metadata={'environment': 'prod', 'notes': 'newer', 'custom': {'keep': True}})
        _, _, results, notices, _ = self.run_bulk(during_modal=intervene)
        row = self.win.manager.store.get_host(target)
        self.assertEqual(row.options, {'tags': 'concurrent,b1-combined', 'compression': 'yes'})
        self.assertEqual(row.metadata, {'environment': 'Development', 'notes': 'newer', 'custom': {'keep': True}})
        self.assertEqual(results, [2])
        self.assertEqual(notices, [])

    def test_deleted_original_during_modal_never_targets_replacement(self):
        from ophion.inventory.store import NewHost
        target = self.host('web-01').id
        replacement = []
        def intervene(_selected):
            row = self.win.manager.store.get_host(target)
            self.win.manager.store.delete_hosts([target])
            replacement.append(self.win.manager.store.add_host(NewHost(
                row.group_id, row.alias, 'replacement.invalid', metadata={'environment': 'Production'})))
        _, _, results, notices, events = self.run_bulk(during_modal=intervene)
        self.assertIsNone(self.win.manager.store.get_host(target))
        row = self.win.manager.store.get_host(replacement[0].id)
        self.assertEqual(row.metadata, {'environment': 'Production'})
        self.assertNotIn('b1-combined', row.options.get('tags', ''))
        self.assertEqual(results, [1])
        self.assertTrue(any('1 missing' in str(n[0]) for n in notices), notices)
        self.assertTrue(events)  # existing tag failure reporting/continuation retained

    def test_existing_environment_reopen_block_is_not_bypassed(self):
        for reason in ('uncertain', 'publication'):
            with self.subTest(reason=reason):
                self.win.manager._environment_reopen_required = reason
                selected, _, results, notices, _ = self.run_bulk()
                self.assertEqual(results, [0])
                self.assertEqual(self.win.manager.store.get_host(selected[0].id).metadata['environment'], 'prod')
                self.assertIn('b1-combined', self.win.manager.store.get_host(selected[0].id).options['tags'])
                self.assertTrue(any('Reopen this inventory' in str(n[0]) for n in notices), notices)
        del self.win.manager._environment_reopen_required

    def test_folder_selection_list_and_combined_workflow_are_unchanged(self):
        sandbox = WindowSandbox(store=False)
        self.addCleanup(sandbox.close)
        self.win = sandbox.window
        selected, captures, results, notices, _ = self.run_bulk()
        self.assertEqual(list(captures[0]), selected)
        self.assertTrue(all(a is b for a, b in zip(captures[0], selected)))
        self.assertEqual(results, [2])
        self.assertEqual(notices, [])
        from ophion.config import ConfigManager
        from ophion.inventory.openssh import iter_hosts
        reopened = ConfigManager(self.win.manager.base_dir)
        hosts = {h.alias: h for h in iter_hosts(reopened.tree)}
        for original in selected:
            self.assertEqual(hosts[original.alias].metadata['environment'], 'Development')
            self.assertIn('b1-combined', hosts[original.alias].option('tags'))
