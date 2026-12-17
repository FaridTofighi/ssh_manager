"""Headless picker ranking, eligibility, source identity and stale-selection cases."""
from dataclasses import replace

import pytest

from ophion.config import HostEntry
from ophion.gtkui.dialogs.linked_picker_model import Candidates, hosts_in, search
from ophion.inventory.linked_routes import with_links


def host(i, alias="gateway", **kwargs):
    return HostEntry(alias, {"hostname": f"hop-{i}.invalid"}, id=f"{i:032x}",
                     parent_group="Operations", child_group="Region/West", **kwargs)


def candidates(hosts, exclude=(), allowed=None):
    return Candidates(hosts, exclude, allowed, lambda h: h.metadata.get("permissions", {}))


def test_inherited_route_can_use_hops_outside_allowlist_but_cannot_reuse_exclusions():
    first, second = host(1), with_links(host(2), [host(1).id])
    assert candidates([first, second], allowed=[second.id]).route(second.id) == (first, second)
    assert candidates([first, second], allowed=[]).rows() == []
    assert candidates([first, second], exclude=[first.id]).rows() == []


@pytest.mark.parametrize("change", [
    lambda h: replace(h, id=""),
    lambda h: replace(h, protocol="ftp"),
    lambda h: replace(h, options={"proxyjump": "manual.invalid"}),
    lambda h: replace(h, options={"port": "70000"}),
    lambda h: replace(h, options={"hostname": "ssh://user:secret@address.invalid"}),
    lambda h: with_links(h, [host(999).id]),
    lambda h: with_links(h, [h.id]),
    lambda h: replace(h, metadata={"permissions": {"can_view": False}}),
    lambda h: replace(h, metadata={"permissions": {"can_connect": False}}),
])
def test_ineligible_upstream_removes_entire_route(change):
    hop = change(host(1))
    downstream = with_links(host(2), [host(1).id])
    assert candidates([hop, downstream]).rows() == []


def test_ambiguous_ids_fail_closed_but_duplicate_aliases_are_independent():
    a, b = host(1), host(2, protocol="sftp")
    assert [r.host for r in candidates([a, b]).rows()] == [a, b]
    assert [r.host for r in candidates([a, replace(a, alias="other"), b]).rows()] == [b]


def test_project_uses_inventory_ranking_fields_path_and_metadata():
    exact, prefix, other = host(1, "jump"), host(2, "jump-west"), host(3, "bastion")
    other.metadata["environment"] = "Sandbox"
    other.options["tags"] = "core,jump"
    rows = candidates([prefix, other, exact]).rows()

    def query(text):
        return search(rows, text, lambda name: None, lambda h: "operator", lambda h: h is other)

    assert [r.host for r in query("jump").rows] == [exact, prefix, other]
    result = query('group:West user:operator env:Sandbox tag:core')
    assert [r.host for r in result.rows] == [other]
    match, = result.matches.values()
    assert match.favorite and "West" in match.subtitle
    assert query("unsupported:value").error


def test_new_snapshot_detects_move_and_edit_to_upstream_even_for_same_selected_id():
    hop, inner = host(1), with_links(host(2), [host(1).id])
    original = candidates([hop, inner]).route(inner.id)
    for changed in (replace(hop, parent_group="Moved"), replace(hop, options={"port": "2202"})):
        assert candidates([changed, inner]).route(inner.id) != original
    assert not candidates([hop, replace(inner, id=host(3).id)]).route(inner.id)


def test_large_snapshot_search_visits_only_eligible_flat_rows():
    inventory = [host(i, f"edge-{i}") for i in range(10000)]
    allowed = [inventory[99].id, inventory[-1].id]
    rows = candidates(inventory, allowed=allowed).rows()
    result = search(rows, "name:edge-9999", lambda _: None, lambda _: "", lambda _: False)
    assert result.count == 1 and result.rows[0].host is inventory[-1]


def test_store_snapshot_reads_current_uuid_folder_without_changing_editors_manager(tmp_path):
    from ophion.inventory.manager import StoreConfigManager
    from ophion.inventory.store import InventoryStore, NewHost

    store = InventoryStore(tmp_path / "inventory.db")
    try:
        old = store.create_group(None, "Old")
        new = store.create_group(None, "Current")
        selected = store.add_host(NewHost(old.id, "gateway"))
        original = StoreConfigManager(store)
        store.move_hosts([selected.id], new.id)
        replacement = store.add_host(NewHost(old.id, "gateway"))
        rows = candidates(hosts_in(StoreConfigManager(store))).rows()
        assert {r.host.id: r.parent for r in rows} == {selected.id: "Current", replacement.id: "Old"}
        assert next(hosts_in(original)).parent_group == "Old"
    finally:
        store.close()


def test_dependency_browser_only_requires_visibility_and_keeps_relationship():
    visible = replace(host(1), options={"proxycommand": "broken"}, metadata={"permissions": {"can_connect": False}})
    hidden = replace(host(2), metadata={"permissions": {"can_view": False}})
    broken = with_links(host(3), [host(999).id])
    labels = {visible.id: "Direct", hidden.id: "Direct", broken.id: "Transitive"}
    model = candidates([visible, hidden, broken, host(4)], allowed=labels)
    assert [r.host for r in model.rows()] == [visible, broken]
    assert model.dependencies == labels
    assert candidates([visible, broken], allowed=set(labels)).rows() == []


def test_metadata_for_empty_query_and_canonical_environment_search():
    from ophion.environments import Environment
    from ophion.gtkui.dialogs.linked_picker_model import present

    h = replace(host(1), options={"hostname": "2001:db8::1", "port": "2222"},
                metadata={"environment": "qa"}, child_group="a/b/c/d")
    rows = candidates([h]).rows()

    def resolve(value):
        return Environment("Testing", aliases=("qa",)) if value == "qa" else None

    result = search(rows, "env:Testing", resolve, lambda _: "operator", lambda _: False)
    assert result.count == 1
    text = present(rows[0], lambda _: "operator", resolve, "Connected", "Direct")
    assert text.host == "gateway\noperator@[2001:db8::1]:2222"
    assert text.location == "Testing\n… / b / c / d"
    assert text.state == "SSH · Connected\nDirect"
    assert "Operations / a / b / c / d" in text.tooltip and text.host in text.tooltip
    assert rows[0].icon


def test_broken_dependent_address_never_displays_uri_userinfo():
    from ophion.gtkui.dialogs.linked_picker_model import present

    h = replace(host(1), options={"hostname": "ssh://fake:secret@address.invalid"})
    row, = candidates([h], allowed={h.id: "Transitive"}).rows()
    text = present(row, lambda _: "", lambda _: None, "Not connected", "Transitive")
    assert "secret" not in text.tooltip and "Unavailable" in text.host


def test_confirm_rechecks_visibility_and_connection_graph_after_modal_response():
    from ophion.gtkui.dialogs.linked_picker_model import confirmed_id

    hop, selected = host(1), with_links(host(2), [host(1).id])
    original = candidates([hop, selected])
    assert confirmed_id(original, selected.id, lambda: candidates([hop, selected])) == selected.id
    assert confirmed_id(original, selected.id, lambda: candidates([replace(hop, alias="changed"), selected])) is None
    assert confirmed_id(original, selected.id, lambda: candidates([hop, replace(selected, id=host(4).id)])) is None
    assert confirmed_id(original, None, lambda: pytest.fail("cancel must not fetch Inventory")) is None
    deps = {selected.id: "Direct"}
    assert confirmed_id(candidates([selected], allowed=deps), selected.id,
                        lambda: candidates([selected], allowed={})) is None


def test_scheduler_coalesces_input_during_capture_and_inflight_rank():
    from types import SimpleNamespace
    from ophion.gtkui.dialogs.linked_picker_model import LatestQuery

    jobs, published, unavailable = [], [], []
    def submit(fn, text, token, **callbacks):
        jobs.append((text, callbacks))
    scheduler = LatestQuery(submit, lambda: True, lambda *args: published.append(args),
                            lambda: unavailable.append(True))
    for text in ("old", "old query"):
        scheduler.request(text)
    assert jobs == []
    scheduler.start(SimpleNamespace(rank=None))
    for text in ("x", "xy", "xyz"):
        scheduler.request(text)
    assert [text for text, _ in jobs] == ["old query"]
    jobs[0][1]["on_result"]((["stale"], ""))
    assert [text for text, _ in jobs] == ["old query", "xyz"] and published == []
    jobs[0][1]["on_error"](ValueError())
    jobs[1][1]["on_result"]((["latest"], ""))
    assert published == [("xyz", ["latest"], "")] and unavailable == []


@pytest.mark.parametrize("end", ["destroy", "source", "error"])
def test_scheduler_stale_delivery_never_publishes(end):
    from types import SimpleNamespace
    from ophion.gtkui.dialogs.linked_picker_model import LatestQuery

    current, notices, jobs = [True], [], []
    scheduler = LatestQuery(lambda *args, **kwargs: jobs.append(kwargs), lambda: current[0],
                            lambda *_: pytest.fail("late publication"), lambda: notices.append(True))
    scheduler.start(SimpleNamespace(rank=None))
    if end == "error":
        jobs[0]["on_error"](ValueError())
    else:
        scheduler.request("pending")
        if end == "source":
            current[0] = False
        else:
            scheduler.close()
            assert jobs[0]["cancel"].is_set()
        jobs[0]["on_result"](([], ""))
    scheduler.request("later")
    assert len(jobs) == 1 and notices == ([] if end == "destroy" else [True])


def test_revision_guards_cached_accept_for_local_external_and_reopened_connections(tmp_path):
    from types import SimpleNamespace
    from ophion.gtkui.dialogs.linked_picker_model import StoreRevision, confirmed_id
    from ophion.inventory.store import InventoryStore

    store = InventoryStore(tmp_path / "linked.sqlite")
    manager = SimpleNamespace(store=store)
    graph = candidates([host(1)])
    try:
        revision = StoreRevision.capture(manager)
        assert not revision.current(SimpleNamespace(store=store))
        with store.transaction():
            assert not revision.current(manager)
        assert confirmed_id(graph, host(1).id, lambda: graph if revision.current(manager) else None) == host(1).id
        store.create_group(None, "Local")
        assert not revision.current(manager)
        revision = StoreRevision.capture(manager)
        other = InventoryStore(store.path)
        try:
            other.create_group(None, "External")
        finally:
            other.close()
        assert confirmed_id(graph, host(1).id, lambda: graph if revision.current(manager) else None) is None
        revision = StoreRevision.capture(manager)
        store.close()
        assert not revision.current(manager)
        store.open()
        assert not revision.current(manager)
    finally:
        store.close()


def test_idle_capture_and_real_worker_rank_have_disjoint_thread_ownership(tmp_path):
    import threading
    from ophion.gtkui.dialogs.linked_picker_model import (PAGE_SIZE, LatestQuery, PickerData, capture_pages)
    from ophion.inventory.store import InventoryStore, NewHost
    from ophion.tasks import QueueDispatcher, TaskRunner

    owner = threading.get_ident()
    store = InventoryStore(tmp_path / "worker.sqlite")
    sql_threads, calls = [], []
    data = PickerData((), None)

    def owner_username(h):
        assert threading.get_ident() == owner
        calls.append(h.id)
        return "operator"

    try:
        group = store.create_group(None, "Operations")
        store.add_hosts_bulk(NewHost(group.id, f"jump-{n}") for n in range(PAGE_SIZE * 2 + 1))
        store.conn.set_trace_callback(lambda _: sql_threads.append(threading.get_ident()))
        pages = capture_pages(store, data, username=owner_username, permissions=lambda _: {},
                              status=lambda _: "unknown", favorite=lambda _: False, environment=lambda _: None)
        assert not data.hosts
        captured = 0
        for _ in pages:
            assert 0 <= len(data.hosts) - captured <= PAGE_SIZE
            captured = len(data.hosts)
        assert len(calls) == len(set(calls)) == 201
        dispatcher = QueueDispatcher()
        runner = TaskRunner(dispatcher)
        result, handles = [], []
        def submit(fn, *args, **kwargs):
            def work():
                assert threading.get_ident() != owner
                return fn(*args)
            handles.append(runner.submit(work, **kwargs))
        scheduler = LatestQuery(submit, lambda: True,
                                lambda text, rows, error: result.append((threading.get_ident(), text, len(rows), error)),
                                lambda: pytest.fail("unexpected worker error"))
        scheduler.request("user:operator")
        scheduler.start(data)
        handles[0].join(5)
        assert handles[0].done() and result == []
        dispatcher.run_pending()
        assert result == [(owner, "user:operator", 201, "")]
        assert set(sql_threads) == {owner} and len(calls) == 201
    finally:
        store.close()


def test_cancel_before_capture_finishes_and_source_changed_before_submit():
    from ophion.gtkui.dialogs.linked_picker_model import LatestQuery

    def never(*_args, **_kwargs):
        pytest.fail("a worker must not start")
    notices = []
    cancelled = LatestQuery(never, lambda: True, never, never)
    cancelled.request("pending")
    cancelled.close()
    cancelled.start(object())
    stale = LatestQuery(never, lambda: False, never, lambda: notices.append(True))
    stale.request("pending")
    stale.start(object())
    assert notices == [True]
