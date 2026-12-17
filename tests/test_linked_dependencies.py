"""Store deletion and navigation boundaries, using independent SQLite connections."""
from dataclasses import replace
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest

from ophion.gtkui.controllers import linked_dependencies as deps
from ophion.inventory.linked_routes import FIELD, GUARD
from ophion.inventory.manager import StoreConfigManager
from ophion.inventory.store import InventoryStore, NewHost


def add(store, group, name, *links, permissions=None):
    meta = {"permissions": permissions} if permissions is not None else {}
    options = {}
    if links:
        meta[FIELD] = list(links)
        options["proxycommand"] = GUARD
    return store.add_host(NewHost(group, name, name + ".invalid", options=options, metadata=meta))


@pytest.fixture
def fixture(tmp_path):
    store = InventoryStore(tmp_path / "inventory.db")
    other = InventoryStore(store.path)
    try:
        group = store.create_group(None, "Bastions")
        child = store.create_group(group.id, "West")
        fleet = store.create_group(None, "Fleet")
        hop = add(store, child.id, "gateway")
        middle = add(store, fleet.id, "middle", hop.id)
        leaf = add(store, fleet.id, "leaf", middle.id, permissions={"can_connect": False})
        manager = StoreConfigManager(store)
        source = manager.tree["Bastions"]["West"].hosts[0]
        win = NS(manager=manager, _confirm=Mock(return_value=True))
        yield NS(store=store, other=other, group=group, child=child, fleet=fleet, hop=source, mid=middle,
                 leaf=leaf, manager=manager, win=win, owner=NS(win=win))
    finally:
        other.close()
        store.close()


def remove(f, hosts=None, group=None):
    if group:
        f.win.tree = NS(get_selected_iter=lambda: object())
        f.win.tree_store = NS(get_path=lambda it: "0")
        f.win.tree_view = NS(environment_row=lambda _: NS(shared=False, parent=group[0], child=group[1]),
                             get_selection=lambda: NS(count_selected_rows=lambda: 1))
    return deps.remove(f.owner, "Confirm deletion", "Cannot be undone.", "Delete", pytest.fail,
                       hosts=[f.hop] if hosts is None and not group else (hosts or []), group=group)


@pytest.mark.parametrize("kind", ["single", "bulk", "parent", "child"])
def test_confirmed_impact_and_preserved_surviving_routes(fixture, kind):
    f = fixture
    hosts = [f.hop]
    if kind == "bulk":
        hosts.append(next(h for h in f.manager.tree["Fleet"][""].hosts if h.id == f.mid.id))
    group = {"parent": ("Bastions", ""), "child": ("Bastions", "West")}.get(kind)
    assert remove(f, hosts, group)[0]
    detail = f.win._confirm.call_args.kwargs["detail"]
    assert "Directly affected hosts: 1" in detail
    assert f"indirectly affected hosts: {0 if kind == 'bulk' else 1}" in detail
    assert f.store.get_host(f.hop.id) is None
    assert f.store.get_host(f.leaf.id) == f.leaf
    assert (f.store.get_host(f.mid.id) is None) == (kind == "bulk")
    if group:
        assert list(f.store.backup_dir.glob("*before-delete*"))


@pytest.mark.parametrize("mutation", ["cancel", "link", "replace", "permissions", "switch", "closing"])
def test_stale_or_cancelled_action_preserves_hosts(fixture, mutation):
    f = fixture

    def confirm(*args, **kwargs):
        if mutation == "link":
            add(f.other, f.fleet.id, "another", f.hop.id)
        elif mutation == "replace":
            f.other.delete_hosts([f.hop.id])
            add(f.other, f.child.id, f.hop.alias)
        elif mutation == "permissions":
            f.other.update_host(f.hop.id, metadata={"permissions": {"can_edit": False}})
        elif mutation == "switch":
            f.win.manager = StoreConfigManager(f.other)
        elif mutation == "closing":
            f.win.closing = True
        return mutation != "cancel"

    f.win._confirm.side_effect = confirm
    result = remove(f)
    assert result is None if mutation == "cancel" else not result[0]
    assert f.store.find_host(f.child.id, f.hop.alias)
    assert f.store.get_host(f.leaf.id) == f.leaf


def test_group_gains_host_during_consent(fixture):
    f = fixture

    def confirm(*_, **kwargs):
        add(f.other, f.child.id, "additional")
        return True

    f.win._confirm.side_effect = confirm
    assert not remove(f, group=("Bastions", ""))[0]
    assert f.store.get_group(f.group.id)
    assert f.store.get_host(f.hop.id)


def test_foreign_equal_host_is_rejected_before_confirm(fixture):
    assert not remove(fixture, [replace(fixture.hop)])[0]
    fixture.win._confirm.assert_not_called()


def test_read_only_store_can_discover_but_cannot_delete(fixture):
    f = fixture
    store = InventoryStore(f.store.path, read_only=True)
    try:
        f.win.manager = StoreConfigManager(store)
        f.hop = f.win.manager.tree["Bastions"]["West"].hosts[0]
        content = deps.with_dependents(f.owner, f.hop, NS(facts=[]))
        assert content.facts[-1][1] == "Used as ProxyJump by 2 hosts"
        assert not remove(f)[0]
        f.win._confirm.assert_not_called()
    finally:
        store.close()


@pytest.mark.parametrize("mutation", ["none", "delete", "hide", "switch"])
def test_picker_receives_viewable_dependents_rechecks_before_reveal(fixture, monkeypatch, mutation):
    from ophion.gtkui import dialogs
    f = fixture
    add(f.store, f.fleet.id, "hidden", f.hop.id, permissions={"can_view": False})
    def choose(parent, win, *, allowed_ids):
        assert allowed_ids == {f.mid.id: "Direct", f.leaf.id: "Transitive"}
        if mutation == "delete":
            f.other.delete_hosts([f.mid.id])
        elif mutation == "hide":
            f.other.update_host(f.leaf.id, metadata={**f.leaf.metadata, "permissions": {"can_view": False}})
        elif mutation == "switch":
            win.manager = StoreConfigManager(f.other)
        return f.leaf.id
    reveal = Mock()
    monkeypatch.setattr(dialogs, "linked_picker", NS(choose=choose, reveal=reveal), raising=False)
    content = deps.with_dependents(f.owner, f.hop, NS(facts=[]))
    content.view_dependents()
    if mutation == "none":
        reveal.assert_called_once_with(f.win, f.leaf.id)
    else:
        reveal.assert_not_called()


def test_writer_cannot_insert_dependency_between_final_review_and_delete(fixture, monkeypatch):
    import sqlite3
    f = fixture
    f.other.conn.execute("PRAGMA busy_timeout=0")
    original = f.store.delete_hosts
    checked = []

    def delete(ids):
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            f.other.conn.execute("BEGIN IMMEDIATE")
        checked.extend(ids)
        original(ids)

    monkeypatch.setattr(f.store, "delete_hosts", delete)
    assert remove(f)[0]
    assert checked == [f.hop.id]


def test_bulk_controller_callbacks_apply_once_per_committed_target(fixture):
    from ophion.gtkui.controllers.host_actions import HostActions

    f = fixture
    mid = next(h for h in f.manager.tree["Fleet"][""].hosts if h.id == f.mid.id)
    f.win.tree = Mock()
    f.win.tree.current_item_is_read_only.return_value = False
    f.win.tree.selected_hosts.return_value = [f.hop, mid]
    f.win.creds = Mock()
    f.win.creds.host_is_read_only.return_value = False
    f.win.creds.credential_key.side_effect = lambda host: host.id
    f.win.colors, f.win.sessions, f.win._log_event = Mock(), Mock(), Mock()
    owner = HostActions(f.win)
    f.win._confirm.return_value = False
    owner.delete_selected()
    f.win.sessions.audit_log.assert_not_called()
    f.win.creds.bind_credential.assert_not_called()
    f.win.tree.rebuild.assert_not_called()
    f.win._confirm.return_value = True
    owner.delete_selected()
    assert f.store.get_host(f.hop.id) is None
    assert f.store.get_host(f.mid.id) is None
    assert f.store.get_host(f.leaf.id) == f.leaf
    for host in (f.hop, mid):
        f.win.sessions.audit_log.assert_any_call("delete", host)
        f.win.creds.bind_credential.assert_any_call(host.id, None)
        f.win.colors.forget_host.assert_any_call(host.parent_group, host.child_group, host.alias)
    f.win.tree.rebuild.assert_called_once_with(refresh=True)
