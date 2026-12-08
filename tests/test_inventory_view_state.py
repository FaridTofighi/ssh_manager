"""Pure state/identity regressions; no GTK imports, widgets or display."""
from dataclasses import replace

from ophion.config import HostEntry
from ophion.gtkui.inventory_view_state import (
    InventoryViewState, host_identity, matches_selection, remap_folder_host, remap_state, unique_hosts, view_states,
)
from ophion.gtkui.constants import RowKind
from ophion.gtkui.controllers.env_grouping import remap_favorite_view_key, remap_view_key, scope_key, view_key
from ophion.gtkui.controllers.tree_controller import TreeRow


def host(alias="node", identity="original"):
    return HostEntry(alias, parent_group="group", child_group="child", id=identity)


def test_four_views_start_collapsed_and_unselected():
    states = view_states("folders")
    assert list(states) == ["folders", "environment", "favorites", "tags"]
    assert all(not state.expanded and not state.selection and state.anchor == 0 for state in states.values())


def test_legacy_filter_initializes_only_last_persisted_mode():
    states = view_states("environment", "user:operator")
    assert states["environment"].filter_query == "user:operator"
    assert all(not states[name].filter_query for name in ("folders", "favorites", "tags"))


def test_invalid_or_transient_persisted_mode_falls_back_to_folders():
    for mode in ("favorites", "tags", "unknown"):
        states = view_states(mode, "proto:ssh")
        assert states["folders"].filter_query == "proto:ssh"
        assert states["favorites"].filter_query == states["tags"].filter_query == ""


def test_view_query_filter_expansion_scroll_do_not_leak():
    states = view_states("folders")
    folders = states["folders"]
    folders.query, folders.filter_query, folders.anchor = "production", "user:ops", 420
    folders.expanded.add(("parent", "group", ""))
    for name in ("environment", "favorites", "tags"):
        assert states[name] == InventoryViewState()


def test_snapshot_detaches_selection_and_expansion_collections():
    original = InventoryViewState(expanded={("parent", "group", "")},
                                  selection=[("host", {"host_id": "original", "alias": "node"})])
    saved = original.snapshot()
    original.expanded.clear()
    original.selection[0][1]["host_id"] = "replacement"
    assert saved.expanded == {("parent", "group", "")}
    assert saved.selection[0][1]["host_id"] == "original"


def test_snapshot_preserves_temporary_search_history_separately():
    state = InventoryViewState(filtered=True, anchor=0, filter_scroll=720,
                               filter_selection=("host", {"host_id": "original"}))
    snapshot = state.snapshot()
    state.filter_selection[1]["host_id"] = "replacement"
    assert snapshot.filtered and snapshot.anchor == 0 and snapshot.filter_scroll == 720
    assert snapshot.filter_selection == ("host", {"host_id": "original"})


def test_store_selection_survives_rename_move_without_retargeting():
    data = {"host_id": "original", "parent": "group", "child": "child", "alias": "node"}
    assert matches_selection(data, replace(host(), alias="renamed", parent_group="moved"))
    assert not matches_selection(data, host(identity="replacement"))


def test_shared_and_owned_inventory_identities_are_distinct():
    original = host()
    assert host_identity(original) != host_identity(original, shared=True)
    assert not matches_selection({"host_id": "original"}, original, shared=True)
    assert matches_selection({"host_id": "original", "shared": "1"}, original, shared=True)


def test_legacy_folder_selection_uses_original_path():
    original = host(identity="")
    data = {"parent": "group", "child": "child", "alias": "node"}
    assert matches_selection(data, original)
    assert not matches_selection(data, replace(original, alias="other"))
    assert not matches_selection(data, replace(original, child_group="other"))


def test_duplicate_tag_occurrences_are_one_selected_target():
    original = host()
    assert unique_hosts([(original, False), (replace(original), False)]) == [original]


def test_selection_dedup_preserves_order_and_shared_source():
    first, second = host(), host("second", "second-id")
    assert unique_hosts([(second, False), (first, False), (second, False), (first, True)]) == [second, first, first]


def test_folder_dedup_keeps_different_paths():
    first = host(identity="")
    other = replace(first, child_group="other")
    assert unique_hosts([(first, False), (other, False), (first, False)]) == [first, other]


def test_inactive_view_remap_preserves_identity_and_query():
    selection = ("host", {"parent": "old", "child": "child", "alias": "node", "host_id": "original",
                          "view_parent": "scoped-old"})
    state = InventoryViewState(query="ops", expanded={("parent", "old", "")},
                               selection=[selection], filter_selection=selection, filter_scroll=60)

    def move(key):
        kind, parent, child = key
        return kind, {"old": "new", "scoped-old": "scoped-new"}.get(parent, parent), child

    remap_state(state, move)
    assert state.expanded == {("parent", "new", "")}
    assert state.selection[0][1]["parent"] == "new"
    assert state.selection[0][1]["view_parent"] == "scoped-new"
    assert state.selection[0][1]["host_id"] == "original"
    assert state.filter_selection == state.selection[0]
    assert state.query == "ops" and state.filter_scroll == 60


def test_folder_favorite_root_rename_updates_scoped_expansion():
    old = TreeRow(RowKind.CHILD, "child", parent="old", child="child",
                  env_scope=scope_key("favorite", "group:old::"))
    new = replace(old, parent="new", env_scope=scope_key("favorite", "group:new::"))
    assert remap_view_key(view_key(old), "old", "new") == view_key(new)
    state = InventoryViewState(expanded={view_key(old)})
    remap_state(state, lambda key: remap_view_key(key, "old", "new"))
    assert state.expanded == {view_key(new)}


def test_folder_favorite_child_rename_updates_only_matching_scope():
    old = TreeRow(RowKind.CHILD, "old", parent="group", child="old",
                  env_scope=scope_key("favorite", "group:group::old::"))
    new = replace(old, child="new", env_scope=scope_key("favorite", "group:group::new::"))
    assert remap_view_key(view_key(old), "group", "group", "old", "new") == view_key(new)
    ancestor = replace(old, env_scope=scope_key("favorite", "group:group::"))
    assert remap_view_key(view_key(ancestor), "group", "group", "old", "new") == view_key(
        replace(ancestor, child="new"))


def test_store_uuid_favorite_scope_is_not_rewritten_by_group_move():
    old = TreeRow(RowKind.CHILD, "child", parent="old", child="child",
                  env_scope=scope_key("favorite", "group:uuid"))
    assert remap_view_key(view_key(old), "old", "new") == view_key(replace(old, parent="new"))


def test_group_rename_does_not_rename_same_label_virtual_tag():
    row = TreeRow(RowKind.TAG, "old", parent="old", env_scope=scope_key("tag", "old"))
    assert remap_view_key(view_key(row), "old", "new") == view_key(row)


def test_folder_host_rename_move_preserves_favorite_selection_scope():
    old_path, new_path = "old::child::node", "new::other::renamed"
    row = TreeRow(RowKind.HOST, "node", parent="old", child="child", alias="node",
                  env_scope=scope_key("favorite", "host:" + old_path))
    data = {"parent": "old", "child": "child", "alias": "node", "view_parent": view_key(row)[1]}
    state = InventoryViewState(selection=[("host", data)], filter_selection=("host", data))
    remap_folder_host(state, old_path, new_path,
                      lambda key: remap_favorite_view_key(key, "host:" + old_path, "host:" + new_path))
    target = replace(row, parent="new", child="other", alias="renamed",
                     env_scope=scope_key("favorite", "host:" + new_path))
    selected = state.selection[0][1]
    assert (selected["parent"], selected["child"], selected["alias"]) == ("new", "other", "renamed")
    assert selected["view_parent"] == view_key(target)[1]
    assert state.filter_selection == state.selection[0]


def test_folder_host_rename_does_not_remap_uuid_shared_or_other_host():
    items = [("host", {"parent": "old", "child": "child", "alias": "node", "host_id": "uuid"}),
             ("host", {"parent": "old", "child": "child", "alias": "node", "shared": "1"}),
             ("host", {"parent": "old", "child": "child", "alias": "different"})]
    state = InventoryViewState(selection=items)
    remap_folder_host(state, "old::child::node", "new::other::renamed", lambda key: key)
    assert state.selection == items


def test_sequential_folder_moves_retain_all_selected_targets():
    state = InventoryViewState(selection=[("host", {"parent": "old", "child": "child", "alias": alias})
                                           for alias in ("first", "second")])
    for alias in ("first", "second"):
        remap_folder_host(state, f"old::child::{alias}", f"new::other::{alias}", lambda key: key)
    assert [(data["parent"], data["child"], data["alias"]) for _kind, data in state.selection] == [
        ("new", "other", "first"), ("new", "other", "second")]
