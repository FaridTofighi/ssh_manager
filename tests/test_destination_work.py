"""Fresh destination snapshots reuse ancestry without weakening authority checks."""

from dataclasses import replace
from unittest.mock import patch

import pytest

from ophion.config import ConfigManager, HostEntry
from ophion.gtkui.destinations import DestinationError, capture_destination, ref_for, snapshot, validate_destination
from ophion.inventory.manager import StoreConfigManager
from ophion.inventory.store import GroupRow, InventoryStore


@pytest.fixture
def manager(tmp_path):
    store = InventoryStore(tmp_path / "synthetic.db")
    owner = StoreConfigManager(store)
    assert owner.create_parent_group("Synthetic")[0]
    assert owner.create_child_group("Synthetic", "Region/Servers")[0]
    assert owner.create_child_group("Synthetic", "Region/Other")[0]
    yield owner
    store.close()


def test_unordered_ancestry_preserves_paths_ids_counts_and_source(manager):
    assert manager.add_host("Synthetic", "Region/Servers", HostEntry("one"))[0]
    rows = manager.store.list_groups()
    expected = snapshot(manager)
    with patch.object(manager.store, "list_groups", return_value=list(reversed(rows))) as read:
        actual = snapshot(manager)
    read.assert_called_once_with()
    assert actual.nodes == expected.nodes
    assert [node.path for node in actual.nodes] == [
        "Synthetic", "Synthetic/Region", "Synthetic/Region/Other", "Synthetic/Region/Servers"]
    assert [node.host_count for node in actual.nodes] == [0, 0, 0, 1]
    assert all(node.id == node.group_id for node in actual.nodes)
    assert actual.source.manager is manager
    assert actual.source.store is manager.store
    assert actual.source.connection is manager.store.conn
    assert actual.source.base_path == manager.base_dir


@pytest.mark.parametrize("corruption", ["self-cycle", "cycle", "orphan", "later-cycle", "later-orphan"])
@pytest.mark.parametrize("reverse", [False, True])
def test_all_branches_reject_cycles_and_orphans(manager, corruption, reverse):
    rows = manager.store.list_groups()
    root = next(row for row in rows if row.parent_id is None)
    region = next(row for row in rows if row.name == "Region")
    other = next(row for row in rows if row.name == "Other")
    if corruption == "self-cycle":
        changed = replace(root, parent_id=root.id)
    elif corruption == "cycle":
        changed = replace(root, parent_id=region.id)
    elif corruption == "orphan":
        changed = replace(region, parent_id="missing-synthetic-id")
    elif corruption == "later-cycle":
        changed = replace(other, parent_id=other.id)
    else:
        changed = replace(other, parent_id="missing-synthetic-id")
    rows = [changed if row.id == changed.id else row for row in rows]
    if reverse:
        rows.reverse()
    with patch.object(manager.store, "list_groups", return_value=rows):
        with pytest.raises(DestinationError, match="hierarchy is unavailable"):
            snapshot(manager)


@pytest.mark.parametrize("change", ["rename", "move", "delete", "replace"])
def test_each_snapshot_observes_mutations_and_old_destination_is_rejected(manager, change):
    before = snapshot(manager)
    selected = before.find("Synthetic", "Region/Servers")
    reference = capture_destination(manager, ref_for(manager, "Synthetic", "Region/Servers"))
    assert validate_destination(manager, reference) is None
    if change == "rename":
        manager.store.rename_group(selected.id, "Renamed")
        expected = "Synthetic/Region/Renamed"
    elif change == "move":
        manager.store.move_group(selected.id, before.find("Synthetic", "").id)
        expected = "Synthetic/Servers"
    else:
        manager.store.delete_group(selected.id)
        expected = None
        if change == "replace":
            replacement = manager.store.create_group(before.find("Synthetic", "Region").id, "Servers")
    with patch.object(manager.store, "list_groups", wraps=manager.store.list_groups) as read:
        after = snapshot(manager)
    read.assert_called_once_with()
    assert before.node(selected.id).path == "Synthetic/Region/Servers"
    if expected is not None:
        assert after.node(selected.id).path == expected
        assert after.find("Synthetic", "Region/Servers") is None
    else:
        assert after.node(selected.id) is None
        if change == "replace":
            assert after.find("Synthetic", "Region/Servers").id == replacement.id != selected.id
            assert after.find("Synthetic", "Region/Servers").host_count == 0
        else:
            assert after.find("Synthetic", "Region/Servers") is None
    assert validate_destination(manager, reference)
    with pytest.raises(DestinationError):
        capture_destination(manager, reference)


def test_fresh_snapshot_observes_ancestor_rename_and_read_only(manager):
    before = snapshot(manager)
    root = before.find("Synthetic", "")
    manager.store.rename_group(root.id, "Renamed")
    manager.store.read_only = True
    after = snapshot(manager)
    assert all(node.parent == "Renamed" for node in after.nodes)
    assert {node.id for node in after.nodes} == {node.id for node in before.nodes}
    assert all(not node.selectable and not node.can_create for node in after.nodes)
    assert all(node.reason == "This inventory is read-only." for node in after.nodes)
    assert all(node.parent == "Synthetic" for node in before.nodes)


def test_folder_snapshot_keeps_structural_and_file_semantics_and_is_fresh(tmp_path):
    manager = ConfigManager(tmp_path / "synthetic-conf")
    assert manager.create_parent_group("Synthetic")[0]
    assert manager.create_child_group("Synthetic", "Region/servers.conf")[0]
    assert manager.add_host("Synthetic", "Region/servers.conf", HostEntry("one"))[0]
    before = snapshot(manager)
    assert [node.path for node in before.nodes] == [
        "Synthetic", "Synthetic/Region", "Synthetic/Region/servers.conf"]
    assert [node.host_count for node in before.nodes] == [0, 0, 1]
    assert [(node.selectable, node.can_create) for node in before.nodes] == [
        (False, True), (False, True), (True, False)]
    assert manager.rename_child_group("Synthetic", "Region/servers.conf", "Region/renamed.conf")[0]
    with patch.object(manager, "refresh", side_effect=AssertionError("unexpected filesystem refresh")):
        after = snapshot(manager)
    assert after.find("Synthetic", "Region/servers.conf") is None
    assert after.find("Synthetic", "Region/renamed.conf").host_count == 1
    assert before.find("Synthetic", "Region/servers.conf") is not None
    assert after.source.manager is manager
    assert after.source.store is None and after.source.connection is None


def test_shared_ancestors_are_resolved_once_even_when_children_precede_parents(manager):
    class ObservedRow:
        def __init__(self, row):
            self.id, self.name = row.id, row.name
            self.row = row
            self.parent_reads = 0

        @property
        def parent_id(self):
            self.parent_reads += 1
            return self.row.parent_id

    rows = [ObservedRow(GroupRow(str(index), str(index - 1) if index else None, f"level-{index}"))
            for index in range(40)]
    with patch.object(manager.store, "list_groups", return_value=list(reversed(rows))):
        model = snapshot(manager)
    assert len(model.nodes) == len(rows)
    assert model.node("39").path == "/".join(f"level-{index}" for index in range(40))
    # At most three edge checks while resolving a row, plus its output parent ID.
    # Rewalking an ancestor for each descendant violates this operation budget.
    assert all(row.parent_reads <= 4 for row in rows)
