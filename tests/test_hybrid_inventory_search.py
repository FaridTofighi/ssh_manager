"""Exercise the shared search projection through the real Sidebar and window controllers."""
from unittest.mock import Mock, patch

import pytest

from ophion.gtkui.constants import RowKind, TreeColumn
from tests import gtk_window_fixture as fixture


pytestmark = pytest.mark.skipif(not fixture.display_available(), reason="requires GTK display")


@pytest.fixture(params=[False, True], ids=["folder", "store"])
def window(request):
    hosts = {
        "Fleet/Gitlab/Platform/runners.conf":
            "Host alpha\n Hostname 10.60.110.111\n Tags runners\n"
            "Host exact-runner\n Hostname 10.60.110.11\n Tags runners\n",
        "Other/Nodes/cloud.conf": "Host twin\n Hostname 10.60.110.11\n User debian\n",
    }
    with patch.dict(fixture.SAMPLE, hosts):
        sandbox = fixture.WindowSandbox(store=request.param)
    try:
        yield sandbox.window
    finally:
        sandbox.close()


def search(win, query):
    entry = win._sidebar.search_entry
    entry.set_text(query)
    entry.emit("search-changed")


def rows(win):
    return [(r[TreeColumn.KIND], r[TreeColumn.ALIAS]) for r in win.tree_store]


def test_scoped_results_ranking_multi_selection_and_action_targets(window):
    sidebar, tree = window._sidebar, window.tree
    tree.select_parent_group("Fleet")
    browsing = tree.current_item()
    expanded = set(window.tree_view.expanded_keys)
    search(window, "10.60.110.11")
    assert rows(window) == [("host", "exact-runner"), ("host", "twin"), ("host", "alpha")]
    assert sidebar.count_chip.get_text() == "3"
    assert tree.current_item() == ("", {})
    view = window.tree_view
    selection = view.get_selection()
    selection.select_path(0)
    selection.select_path(1)
    selected = tree.selected_hosts()
    targets = window.multirun.matching_hosts()
    assert len(targets) == 3 and len(selected) == 2
    sidebar.search_controls.tree_button.set_active(True)
    assert rows(window)[0][0] == RowKind.PARENT.value
    assert {id(h) for h in tree.selected_hosts()} == {id(h) for h in selected}
    assert {id(h) for h in window.multirun.matching_hosts()} == {id(h) for h in targets}
    assert sidebar.count_chip.get_text() == "3"
    sidebar.search_controls.exact_button.set_active(True)
    assert {id(h) for h in window.multirun.matching_hosts()} == {id(h) for h in selected}
    search(window, "  ")
    assert not sidebar.search_controls.active
    assert tree.current_item() == browsing and view.expanded_keys == expanded
    search(window, "ip:10.60.110.11")
    assert not sidebar.search_controls.tree_mode and not sidebar.search_controls.exact
    assert len(rows(window)) == 2


def test_saved_filter_and_invalid_queries_do_not_broaden_targets(window):
    sidebar = window._sidebar
    sidebar.filter_entry.set_text("tag:runners")
    search(window, 'ip:10.60.110.11')
    assert rows(window) == [("host", "exact-runner")]
    for query in ('ip:', 'unsupported:abc', 'name:"runner'):
        search(window, query)
        assert not rows(window) and sidebar.search_controls.error.get_visible()
        assert sidebar.count_chip.get_text() == "0"
        assert window.multirun.matching_hosts() == []
    sidebar.search_controls.clear_query()
    assert window.tree.filter_query == "tag:runners"
    assert {h.alias for h in window.multirun.matching_hosts()} == {"alpha", "exact-runner"}


def test_search_selection_is_local_and_retains_existing_session(window, monkeypatch):
    tree = window.tree
    host = tree.find_host_by_alias("exact-runner")
    tab = window.terminal_tabs.new_terminal(host, autostart=False)
    terminal = tab._terminal
    # Explicit selection normally permits the existing host-page latency probe.
    # Search and its restore path may display cached facts but cannot initiate IO.
    window.host_page.latency.enabled = True
    blocked = Mock(side_effect=AssertionError("Unexpected network or session action"))
    monkeypatch.setattr(window.host_page.latency, "request", blocked)
    monkeypatch.setattr(window.sessions, "open_hosts", blocked)
    search(window, "group:Gitlab")
    tree.select_host(host.parent_group, host.child_group, host.alias)
    window.host_page._refresh_latency_tick()
    assert tree.selected_host() is host and window.host_page.build_content().kind == "host"
    search(window, "absent")
    search(window, "")
    assert window.terminal_tabs.current_tab() is tab and tab._terminal is terminal
    blocked.assert_not_called()


def test_query_only_edits_reuse_browsing_rows_until_inventory_changes(window, monkeypatch):
    sidebar, tree = window._sidebar, window.tree
    tree.rebuild()
    metadata = Mock(wraps=window.creds.password_summary)
    monkeypatch.setattr(window.creds, "password_summary", metadata)
    search(window, "exact-runner")
    search(window, "ip:10.60.110.11")
    sidebar.search_controls.tree_button.set_active(True)
    search(window, "")
    metadata.assert_not_called()
    host = tree.find_host_by_alias("exact-runner")
    tree.set_host_status(host, "failed")
    search(window, "exact-runner")
    assert metadata.called
    assert window.tree_store[0][TreeColumn.STATUS] == "failed"
    host.options["hostname"] = "192.0.2.44"
    tree.rebuild()
    search(window, "ip:192.0.2.44")
    assert rows(window) == [("host", "exact-runner")]


def test_reveal_and_macro_navigation_are_local(window, monkeypatch):
    from ophion.gtkui.controllers import search_navigation
    from ophion.gtkui.sidebar_views import SidebarViewId

    sidebar, tree = window._sidebar, window.tree
    window.host_page.latency.enabled = True
    blocked = Mock(side_effect=AssertionError("Navigation started a network operation"))
    monkeypatch.setattr(window.host_page.latency, "request", blocked)
    search(window, "name:exact-runner")
    host = tree.find_host_by_alias("exact-runner")
    tree.select_host(host.parent_group, host.child_group, host.alias)
    assert search_navigation.reveal(tree, tree.current_item())
    assert tree.selected_host() is host and search_navigation.can_return(tree)
    blocked.assert_not_called()
    sidebar.show_tool(SidebarViewId.MACROS)
    assert not search_navigation.can_return(tree)
    assert not sidebar.search_controls.return_button.get_visible()


def test_run_on_matches_during_pending_query_never_uses_the_old_target_set(window):
    search(window, "group:Gitlab")
    assert len(window.multirun.matching_hosts()) == 2
    window._sidebar.search_entry.set_text("ip:10.60.110.11")
    assert window.multirun.matching_hosts() == []
    window._sidebar.search_entry.emit("search-changed")
    assert {h.alias for h in window.multirun.matching_hosts()} == {"exact-runner", "twin"}
