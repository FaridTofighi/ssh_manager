"""Pure Activity Rail projections: no GTK widgets, managers or application objects."""

import copy
import json
import unittest
from dataclasses import replace
from pathlib import Path

from ophion.config import GroupConfig, HostEntry
from ophion.environments import Environment, EnvironmentRegistry, EnvironmentSettings
from ophion.gtkui.constants import GROUP_KINDS, RowKind
from ophion.gtkui.controllers.env_grouping import environment_rows, inventory_key, scope_key, view_key
from ophion.gtkui.controllers.inventory_projection import (
    favorites_rows, host_count, tag_counts, tag_definitions, tag_rows,
)
from ophion.gtkui.controllers.tree_controller import TreeCallbacks, TreeRow, build_tree_rows, filter_host
from ophion.gtkui.favorites import group_key, group_path, host_key
from ophion.gtkui.inventory_views import InventoryView


def sample(store=False, *, query="", terms=None, shared=False):
    hosts = [HostEntry("alpha", {"tags": " Web, DB,WEB,, ", "hostname": "alpha.invalid"},
                       metadata={"environment": "Production", "notes": "synthetic note"},
                       parent_group="fleet", child_group="region/servers", id="uuid-alpha" if store else ""),
             HostEntry("beta", {"tags": "web, Straße,STRASSE,تولید"},
                       parent_group="fleet", child_group="region/servers", id="uuid-beta" if store else ""),
             HostEntry("untagged", parent_group="fleet", child_group="region/servers",
                       id="uuid-untagged" if store else "")]
    tree = {"fleet": {
        "region/servers": GroupConfig("fleet", "region/servers", Path("synthetic/servers"), hosts,
                                       id="uuid-group" if store else "", file_backed=not store),
        "empty": GroupConfig("fleet", "empty", Path("synthetic/empty"), [], file_backed=not store),
    }}
    rows = build_tree_rows([(tree, shared)], query=query, terms=terms,
                           callbacks=TreeCallbacks(read_only=lambda host: host.alias == "beta"))
    registry = EnvironmentRegistry(EnvironmentSettings(items=[Environment("Production", "#CC0000", "PROD")]))
    return environment_rows(rows, registry, TreeRow), hosts


def flat_hosts(rows):
    return [row for top in rows for row in top.walk() if row.kind is RowKind.HOST]


def favorite_key(row):
    if row.kind is RowKind.HOST:
        return host_key(row.host.id or row.key)
    return group_key(group_path(row.parent, row.child))


class InventoryViewTests(unittest.TestCase):
    def test_values_roundtrip_and_unknown_state_falls_back(self):
        self.assertEqual([view.value for view in InventoryView], ["folders", "environment", "favorites", "tags"])
        for view in InventoryView:
            self.assertEqual(json.loads(json.dumps(view)), view.value)
            self.assertIs(InventoryView.coerce(view), view)
            self.assertIs(InventoryView.coerce(str(view)), view)
        for unknown in (None, "other", "environments", {}, []):
            self.assertIs(InventoryView.coerce(unknown), InventoryView.FOLDERS)

    def test_tags_are_virtual_not_mutable_folder_kinds(self):
        self.assertIs(RowKind.coerce("tag"), RowKind.TAG)
        self.assertTrue(RowKind.TAG.is_group)
        self.assertNotIn(RowKind.TAG.value, GROUP_KINDS)


class FavoritesProjectionTests(unittest.TestCase):
    def test_store_and_folder_host_identity_order_and_input_are_preserved(self):
        for store in (False, True):
            with self.subTest(store=store):
                rows, hosts = sample(store)
                before = copy.deepcopy(rows)
                original = flat_hosts(rows)
                keys = [favorite_key(original[1]), favorite_key(original[0])]
                projected = favorites_rows(rows, keys, favorite_key)
                self.assertEqual([row.alias for row in projected], ["beta", "alpha"])
                self.assertEqual(keys, [favorite_key(row) for row in projected])
                self.assertEqual(rows, before)
                for row, old in zip(projected, (original[1], original[0])):
                    self.assertIsNot(row, old)
                    self.assertIs(row.host, old.host)
                    self.assertEqual(row.key, old.key)
                    self.assertEqual((row.read_only, row.env_badge), (old.read_only, old.env_badge))
                    self.assertIsNot(row.children, old.children)
                self.assertIs(projected[1].host, hosts[0])

    def test_nested_folder_and_empty_folder_keep_actual_row_kinds_and_hierarchy(self):
        rows, _ = sample()
        keys = ["group:fleet::region::", "group:fleet::empty::"]
        projected = favorites_rows(rows, keys, favorite_key)
        self.assertEqual([row.kind for row in projected], [RowKind.CHILD_FOLDER, RowKind.CHILD])
        self.assertEqual(projected[0].children[0].child, "region/servers")
        self.assertEqual(len(flat_hosts(projected)), 3)
        self.assertEqual(projected[1].children, [])
        self.assertEqual([row.count for row in projected], [3, 0])

    def test_overlap_keeps_star_order_distinct_scopes_and_unique_host_count(self):
        rows, _ = sample(True)
        keys = ["host:uuid-alpha", "group:fleet::", "group:fleet::region::"]
        projected = favorites_rows(rows, keys, favorite_key)
        self.assertEqual([json.loads(row.env_scope)[1] for row in projected], keys)
        alpha = [row for row in flat_hosts(projected) if row.alias == "alpha"]
        self.assertEqual(len(alpha), 3)
        self.assertEqual(len({view_key(row) for row in alpha}), 3)
        self.assertEqual(len({row.key for row in alpha}), 1)
        self.assertEqual(host_count(projected), 3)

    def test_missing_search_excluded_duplicate_and_shared_favorites(self):
        rows, _ = sample(True, query="alpha")
        shared, _ = sample(True, shared=True)
        keys = ["host:uuid-beta", "missing", "host:uuid-alpha", "host:uuid-alpha"]
        projected = favorites_rows(rows + shared, keys, favorite_key)
        self.assertEqual([row.host.id for row in projected], ["uuid-alpha"])
        self.assertFalse(projected[0].shared)
        self.assertEqual(keys, ["host:uuid-beta", "missing", "host:uuid-alpha", "host:uuid-alpha"])

    def test_replaced_store_host_with_same_display_path_does_not_match_old_uuid(self):
        rows, _ = sample(True)
        old_key = favorite_key(flat_hosts(rows)[0])
        flat_hosts(rows)[0].host = replace(flat_hosts(rows)[0].host, id="replacement-uuid")
        self.assertEqual(favorites_rows(rows, [old_key], favorite_key), [])

    def test_renamed_moved_store_host_uses_same_uuid(self):
        host = HostEntry("new-alias", id="same-uuid", parent_group="new-parent", child_group="new-child")
        row = TreeRow(RowKind.HOST, host.alias, "new-parent", "new-child", host.alias, host)
        projected = favorites_rows([row], ["host:same-uuid"], favorite_key)
        self.assertEqual(projected[0].key, "new-parent::new-child::new-alias")
        self.assertIs(projected[0].host, host)

    def test_store_group_resolver_owns_group_identity_not_display_path(self):
        rows, _ = sample(True)
        key_for = lambda row: "group:stable-group" if row.kind is RowKind.PARENT else favorite_key(row)
        projected = favorites_rows(rows, ["group:stable-group"], key_for)
        self.assertEqual(projected[0].parent, "fleet")
        self.assertEqual(host_count(projected), 3)

    def test_ambiguous_resolved_key_is_rejected_without_guessing(self):
        rows, _ = sample(True)
        self.assertEqual(favorites_rows(rows, ["ambiguous"], lambda row: "ambiguous"), [])

    def test_empty_inputs_do_not_create_virtual_favorites_or_modify_state(self):
        self.assertEqual(favorites_rows([], ["host:missing"], favorite_key), [])
        self.assertEqual(favorites_rows(sample()[0], [], favorite_key), [])


class TagProjectionTests(unittest.TestCase):
    def test_normalization_counts_and_labels_follow_existing_host_tag_search(self):
        rows, hosts = sample()
        counts = tag_counts(rows)
        self.assertEqual(counts, {"db": 1, "strasse": 1, "straße": 1, "web": 2, "تولید": 1})
        definitions = {tag.key: tag for tag in tag_definitions(rows)}
        self.assertEqual(definitions["web"].label, "Web")
        for tag in definitions:
            self.assertEqual(counts[tag], sum(filter_host(host, [("tag", tag)]) for host in hosts))

    def test_grouped_rows_preserve_objects_keys_metadata_decorations_and_permissions(self):
        for store in (False, True):
            with self.subTest(store=store):
                rows, _ = sample(store)
                before = copy.deepcopy(rows)
                originals = {row.key: row for row in flat_hosts(rows)}
                grouped = tag_rows(rows, TreeRow)
                self.assertTrue(all(row.kind is RowKind.TAG and not row.file_backed for row in grouped))
                for row in flat_hosts(grouped):
                    old = originals[row.key]
                    self.assertIs(row.host, old.host)
                    self.assertEqual((row.read_only, row.status, row.env_badge, row.env_color),
                                     (old.read_only, old.status, old.env_badge, old.env_color))
                    self.assertEqual(inventory_key(view_key(row)), (row.kind.value, old.parent, old.child))
                self.assertEqual(rows, before)
                self.assertEqual(host_count(grouped), 2)

    def test_multifilter_is_or_and_only_selected_groups_are_shown(self):
        rows, _ = sample()
        grouped = tag_rows(rows, TreeRow, selected=[" DB ", "STRASSE"])
        self.assertEqual([json.loads(row.env_scope)[1] for row in grouped], ["db", "strasse"])
        self.assertEqual({row.alias for row in flat_hosts(grouped)}, {"alpha", "beta"})
        self.assertEqual(host_count(grouped), 2)

    def test_missing_selection_does_not_silently_expand_to_all_tags(self):
        rows, _ = sample()
        self.assertEqual(tag_rows(rows, TreeRow, selected=["deleted-tag"]), [])

    def test_search_and_advanced_filters_are_not_reimplemented_or_bypassed(self):
        rows, _ = sample(query="alpha", terms=[("tag", "db")])
        self.assertEqual(tag_counts(rows), {"db": 1, "web": 1})
        self.assertEqual({row.alias for row in flat_hosts(tag_rows(rows, TreeRow))}, {"alpha"})

    def test_nested_hierarchy_and_pruned_counts_are_real(self):
        rows, _ = sample()
        grouped = tag_rows(rows, TreeRow, selected=["db"])
        top = grouped[0].children[0]
        self.assertIs(top.kind, RowKind.PARENT)
        self.assertEqual(top.count, 1)
        self.assertEqual(top.children[0].child, "region")
        self.assertEqual(top.children[0].children[0].child, "region/servers")
        self.assertEqual(top.children[0].children[0].count, 1)

    def test_virtual_names_cannot_collide_with_environment_or_folder_scope(self):
        row = TreeRow(RowKind.HOST, "host", "Production", "nested", "host",
                      HostEntry("host", {"tags": 'Production,tag:quoted"name'}))
        grouped = tag_rows([row], TreeRow)
        self.assertEqual(len({view_key(group) for group in grouped}), 2)
        for group in grouped:
            kind, value = json.loads(group.env_scope)
            self.assertEqual(kind, "tag")
            self.assertNotEqual(group.env_scope, scope_key("listed", value))

    def test_shared_store_uuid_is_separate_source_and_read_only(self):
        personal, _ = sample(True)
        shared, _ = sample(True, shared=True)
        self.assertEqual(tag_counts(personal + shared)["web"], 4)
        grouped = tag_rows(personal + shared, TreeRow, selected=["web"])
        self.assertEqual(host_count(grouped), 4)
        self.assertTrue(all(row.read_only for row in flat_hosts(grouped) if row.shared))

    def test_counts_deduplicate_repeated_projection_appearances(self):
        rows, _ = sample(True)
        projected = favorites_rows(rows, ["host:uuid-alpha", "group:fleet::"], favorite_key)
        self.assertEqual(tag_counts(projected), tag_counts(rows))

    def test_folder_count_uses_tuple_identity_not_ambiguous_separator_concatenation(self):
        first = TreeRow(RowKind.HOST, "c", "a::b", "", "c", HostEntry("c"))
        second = TreeRow(RowKind.HOST, "c", "a", "b::", "c", HostEntry("c"))
        self.assertEqual(host_count([first, second]), 2)

    def test_empty_and_untagged_hosts_do_not_invent_a_tag_or_read_metadata_tags(self):
        row = TreeRow(RowKind.HOST, "plain", "fleet", alias="plain",
                      host=HostEntry("plain", {"tags": " ,, "}, {"tags": "not-the-tag-source"}))
        self.assertEqual(tag_counts([row]), {})
        self.assertEqual(tag_rows([row], TreeRow), [])
        self.assertEqual(tag_rows([], TreeRow), [])
