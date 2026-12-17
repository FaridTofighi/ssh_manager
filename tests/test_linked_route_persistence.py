"""Linked-route persistence and portable import boundaries, without GTK or SSH."""
import copy

import pytest

from ophion import native_format as F
from ophion.config import ConfigManager, HostEntry
from ophion.exporters.native import build_export
from ophion.importers import native as N
from ophion.inventory import route_save
from ophion.inventory.linked_routes import FIELD, GUARD, RouteError, RouteGraph, with_links
from ophion.inventory.manager import StoreConfigManager
from ophion.inventory.openssh import commit_openssh_import, iter_hosts, plan_openssh_import, write_export
from ophion.inventory.store import InventoryStore, NewHost, ValidationError
from tests.test_native_commit import FakeCredentialStore


@pytest.fixture
def store(tmp_path):
    with_store = InventoryStore(tmp_path / "inventory.db")
    yield with_store
    with_store.close()


def inventory(store):
    group = store.create_group(None, "network")
    hop = store.add_host(NewHost(group.id, "jump", "jump.invalid", user="ops"))
    leaf = store.add_host(NewHost(group.id, "destination", "destination.invalid",
                                 metadata={"tags": ["lab"], "owner": "operator"}))
    return StoreConfigManager(store), hop, leaf


def edit(manager, identity, links):
    host = next(host for host in iter_hosts(manager.tree) if host.id == identity)
    snapshot = route_save.capture(manager, host.parent_group, host.child_group, host)
    draft = with_links(host, links)
    return route_save.save(manager, snapshot, draft)


def imported(store, document, *, excluded=()):
    manager = StoreConfigManager(store)
    parsed = N.read_native(F.dump_document(document))
    plan = N.plan_native(parsed, N.NativeImportOptions(), excluded, N.ExistingInventory.from_store(store))
    job = N.apply_mapping(plan, {}, {})
    return N.commit_native(job, manager, FakeCredentialStore())


def test_edit_reopen_unlink_and_legacy_guard(store):
    manager, hop, leaf = inventory(store)
    assert edit(manager, leaf.id, [hop.id])[0]
    with pytest.raises(ValidationError):
        store.update_host(leaf.id, options={})
    with pytest.raises(ValidationError):
        store.update_host(leaf.id, options={}, metadata={})
    reopened = InventoryStore(store.path)
    try:
        row = reopened.get_host(leaf.id)
        assert row.metadata == {**leaf.metadata, FIELD: [hop.id]}
        assert row.options == {"proxycommand": GUARD}
        assert reopened.schema_version == 2
    finally:
        reopened.close()
    assert edit(manager, leaf.id, [])[0]
    assert store.get_host(leaf.id).metadata == leaf.metadata
    assert store.get_host(leaf.id).options == {}


def test_checked_create_and_rejection_rollback(store):
    manager, hop, leaf = inventory(store)
    target = route_save.capture(manager, "network", "")
    draft = with_links(HostEntry("new", {"hostname": "new.invalid"}), [hop.id])
    assert route_save.save(manager, target, draft)[0]
    assert store.get_host(draft.id).metadata == {FIELD: [hop.id]}
    assert not edit(manager, hop.id, [draft.id])[0]
    assert store.get_host(hop.id) == hop
    bad = with_links(HostEntry("missing"), ["a" * 32])
    assert not route_save.save(manager, target, bad)[0]
    assert not bad.id and len(store.list_hosts()) == 3


def test_stale_source_and_group_identity_leave_original_unchanged(store):
    manager, hop, leaf = inventory(store)
    host = next(host for host in iter_hosts(manager.tree) if host.id == leaf.id)
    original = route_save.capture(manager, "network", "", host)
    changed = store.update_host(leaf.id, user="updated")
    assert not route_save.save(manager, original, with_links(host, [hop.id]))[0]
    assert store.get_host(leaf.id) == changed
    with pytest.raises(RouteError):
        route_save.capture(manager, "network", "", host)
    target = route_save.capture(manager, "network", "")
    store.rename_group(target.group_id, "moved")
    store.create_group(None, "network")
    assert not route_save.save(manager, target, with_links(HostEntry("draft"), [hop.id]))[0]


def test_only_ssh_destinations_may_be_linked(store):
    manager, hop, leaf = inventory(store)
    group = store.find_group(["network"])
    for protocol in ["sftp", "ftp", "rdp"]:
        with pytest.raises(ValidationError):
            store.add_host(NewHost(group.id, "invalid-type", "node.invalid", protocol=protocol,
                                   options={"proxycommand": GUARD}, metadata={FIELD: [hop.id]}))
    assert len(store.list_hosts()) == 2


def test_native_remaps_file_references_in_order_and_excludes_database_ids(store, tmp_path):
    manager, hop, leaf = inventory(store)
    second = store.add_host(NewHost(hop.group_id, "second", "second.invalid"))
    assert edit(manager, leaf.id, [second.id, hop.id])[0]
    document, _ = build_export(store)
    assert document["version"] == 2
    plain = F.dump_document(document)
    assert all(row.id.encode() not in plain for row in [leaf, hop, second])
    target = InventoryStore(tmp_path / "target.db")
    try:
        result = imported(target, document)
        assert result.status == N.ImportStatus.SUCCESS, result.message
        by_name = {r.alias: r for r in target.list_hosts()}
        assert by_name["destination"].metadata[FIELD] == [by_name["second"].id, by_name["jump"].id]
        assert by_name["destination"].options == {"proxycommand": GUARD}
    finally:
        target.close()


def test_partial_export_stays_blocked_even_in_source_inventory(store):
    manager, hop, leaf = inventory(store)
    assert edit(manager, leaf.id, [hop.id])[0]
    doc, report = build_export(store, scope="hosts", host_ids=[leaf.id])
    assert report.warnings
    # Re-import into a different group while the original hop still exists.
    doc["groups"][0]["name"] = "partial"
    result = imported(store, doc)
    assert result.status == N.ImportStatus.SUCCESS, result.message
    assert result.warnings
    group = store.find_group(["partial"])
    row = store.find_host(group.id, leaf.alias)
    assert row.metadata[FIELD] != [hop.id]
    assert store.get_host(row.metadata[FIELD][0]) is None
    manager.refresh()
    hosts = list(iter_hosts(manager.tree))
    with pytest.raises(RouteError):
        RouteGraph(hosts).resolve(next(h for h in hosts if h.id == row.id))


def test_import_rejects_raw_or_ambiguous_identity_and_missing_guard(store):
    manager, hop, leaf = inventory(store)
    assert edit(manager, leaf.id, [hop.id])[0]
    original, _ = build_export(store)
    for fault in ["raw", "duplicate", "no-guard", "old-version"]:
        doc = copy.deepcopy(original)
        group = doc["groups"][0]
        node = next(h for h in group["hosts"] if h["alias"] == leaf.alias)
        if fault == "raw":
            node["metadata"][FIELD] = [hop.id]
        elif fault == "duplicate":
            group["hosts"].append(copy.deepcopy(next(h for h in group["hosts"] if h["alias"] == hop.alias)))
        elif fault == "no-guard":
            node.pop("options")
        else:
            doc["version"] = 1
        with pytest.raises(F.NativeFormatError):
            N.read_native(F.dump_document(doc))


def test_native_cyclic_import_rolled_back(store, tmp_path):
    manager, hop, leaf = inventory(store)
    assert edit(manager, leaf.id, [hop.id])[0]
    doc, _ = build_export(store)
    node = next(h for h in doc["groups"][0]["hosts"] if h["alias"] == leaf.alias)
    node["metadata"]["proxy_jump_refs"] = [node["ref"]]
    target = InventoryStore(tmp_path / "target.db")
    try:
        assert imported(target, doc).status == N.ImportStatus.FAILED
        assert target.list_groups() == [] and target.list_hosts() == []
    finally:
        target.close()


def test_openssh_export_and_folder_route_writes_rejected(store, tmp_path):
    manager, hop, leaf = inventory(store)
    assert edit(manager, leaf.id, [hop.id])[0]
    path = tmp_path / "export.conf"
    path.write_text("keep")
    with pytest.raises(ValueError, match="native|Ophion"):
        write_export(manager.tree, path)
    assert path.read_text() == "keep"
    base = tmp_path / "folders"
    (base / "group").mkdir(parents=True)
    config = base / "group" / "sample.conf"
    original = "Host sample\n    HostName sample.invalid\n"
    config.write_text(original)
    folders = ConfigManager(base)
    sample = next(iter_hosts(folders.tree))
    assert not sample.id
    ok, _ = folders.update_host("group", "sample.conf", "sample", with_links(sample, [hop.id]))
    assert not ok and config.read_text() == original
    config.write_text(original + f"# meta proxy_jump_ids={hop.id}\n")
    plan = plan_openssh_import([config])
    assert not plan.hosts and plan.skipped == 1
    assert commit_openssh_import(plan, manager).added == 0


def test_checked_save_rejects_inaccessible_hop_and_read_only_host(store):
    manager, hop, leaf = inventory(store)
    store.update_host(hop.id, metadata={"permissions": {"can_view": False}})
    ok, reason = edit(manager, leaf.id, [hop.id])
    assert not ok and "permission" in reason
    assert store.get_host(leaf.id) == leaf
    store.update_host(leaf.id, metadata={"permissions": {"can_edit": False}})
    manager.refresh()
    host = next(host for host in iter_hosts(manager.tree) if host.id == leaf.id)
    with pytest.raises(RouteError, match="permission"):
        route_save.capture(manager, "network", "", host)


def test_checked_save_rejects_incompatible_change_to_transitive_dependency(store):
    manager, hop, leaf = inventory(store)
    upstream = store.add_host(NewHost(hop.group_id, "upstream", "upstream.invalid"))
    assert edit(manager, hop.id, [upstream.id])[0]
    assert edit(manager, leaf.id, [hop.id])[0]
    host = next(h for h in iter_hosts(manager.tree) if h.id == upstream.id)
    snapshot = route_save.capture(manager, "network", "", host)
    changed = copy.deepcopy(host)
    changed.protocol = "ftp"
    ok, _ = route_save.save(manager, snapshot, changed)
    assert not ok and store.get_host(upstream.id) == upstream


def test_checked_save_never_commits_partial_state_into_outer_transaction(store):
    manager, hop, leaf = inventory(store)
    with store.transaction():
        assert not edit(manager, leaf.id, [hop.id])[0]
    assert store.get_host(leaf.id) == leaf


def test_changed_nested_jump_between_dialog_and_save_rejects_entire_draft(store):
    manager, hop, leaf = inventory(store)
    upstream = store.add_host(NewHost(hop.group_id, "upstream", "upstream.invalid"))
    assert edit(manager, hop.id, [upstream.id])[0]
    host = next(h for h in iter_hosts(manager.tree) if h.id == leaf.id)
    original = route_save.capture(manager, "network", "", host)
    store.update_host(upstream.id, hostname="changed.invalid")
    ok, message = route_save.save(manager, original, with_links(host, [hop.id]))
    assert not ok and "changed" in message
    assert store.get_host(leaf.id) == leaf


def test_create_target_selected_late_retains_chooser_snapshot(store):
    manager, hop, leaf = inventory(store)
    before = route_save.capture_hosts(manager)
    new_group = store.create_group(None, "newgroup")
    store.update_host(hop.id, user="changed")
    target = route_save.capture(manager, "newgroup", "", expected_hops=before)
    assert not route_save.save(manager, target, with_links(HostEntry("new"), [hop.id]))[0]
    assert not store.list_hosts(new_group.id)


def test_duplicate_revalidates_original_and_creates_fresh_identity(store):
    manager, hop, leaf = inventory(store)
    assert edit(manager, leaf.id, [hop.id])[0]
    original = next(h for h in iter_hosts(manager.tree) if h.id == leaf.id)
    source = route_save.capture(manager, "network", "", original)
    target = route_save.capture(manager, "network", "", expected_hops=source.expected)
    draft = with_links(original, [hop.id])
    draft.id, draft.alias = "", "copy"
    ok, message = route_save.save(manager, target, draft, source=source)
    assert ok, message
    assert draft.id not in (leaf.id, hop.id) and store.get_host(draft.id).metadata == original.metadata
    replacement = with_links(original, [hop.id])
    replacement.id, replacement.alias = "", "second"
    store.update_host(leaf.id, user="changed")
    assert not route_save.save(manager, target, replacement, source=source)[0]
    assert len(store.list_hosts()) == 3 and not replacement.id


def test_unselected_group_hop_remains_unresolved_on_import(store, tmp_path):
    manager, hop, leaf = inventory(store)
    group = store.create_group(None, "gateways")
    store.move_hosts([hop.id], group.id)
    assert edit(manager, leaf.id, [hop.id])[0]
    doc, _ = build_export(store)
    parsed = N.read_native(F.dump_document(doc))
    excluded = [g.key for g in parsed.groups if g.name == "gateways"]
    assert len(excluded) == 1
    with_store = InventoryStore(tmp_path / "import.db")
    try:
        local_group = with_store.create_group(None, "gateways")
        # The source UUID exists locally, but wasn't introduced by this import.
        with_store.add_host(NewHost(local_group.id, hop.alias, hop.hostname, user=hop.user, id=hop.id))
        result = imported(with_store, doc, excluded=excluded)
        assert result.status == N.ImportStatus.SUCCESS and result.warnings, result.message
        row = next(r for r in with_store.list_hosts() if r.alias == leaf.alias)
        [unavailable] = row.metadata[FIELD]
        assert unavailable != hop.id and with_store.get_host(unavailable) is None
        assert row.options == {"proxycommand": GUARD}
    finally:
        with_store.close()


@pytest.mark.parametrize("policy", [N.ConflictPolicy.SKIP, N.ConflictPolicy.OVERWRITE])
def test_imported_hop_uses_only_explicit_file_mapping(store, tmp_path, policy):
    manager, hop, leaf = inventory(store)
    assert edit(manager, leaf.id, [hop.id])[0]
    doc, _ = build_export(store)
    parsed = N.read_native(F.dump_document(doc))
    target = InventoryStore(tmp_path / "target.db")
    try:
        parent = target.create_group(None, "network")
        local = target.add_host(NewHost(parent.id, hop.alias, hop.hostname, user=hop.user))
        options = N.NativeImportOptions(conflict_policy=policy)
        plan = N.plan_native(parsed, options, (), N.ExistingInventory.from_store(target))
        job = N.apply_mapping(plan, {}, {})
        result = N.commit_native(job, StoreConfigManager(target), FakeCredentialStore())
        assert result.status == N.ImportStatus.SUCCESS, result.message
        [identity] = target.find_host(parent.id, leaf.alias).metadata[FIELD]
        if policy is N.ConflictPolicy.SKIP:
            assert identity != local.id and target.get_host(identity) is None and result.warnings
        else:
            assert identity == local.id and not result.warnings
    finally:
        target.close()


@pytest.mark.parametrize("change", ["move", "permission", "address", "key-file", "route", "no-snapshot"])
def test_linked_import_overwrite_rechecks_target_before_writing(store, change):
    manager, hop, leaf = inventory(store)
    if change == "route":
        before = store.add_host(NewHost(hop.group_id, "first", "first.invalid"))
        after = store.add_host(NewHost(hop.group_id, "second", "second.invalid"))
        assert edit(manager, hop.id, [before.id])[0]
    assert edit(manager, leaf.id, [hop.id])[0]
    document, _ = build_export(store)
    plan = N.plan_native(N.read_native(F.dump_document(document)),
                         N.NativeImportOptions(conflict_policy=N.ConflictPolicy.OVERWRITE),
                         (), N.ExistingInventory.from_store(store))
    job = N.apply_mapping(plan, {}, {})
    if change == "move":
        store.move_hosts([hop.id], store.create_group(None, "elsewhere").id)
    elif change == "permission":
        store.update_host(hop.id, metadata={"permissions": {"can_edit": False}})
    elif change == "address":
        store.update_host(hop.id, hostname="updated.invalid")
    elif change == "key-file":
        store.update_host(hop.id, options={"identityfile": "/fixture/private-key-path"})
    elif change == "route":
        assert edit(manager, hop.id, [after.id])[0]
        assert store.get_host(hop.id).options == {"proxycommand": GUARD}
    else:
        plan.existing._original_rows.clear()
    before = store.list_hosts()
    report = N.commit_native(job, manager, FakeCredentialStore())
    assert report.status == N.ImportStatus.FAILED and store.list_hosts() == before


def test_raw_store_and_import_reject_malformed_or_missing_relationships(store):
    manager, hop, leaf = inventory(store)
    with pytest.raises(ValidationError):
        store.add_host(NewHost(leaf.group_id, "dangling", "dangling.invalid", metadata={FIELD: ["a" * 32]},
                               options={"proxycommand": GUARD}))
    assert edit(manager, leaf.id, [hop.id])[0]
    doc, _ = build_export(store)
    host = next(h for h in doc["groups"][0]["hosts"] if h["alias"] == leaf.alias)
    del host["metadata"]["proxy_jump_refs"]
    with pytest.raises(F.NativeFormatError):
        N.read_native(F.dump_document(doc))
    assert len(store.list_hosts()) == 2


def test_version_one_overwrite_cannot_invalidate_an_existing_link(store):
    manager, hop, leaf = inventory(store)
    assert edit(manager, leaf.id, [hop.id])[0]
    doc, _ = build_export(store, scope="hosts", host_ids=[hop.id])
    assert doc["version"] == 1
    node = doc["groups"][0]["hosts"][0]
    node["options"] = {"proxyjump": "another.invalid"}
    plan = N.plan_native(N.read_native(F.dump_document(doc)),
                         N.NativeImportOptions(conflict_policy=N.ConflictPolicy.OVERWRITE),
                         (), N.ExistingInventory.from_store(store))
    result = N.commit_native(N.apply_mapping(plan, {}, {}), manager, FakeCredentialStore())
    assert result.status == N.ImportStatus.FAILED and store.get_host(hop.id) == hop


def test_raw_update_rejects_indirect_cycle_inside_outer_transaction(store):
    manager, first, second = inventory(store)
    assert edit(manager, second.id, [first.id])[0]
    with store.transaction():
        with pytest.raises(ValidationError, match="circular"):
            store.update_host(first.id, options={"proxycommand": GUARD}, metadata={FIELD: [second.id]})
        assert store.get_host(first.id) == first
    assert store.get_host(first.id) == first


def test_raw_insert_rejects_non_ssh_hop(store):
    manager, hop, leaf = inventory(store)
    store.update_host(hop.id, protocol="ftp")
    with pytest.raises(ValidationError, match="SSH-compatible"):
        store.add_host(NewHost(hop.group_id, "invalid", "invalid.invalid", metadata={FIELD: [hop.id]},
                               options={"proxycommand": GUARD}))
    assert store.find_host(leaf.group_id, "invalid") is None


def test_raw_route_update_revalidates_existing_dependent(store):
    manager, first, leaf = inventory(store)
    second = store.add_host(NewHost(first.group_id, "second", "second.invalid"))
    assert edit(manager, leaf.id, [first.id, second.id])[0]
    with pytest.raises(ValidationError, match="repeats"):
        store.update_host(second.id, metadata={FIELD: [first.id]}, options={"proxycommand": GUARD})
    assert store.get_host(second.id) == second


def test_full_graph_read_only_for_changed_relationships(store, monkeypatch):
    manager, first, leaf = inventory(store)
    assert edit(manager, leaf.id, [first.id])[0]

    def unexpected_scan():
        pytest.fail("An ordinary write or unchanged relationship scanned the route graph.")

    monkeypatch.setattr(store, "list_hosts", unexpected_scan)
    direct = store.add_host(NewHost(first.group_id, "direct", "direct.invalid"))
    assert store.update_host(direct.id, user="new-user").user == "new-user"
    assert store.update_host(leaf.id, alias="renamed").metadata[FIELD] == [first.id]
