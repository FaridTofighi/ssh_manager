"""Store capture allocation changes preserve value timing and write provenance."""

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from ophion.config import ConfigManager, HostEntry
from ophion import environment_hosts as hosts
from ophion.inventory import environment_mutation as mutation
from ophion.inventory.manager import StoreConfigManager
from ophion.inventory.store import InventoryStore


@pytest.fixture
def manager(tmp_path):
    store = InventoryStore(tmp_path / "synthetic.db")
    manager = StoreConfigManager(store)
    assert manager.create_parent_group("Synthetic")[0]
    assert manager.create_child_group("Synthetic", "group")[0]
    for alias in ("first", "second"):
        assert manager.add_host("Synthetic", "group", HostEntry(
            alias, metadata={"environment": "Production", "notes": alias}))[0]
    yield manager
    store.close()


def entries(manager):
    return sorted(manager.tree["Synthetic"]["group"].hosts, key=lambda host: host.alias)


@pytest.mark.parametrize("metadata, expected", [
    ({}, ""), ({"environment": None}, ""), ({"environment": ""}, ""),
    ({"environment": " Production "}, "Production"), ({"environment": "ناشناخته"}, "ناشناخته"),
    ({"environment": False}, ""), ({"environment": 7}, "7"),
    ({"environment": ["Production"]}, "['Production']"), (None, ""),
])
def test_public_snapshot_keeps_exact_value_normalization_and_plain_type(metadata, expected):
    item = SimpleNamespace(parent_group=12, child_group=None, alias="synthetic", metadata=metadata)
    result = hosts.snapshot(iter([item]))
    assert result == [hosts.HostValue(("12", "None", "synthetic"), expected)]
    assert type(result[0]) is hosts.HostValue
    assert mutation.snapshot is hosts.snapshot


def test_store_capture_constructs_only_guarded_values(manager):
    original = entries(manager)
    with patch.object(hosts, "HostValue", wraps=hosts.HostValue) as plain:
        values = mutation.capture(manager, iter(original), lambda _host: False)
    plain.assert_not_called()
    assert [(value.key, value.value) for value in values] == [
        (("Synthetic", "group", "first"), "Production"),
        (("Synthetic", "group", "second"), "Production")]
    assert all(isinstance(value, hosts._GuardedValue) for value in values)
    for value, host in zip(values, original):
        assert value.guard.owner() is manager
        assert value.guard.store() is manager.store
        assert value.guard.host_id == host.id
        assert value.guard.belongs and not value.guard.read_only


def test_snapshot_import_alias_still_controls_store_capture_when_replaced(manager):
    original = entries(manager)
    supplied = [hosts.HostValue(("custom", "path", host.alias), "custom value") for host in original]
    with patch.object(mutation, "snapshot", return_value=supplied) as snapshot:
        values = mutation.capture(manager, original, lambda _host: False)
    snapshot.assert_called_once_with(original)
    assert [(value.key, value.value) for value in values] == [(value.key, value.value) for value in supplied]
    assert [value.guard.host_id for value in values] == [host.id for host in original]


def test_extraction_completes_before_callbacks_but_guards_remain_per_host(manager):
    original = entries(manager)
    events = []
    value_of, token, raw = hosts.value_of, mutation._connection_token, mutation._raw

    def value(host):
        events.append("value:" + host.alias)
        return value_of(host)

    def connection(store):
        events.append("token")
        return token(store)

    def metadata(value):
        events.append("raw:" + value["environment"])
        return raw(value)

    def read_only(host):
        events.append("readonly:" + host.alias)
        if host is original[0]:
            original[1].alias = "changed"
            original[1].metadata["environment"] = "Staging"
        return host is original[1]

    with patch.object(hosts, "value_of", value), patch.object(mutation, "_connection_token", connection), \
            patch.object(mutation, "_raw", metadata):
        values = mutation.capture(manager, original, read_only)
    assert events == ["value:first", "value:second", "token", "raw:Production", "readonly:first",
                      "token", "raw:Staging", "readonly:changed"]
    assert values[1].key == ("Synthetic", "group", "second")
    assert values[1].value == "Production"
    assert values[1].guard.expected.value == "Staging"
    assert values[1].guard.read_only


def test_reconnect_during_callback_retains_distinct_per_host_tokens(manager):
    original = entries(manager)
    previous = manager.store.conn
    calls = []

    def read_only(host):
        calls.append(host.id)
        if host is original[0]:
            manager.store.close()
            manager.store.open()
        return False

    values = mutation.capture(manager, original, read_only)
    assert manager.store.conn is not previous
    assert calls == [host.id for host in original]
    assert values[0].guard.connection is not values[1].guard.connection
    result = mutation.apply_store(manager, hosts.set_all(values, "Development"), lambda _host: False)
    assert [outcome.status for outcome in result.outcomes] == [mutation.Status.IDENTITY, mutation.Status.WRITTEN]
    assert manager.store.get_host(original[0].id).metadata["environment"] == "Production"
    assert manager.store.get_host(original[1].id).metadata["environment"] == "Development"


def test_callback_mutation_of_later_persisted_host_is_not_blessed(manager):
    original = entries(manager)

    def read_only(host):
        if host is original[0]:
            manager.store.update_host(original[1].id, metadata={"environment": "Staging", "notes": "newer"})
        return False

    values = mutation.capture(manager, original, read_only)
    assert values[1].value == values[1].guard.expected.value == "Production"
    result = mutation.apply_store(manager, hosts.set_all(values, "Development"), lambda _host: False)
    assert [outcome.status for outcome in result.outcomes] == [mutation.Status.WRITTEN, mutation.Status.STALE]
    assert manager.store.get_host(original[1].id).metadata == {"environment": "Staging", "notes": "newer"}


def test_read_only_change_between_callbacks_preserves_short_circuit_order(manager):
    original = entries(manager)
    calls = []

    def read_only(host):
        calls.append(host.id)
        manager.store.read_only = True
        return False

    values = mutation.capture(manager, original, read_only)
    assert calls == [original[0].id]
    assert [value.guard.read_only for value in values] == [False, True]
    result = mutation.apply_store(manager, hosts.set_all(values, "Development"), lambda _host: False)
    assert all(outcome.status is mutation.Status.READ_ONLY for outcome in result.outcomes)


def test_every_capture_reads_current_values_and_rejects_foreign_identity(manager):
    original = entries(manager)
    first = mutation.capture(manager, original, lambda _host: False)
    manager.store.update_host(original[0].id, metadata={"environment": "Staging"})
    manager.refresh()
    current = entries(manager)
    second = mutation.capture(manager, current, lambda _host: False)
    assert first[0].value == "Production" and second[0].value == "Staging"
    stale = mutation.apply_store(manager, hosts.set_all(first[:1], "Development"), lambda _host: False)
    assert stale.outcomes[0].status is mutation.Status.STALE
    clone = replace(current[0])
    foreign = mutation.capture(manager, [clone], lambda _host: False)
    assert not foreign[0].guard.belongs
    result = mutation.apply_store(manager, hosts.set_all(foreign, "Development"), lambda _host: False)
    assert result.outcomes[0].status is mutation.Status.IDENTITY
    assert manager.store.get_host(original[0].id).metadata["environment"] == "Staging"


def test_folder_keeps_plain_snapshot_port_and_file_provenance(tmp_path):
    manager = ConfigManager(tmp_path / "synthetic-conf")
    assert manager.create_parent_group("Synthetic")[0]
    assert manager.create_child_group("Synthetic", "group")[0]
    assert manager.add_host("Synthetic", "group", HostEntry("first", metadata={"environment": "Production"}))[0]
    original = entries(manager)
    with patch.object(mutation, "snapshot", wraps=mutation.snapshot) as snapshot, \
            patch.object(mutation, "_snapshot_pairs", side_effect=AssertionError("Store-only extraction")):
        values = mutation.capture(manager, original, lambda _host: False)
    snapshot.assert_called_once_with(original)
    assert [(value.key, value.value) for value in values] == [
        (hosts.snapshot(original)[0].key, "Production")]
    guard = values[0].guard
    assert guard.owner() is manager and guard.host() is original[0]
    assert guard.base == manager.base_dir and guard.path == original[0].source_file
    assert guard.revision is not None and not guard.read_only
