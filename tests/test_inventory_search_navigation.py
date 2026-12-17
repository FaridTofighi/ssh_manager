"""Search navigation through the real window tree, with synthetic inventories."""
import unittest
from dataclasses import replace
from unittest.mock import patch

from ophion.gtkui.controllers import search_navigation as nav
from tests.gtk_window_fixture import WindowSandbox, display_available


@unittest.skipUnless(display_available(), "GTK display required")
class RevealTests(unittest.TestCase):
    store = True

    def setUp(self):
        sandbox = WindowSandbox(store=self.store)
        self.addCleanup(sandbox.close)
        self.win = sandbox.window
        self.tree = self.win.tree
        self.sidebar = self.win._sidebar
        self.views = self.win.environments.sidebar
        self.controls = self.sidebar.search_controls

    def search(self, query):
        self.sidebar.search_entry.set_text(query)
        self.tree.rebuild()

    def select(self, alias):
        host = self.tree.find_host_by_alias(alias)
        self.tree.select_host(host.parent_group, host.child_group, host.alias)
        return self.tree.current_item()

    def test_reveal_from_other_view_restores_both_searches_and_settings(self):
        self.sidebar.set_filter_text("tag:absent")
        self.search("missing")
        self.views.set_mode("environment")
        self.controls.set_options(True, True)
        self.search("web-01")
        item = self.select("web-01")
        self.assertEqual(item[0], "host")
        with patch.object(self.win.sessions, "open_hosts") as connect:
            self.assertTrue(nav.reveal(self.tree, item))
            self.assertEqual(self.views.mode, "folders")
            self.assertEqual((self.tree.filter_query, self.sidebar.search_text), ("", ""))
            self.assertEqual(self.tree.selected_host().alias, "web-01")
            self.assertFalse(self.controls.exact or self.controls.tree_mode)
            self.assertTrue(nav.can_return(self.tree))
            self.assertTrue(nav.return_to_results(self.tree))
            self.assertFalse(nav.can_return(self.tree))
            self.assertEqual(self.views.mode, "environment")
            self.assertEqual(self.sidebar.search_text, "web-01")
            self.assertTrue(self.controls.exact and self.controls.tree_mode)
            self.assertEqual(self.tree.selected_host().alias, "web-01")
            self.views.set_mode("folders")
            self.assertEqual((self.tree.filter_query, self.sidebar.search_text), ("tag:absent", "missing"))
            self.assertFalse(self.controls.exact or self.controls.tree_mode)
            connect.assert_not_called()

    def test_menu_captures_result_and_preserves_unrelated_expansion(self):
        self.win.tree_view.set_row_expanded("parent", "staging")
        self.search("web")
        self.select("web-01")
        action = next(item.callback for section in self.tree.context_menu_spec() for item in section.items
                      if item.label == "Reveal in _Inventory")
        self.select("web-02")
        action()
        self.assertEqual(self.tree.selected_host().alias, "web-01")
        self.assertIn(("parent", "staging", ""), self.win.tree_view.expanded_keys)
        self.assertTrue(nav.return_to_results(self.tree))
        self.assertEqual(self.tree.selected_host().alias, "web-02")
        self.search("")
        self.assertIsNone(nav.reveal_action(self.tree, self.tree.current_item()))

    def test_manual_view_change_abandons_return_and_restores_folder_query(self):
        self.search("web")
        self.assertTrue(nav.reveal(self.tree, self.select("web-01")))
        self.views.set_mode("tags")
        self.assertFalse(nav.return_to_results(self.tree))
        self.views.set_mode("folders")
        self.assertEqual(self.sidebar.search_text, "web")

    def test_stale_or_moved_result_never_targets_a_reused_alias(self):
        self.search("web")
        item = self.select("web-01")
        host = self.tree.selected_host()
        manager = self.win.manager
        renamed = replace(host, alias="renamed")
        ok, reason = manager.update_host(host.parent_group, host.child_group, host.alias, renamed)
        self.assertTrue(ok, reason)
        replacement_group = host if self.store else self.tree.find_host_by_alias("stage-app")
        ok, reason = manager.add_host(replacement_group.parent_group, replacement_group.child_group,
                                      replace(host, id=""))
        self.assertTrue(ok, reason)
        # Only the Store supplies a stable identity across a rename.
        self.assertEqual(nav.reveal(self.tree, item), self.store)
        if self.store:
            self.assertEqual(self.tree.selected_host().alias, "renamed")
        else:
            self.assertEqual(self.sidebar.search_text, "web")

    def test_operational_result_menu_requires_live_selection_query_and_original_object(self):
        self.search("web")
        self.select("web-01")

        def delete_callback():
            return next(item.callback for section in self.tree.context_menu_spec() for item in section.items
                        if item.destructive)

        with patch.object(self.win.actions, "delete_selected") as delete:
            current = delete_callback()
            current()
            delete.assert_called_once()
            delete.reset_mock()
            self.select("web-02")
            current()
            delete.assert_not_called()

            prior = delete_callback()
            self.tree.rebuild()
            self.assertEqual(self.tree.selected_host().alias, "web-02")
            prior()
            delete.assert_not_called()

            pending = delete_callback()
            self.sidebar.search_entry.set_text("web-02")
            pending()
            delete.assert_not_called()
            self.search("web")
            self.select("web-01")
            before_replace = delete_callback()
            # Simulate a fresh backend snapshot while the menu still has the old row.
            self.win.manager.refresh()
            before_replace()
            delete.assert_not_called()

    def test_result_menu_protects_complete_multiselection(self):
        from ophion.gtkui.constants import TreeColumn

        self.search("web")
        self.select("web-01")
        second = self.tree.find_tree_path(lambda model, it: model.get_value(it, TreeColumn.ALIAS) == "web-02")
        self.win.tree_view.get_selection().select_path(second)
        self.assertEqual(len(self.tree.selected_hosts()), 2)
        with patch.object(self.win.actions, "connect_selected") as connect:
            callback = next(item.callback for section in self.tree.context_menu_spec() for item in section.items
                            if item.label == "_Connect")
            callback()
            connect.assert_called_once()
            connect.reset_mock()
            self.win.tree_view.get_selection().unselect_path(second)
            callback()
            connect.assert_not_called()

    def test_native_keyboard_context_menu_reveals_without_connecting(self):
        from gi.repository import Gdk, Gtk
        from tests.test_local_terminal import pump

        self.win.show()
        view = self.win.tree_view
        self.assertTrue(pump(2, until=view.get_mapped))
        self.search("web")
        self.select("web-01")
        view.grab_focus()
        display = view.get_display()
        found, keys = Gdk.Keymap.get_for_display(display).get_entries_for_keyval(Gdk.KEY_Menu)
        self.assertTrue(found)
        event = Gdk.Event.new(Gdk.EventType.KEY_PRESS)
        event.key.window = self.win.get_window()
        event.key.keyval = Gdk.KEY_Menu
        event.key.hardware_keycode = keys[0].keycode
        event.set_device(display.get_default_seat().get_keyboard())
        Gtk.main_do_event(event)
        menus = Gtk.Menu.get_for_attach_widget(view)
        menu = next(menu for menu in menus if menu.get_mapped())
        action = next(item for item in menu.get_children() if item.get_child()
                      and any(isinstance(label, Gtk.Label) and label.get_text() == "Reveal in Inventory"
                              for label in item.get_child().get_children()))
        with patch.object(self.win.sessions, "open_hosts") as connect:
            menu.activate_item(action, True)
            self.assertTrue(nav.can_return(self.tree))
            self.assertEqual(self.tree.selected_host().alias, "web-01")
            connect.assert_not_called()

    def test_manual_selection_dismisses_return_action(self):
        self.search("web")
        self.assertTrue(nav.reveal(self.tree, self.select("web-01")))
        self.assertTrue(self.controls.return_button.get_visible())
        self.select("web-02")
        self.assertFalse(nav.can_return(self.tree))
        self.assertFalse(self.controls.return_button.get_visible())

    def test_shared_result_disambiguates_same_path_in_personal_inventory(self):
        from ophion.config import ConfigManager
        from ophion.gtkui.controllers.tree_controller import SHARED_PREFIX

        staging = self.win.manager.base_dir.parent / "shared-nav-fixture"
        group_dir = staging / "prod"
        group_dir.mkdir(parents=True)
        (group_dir / "web.conf").write_text("Host web-01\n    HostName shared.invalid\n", encoding="utf-8")
        self.win.inventory.shared_manager = ConfigManager(staging)
        self.tree.rebuild()
        self.search("web-01")
        self.tree.select_host(SHARED_PREFIX + "prod", "web.conf", "web-01")
        item = self.tree.current_item()
        self.assertEqual(item[1]["shared"], "1")
        self.assertTrue(nav.reveal(self.tree, item))
        self.assertEqual(self.tree.current_item()[1]["shared"], "1")
        self.assertEqual(self.tree.selected_host().option("hostname"), "shared.invalid")

    def test_removed_favorite_invalidates_captured_menu_even_when_query_still_matches(self):
        self.select("web-01")
        self.win.favorites.toggle_selected()
        self.views.set_mode("favorites")
        self.search("web")
        item = self.select("web-01")
        action = nav.reveal_action(self.tree, item)
        self.assertTrue(callable(action))
        self.win.favorites.toggle_selected()
        action()
        self.assertEqual(self.views.mode, "favorites")
        self.assertEqual(self.sidebar.search_text, "web")
        self.assertFalse(nav.can_return(self.tree))

    def test_tag_search_reveal_and_return_preserves_tag_scope(self):
        self.views.set_mode("tags")
        self.views.set_tag_filter("web")
        self.search("web")
        item = self.select("web-01")
        self.assertTrue(nav.reveal(self.tree, item))
        self.assertEqual(self.views.mode, "folders")
        self.assertTrue(nav.return_to_results(self.tree))
        self.assertEqual((self.views.mode, self.views.tags), ("tags", ["web"]))
        self.assertEqual(self.tree.selected_host().alias, "web-01")

    def test_deleted_result_keeps_results_open(self):
        self.search("web")
        item = self.select("web-01")
        host = self.tree.selected_host()
        ok, reason = self.win.manager.delete_host(host.parent_group, host.child_group, host.alias)
        self.assertTrue(ok, reason)
        with patch.object(self.win, "_notify_info") as notice:
            self.assertFalse(nav.reveal(self.tree, item))
        notice.assert_called_once()
        self.assertNotIn(host.alias, [found.alias for found in self.tree.host_lookup.values()])
        self.assertFalse(nav.can_return(self.tree))
        self.assertEqual(self.sidebar.search_text, "web")


class FolderRevealTests(RevealTests):
    store = False

    def test_reveal_menu_rejects_folder_delete_and_recreate_at_same_path(self):
        self.search("web")
        item = self.select("web-01")
        host = self.tree.selected_host()
        reveal = nav.reveal_action(self.tree, item)
        manager = self.win.manager
        ok, reason = manager.delete_host(host.parent_group, host.child_group, host.alias)
        self.assertTrue(ok, reason)
        ok, reason = manager.add_host(host.parent_group, host.child_group, replace(host))
        self.assertTrue(ok, reason)
        self.tree.rebuild()
        self.assertIsNot(self.tree.selected_host(), host)
        with patch.object(self.win, "_notify_info") as notice:
            reveal()
        notice.assert_called_once()
        self.assertEqual(self.sidebar.search_text, "web")
        self.assertFalse(nav.can_return(self.tree))
        self.assertIsNone(self.tree.selected_host())
        self.assertTrue(nav.reveal(self.tree, self.select("web-01")))

    def test_folder_rename_during_reveal_remaps_result_and_pre_search_selection(self):
        self.select("web-01")
        self.search("web")
        self.assertTrue(nav.reveal(self.tree, self.select("web-01")))
        host = self.tree.selected_host()
        changed = replace(host, alias="web-renamed")
        ok, reason = self.win.manager.update_host(host.parent_group, host.child_group, host.alias, changed)
        self.assertTrue(ok, reason)
        self.win.favorites.rename_host("prod::web.conf::web-01", "prod::web.conf::web-renamed")
        self.tree.rebuild()
        self.assertEqual(self.tree.selected_host().alias, "web-renamed")
        self.assertTrue(nav.return_to_results(self.tree))
        self.assertEqual(self.sidebar.search_text, "web")
        self.assertEqual(self.tree.selected_host().alias, "web-renamed")
        self.search("")
        self.assertEqual(self.tree.selected_host().alias, "web-renamed")


@unittest.skipUnless(display_available(), "GTK display required")
class ResultScrollTests(unittest.TestCase):
    def test_return_restores_painted_result_anchor_then_clear_restores_browsing(self):
        from tests.test_environments_settings_ui import TreeViewPreservationTests

        fixture = TreeViewPreservationTests()
        self.addCleanup(fixture.doCleanups)
        fixture.open_window(store=True)
        tree = fixture.win.tree
        original, browsing_anchor = fixture.scrolled_selection()
        fixture.constrain(search="sample")
        fixture.select("sample-020")
        selected = tree.current_item()
        fixture.adjustment.set_value(420)
        fixture.settle()
        self.assertAlmostEqual(fixture.adjustment.get_value(), 420, delta=0.5)
        self.assertTrue(nav.reveal(tree, selected))
        fixture.settle()
        self.assertTrue(nav.return_to_results(tree))
        fixture.settle()
        self.assertEqual(tree.current_item(), selected)
        self.assertAlmostEqual(fixture.adjustment.get_value(), 420, delta=0.5)
        fixture.constrain(search="")
        self.assertEqual(tree.current_item(), original)
        self.assertAlmostEqual(fixture.adjustment.get_value(), browsing_anchor, delta=0.5)
