"""Store identity, relationship composition and fail-closed route contracts."""
from copy import deepcopy
from dataclasses import replace

import pytest

from ophion.config import HostEntry
from ophion.inventory.linked_routes import FIELD, GUARD, MAX_HOPS, RouteError, RouteGraph, with_links


def host(number, *links, protocol="ssh", **options):
    entry = HostEntry(f"host-{number}", {"hostname": "endpoint.invalid", **options},
                      id=f"{number:032x}", protocol=protocol)
    if links:
        entry.metadata[FIELD] = [linked.id for linked in links]
        entry.options["proxycommand"] = GUARD
    return entry


def test_proposed_route_uses_latest_hops_by_id_in_effective_order():
    outer = host(1)
    inner = host(2, outer, protocol="sftp")
    old = host(3)
    extra = host(4)
    graph = RouteGraph((outer, inner, old, extra))
    proposed = with_links(old, [inner.id, extra.id])
    assert graph.resolve(proposed) == (outer, inner, extra)
    assert graph.resolve(replace(proposed, id="")) == (outer, inner, extra)
    # Rename and move; another host now has exactly the old name and address.
    moved = replace(outer, alias="renamed", parent_group="Elsewhere", options={"hostname": "new.invalid"})
    duplicate_name = replace(outer, id=host(5).id)
    new = RouteGraph((moved, inner, duplicate_name, extra))
    assert new.resolve(proposed) == (moved, inner, extra)
    with pytest.raises(RouteError, match="missing"):
        RouteGraph((duplicate_name, inner, extra)).resolve(proposed)
    assert not old.metadata and "proxycommand" not in old.options


def test_staged_edits_preserve_unrelated_data_and_do_not_alias_nested_values():
    original = host(7, identityfile="synthetic-key")
    original.metadata = {"unknown": {"nested": [1]}}
    before = deepcopy(original)
    ids = [host(8).id]
    linked = with_links(original, ids)
    ids.clear()
    assert linked.metadata[FIELD] == [host(8).id] and linked.options["proxycommand"] == GUARD
    assert with_links(linked, []) == original
    linked.metadata["unknown"]["nested"].append(2)
    assert original == before


@pytest.mark.parametrize("key", ["ProxyJump", "proxy_jump", "jump_host", "ProxyCommand", "proxy_command"])
def test_manual_destination_unchanged_and_never_implicitly_composed(key):
    manual = host(1, **{key: "manual.invalid"})
    assert RouteGraph(()).resolve(manual) == ()
    assert with_links(manual, []) == manual
    with pytest.raises(RouteError, match="manual"):
        with_links(manual, [host(2).id])
    with pytest.raises(RouteError, match="manual"):
        RouteGraph([manual]).resolve(host(2, manual))


@pytest.mark.parametrize("raw", [None, {}, "", [], [""], [1], "a"*32, ["a"*31], ["G"*32],
                                 ["A"*32], ["a"*32, "a"*32], ["a"*32]*17])
def test_malformed_persisted_marker_never_becomes_direct(raw):
    entry = host(1)
    entry.metadata[FIELD] = raw
    entry.options["proxycommand"] = GUARD
    with pytest.raises(RouteError):
        RouteGraph(()).resolve(entry)


@pytest.mark.parametrize("options", [{}, {"proxycommand": "none"}, {"proxycommand": GUARD, "ProxyJump": "none"},
                                      {"proxy_command": GUARD}, {"proxycommand": GUARD, "ProxyCommand": GUARD}])
def test_missing_or_conflicting_guard_and_explicit_clear(options):
    entry = host(1, host(2))
    entry.options = options
    with pytest.raises(RouteError, match="guard"):
        RouteGraph([host(2)]).resolve(entry)
    cleared = with_links(entry, [])
    assert FIELD not in cleared.metadata and all(value != GUARD for value in cleared.options.values())
    assert cleared.options == {k: v for k, v in options.items() if v != GUARD}


def test_orphan_guard_blocks_until_explicit_clear():
    guarded = host(1, proxycommand=GUARD)
    with pytest.raises(RouteError, match="no linked"):
        RouteGraph(()).resolve(guarded)
    assert not RouteGraph(()).resolve(with_links(guarded, []))


@pytest.mark.parametrize("protocol", ["ftp", "ftps", "rdp", "unexpected"])
def test_protocol_eligibility_of_hop_and_destination(protocol):
    unsupported = host(2, protocol=protocol)
    good = host(1)
    for target, inventory in ((host(1, unsupported), [unsupported]),
                              (with_links(unsupported, [good.id]), [good])):
        with pytest.raises(RouteError, match="SSH-compatible"):
            RouteGraph(inventory).resolve(target)


@pytest.mark.parametrize(("option", "value"), [
    ("hostname", "-option"), ("hostname", "one.invalid\nsecond.invalid"), ("hostname", "a;b"),
    ("hostname", "999.0.0.1"), ("hostname", "arg%h"), ("hostname", "[fe80::1%bad zone]"),
    ("user", "bad user"), ("user", "-bad"), ("port", "0"), ("port", "65536"),
    ("port", "9" * 5000), ("port", "bad"), ("Unrelated", "bad\nvalue"), ("invalid=name", "xyz"),
])
def test_malformed_linked_endpoint_blocks_at_any_position_without_echo(option, value):
    bad = host(1, **{option: value})
    good = host(2)
    for dest, hops in ((host(3, bad), [bad]), (with_links(bad, [good.id]), [good])):
        with pytest.raises(RouteError) as caught:
            RouteGraph(hops).resolve(dest)
        assert value not in str(caught.value)


@pytest.mark.parametrize("address", ["192.0.2.1", "2001:db8::1", "[fe80::2%eth0]", "app.example.invalid."])
def test_valid_distinct_hop_endpoints_preserved(address):
    hop = host(1, hostname=address, port="2222", user="ops@realm")
    dest = host(2, hop, hostname="elsewhere.invalid", port="2200", user="another")
    resolved, = RouteGraph([hop]).resolve(dest)
    assert resolved.options == hop.options


def test_cycle_repeat_depth_and_ambiguity():
    first, second, third = (host(n) for n in range(3))
    for dest, hops, message in [
        (with_links(first, [first.id]), [], "circular"),
        (with_links(first, [second.id]), [with_links(second, [third.id]), with_links(third, [first.id])], "circular"),
        (with_links(first, [second.id, third.id]), [second, with_links(third, [second.id])], "repeats"),
        (with_links(first, [second.id]), [second, replace(second)], "ambiguous"),
        (with_links(first, [second.id]), [first, replace(first), second], "ambiguous"),
    ]:
        with pytest.raises(RouteError, match=message):
            RouteGraph(hops).resolve(dest)
    chain = [host(100)]
    for number in range(1, MAX_HOPS + 2):
        chain.append(host(100 + number, chain[-1]))
    graph = RouteGraph(chain)
    assert graph.resolve(chain[MAX_HOPS]) == tuple(chain[:MAX_HOPS])
    with pytest.raises(RouteError, match="limit"):
        graph.resolve(chain[-1])


def test_dependency_lookup_including_dangling_malformed_and_cyclic_relationships():
    root = host(1)
    one, two = host(2, root), host(3, root)
    indirect = host(4, one)
    diamond = host(5, one, two)
    indirect.options.clear()  # broken guard still names its bastion
    one.metadata[FIELD].append(diamond.id)  # damaged dependency cycle
    graph = RouteGraph([one, two, indirect, diamond])  # root already missing
    assert graph.dependents(root.id) == ({one.id, two.id}, {indirect.id, diamond.id})
    assert graph.dependents(one.id) == ({indirect.id, diamond.id}, set())


@pytest.mark.parametrize("size", [1200, 5000, 10000])
def test_large_inventory_build_once_and_resolve_only_effective_hops(size, monkeypatch):
    from ophion.inventory import linked_routes

    root = host(0)
    gateways = [host(i, root) for i in range(1, 21)]
    leaves = [host(i, gateways[i % 20]) for i in range(21, size)]
    graph = RouteGraph(iter([root, *gateways, *leaves]))
    direct, transitive = graph.dependents(root.id)
    assert direct == {g.id for g in gateways} and transitive == {leaf.id for leaf in leaves}
    calls = []
    original = linked_routes._validate_endpoint

    def validate(entry):
        calls.append(entry.id)
        original(entry)

    monkeypatch.setattr(linked_routes, "_validate_endpoint", validate)
    for leaf in leaves[:25]:
        hops = graph.resolve(leaf)
        assert [h.id for h in hops] == [root.id, *leaf.metadata[FIELD]]
    assert len(calls) == 3 * 25


def test_bad_proposal_and_unknown_id_are_not_identity_fallbacks():
    entry = host(1)
    for bad in ("a"*32, None, [None], [entry.alias], [entry.id, entry.id]):
        with pytest.raises(RouteError):
            with_links(entry, bad)
    linked = replace(host(2, entry), id="mutable-path")
    with pytest.raises(RouteError, match="destination"):
        RouteGraph([entry]).resolve(linked)
    with pytest.raises(RouteError):
        RouteGraph([entry]).dependents(entry.alias)


@pytest.mark.parametrize("override", [dict(options=None), dict(metadata=None), dict(protocol=[]), dict(alias="")])
def test_damaged_referenced_host_is_reported_without_blocking_unrelated_routes(override):
    bad = replace(host(1), **override)
    good = host(2)
    graph = RouteGraph([bad, good])
    assert graph.resolve(host(3, good)) == (good,)
    with pytest.raises(RouteError):
        graph.resolve(host(4, bad))


def test_import_accepts_only_explicit_unavailable_leaves_but_runtime_rejects_them():
    missing = host(1)
    middle = host(2, missing)
    dest = host(3, middle)
    graph = RouteGraph([middle, dest])
    assert graph.validate_import(dest, frozenset([missing.id])) is None
    with pytest.raises(RouteError, match="missing"):
        graph.validate_import(dest, frozenset([host(4).id]))
    with pytest.raises(RouteError, match="missing"):
        graph.resolve(dest)
    with pytest.raises(RouteError, match="collides"):
        RouteGraph([middle, missing]).validate_import(dest, frozenset([missing.id]))


def test_unavailable_leaf_counts_towards_expanded_limit_and_duplicate_checks():
    leaf = host(100)
    missing = frozenset([leaf.id])
    chain = [leaf]
    for i in range(MAX_HOPS + 1):
        chain.append(host(i, chain[-1]))
    graph = RouteGraph(chain[1:])
    assert graph.validate_import(chain[MAX_HOPS], missing) is None
    with pytest.raises(RouteError, match="limit"):
        graph.validate_import(chain[MAX_HOPS + 1], missing)
    with pytest.raises(RouteError, match="repeats"):
        graph.validate_import(host(200, leaf, chain[1]), missing)


def test_import_validates_remaining_edges_and_source_after_unavailable_leaf():
    missing, reachable = host(1), host(2)
    dest = host(3, missing, reachable)
    unknown = frozenset([missing.id])
    with pytest.raises(RouteError, match="circular"):
        RouteGraph([with_links(reachable, [dest.id])]).validate_import(dest, unknown)
    with pytest.raises(RouteError, match="SSH-compatible"):
        RouteGraph([replace(reachable, protocol="rdp")]).validate_import(dest, unknown)
    with pytest.raises(RouteError, match="guard"):
        RouteGraph([reachable]).validate_import(replace(dest, options={}), unknown)
