"""Synthetic destination hierarchy and submission authority; no GTK or network."""
from contextlib import closing
from dataclasses import FrozenInstanceError
from pathlib import Path
import shutil
from unittest.mock import patch

import pytest

from ophion.config import ConfigManager, GroupConfig, HostEntry
from ophion.gtkui.destinations import (
    DestinationError, capture_destination, filter_nodes, ref_for, select_destination,
    snapshot, stage_child, validate_destination,
)
from ophion.inventory.manager import StoreConfigManager
from ophion.inventory.store import InventoryStore


@pytest.fixture
def store(tmp_path):
    value = InventoryStore(tmp_path / "inventory.db")
    yield value
    value.close()


@pytest.fixture
def db(store):
    manager = StoreConfigManager(store)
    assert manager.create_parent_group("Personal")[0]
    assert manager.create_child_group("Personal", "Region/Servers")[0]
    return manager


@pytest.fixture
def folder(tmp_path):
    manager = ConfigManager(tmp_path / "conf.d")
    assert manager.create_parent_group("Personal")[0]
    assert manager.create_child_group("Personal", "Region/servers.conf")[0]
    return manager


def node(model, child="", parent="Personal"):
    found = model.find(parent, child)
    assert found is not None
    return found


def test_store_real_hierarchy_and_root_eligibility(db):
    model = snapshot(db)
    root, region, servers = model.nodes
    assert [item.label for item in model.nodes] == ["Personal", "Region", "Servers"]
    assert root.parent_id is None
    assert region.parent_id == root.id
    assert servers.parent_id == region.id
    assert all(item.selectable and item.can_create for item in model.nodes)
    assert all(item.id == item.group_id for item in model.nodes)
    assert select_destination(model, root.id).legacy == ("Personal", "", False)


def test_folder_structural_nodes_and_file_capabilities(folder):
    model = snapshot(folder)
    root, region, servers = model.nodes
    assert [item.label for item in model.nodes] == ["Personal", "Region", "servers.conf"]
    assert not root.selectable and root.can_create
    assert not region.selectable and region.can_create
    assert servers.selectable and not servers.can_create
    assert servers.parent_id == region.id
    with pytest.raises(DestinationError):
        select_destination(model, region.id)
    with pytest.raises(DestinationError):
        stage_child(model, servers.id, "child")


def test_search_keeps_ancestors_and_no_replacement_selection(db):
    assert db.create_child_group("Personal", "Other")[0]
    model = snapshot(db)
    assert [item.label for item in filter_nodes(model, "SERVERS")] == ["Personal", "Region", "Servers"]
    assert filter_nodes(model, "absent") == ()
    assert filter_nodes(model, "") is model.nodes
    assert [item.label for item in filter_nodes(model, "Personal/Region")] == ["Personal", "Region", "Servers"]


def test_snapshot_indexes_are_immutable_and_nodes_are_shared(db):
    model = snapshot(db)
    chosen = model.nodes[0]
    assert model.node(chosen.id) is chosen
    assert model.find(chosen.parent, chosen.child) is chosen
    with pytest.raises(TypeError):
        model._by_id["replacement"] = chosen
    with pytest.raises(FrozenInstanceError):
        chosen.label = "Changed"


@pytest.mark.parametrize("backend", ["db", "folder"])
def test_selection_and_staging_do_not_access_backend(request, backend):
    manager = request.getfixturevalue(backend)
    model = snapshot(manager)
    with patch.object(manager, "refresh", side_effect=AssertionError("refresh")), \
            patch.object(Path, "stat", side_effect=AssertionError("stat")), \
            patch.object(manager, "create_child_group", side_effect=AssertionError("write")):
        existing = next(item for item in model.nodes if item.selectable)
        assert select_destination(model, existing.id).create_child is False
        staged = stage_child(model, node(model).id, "New")
        assert staged.create_child
        assert filter_nodes(model, "Region")


def test_store_snapshot_uses_live_uuid_topology_without_tree_refresh(db):
    original = db.group_id("Personal", "Region/Servers")
    db.store.rename_group(original, "Renamed")
    with patch.object(db, "refresh", side_effect=AssertionError("refresh")):
        model = snapshot(db)
    assert model.find("Personal", "Region/Servers") is None
    assert node(model, "Region/Renamed").id == original


@pytest.mark.parametrize("change", ["rename", "delete", "replace", "move"])
def test_store_saved_ref_rejects_stale_uuid_or_path(db, change):
    ref = ref_for(db, "Personal", "Region/Servers")
    identity = node(ref.snapshot, ref.child).id
    if change == "rename":
        db.store.rename_group(identity, "Renamed")
    elif change == "move":
        db.store.move_group(identity, db.group_id("Personal"))
    else:
        holder = db.store.get_group(identity).parent_id
        db.store.delete_group(identity)
        if change == "replace":
            db.store.create_group(holder, "Servers")
    assert validate_destination(db, ref)


def test_store_context_ref_rejects_stale_cached_child_uuid(db):
    old = db.group_id("Personal", "Region/Servers")
    holder = db.store.get_group(old).parent_id
    db.store.delete_group(old)
    replacement = db.store.create_group(holder, "Servers")
    assert replacement.id != old
    with pytest.raises(DestinationError):
        ref_for(db, "Personal", "Region/Servers")


def test_store_context_ref_rejects_renamed_root(db):
    db.store.rename_group(db.group_id("Personal"), "Renamed")
    with pytest.raises(DestinationError):
        ref_for(db, "Personal", "")


def test_store_source_manager_and_store_replacement_rejected(db, tmp_path):
    ref = ref_for(db, "Personal", "Region/Servers")
    other_manager = StoreConfigManager(db.store)
    assert validate_destination(other_manager, ref)
    with closing(InventoryStore(tmp_path / "replacement.db")) as other:
        original = db.store
        db.store = other
        assert validate_destination(db, ref)
        db.store = original
    assert validate_destination(db, ref) is None


def test_store_connection_replacement_rejected(db, tmp_path):
    ref = ref_for(db, "Personal", "Region/Servers")
    with closing(InventoryStore(tmp_path / "replacement.db")) as other:
        with patch.object(db.store, "_conn", other.conn):
            assert validate_destination(db, ref)


def test_readonly_and_shared_never_selectable(db):
    assert db.create_parent_group("[Shared] Team")[0]
    model = snapshot(db)
    shared = node(model, parent="[Shared] Team")
    assert not shared.selectable and not shared.can_create and shared.reason
    ref = ref_for(db, "Personal", "")
    db.store.read_only = True
    assert validate_destination(db, ref)
    assert all(not item.selectable and not item.can_create for item in snapshot(db).nodes)


def test_single_file_folder_is_readonly(tmp_path):
    path = tmp_path / "config"
    path.write_text("", encoding="utf-8")
    manager = ConfigManager(path)
    assert all(not item.selectable and not item.can_create for item in snapshot(manager).nodes)


def test_empty_inventory_has_no_artificial_root(store, tmp_path):
    assert snapshot(StoreConfigManager(store)).nodes == ()
    assert snapshot(ConfigManager(tmp_path / "empty")).nodes == ()


@pytest.mark.parametrize("name", ["/absolute", "relative/", "x//y", "", "../escape", "x/../escape", "x /space"])
def test_folder_invalid_staging_does_not_write(folder, name):
    model = snapshot(folder)
    before = tuple(folder.base_dir.rglob("*"))
    with pytest.raises(DestinationError):
        stage_child(model, node(model).id, name)
    assert tuple(folder.base_dir.rglob("*")) == before


def test_stage_folder_suffix_nested_and_existing_file_collision(folder):
    model = snapshot(folder)
    ref = stage_child(model, node(model, "Region").id, "new/team.CONF")
    assert ref.legacy == ("Personal", "Region/new/team.CONF", True)
    assert not (folder.base_dir / "Personal/Region/new").exists()
    with pytest.raises(DestinationError):
        stage_child(model, node(model).id, "Region/servers.conf/child")
    with pytest.raises(DestinationError):
        stage_child(model, node(model, "Region").id, "servers")


def test_store_stage_backend_casefold_and_unicode_normalization(db):
    model = snapshot(db)
    with pytest.raises(DestinationError):
        stage_child(model, node(model).id, "region")
    staged = stage_child(model, node(model, "Region").id, " Cafe\u0301 / New group ")
    assert staged.child == "Region/Café/New group"
    assert not db.store.find_group(("Personal", "Region", "Café"))


def test_store_existing_dot_group_names_remain_legal(db):
    model = snapshot(db)
    assert stage_child(model, node(model).id, ".").child == "."


def test_staged_store_target_collision_after_acceptance(db):
    model = snapshot(db)
    ref = capture_destination(db, stage_child(model, node(model, "Region").id, "New"))
    assert db.create_child_group("Personal", "Region/new")[0]
    assert validate_destination(db, ref)


def test_staged_store_anchor_rename_rejected(db):
    model = snapshot(db)
    ref = capture_destination(db, stage_child(model, node(model, "Region").id, "New"))
    db.store.rename_group(ref.anchor_id, "Changed")
    assert validate_destination(db, ref)


def test_staged_store_intermediate_replacement_rejected(db):
    model = snapshot(db)
    ref = capture_destination(db, stage_child(model, node(model).id, "Region/New"))
    region = db.group_id("Personal", "Region")
    db.store.delete_group(region)
    db.store.create_group(db.group_id("Personal"), "Region")
    assert validate_destination(db, ref)


@pytest.mark.parametrize("change", ["delete", "replace", "edit", "directory"])
def test_folder_changed_destination_rejected_without_refresh(folder, change):
    ref = ref_for(folder, "Personal", "Region/servers.conf")
    path = folder.tree["Personal"][ref.child].path
    if change == "edit":
        path.write_text("Host external\n    HostName example.test\n", encoding="utf-8")
    else:
        path.rename(path.with_name("saved.conf"))
        if change == "replace":
            path.write_text("", encoding="utf-8")
        elif change == "directory":
            path.mkdir()
    with patch.object(folder, "refresh", side_effect=AssertionError("refresh stale source")):
        assert validate_destination(folder, ref)


def test_folder_missing_base_never_recreated(folder):
    ref = ref_for(folder, "Personal", "Region/servers.conf")
    shutil.rmtree(folder.base_dir)
    assert validate_destination(folder, ref)
    assert not folder.base_dir.exists()


def test_folder_valid_submission_refreshes_once_and_discards_cached_ghost(folder):
    ref = ref_for(folder, "Personal", "Region/servers.conf")
    folder.tree["Personal"][ref.child].hosts.append(HostEntry("ghost"))
    with patch.object(folder, "refresh", wraps=folder.refresh) as refreshed:
        assert validate_destination(folder, ref) is None
        assert refreshed.call_count == 1
    assert folder.tree["Personal"][ref.child].hosts == []


def test_folder_base_or_manager_replacement_rejected(folder, tmp_path):
    ref = ref_for(folder, "Personal", "Region/servers.conf")
    assert validate_destination(ConfigManager(folder.base_dir), ref)
    folder.base_dir = tmp_path / "elsewhere"
    assert validate_destination(folder, ref)
    assert not folder.base_dir.exists()


def test_staged_folder_existing_intermediate_replacement_rejected(folder):
    model = snapshot(folder)
    ref = capture_destination(folder, stage_child(model, node(model).id, "Region/New"))
    holder = folder.base_dir / "Personal/Region"
    holder.rename(holder.with_name("old"))
    holder.mkdir()
    assert validate_destination(folder, ref)


def test_staged_folder_new_intermediate_or_collision_rejected(folder):
    model = snapshot(folder)
    ref = capture_destination(folder, stage_child(model, node(model).id, "future/new"))
    (folder.base_dir / "Personal/future").mkdir()
    assert validate_destination(folder, ref)
    direct = capture_destination(folder, stage_child(snapshot(folder), node(snapshot(folder)).id, "new"))
    (folder.base_dir / "Personal/new.conf").write_text("", encoding="utf-8")
    assert validate_destination(folder, direct)


def test_folder_root_file_group_is_selectable_but_cannot_stage_wrong_parent(tmp_path):
    base = tmp_path / "configset"
    base.mkdir()
    (base / "root.conf").write_text("", encoding="utf-8")
    manager = ConfigManager(base)
    model = snapshot(manager)
    assert not node(model, parent="configset").can_create
    ref = ref_for(manager, "configset", "root.conf")
    assert validate_destination(manager, ref) is None


def test_direct_counts_never_load_hosts_or_secrets(db):
    assert db.add_host("Personal", "Region/Servers", HostEntry("synthetic"))[0]
    with patch.object(db.store, "list_hosts", side_effect=AssertionError("host read")):
        model = snapshot(db)
    assert node(model, "Region/Servers").host_count == 1
    assert node(model, "Region").host_count == 0


def test_large_hierarchy_lookup_search_and_staging_are_metadata_only(tmp_path):
    manager = ConfigManager(tmp_path / "large")
    manager.tree = {"Personal": {f"region/{index}.conf": GroupConfig(
        "Personal", f"region/{index}.conf", manager.base_dir / f"Personal/region/{index}.conf", [])
        for index in range(5000)}}
    model = snapshot(manager)
    assert len(model.nodes) == 5002
    assert all(model.node(item.id) is item for item in model.nodes)
    assert [item.label for item in filter_nodes(model, "region/4999")] == ["Personal", "region", "4999.conf"]


def test_closed_store_snapshot_capture_and_validation_fail_safely(db):
    ref = ref_for(db, "Personal", "Region/Servers")
    db.store.close()
    with pytest.raises(DestinationError):
        snapshot(db)
    with pytest.raises(DestinationError):
        ref_for(db, "Personal", "Region/Servers")
    with pytest.raises(DestinationError):
        capture_destination(db, ref)
    assert validate_destination(db, ref)


def test_folder_capture_and_validation_never_persist_staged_child(folder):
    model = snapshot(folder)
    ref = stage_child(model, node(model, "Region").id, "New")
    with patch.object(folder, "create_child_group", side_effect=AssertionError("create")), \
            patch.object(folder, "add_host", side_effect=AssertionError("save")):
        captured = capture_destination(folder, ref)
        assert validate_destination(folder, captured) is None
    assert not (folder.base_dir / "Personal/Region/New.conf").exists()


@pytest.mark.parametrize("relative,expected", [
    ("REGION/new", "Region/new"),
    ("region/SERVERS/new", "Region/Servers/new"),
    ("region/Future/new", "Region/Future/new"),
])
def test_store_stage_reuses_existing_holder_spelling_and_uuid(db, relative, expected):
    model = snapshot(db)
    with patch.object(db.store, "find_group", side_effect=AssertionError("selection IO")):
        staged = stage_child(model, node(model).id, relative)
    assert staged.child == expected
    captured = capture_destination(db, staged)
    assert validate_destination(db, captured) is None
    existing = db.group_id("Personal", "Region")
    assert db.create_child_group(staged.parent, staged.child)[0]
    saved = ref_for(db, staged.parent, staged.child)
    assert saved.child == expected
    assert db.group_id("Personal", "Region") == existing
