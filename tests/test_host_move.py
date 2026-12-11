"""Move preconditions and routing using temporary inventories; no GTK/network."""
from copy import deepcopy
from pathlib import Path
import shutil
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from ophion.config import ConfigManager, HostEntry
from ophion.credentials import CredentialStore
from ophion.gtkui.controllers import host_move
from ophion.gtkui.destinations import DestinationError, ref_for
from ophion.inventory.backend import has_store
from ophion.inventory.manager import StoreConfigManager
from ophion.inventory.store import InventoryStore
from ophion.secure_store import InMemoryKeyring, SecureStore


def editable(_host):
    return False


@pytest.fixture(params=["store", "folder"])
def manager(request, tmp_path):
    store = InventoryStore(tmp_path / "inventory.db") if request.param == "store" else None
    manager = StoreConfigManager(store) if store else ConfigManager(tmp_path / "inventory")
    assert manager.create_parent_group("Root")[0]
    for child in ("source.conf", "target.conf"):
        assert manager.create_child_group("Root", child)[0]
    for alias in ("alpha", "beta"):
        assert manager.add_host("Root", "source.conf", HostEntry(alias, {"hostname": alias + ".invalid"},
                               metadata={"environment": "Production", "notes": " retained ",
                                         "future": {"items": [None, False, ""]}}))[0]
    yield manager
    if store:
        store.close()


def hosts(manager, child="source.conf"):
    return manager.tree["Root"][child].hosts


def target(manager, child="target.conf", *, create=False):
    return ref_for(manager, "Root", child, create)


def plan(manager, *, bulk=False):
    return host_move.capture(manager, hosts(manager) if bulk else hosts(manager)[:1], editable)


def test_actual_tree_entry_moves_and_preserves_identity_metadata(manager):
    original = deepcopy(hosts(manager)[0])
    captured = plan(manager)
    assert host_move.submit(manager, captured, target(manager), editable)[0]
    moved = hosts(manager, "target.conf")[0]
    assert moved.alias == original.alias
    assert moved.id == original.id
    assert moved.options == original.options
    assert moved.metadata == original.metadata
    assert [host.alias for host in hosts(manager)] == ["beta"]
    if has_store(manager):
        assert original.source_file == Path()
        assert moved.source_file == Path()
    else:
        assert moved.source_file == manager.base_dir / "Root" / "target.conf"


def test_noop_disabled_and_never_calls_backend(manager):
    captured = plan(manager, bulk=True)
    destination = target(manager, "source.conf")
    assert captured.destination_error(destination)
    with patch.object(manager, "move_hosts") as move:
        assert not host_move.submit(manager, captured, destination, editable)[0]
    move.assert_not_called()


def test_missing_capture_never_falls_back_to_tuple(manager):
    captured = plan(manager)
    with patch.object(manager, "move_hosts") as move:
        assert not host_move.submit(manager, captured, None, editable)[0]
    move.assert_not_called()


def test_staged_folder_created_only_by_successful_backend_move(manager):
    captured = plan(manager)
    destination = target(manager, "new/deep.conf", create=True)
    assert "new/deep.conf" not in manager.tree["Root"]
    with patch.object(manager, "move_hosts", wraps=manager.move_hosts) as move:
        assert host_move.submit(manager, captured, destination, editable)[0]
    move.assert_called_once_with([("Root", "source.conf", "alpha")], "Root", "new/deep.conf", create_child=True)
    assert [host.alias for host in hosts(manager, "new/deep.conf")] == ["alpha"]


@pytest.mark.parametrize("change", ["delete", "rename", "replace", "edit", "move"])
def test_stale_source_blocks_entire_bulk_before_destination_creation(manager, change):
    captured = plan(manager, bulk=True)
    destination = target(manager, "new.conf", create=True)
    original = deepcopy(hosts(manager)[0])
    if change in ("delete", "replace"):
        assert manager.delete_host("Root", "source.conf", original.alias)[0]
        if change == "replace":
            original.id = ""
            assert manager.add_host("Root", "source.conf", original)[0]
    elif change == "move":
        assert manager.move_hosts([("Root", "source.conf", original.alias)], "Root", "target.conf")[0]
    else:
        updated = deepcopy(original)
        if change == "rename":
            updated.alias = "renamed"
        else:
            updated.options["hostname"] = "changed.invalid"
        assert manager.update_host("Root", "source.conf", original.alias, updated)[0]
    with patch.object(manager, "move_hosts") as move:
        assert not host_move.submit(manager, captured, destination, editable)[0]
    move.assert_not_called()
    assert "new.conf" not in manager.tree["Root"]
    assert any(host.alias == "beta" for host in hosts(manager))


@pytest.mark.parametrize("change", ["delete", "replace", "rename"])
def test_stale_destination_blocks_without_recreation(manager, change):
    captured = plan(manager)
    destination = target(manager)
    if change == "rename":
        assert manager.rename_child_group("Root", "target.conf", "changed.conf")[0]
    else:
        assert manager.delete_child_group("Root", "target.conf")[0]
        if change == "replace":
            assert manager.create_child_group("Root", "target.conf")[0]
    with patch.object(manager, "move_hosts") as move:
        assert not host_move.submit(manager, captured, destination, editable)[0]
    move.assert_not_called()
    assert len(hosts(manager)) == 2


def test_permission_revoked_after_modal_blocks_move(manager):
    captured = plan(manager)
    with patch.object(manager, "move_hosts") as move:
        assert not host_move.submit(manager, captured, target(manager), lambda _host: True)[0]
    move.assert_not_called()


def test_permission_metadata_rejected_at_capture(manager):
    original = deepcopy(hosts(manager)[0])
    original.metadata["permissions"] = {"can_edit": False}
    assert manager.update_host("Root", "source.conf", original.alias, original)[0]
    with pytest.raises(DestinationError):
        plan(manager)


def test_source_changed_before_capture_is_not_adopted(manager):
    displayed = hosts(manager)[0]
    changed = deepcopy(displayed)
    changed.options["hostname"] = "replacement.invalid"
    assert manager.update_host("Root", "source.conf", displayed.alias, changed)[0]
    with pytest.raises(DestinationError):
        host_move.capture(manager, [displayed], editable)


def test_alias_conflict_uses_existing_backend_rejection(manager):
    assert manager.add_host("Root", "target.conf", HostEntry("alpha", {"hostname": "other.invalid"}))[0]
    captured = plan(manager)
    assert not host_move.submit(manager, captured, target(manager), editable)[0]
    assert len(hosts(manager)) == 2
    assert hosts(manager, "target.conf")[0].option("hostname") == "other.invalid"


def test_source_provenance_rejects_different_manager(manager):
    captured, destination = plan(manager), target(manager)
    other = StoreConfigManager(manager.store) if has_store(manager) else ConfigManager(manager.base_dir)
    with patch.object(other, "move_hosts") as move:
        assert not host_move.submit(other, captured, destination, editable)[0]
    move.assert_not_called()


def test_duplicate_visual_occurrences_move_once(manager):
    displayed = hosts(manager)[0]
    captured = host_move.capture(manager, [displayed, displayed], editable)
    assert len(captured.sources) == 1
    assert host_move.submit(manager, captured, target(manager), editable)[0]


def test_conflicting_visual_occurrences_are_not_silently_deduplicated(manager):
    displayed = hosts(manager)[0]
    stale = deepcopy(displayed)
    stale.options["hostname"] = "stale.invalid"
    with pytest.raises(DestinationError):
        host_move.capture(manager, [displayed, stale], editable)


def make_actions(manager, destination, *, during_picker=lambda: None, cancel=False):
    creds = SimpleNamespace(host_is_read_only=editable,
                            credential_key=lambda host: host.id or "::".join(host_move._key(host)),
                            rebind_credential=Mock(return_value=True))
    win = SimpleNamespace(manager=manager, creds=creds, favorites=SimpleNamespace(rename_host=Mock()),
                          colors=SimpleNamespace(move_host=Mock()),
                          tree=SimpleNamespace(rebuild=Mock(), select_host=Mock()), sessions=object())
    actions = SimpleNamespace(win=win, log_event=Mock())

    def pick(_title, **kwargs):
        actions.context = kwargs["operation_context"]
        during_picker()
        actions._picked_destination = destination
        return None if cancel else destination.legacy

    actions.pick_group = pick
    return actions


def test_cancel_does_not_mutate_or_create(manager):
    actions = make_actions(manager, target(manager, "new.conf", create=True), cancel=True)
    with patch.object(manager, "move_hosts") as move:
        host_move.run(actions, hosts(manager)[:1], bulk=False)
    move.assert_not_called()
    assert "new.conf" not in manager.tree["Root"]
    actions.win.tree.rebuild.assert_not_called()
    actions.win.creds.rebind_credential.assert_not_called()


def test_owner_closing_during_picker_never_submits(manager):
    actions = make_actions(manager, target(manager))
    original_pick = actions.pick_group

    def close_then_pick(*args, **kwargs):
        actions.win.closing = True
        return original_pick(*args, **kwargs)

    actions.pick_group = close_then_pick
    with patch.object(manager, "move_hosts") as move:
        host_move.run(actions, hosts(manager)[:1], bulk=False)
    move.assert_not_called()
    actions.win.tree.rebuild.assert_not_called()


def test_context_actual_selection_locations_and_retained_sessions(manager):
    chosen = hosts(manager)[:1]
    actions = make_actions(manager, target(manager))
    sessions = actions.win.sessions
    host_move.run(actions, chosen, bulk=False)
    assert actions.context.fields == (("Selected Host", "alpha"), ("Current location", "Root/source.conf"))
    assert actions.win.sessions is sessions
    actions.win.tree.select_host.assert_called_once_with("Root", "target.conf", "alpha")
    actions.win.colors.move_host.assert_called_once_with(
        ("Root", "source.conf", "alpha"), ("Root", "target.conf", "alpha"))
    if has_store(manager):
        actions.win.creds.rebind_credential.assert_not_called()
        actions.win.favorites.rename_host.assert_not_called()
    else:
        actions.win.creds.rebind_credential.assert_called_once_with(
            "Root::source.conf::alpha", "Root::target.conf::alpha")
        actions.win.favorites.rename_host.assert_called_once_with(
            "Root::source.conf::alpha", "Root::target.conf::alpha")


def test_bulk_noop_rows_have_no_color_favorite_or_binding_updates(manager):
    assert manager.add_host("Root", "target.conf", HostEntry("already", {"hostname": "already.invalid"}))[0]
    chosen = [hosts(manager)[0], hosts(manager, "target.conf")[0]]
    actions = make_actions(manager, target(manager))
    host_move.run(actions, chosen, bulk=True)
    actions.win.colors.move_host.assert_called_once_with(
        ("Root", "source.conf", "alpha"), ("Root", "target.conf", "alpha"))
    assert sorted(host.alias for host in hosts(manager, "target.conf")) == ["alpha", "already"]
    actions.win.tree.select_host.assert_not_called()
    if has_store(manager):
        actions.win.creds.rebind_credential.assert_not_called()
        actions.win.favorites.rename_host.assert_not_called()
    else:
        actions.win.creds.rebind_credential.assert_called_once_with(
            "Root::source.conf::alpha", "Root::target.conf::alpha")
        actions.win.favorites.rename_host.assert_called_once_with(
            "Root::source.conf::alpha", "Root::target.conf::alpha")


def test_revalidation_after_picker_prevents_old_alias_retarget(manager):
    chosen = hosts(manager)[:1]

    def replace():
        assert manager.delete_host("Root", "source.conf", "alpha")[0]
        assert manager.add_host("Root", "source.conf", HostEntry("alpha", {"hostname": "other.invalid"}))[0]

    actions = make_actions(manager, target(manager), during_picker=replace)
    with patch.object(manager, "move_hosts") as move:
        host_move.run(actions, chosen, bulk=False)
    move.assert_not_called()
    assert actions.log_event.call_args.args[1] is False
    actions.win.colors.move_host.assert_not_called()


def test_backend_failure_does_not_publish_metadata_success(manager):
    actions = make_actions(manager, target(manager))
    with patch.object(manager, "move_hosts", return_value=(False, "Synthetic write failure")):
        host_move.run(actions, hosts(manager)[:1], bulk=False)
    actions.log_event.assert_called_once_with("Synthetic write failure", False)
    actions.win.creds.rebind_credential.assert_not_called()
    actions.win.favorites.rename_host.assert_not_called()
    actions.win.colors.move_host.assert_not_called()


def test_private_binding_and_password_survive_move(manager, tmp_path):
    store = CredentialStore(SecureStore(InMemoryKeyring()), path=tmp_path / "credentials.json")
    actions = make_actions(manager, target(manager))
    original = hosts(manager)[0]
    old_key = actions.win.creds.credential_key(original)
    credential = store.create_private(old_key, "tester", "synthetic-only")
    actions.win.creds.rebind_credential.side_effect = lambda old, new: store.rebind_host(old, new)
    host_move.run(actions, [original], bulk=False)
    new_key = original.id or "Root::target.conf::alpha"
    assert store.binding_for_host(new_key) == credential.id
    assert store.private_for_host(new_key).id == credential.id
    if new_key != old_key:
        assert store.binding_for_host(old_key) is None
    assert store.get_password(credential.id) == "synthetic-only"


def test_failed_binding_rekey_reports_committed_move(tmp_path):
    manager = ConfigManager(tmp_path / "inventory")
    assert manager.create_parent_group("Root")[0]
    for child in ("source.conf", "target.conf"):
        assert manager.create_child_group("Root", child)[0]
    assert manager.add_host("Root", "source.conf", HostEntry("alpha"))[0]
    actions = make_actions(manager, target(manager))
    actions.win.creds.rebind_credential.return_value = False
    host_move.run(actions, hosts(manager), bulk=False)
    assert hosts(manager) == []
    assert hosts(manager, "target.conf")[0].alias == "alpha"
    assert actions.log_event.call_args.args[1] is False
    assert "Hosts moved" in actions.log_event.call_args.args[0]
    actions.win.favorites.rename_host.assert_called_once()
    actions.win.tree.rebuild.assert_called_once_with(refresh=True)


def test_closed_store_rejects_without_mutation(tmp_path):
    store = InventoryStore(tmp_path / "inventory.db")
    manager = StoreConfigManager(store)
    assert manager.create_parent_group("Root")[0]
    for child in ("source.conf", "target.conf"):
        assert manager.create_child_group("Root", child)[0]
    assert manager.add_host("Root", "source.conf", HostEntry("alpha"))[0]
    captured, destination = plan(manager), target(manager)
    store.close()
    with patch.object(manager, "move_hosts") as move:
        assert not host_move.submit(manager, captured, destination, editable)[0]
    move.assert_not_called()


def test_store_staged_move_retains_backend_transaction_rollback(tmp_path):
    store = InventoryStore(tmp_path / "inventory.db")
    try:
        manager = StoreConfigManager(store)
        assert manager.create_parent_group("Root")[0]
        for child in ("source.conf", "other.conf"):
            assert manager.create_child_group("Root", child)[0]
            assert manager.add_host("Root", child, HostEntry("alpha"))[0]
        chosen = [hosts(manager)[0], hosts(manager, "other.conf")[0]]
        captured = host_move.capture(manager, chosen, editable)
        destination = target(manager, "staged.conf", create=True)
        assert not host_move.submit(manager, captured, destination, editable)[0]
        assert manager.group_id("Root", "staged.conf") is None
        assert hosts(manager)[0].id == chosen[0].id
        assert hosts(manager, "other.conf")[0].id == chosen[1].id
    finally:
        store.close()


def test_folder_removed_base_not_recreated(tmp_path):
    manager = ConfigManager(tmp_path / "inventory")
    assert manager.create_parent_group("Root")[0]
    for child in ("source.conf", "target.conf"):
        assert manager.create_child_group("Root", child)[0]
    assert manager.add_host("Root", "source.conf", HostEntry("alpha"))[0]
    captured, destination = plan(manager), target(manager)
    shutil.rmtree(manager.base_dir)
    assert not host_move.submit(manager, captured, destination, editable)[0]
    assert not manager.base_dir.exists()
