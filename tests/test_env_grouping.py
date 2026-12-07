"""Environment grouping preserves inventory identities and isolates view state."""
import copy
import unittest
from pathlib import Path
from unittest import mock

from ophion.config import GroupConfig, HostEntry
from ophion.environments import Environment, EnvironmentRegistry, EnvironmentSettings
from ophion.gtkui.constants import RowKind
from ophion.gtkui.controllers.env_grouping import environment_rows, inventory_key, remap_view_key, view_key
from ophion.gtkui.controllers.tree_controller import TreeCallbacks, TreeRow, build_tree_rows
from tests.gtk_window_fixture import display_available
from tests.test_gtkui_tree import labels


def sample(values=("prod", "Staging", "", "Custom")):
    hosts = [HostEntry(f"host-{i}", {"hostname": f"host-{i}.invalid"}, parent_group="billing",
                       child_group="nested/servers.conf", metadata={"environment": value})
             for i, value in enumerate(values)]
    return {"billing": {"nested/servers.conf": GroupConfig("billing", "nested/servers.conf",
                                                           Path("billing/nested/servers.conf"), hosts),
                        "empty.conf": GroupConfig("billing", "empty.conf", Path("billing/empty.conf"), [])}}


def registry():
    return EnvironmentRegistry(EnvironmentSettings(items=[
        Environment("Production", "#CC0000", "PROD", True, ("prod",)),
        Environment("Staging", "#AA8800", "STG"), Environment("Unused")]))


def grouped(values=("prod", "Staging", "", "Custom"), **kwargs):
    return environment_rows(build_tree_rows([(sample(values), False)]), registry(), TreeRow, grouped=True, **kwargs)


def hosts(rows):
    return [row for top in rows for row in top.walk() if row.kind is RowKind.HOST]


class GroupingTests(unittest.TestCase):
    def test_folders_mode_preserves_existing_output_and_input(self):
        rows = build_tree_rows([(sample(), False)], callbacks=TreeCallbacks(color=lambda *args: "#123456"))
        original = copy.deepcopy(rows)
        decorated = environment_rows(rows, registry(), TreeRow)
        self.assertEqual(labels(decorated), labels(original))
        self.assertEqual(rows, original)
        for old, new in zip(hosts(rows), hosts(decorated)):
            self.assertIs(old.host, new.host)
            self.assertEqual((old.key, old.color), (new.key, new.color))
        self.assertEqual((hosts(decorated)[0].env_name, hosts(decorated)[0].env_badge), ("Production", "PROD"))
        self.assertEqual(hosts(decorated)[0].env_color, "#CC0000")
        self.assertEqual(hosts(decorated)[3].env_badge, "")

    def test_order_counts_and_hierarchy_pruning(self):
        rows = grouped()
        self.assertEqual([r.text for r in rows], ["Production", "Staging", "Unused", "No environment", "Custom"])
        self.assertEqual([r.count for r in rows], [1, 1, 0, 1, 1])
        self.assertFalse(rows[2].children)
        for top in (rows[0], rows[1], rows[3], rows[4]):
            self.assertEqual([r.text for r in top.walk()], [top.text, "billing", "nested", "servers.conf", hosts([top])[0].text])
            self.assertTrue(all(r.count == 1 for r in top.walk() if r.kind is not RowKind.HOST))

    def test_empty_defined_environments_hide_only_during_filtering(self):
        self.assertIn("Unused", [r.text for r in grouped()])
        self.assertNotIn("Unused", [r.text for r in grouped(filtered=True)])
        self.assertEqual(environment_rows([], registry(), TreeRow, grouped=True, filtered=True), [])
        self.assertEqual([r.text for r in environment_rows([], registry(), TreeRow, grouped=True)],
                         ["Production", "Staging", "Unused"])

    def test_unknown_values_keep_text_and_other_threshold_is_strict(self):
        values = ("z", "é", "custom", " فارسی ", "ProductionX")
        rows = grouped(values)
        self.assertEqual({r.text for r in rows[3:]}, set(values))
        rows = grouped((*values, "sixth"))
        self.assertEqual(rows[-1].text, "Other")
        self.assertEqual(rows[-1].count, 6)
        self.assertEqual([r.host.metadata["environment"] for r in hosts(rows)], list((*values, "sixth")))
        self.assertTrue(all(not r.env_badge and not r.env_color for r in hosts(rows)))

    def test_alias_case_and_whitespace_resolve_without_rewriting(self):
        rows = grouped((" PROD ", "production", "Production"))
        self.assertEqual(rows[0].count, 3)
        self.assertEqual([r.host.metadata["environment"] for r in hosts(rows)], [" PROD ", "production", "Production"])

    def test_search_and_filter_are_not_reimplemented(self):
        callbacks = TreeCallbacks(environment=lambda value: registry().resolve(value).name.casefold() if registry().resolve(value) else "")
        rows = build_tree_rows([(sample(), False)], query="host-0", terms=[("environment", "production")], callbacks=callbacks)
        result = environment_rows(rows, registry(), TreeRow, grouped=True, filtered=True)
        self.assertEqual([r.text for r in result], ["Production"])
        self.assertEqual([r.alias for r in hosts(result)], ["host-0"])

    def test_shared_and_readonly_flags_survive_partition(self):
        rows = build_tree_rows([(sample(("prod",)), True)], callbacks=TreeCallbacks(read_only=lambda h: True))
        result = environment_rows(rows, registry(), TreeRow, grouped=True)
        row = hosts(result)[0]
        self.assertTrue(row.shared); self.assertTrue(row.read_only)
        self.assertTrue(row.parent.startswith("[Shared] "))
        self.assertIs(row.host, hosts(rows)[0].host)

    def test_empty_registry_still_partitions_none_and_unlisted(self):
        result = environment_rows(build_tree_rows([(sample(), False)]), EnvironmentRegistry(EnvironmentSettings(items=[])),
                                  TreeRow, grouped=True)
        self.assertEqual(result[0].text, "No environment")
        self.assertEqual(sum(r.count for r in result), 4)
        self.assertTrue(all(not r.env_badge for r in hosts(result)))

    def test_duplicate_folder_keys_are_namespaced_only_for_view(self):
        rows = grouped()
        first, second = rows[0].children[0], rows[1].children[0]
        self.assertEqual(first.key, second.key)
        self.assertNotEqual(view_key(first), view_key(second))
        self.assertEqual(inventory_key(view_key(first)), ("parent", "billing", ""))
        self.assertEqual(inventory_key(view_key(first)), inventory_key(view_key(second)))
        self.assertNotEqual(view_key(rows[0]), view_key(rows[1]))

    def test_scope_does_not_collide_with_display_names(self):
        reg = EnvironmentRegistry(EnvironmentSettings(items=[Environment("No environment"), Environment("Other")]))
        rows = environment_rows(build_tree_rows([(sample(("", "No environment", "Other")), False)]), reg, TreeRow, grouped=True)
        self.assertEqual(len({view_key(r) for r in rows}), 3)

    def test_remap_keeps_environment_namespace_and_real_folder_semantics(self):
        row = grouped()[0].children[0].children[0].children[0]
        key = view_key(row)
        moved = remap_view_key(key, "billing", "accounts", "nested", "moved")
        self.assertEqual(inventory_key(moved), ("child", "accounts", "moved/servers.conf"))
        self.assertEqual(remap_view_key(key, "unrelated", "x"), key)
        root = view_key(grouped()[0])
        self.assertEqual(remap_view_key(root, "", "accounts"), root)
        self.assertEqual(remap_view_key(("parent", "billing", ""), "billing", "accounts"), ("parent", "accounts", ""))

    def test_raw_legacy_folder_key_is_unchanged(self):
        key = ("parent", "\0environment:invalid", "")
        self.assertEqual(inventory_key(key), key)
        self.assertEqual(remap_view_key(key, "other", "new"), key)
        self.assertEqual(remap_view_key(key, key[1], "new"), ("parent", "new", ""))

    def test_environment_menu_has_no_folder_mutation_or_favorite(self):
        from ophion.gtkui.controllers.context_menus import environment_menu, group_menu
        calls = []
        menu = environment_menu(lambda: calls.append("expand"), lambda: calls.append("collapse"), lambda: calls.append("edit"))
        items = menu[0].items
        self.assertEqual(len(items), 3)
        for item in items:
            self.assertFalse(item.destructive); item.callback()
        self.assertEqual(calls, ["expand", "collapse", "edit"])
        self.assertEqual(group_menu(object(), RowKind.ENVIRONMENT), [])


@unittest.skipUnless(display_available(), "GTK display required")
class GroupingViewTests(unittest.TestCase):
    def setUp(self):
        from ophion.gtkui.views.session_tree import SessionTreeView
        self.view = SessionTreeView()
        self.addCleanup(self.view.destroy)
        self.rows = grouped()
        self.view.populate(self.rows)

    def test_repeated_folder_expand_and_lookup_do_not_collide(self):
        first, second = self.rows[:2]
        keys = {view_key(first), view_key(first.children[0]), view_key(second)}
        self.view.expanded_keys = keys
        self.view.populate(self.rows)
        a = self.view._find_path(*view_key(first.children[0]))
        b = self.view._find_path(*view_key(second.children[0]))
        self.assertNotEqual(a.to_string(), b.to_string())
        self.assertTrue(self.view.row_expanded(a)); self.assertFalse(self.view.row_expanded(b))
        self.assertEqual(self.view.expanded_keys, keys)

    def test_legacy_host_lookup_and_visible_selection_survive_rebuild(self):
        row = hosts(self.rows)[0]
        self.view.expand_all_rows()
        path = self.view._find_path("host", row.parent, row.child, row.alias)
        self.assertIsNotNone(path)
        self.view.get_selection().select_path(path)
        self.view.populate(self.rows)
        path = self.view._find_path("host", row.parent, row.child, row.alias)
        self.assertTrue(self.view.is_row_visible(path))
        self.view.get_selection().select_path(path)
        self.assertTrue(self.view.get_selection().path_is_selected(path))

    def test_temporary_reveal_and_clearing_preserve_user_expansion(self):
        from ophion.gtkui.controllers.tree import search_reveal_keys_resolved
        first = self.rows[0]
        self.view.expanded_keys = {view_key(first)}
        before = set(self.view.expanded_keys)
        temporary = search_reveal_keys_resolved(self.rows, "host-0", [])
        self.assertIn(view_key(first), temporary)
        self.assertIn(view_key(first.children[0]), temporary)
        self.assertNotIn(view_key(self.rows[1]), temporary)
        self.view.populate(self.rows, temporary=temporary)
        self.assertEqual(self.view.expanded_keys, before)
        self.view.populate(self.rows)
        self.assertFalse(self.view.row_expanded(self.view._find_path(*view_key(first.children[0]))))

    def test_folder_remap_preserves_scopes(self):
        self.view.expand_all_rows()
        previous = set(self.view.expanded_keys)
        self.view.remap_keys("billing", "accounts")
        self.assertEqual(self.view.expanded_keys, {remap_view_key(k, "billing", "accounts") for k in previous})

    def test_virtual_nodes_are_not_actionable_inventory_targets(self):
        from tests.gtk_window_fixture import WindowSandbox
        sandbox = WindowSandbox(store=True)
        self.addCleanup(sandbox.close)
        win = sandbox.window
        win.tree_view.populate(self.rows)
        win.tree_view.set_cursor(self.view._find_path(*view_key(self.rows[0])))
        self.assertEqual(win.tree.selected_hosts(), [])
        self.assertIsNone(win.favorites.key_for(RowKind.ENVIRONMENT, ""))
        with mock.patch.object(win.manager, "delete_host") as delete_host, mock.patch.object(win.manager, "delete_parent_group") as delete_group:
            win.hosts.delete_current_item()
            delete_host.assert_not_called(); delete_group.assert_not_called()
        self.assertEqual(len(win.tree.context_menu_spec()[0].items), 3)

    def test_actual_controller_restores_the_same_repeated_folder_without_expansion(self):
        from tests.gtk_window_fixture import WindowSandbox
        sandbox = WindowSandbox(store=True)
        self.addCleanup(sandbox.close)
        win = sandbox.window
        win.tree_view.populate(self.rows)
        win.tree_view.expand_all_rows()
        wanted = view_key(self.rows[1].children[0])
        win.tree_view.set_cursor(win.tree_view._find_path(*wanted))
        selected = win.tree.current_item()
        self.assertEqual(selected[1]["parent"], "billing")
        self.assertEqual(selected[1]["view_parent"], wanted[1])
        win.tree_view.populate(self.rows)
        win.tree.restore_selection(*selected)
        self.assertEqual(win.tree.current_item(), selected)
        win.tree_view.collapse_all_rows()
        win.tree_view.get_selection().unselect_all()
        win.tree.restore_selection(*selected)
        self.assertEqual(win.tree.current_item(), ("", {}))
        self.assertEqual(win.tree_view.expanded_keys, set())
