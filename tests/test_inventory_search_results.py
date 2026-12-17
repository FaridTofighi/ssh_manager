"""Pure Hybrid Inventory Search contracts, using the same scoped rows as the tree."""
from dataclasses import replace
from unittest.mock import Mock

import pytest

from ophion.config import HostEntry
from ophion.environments import EnvironmentRegistry
from ophion.gtkui.constants import RowKind
from ophion.gtkui.inventory_view_state import host_identity
from ophion.gtkui.controllers.env_grouping import view_key
from ophion.gtkui.controllers.inventory_projection import tag_rows
from ophion.gtkui.controllers.search_results import SearchQuery, project
from ophion.gtkui.controllers.tree_controller import TreeRow


def row(alias="build", hostname="10.60.110.11", *, parent="Ops", child="Application Platform/runner",
        shared=False, identity="", options=None, **kwargs):
    host = HostEntry(alias, options={"HostName": hostname, **(options or {})}, parent_group=parent,
                     child_group=child, id=identity, **kwargs)
    return TreeRow(RowKind.HOST, alias, ("[Shared] " if shared else "") + parent, child, alias, host, shared=shared)


def identity(row):
    return host_identity(row.host, shared=row.shared)


def callbacks():
    return dict(environment=EnvironmentRegistry().resolve,
                username=lambda host: host.option("user") or "", favorite=lambda host: host.alias == "build")


def find(query, *rows, exact=False, tree=False):
    return project(rows, query, exact, tree, **callbacks())


def test_ranking_and_ties_are_independent_of_input_order():
    candidates = [
        row("zoe", "z.invalid", child="needle"),
        row("tagged", "t.invalid", options={"tags": "needle"}),
        row("an-needle", "s.invalid"), row("needle-prefix", "p.invalid"),
        row("needle", "other.invalid"), row("dns", "needle"),
        row("another", "needle"),
    ]
    expected = ["another", "dns", "needle", "needle-prefix", "an-needle", "tagged", "zoe"]
    for source in (candidates, list(reversed(candidates))):
        result = find("needle", *source)
        assert [r.alias for r in result.rows] == expected


@pytest.mark.parametrize("query,exact,expected", [
    ("10.60.110.11", False, ["exact", "long"]), ("10.60.110.11", True, ["exact"]),
    ("ip:10.60.110.11", False, ["exact"]), ('"10.60.110.11"', False, ["exact"]),
    ("ip:10.60.110.", False, ["exact", "long"]), ("ip:10.60.110.", True, []),
    ("hostname:10.60.110.11", False, ["exact", "long"]),
])
def test_ip_equality_and_prefix(query, exact, expected):
    result = find(query, row("long", "10.60.110.111"), row("exact"), exact=exact)
    assert [r.alias for r in result.rows] == expected


@pytest.mark.parametrize("query", ["ip:2001:db8::cafe", "[2001:db8::cafe]", '"2001:db8::cafe"'])
def test_normalized_ipv6_with_brackets(query):
    host = row(hostname="[2001:0db8:0:0:0:0:0:cafe]")
    assert find(query, host, exact=True).rows == [host]


@pytest.mark.parametrize("query", ["portal:2222", "ops@portal:2222", "ssh://ops@portal:2222", "face::1"])
def test_ordinary_address_syntax(query):
    hostname = "face::1" if query == "face::1" else "portal"
    host = row(hostname=hostname, options={"user": "ops", "port": "2222"})
    result = find(query, host)
    assert result.rows == [host] and not result.error


@pytest.mark.parametrize("query", ["tag:", "ip: ", 'env:""', 'user:"open', 'tag:"a"tail',
                                    'group:a"b"', "unknown:value", "tag:ok password:no", '"  "'])
def test_invalid_does_not_broaden_or_echo(query):
    result = find(query, row())
    assert result.error and result.rows == [] and result.count == 0
    assert query not in result.error


@pytest.mark.parametrize("query,exact,count", [
    ('env:prd protocol:sftp tag:kube GROUP:"Application Platform" build', False, 1),
    ('env:prod protocol:sftp tag:kube', True, 0),
    ('env:live protocol:sftp tag:kubernetes name:build user:"Editor"', True, 1),
    ("alias:builder", False, 0), ("env:unlisted", False, 0),
    ("user:ed", False, 1), ("user:ed", True, 0), ('user:"ed"', False, 0),
    ("kubernetes,CI", False, 1), ('env:prod group:missing', False, 0),
])
def test_qualified_terms_and_authoritative_fields(query, exact, count):
    host = row(protocol="sftp", options={"tags": "Kubernetes,CI", "user": "Editor"},
               metadata={"environment": "Production"})
    assert find(query, host, exact=exact).count == count


def test_unlisted_environment_keeps_original_value():
    host = row(metadata={"environment": "Sand Box"})
    assert find('env:"sand box"', host).rows == [host]


def test_plain_text_only_and_character_offsets():
    host = row("Straße<&>ß", options={"tags": "Öl & <Farbe>"})
    result = find('ss tag:"Öl & <Farbe>"', host)
    info = result.matches[identity(host)]
    assert info.primary_ranges == ((4, 5), (9, 10))
    assert "<Farbe>" in info.subtitle
    assert [info.subtitle[a:b] for a, b in info.secondary_ranges] == ["Öl & <Farbe>"]
    assert info.subtitle.endswith("Ops / Application Platform / runner")


def test_tree_and_flat_counts_keep_source_identities_and_virtual_occurrences():
    hosts = [row(identity="id1", options={"tags": "One,Two"}),
             row(identity="id1", options={"tags": "One,Two"}, shared=True)]
    parent = TreeRow(RowKind.PARENT, "Ops", "Ops", children=[hosts[0]])
    shared = TreeRow(RowKind.PARENT, "[Shared] Ops", "[Shared] Ops", children=[hosts[1]], shared=True)
    tagged = tag_rows([parent, shared], TreeRow)
    flat = find("build", *tagged)
    tree = find("build", *tagged, tree=True)
    assert flat.count == tree.count == 2
    assert [r.host is hosts[index].host for index, r in enumerate(flat.rows)] == [True, True]
    occurrences = [r for top in tree.rows for r in top.walk() if r.host]
    assert len(occurrences) == 4
    assert len({(r.key, r.env_scope) for r in occurrences}) == 4
    assert set(tree.matches) == {identity(r) for r in hosts}
    assert tree.matches[identity(hosts[0])].favorite and not tree.matches[identity(hosts[1])].favorite
    assert all(r.env_scope == tagged[0].env_scope for r in flat.rows)
    assert tree.rows[0] is not tagged[0] and all(top.count == 2 for top in tagged)


def test_group_only_match_and_scoped_breadcrumbs():
    host = row(child="a/b")
    empty = TreeRow(RowKind.CHILD, "Empty", "Ops", child="Empty", env_scope="personal")
    group = TreeRow(RowKind.PARENT, "Ops", "Ops", children=[empty, host], count=1)
    tree = find('group:"Empty"', group, tree=True)
    assert tree.count == 0 and len(tree.rows) == 1
    assert tree.rows[0].children == [replace(empty, tooltip="0 hosts")]
    assert tree.group_matches == {view_key(empty)}
    assert find('group:"Empty"', group).rows == []
    assert find("group:ops/a/b", group).rows == [host]
    assert find("group:a/b", replace(host, env_scope="tag")).rows[0].host is host.host
    assert group.children == [empty, host] and group.count == 1


def test_excluded_sensitive_fields():
    host = row(options={"ProxyJump": "ssh://ops:syn-secret@jump.invalid",
                        "ProxyCommand": "synthetic-proxy-command", "IdentityFile": "synthetic-private-file"},
               metadata={"notes": "synthetic-notes", "token": "synthetic-token"})
    host.search = "synthetic-raw-blob"
    host.tooltip = "synthetic-secret-tooltip"
    for term in ("syn-secret", "synthetic-proxy", "synthetic-private", "synthetic-notes",
                 "synthetic-token", "synthetic-raw", "synthetic-secret"):
        assert not find(term, host).rows
    assert "syn-secret" not in find("build", host).matches[identity(host)].subtitle
    host.host.options["HostName"] = "ssh://ops:syn-secret@hidden.invalid"
    assert not find("syn-secret", host).rows


def test_legacy_jump_search_remains_local_and_supplies_context():
    host = row(options={"ProxyJump": "ops@bastion.invalid:2222,second.invalid"})
    result = find("bastion", host)
    info = result.matches[identity(host)]
    assert "bastion.invalid" in info.subtitle
    assert [info.subtitle[a:b] for a, b in info.secondary_ranges] == ["bastion"]


def test_prepared_plan_does_not_repeat_lookups_or_count_out_of_scope_hits():
    host = row(options={"user": "ops"})
    excluded = row("also-found", options={"user": "ops"})
    ports = callbacks()
    ports["username"] = Mock(side_effect=AssertionError("caller already supplied the display user"))
    ports["favorite"] = Mock(return_value=True)
    plan = SearchQuery("user:ops", False, **ports)
    for r in (host, excluded):
        assert plan.accept_host(r.host, r.parent, r.child, False, "ops")
    assert not plan.accept_group("ops", "")
    result = plan.project([host], False)
    assert result.rows == [host] and result.count == 1 and set(result.matches) == {identity(host)}
    assert ports["favorite"].call_count == 2


def test_no_limit_or_address_based_deduplication():
    hosts = [row(f"build-{n}", identity=str(n)) for n in range(300)]
    result = find("build", *hosts)
    assert result.count == len(result.rows) == len(result.matches) == len(hosts)


def test_exact_group_highlight_stays_in_matched_component_and_explains_hidden_match():
    host = row(parent="Development", child="ops/Dev")
    info = find('group:"dev"', host).matches[identity(host)]
    assert [info.subtitle[a:b] for a, b in info.secondary_ranges] == ["Dev"]
    host = row(parent="Root", child="one/two/three/four")
    info = find('group:"Root"', host).matches[identity(host)]
    assert info.subtitle == "Group: Root · … / two / three / four"
    assert [info.subtitle[a:b] for a, b in info.secondary_ranges] == ["Root"]


def test_normalized_ip_highlights_original_spelling():
    host = row(hostname="[2001:0db8::0001]")
    info = find("ip:2001:db8::1", host).matches[identity(host)]
    assert [info.subtitle[a:b] for a, b in info.secondary_ranges] == ["[2001:0db8::0001]"]


def test_alias_match_skips_metadata_lookup_but_keeps_better_hostname_rank():
    port = Mock(side_effect=AssertionError("unneeded metadata lookup"))
    ports = dict(callbacks(), environment=port)
    first = row("node-other", "node", metadata={"environment": "Development"})
    second = row("node", "other", metadata={"environment": "Production"})
    assert project([second, first], "node", False, False, **ports).rows == [first, second]
    port.assert_not_called()


def test_port_and_credential_free_jump_list_forms():
    host = row(options={"port": "2222", "proxyjump": "one,ssh://ops@two:22"})
    assert find("2222", host, exact=True).rows == [host]
    assert find('"one,ssh://ops@two:22"', host).rows == [host]


def test_partial_ip_matches_only_literal_addresses():
    address = row("literal", "10.60.110.11")
    name = row("dns", "10.60.example.invalid")
    alias = row("10.60", "other.invalid")
    assert find("ip:10.60", name, alias, address).rows == [address]
    assert find("ip:10.60", name, alias, address, exact=True).rows == []


def test_hostname_selector_uses_alias_fallback_without_promoting_alias_rank():
    fallback = row("node.invalid", "")
    configured = row("zulu", "node.invalid")
    assert find("hostname:node.invalid", fallback, exact=True).rows == [fallback]
    assert not find("hostname:node.invalid", row("node.invalid", "", protocol="ftp")).rows
    assert find("node.invalid", fallback, configured).rows == [configured, fallback]
    assert find("hostname:node.invalid zulu", fallback, configured).rows == [configured]


def test_organizational_path_excludes_source_file_and_virtual_labels():
    host = row(child="Ops/Current")
    host.host.source_file = host.host.source_file / "synthetic-obsolete-path.conf"
    virtual = TreeRow(RowKind.TAG, "synthetic-virtual-label", "", children=[host])
    for query in ("group:synthetic-obsolete-path", "group:synthetic-virtual-label", "synthetic-obsolete-path"):
        assert find(query, virtual).rows == []


@pytest.mark.parametrize("term", ["n", "ss", "…", "<", "10.60.110.11"])
def test_ordinary_alias_fast_path_agrees_with_full_matcher(term):
    hosts = [
        row(f"nß…<{term}", term, parent="N<&>", child="ß-Group/Folder/Near"),
        row(f"{term}-nß…<", "long.invalid", parent="Hidden", child="Upper/ß-Node/Inner/Last"),
        row(term, "other.invalid", parent=f"{term}-Team", child="Middle/Leaf"),
    ]
    fast = find(term, *hosts)
    repeated = find(f"{term} {term}", *hosts)
    assert fast.rows == repeated.rows and fast.count == 3
    assert fast.matches == repeated.matches


def test_ordinary_alias_path_skips_group_and_metadata_candidate_enumeration(monkeypatch):
    from ophion.gtkui.controllers import search_results

    unexpected = Mock(side_effect=AssertionError("unnecessary field enumeration"))
    monkeypatch.setattr(search_results, "_group_values", unexpected)
    monkeypatch.setattr(search_results, "_match", unexpected)
    host = row("n-host", parent="N-Parent", child="Leaf/Nest")
    info = find("n", host).matches[identity(host)]
    assert [info.subtitle[a:b] for a, b in info.secondary_ranges] == ["N", "n", "N"]
    unexpected.assert_not_called()


def test_legacy_plain_fields_and_combined_contiguous_text_remain_searchable():
    from ophion.gtkui.controllers.tree_controller import search_text_for_host

    host = row("Runner", "node.example.invalid", protocol="sftp", options={
        "user": "Developer", "tags": "blue,Cluster", "ProxyJump": "ops@[fe80::b%eth0]:2222",
    })
    legacy = search_text_for_host(host.host, "Developer")
    for query in ("runner", "example.invalid", "developer", "blue,clu", "fe80::b%eth0",
                  "ops@[fe80::b%eth0]:2222", "sftp", "runner node.example", "developer blue,cluster"):
        assert query in legacy
        assert find(query, host).rows == [host]


def test_prepared_group_predicate_agrees_across_ordinary_and_general_paths():
    ports = callbacks()
    for term in ("n", "ss", "…"):
        simple = SearchQuery(term, False, **ports)
        general = SearchQuery(f"{term} {term}", False, **ports)
        for parent, child in (("Nope", ""), ("Team", "a/ß/…"), ("Team", "A/B/C")):
            assert simple.accept_group(parent, child) == general.accept_group(parent, child)


def test_legacy_ipv4_mapped_jump_literal():
    host = row(options={"proxyjump": "ops@[::ffff:192.0.2.1]:2222"})
    assert find("192.0.2.1", host).rows == [host]


@pytest.mark.parametrize("tree_mode", [False, True])
@pytest.mark.parametrize("store_id", ["", "same-store-id"])
def test_shared_prefix_collision_preserves_each_hosts_match(tree_mode, store_id):
    personal = row(parent="[Shared] Ops", identity=store_id, options={"user": "needle-user"})
    shared = row(parent="Ops", shared=True, identity=store_id, options={"tags": "needle-tag"})
    assert personal.key == shared.key
    result = find("needle", personal, shared, tree=tree_mode)
    assert result.count == 2 and len(result.rows) == 2
    assert set(result.matches) == {identity(personal), identity(shared)}
    first = result.matches[identity(personal)]
    second = result.matches[identity(shared)]
    assert first.favorite and not second.favorite
    assert "needle-user" in first.subtitle and "needle-tag" in second.subtitle
    assert [first.subtitle[a:b] for a, b in first.secondary_ranges] == ["needle"]
    assert [second.subtitle[a:b] for a, b in second.secondary_ranges] == ["needle"]


@pytest.mark.parametrize("tree_mode", [False, True])
def test_exact_source_parent_strips_one_display_prefix_only_for_shared_inventory(tree_mode):
    shared = row(parent="Ops", shared=True)
    personal_literal = row(parent="[Shared] Ops")
    shared_literal = row(parent="[Shared] Ops", shared=True)
    hosts = [shared, personal_literal, shared_literal]
    result = find('group:"Ops"', *hosts, tree=tree_mode)
    assert result.rows == [shared] and set(result.matches) == {identity(shared)}
    assert result.matches[identity(shared)].subtitle.startswith("Ops / ")
    literal = find('group:"[Shared] Ops"', *hosts, tree=tree_mode)
    assert {identity(r) for r in literal.rows} == {identity(personal_literal), identity(shared_literal)}
    assert all(match.subtitle.startswith("[Shared] Ops / ") for match in literal.matches.values())


def test_shared_empty_group_exact_query_uses_source_parent():
    shared = TreeRow(RowKind.PARENT, "[Shared] Ops", "[Shared] Ops", shared=True)
    personal = replace(shared, shared=False)
    actual = find('group:"Ops"', personal, shared, tree=True)
    assert actual.count == 0 and [r.shared for r in actual.rows] == [True]
    literal = find('group:"[Shared] Ops"', personal, shared, tree=True)
    assert literal.count == 0 and [r.shared for r in literal.rows] == [False]
