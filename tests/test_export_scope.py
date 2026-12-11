"""Native export submission identity, using only detached synthetic rows.

No GTK imports, application initialization, inventory writes or export I/O.
"""

from dataclasses import replace
import sqlite3
from types import SimpleNamespace

import pytest

from ophion.gtkui.export_scope import ExportScopeUnavailable, capture_selection
from ophion.inventory.store import GroupRow, HostRow, InventoryUnavailable


class MemoryRows:
    def __init__(self):
        self.conn = object()
        self.groups = {"root": GroupRow("root", None, "Example"),
                       "child": GroupRow("child", "root", "Nested")}
        self.hosts = {"h1": HostRow("h1", "child", "one"),
                      "h2": HostRow("h2", "root", "two")}

    def get_group(self, key):
        return self.groups.get(key)

    def get_host(self, key):
        return self.hosts.get(key)


@pytest.fixture
def source():
    return SimpleNamespace(store=MemoryRows())


@pytest.mark.parametrize("scope", ("all", "groups", "hosts"))
def test_valid_original_identity(source, scope):
    selected = capture_selection(source, "child", ["h1", "h2"])
    selected.validate(source, scope)
    assert selected.host_ids == ("h1", "h2")
    assert selected.group_id == "child"


@pytest.mark.parametrize("scope", ("", "host", "ALL", "unknown"))
def test_unknown_scope_cannot_become_all(source, scope):
    with pytest.raises(ExportScopeUnavailable):
        capture_selection(source, "child", ["h1"]).validate(source, scope)


@pytest.mark.parametrize("keys", ([], [""], ["missing"], ["h1", "missing"], ["h1", ""]))
def test_empty_or_partial_host_selection_never_broadens(source, keys):
    with pytest.raises(ExportScopeUnavailable):
        capture_selection(source, "child", keys).validate(source, "hosts")


@pytest.mark.parametrize("group", (None, "", "missing"))
def test_missing_group_never_broadens(source, group):
    with pytest.raises(ExportScopeUnavailable):
        capture_selection(source, group, ["h1"]).validate(source, "groups")


def test_all_does_not_require_sidebar_selection(source):
    capture_selection(source, None, []).validate(source, "all")


def test_duplicate_occurrences_keep_original_order_without_partial_scope(source):
    selected = capture_selection(source, None, ["h2", "h1", "h2"])
    assert selected.host_ids == ("h2", "h1")
    selected.validate(source, "hosts")


@pytest.mark.parametrize("scope", ("all", "groups", "hosts"))
@pytest.mark.parametrize("replacement", ("manager", "store", "connection"))
def test_source_replacement_rejected_even_with_same_rows(source, scope, replacement):
    selected = capture_selection(source, "child", ["h1"])
    if replacement == "manager":
        source = SimpleNamespace(store=source.store)
    elif replacement == "store":
        source.store = MemoryRows()
    else:
        source.store.conn = object()
    with pytest.raises(ExportScopeUnavailable):
        selected.validate(source, scope)


@pytest.mark.parametrize("scope", ("groups", "hosts"))
@pytest.mark.parametrize("change", ("delete", "rename", "move", "ancestor", "replace"))
def test_group_chain_revalidated(source, scope, change):
    selected = capture_selection(source, "child", ["h1"])
    groups = source.store.groups
    if change == "delete":
        del groups["child"]
    elif change == "rename":
        groups["child"] = replace(groups["child"], name="Changed")
    elif change == "move":
        groups["child"] = replace(groups["child"], parent_id=None)
    elif change == "ancestor":
        groups["root"] = replace(groups["root"], name="Renamed")
    else:
        groups["new-root"] = replace(groups.pop("root"), id="new-root")
        groups["child"] = replace(groups["child"], parent_id="new-root")
    with pytest.raises(ExportScopeUnavailable):
        selected.validate(source, scope)


@pytest.mark.parametrize("change", ("delete", "rename", "move", "replace"))
def test_each_host_identity_revalidated(source, change):
    selected = capture_selection(source, None, ["h1", "h2"])
    hosts = source.store.hosts
    if change == "delete":
        del hosts["h2"]
    elif change == "rename":
        hosts["h2"] = replace(hosts["h2"], alias="Changed")
    elif change == "move":
        hosts["h2"] = replace(hosts["h2"], group_id="child")
    else:
        hosts["new"] = replace(hosts.pop("h2"), id="new")
    with pytest.raises(ExportScopeUnavailable):
        selected.validate(source, "hosts")


def test_identity_capture_does_not_copy_options_metadata_or_mutate_rows(source):
    host = replace(source.store.hosts["h1"], options={"arbitrary": "synthetic"},
                   metadata={"environment": None, "notes": "  whitespace  "})
    source.store.hosts["h1"] = host
    selected = capture_selection(source, "child", ["h1"])
    selected.validate(source, "hosts")
    assert "synthetic" not in repr(selected)
    assert source.store.hosts["h1"] is host
    assert host.metadata == {"environment": None, "notes": "  whitespace  "}


def test_nonidentity_edits_use_current_data_without_retargeting(source):
    selected = capture_selection(source, None, ["h1"])
    source.store.hosts["h1"] = replace(source.store.hosts["h1"], hostname="edited.invalid")
    selected.validate(source, "hosts")


@pytest.mark.parametrize("error", (InventoryUnavailable("closed"), sqlite3.OperationalError("synthetic"),
                                  OSError("unavailable")))
def test_read_failures_are_safe_scope_errors(source, error):
    selected = capture_selection(source, "child", ["h1"])

    def failed(_key):
        raise error

    source.store.get_group = failed
    with pytest.raises(ExportScopeUnavailable, match="inventory is unavailable"):
        selected.validate(source, "groups")
    with pytest.raises(ExportScopeUnavailable, match="inventory is unavailable"):
        capture_selection(source, "child", ["h1"])


def test_folder_source_rejected():
    with pytest.raises(ExportScopeUnavailable):
        capture_selection(SimpleNamespace(), None, [])


def test_malformed_cycle_or_missing_ancestor_cannot_export_group(source):
    source.store.groups["root"] = replace(source.store.groups["root"], parent_id="child")
    with pytest.raises(ExportScopeUnavailable):
        capture_selection(source, "child", []).validate(source, "groups")
    del source.store.groups["root"]
    with pytest.raises(ExportScopeUnavailable):
        capture_selection(source, "child", []).validate(source, "groups")
