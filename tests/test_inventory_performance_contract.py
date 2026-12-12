"""Rebuild optimizations retain complete rows, current identities and native semantics."""
from copy import deepcopy
from dataclasses import fields, replace
from types import SimpleNamespace
from unittest import mock

import pytest

from ophion.config import HostEntry
from ophion.environments import Environment, EnvironmentRegistry, EnvironmentSettings
from ophion.gtkui.constants import RowKind, TreeColumn
from ophion.gtkui.controllers.env_grouping import environment_rows, scope_key, view_key
from ophion.gtkui.controllers.tree_controller import TreeRow


def host_row(alias="same", *, shared=False, scope="", identity=""):
    parent = "[Shared] fleet" if shared else "fleet"
    host = HostEntry(alias, {"hostname": f"{alias}.invalid", "tags": "synthetic"},
                     parent_group="fleet", child_group="nested/hosts", id=identity,
                     metadata={"environment": "prod", "notes": "synthetic note"})
    return TreeRow(RowKind.HOST, alias, parent, "nested/hosts", alias, host,
                   search=f"{alias} synthetic", color="#123456", status="connected",
                   tooltip="full synthetic metadata", shared=shared, read_only=shared,
                   file_backed=not bool(identity), env_scope=scope)


def registry():
    return EnvironmentRegistry(EnvironmentSettings(items=[
        Environment("Production", "#CC0000", "PROD", True, ("prod",)),
        Environment("Staging", "#AA8800", "STG")]))


@pytest.fixture
def view():
    from gi.repository import Gtk
    from ophion.gtkui.views.session_tree import SessionTreeView

    assert Gtk.init_check()[0], "run this native contract through tools/run_gtk_tests.py"
    result = SessionTreeView()
    yield result
    result.destroy()


def test_empty_selection_never_looks_up_rows_but_still_deselects():
    from ophion.gtkui.controllers.tree import TreeController, _selection_path

    owner = SimpleNamespace(win=None, select_path=mock.Mock())
    assert _selection_path(owner, "", {}) is None
    TreeController.restore_selection(owner, "", {})
    owner.select_path.assert_called_once_with(None, reveal=False)


@pytest.mark.parametrize("shared", [False, True])
@pytest.mark.parametrize("store", [False, True])
def test_index_keeps_first_real_occurrence_and_each_scoped_occurrence(view, store, shared):
    rows = [host_row(shared=shared, identity="uuid-synthetic" if store else "",
                     scope=scope_key("favorite", str(i))) for i in range(2)]
    returned = view.populate(rows)
    with mock.patch.object(view.store, "foreach", side_effect=AssertionError("indexed hit scanned model")):
        assert view.row_path("host", rows[0].parent, rows[0].child, "same").to_string() == "0"
        assert view.row_path("host", rows[0].parent, rows[0].child).to_string() == "0"
        for index, row in enumerate(rows):
            assert view.row_path(*view_key(row), row.alias).to_string() == str(index)
    assert view.store.get_path(returned[rows[0].key]).to_string() == "1"  # existing return contract
    assert [view.store.get_path(it).to_string() for it in view.iter_host_rows(rows[0].key)] == ["0", "1"]


def test_population_generation_replaces_index_and_current_host_value(view):
    old = host_row("old", identity="uuid-stable")
    view.populate([old])
    previous = view._row_index
    new = host_row("renamed", identity="uuid-stable")
    view.populate([new])
    assert view._row_index is not previous
    assert view.row_path("host", old.parent, old.child, old.alias) is None
    with mock.patch.object(view.store, "foreach", side_effect=AssertionError("new generation missing")):
        path = view.row_path("host", new.parent, new.child, new.alias)
        assert view.store[path][TreeColumn.HOST] is new.host
    view.populate([])
    assert not view._row_index
    assert view.row_path("host", new.parent, new.child, new.alias) is None


@pytest.mark.parametrize("mutation", ["prepend", "remove", "reorder", "rename"])
def test_native_mutations_preserve_first_match(view, mutation):
    from ophion.gtkui.views.environment_rows import row_values

    rows = [host_row(identity=f"uuid-{i}") for i in range(2)]
    if mutation == "rename":
        rows[0] = host_row("different", identity="uuid-0")
    view.populate(rows)
    model = view.store
    first, second = model.get_iter("0"), model.get_iter("1")
    if mutation == "prepend":
        earlier = host_row(identity="uuid-prepended")
        model.prepend(None, row_values(earlier, earlier.host))
        expected = earlier.host
    elif mutation == "remove":
        model.remove(first)
        expected = rows[1].host
    elif mutation == "reorder":
        model.move_before(second, first)
        expected = rows[1].host
    else:
        model.set_value(first, TreeColumn.ALIAS, "same")
        expected = rows[0].host
    path = view.row_path("host", "fleet", "nested/hosts", "same")
    assert path.to_string() == "0"
    assert model[path][TreeColumn.HOST] is expected
    assert not view._row_index


def test_supplied_native_store_and_model_replacement_fall_back(view):
    from ophion.gtkui.views.environment_rows import row_values
    from ophion.gtkui.views.session_tree import new_tree_store

    row = host_row()
    view.store.append(None, row_values(row, row.host))
    assert view.row_path("host", row.parent, row.child, row.alias).to_string() == "0"
    view.populate([row])
    model = new_tree_store()
    model.append(None, row_values(row, row.host))
    view.set_model(model)
    assert not view._row_index
    assert view.row_path("host", row.parent, row.child, row.alias).to_string() == "0"


def test_index_hooks_are_absent_during_population_and_released_on_destroy(view):
    from ophion.gtkui.views import session_tree

    original = session_tree._index_row
    observations = []

    def inspect(index, row, tree_iter):
        observations.append(tuple(view._row_index_handlers))
        return original(index, row, tree_iter)

    with mock.patch.object(session_tree, "_index_row", inspect):
        view.populate([host_row()])
        first_handlers = list(view._row_index_handlers)
        view.populate([host_row("second")])
    assert observations == [(), ()]
    assert all(not model.handler_is_connected(handler) for model, handler in first_handlers)
    handlers = list(view._row_index_handlers)
    assert len(handlers) == 4
    view.destroy()
    assert all(not model.handler_is_connected(handler) for model, handler in handlers)


def test_native_values_copy_each_host_and_clear_group_values(view):
    first, second = host_row("first"), host_row("second")
    parent = TreeRow(RowKind.PARENT, "fleet", "fleet", children=[first, second])
    empty = TreeRow(RowKind.PARENT, "empty", "empty")
    view.populate([parent, empty])
    model = view.store
    assert model["0"][TreeColumn.HOST] is None
    assert model["0:0"][TreeColumn.HOST] is first.host
    assert model["0:1"][TreeColumn.HOST] is second.host
    assert model["1"][TreeColumn.HOST] is None
    saved = first.host
    first.host.options["hostname"] = "updated.invalid"
    first.host = HostEntry("replacement")
    assert model["0:0"][TreeColumn.HOST] is saved
    assert model["0:0"][TreeColumn.HOST].options["hostname"] == "updated.invalid"
    assert model["0:1"][TreeColumn.HOST] is second.host
    view.populate([parent, empty])
    assert model["0:0"][TreeColumn.HOST] is first.host
    assert model["1"][TreeColumn.HOST] is None


@pytest.mark.parametrize("grouped", [False, True])
@pytest.mark.parametrize("shared", [False, True])
def test_decoration_copies_all_fields_and_children_without_copying_host(grouped, shared):
    leaf = host_row(shared=shared, identity="uuid-synthetic")
    root = TreeRow(RowKind.PARENT, "fleet", leaf.parent, children=[leaf], count=1,
                   color="#654321", tooltip="one host", read_only=shared)
    before = deepcopy(root)
    result = environment_rows([root], registry(), TreeRow, grouped=grouped)
    actual = next(row for top in result for row in top.walk() if row.kind is RowKind.HOST)
    assert root == before
    assert actual is not leaf and actual.host is leaf.host
    assert actual.children is not leaf.children
    changed = {"env_name", "env_color", "env_badge", "env_scope", "tooltip", "children"}
    for item in fields(TreeRow):
        if item.name not in changed:
            assert getattr(actual, item.name) == getattr(leaf, item.name), item.name
    assert (actual.env_name, actual.env_color, actual.env_badge) == ("Production", "#CC0000", "PROD")
    assert actual.tooltip == leaf.tooltip + "\nEnvironment: Production"
    actual.children.append(host_row("added"))
    assert leaf.children == []
    copied_root = next(row for top in result for row in top.walk() if row.kind is RowKind.PARENT)
    assert copied_root.children is not root.children


def test_decoration_resolves_current_metadata_and_registry_each_call():
    rows = [host_row("first"), host_row("second")]
    environments = registry()
    with mock.patch.object(environments, "resolve", wraps=environments.resolve) as resolve:
        initial = environment_rows(rows, environments, TreeRow)
        assert resolve.call_count == 1  # shared raw value within this rebuild only
        rows[0].host.metadata["environment"] = "Staging"
        rows[1].host.metadata["environment"] = "unknown"
        current = environment_rows(rows, environments, TreeRow)
        assert resolve.call_count == 3
    assert [row.env_name for row in initial] == ["Production", "Production"]
    assert [row.env_name for row in current] == ["Staging", ""]
    updated = EnvironmentRegistry(EnvironmentSettings(items=[Environment("Staging", "#008800", "NEW")]))
    latest = environment_rows(rows, updated, TreeRow)
    assert (latest[0].env_color, latest[0].env_badge) == ("#008800", "NEW")


@pytest.mark.parametrize("store", [False, True])
def test_actual_backend_rebuild_preserves_selected_identity_and_live_metadata(store):
    from tests.gtk_window_fixture import WindowSandbox
    from ophion.inventory.openssh import iter_hosts

    sandbox = WindowSandbox(store=store)
    try:
        win = sandbox.window
        host = next(h for h in iter_hosts(win.manager.tree) if h.alias == "web-01")
        win.tree.select_host(host.parent_group, host.child_group, host.alias)
        changed = replace(host, options={**host.options, "hostname": "fresh.invalid"},
                          metadata={**host.metadata, "environment": "Staging"})
        ok, message = win.manager.update_host(host.parent_group, host.child_group, host.alias, changed)
        assert ok, message
        win.tree.rebuild(refresh=True)
        kind, data = win.tree.current_item()
        assert kind == "host" and data["alias"] == host.alias
        if store:
            assert data["host_id"] == host.id
        path = win.tree_view.row_path("host", host.parent_group, host.child_group, host.alias)
        assert "fresh.invalid" in win.tree_store[path][TreeColumn.SEARCH]
        assert "fresh.invalid" in win.tree_store[path][TreeColumn.TOOLTIP]
        assert win.tree_view.environment_row(path).env_name == "Staging"
    finally:
        sandbox.close()


def _previous_kind(value):
    from enum import Enum

    raw = value.value if isinstance(value, Enum) else value
    try:
        return RowKind(str(raw))
    except ValueError:
        return None


def _previous_icon(kind, expanded, read_only, file_backed_group, selected, has_children, protocol):
    """Pre-optimization pure mapping, retained as an exhaustive equivalence oracle."""
    from ophion import protocols
    from ophion.gtkui.constants import Icons
    from ophion.gtkui.tree_icons import TreeIcon

    row_kind = _previous_kind(kind)
    if row_kind is RowKind.ENVIRONMENT:
        return TreeIcon(Icons.TILE)
    if row_kind is RowKind.TAG:
        return TreeIcon(Icons.TAG)
    if row_kind is RowKind.HOST:
        connection = protocols.get(protocol) if protocol else None
        family = connection.family if connection is not None else ""
        name = {"transfer": Icons.TRANSFER, "desktop": Icons.DESKTOP}.get(family, Icons.HOST)
        return TreeIcon(name, lock=bool(read_only))
    if (_previous_kind(kind) is RowKind.CHILD) if file_backed_group is None else file_backed_group:
        return TreeIcon(Icons.FILE_CONF)
    return TreeIcon(Icons.FOLDER_OPEN if expanded and has_children else Icons.FOLDER)


def test_kind_and_icon_equivalence_for_all_roles_flags_and_protocols():
    from enum import Enum
    from itertools import product
    from ophion.gtkui.tree_icons import tree_icon_for

    class Other(Enum):
        HOST = "host"
        CHILD = "child"
        UNKNOWN = "future"

    values = [*RowKind, *(kind.value for kind in RowKind), *Other,
              "future", "", " HOST ", None, False, 12, [], {}]
    for value in values:
        assert RowKind.coerce(value) is _previous_kind(value)
        for expanded, read_only, file_backed, selected, children, protocol in product(
                (False, True), (False, True), (None, False, True), (False, True), (False, True),
                ("", "ssh", "sftp", "ftp", "rdp", "future-protocol", " RDP ")):
            expected = _previous_icon(value, expanded, read_only, file_backed, selected, children, protocol)
            actual = tree_icon_for(value, expanded, read_only, file_backed,
                                   selected=selected, has_children=children, protocol=protocol)
            assert actual == expected, (value, expanded, read_only, file_backed, selected, children, protocol)


def test_icon_protocol_family_is_resolved_live(monkeypatch):
    from ophion import protocols
    from ophion.gtkui.constants import Icons
    from ophion.gtkui.tree_icons import tree_icon_for

    monkeypatch.setattr(protocols, "_KINDS", dict(protocols._KINDS))
    custom = protocols.ConnectionKind("synthetic-live", "Synthetic", "SYN", "unused", 10000, family="transfer")
    for family, expected in (("transfer", Icons.TRANSFER), ("desktop", Icons.DESKTOP), ("shell", Icons.HOST)):
        protocols.register(replace(custom, family=family))
        assert tree_icon_for(RowKind.HOST, protocol=custom.id).name == expected
        assert tree_icon_for(RowKind.HOST, read_only=True, protocol=custom.id).lock
    protocols._KINDS.pop(custom.id)
    assert tree_icon_for(RowKind.HOST, protocol=custom.id).name == Icons.HOST


def test_reused_icons_are_frozen_and_have_no_theme_or_selection_state():
    from dataclasses import FrozenInstanceError
    from ophion.gtkui.tree_icons import icon_color, tree_icon_for
    from ophion.gtkui.theme.tokens import DARK, LIGHT

    for kind in RowKind:
        for protocol in ("ssh", "rdp", "sftp"):
            for locked in (False, True):
                icon = tree_icon_for(kind, read_only=locked, protocol=protocol)
                assert icon is tree_icon_for(kind, read_only=locked, selected=True, protocol=protocol)
                with pytest.raises(FrozenInstanceError):
                    icon.lock = not icon.lock
                assert icon_color(DARK, icon) == DARK.icon_default
                assert icon_color(LIGHT, icon) == LIGHT.icon_default
                assert icon_color(DARK, icon, "#123456") == "#123456"
                assert icon.lock == (locked and kind is RowKind.HOST)


def test_file_backed_helper_remains_patchable_and_receives_coerced_kind():
    from ophion.gtkui import tree_icons
    from ophion.gtkui.constants import Icons

    with mock.patch.object(tree_icons, "file_backed", return_value=True) as file_backed:
        assert tree_icons.tree_icon_for("parent").name == Icons.FILE_CONF
        file_backed.assert_called_once_with(RowKind.PARENT)
    with mock.patch.object(tree_icons, "file_backed", side_effect=AssertionError("explicit override ignored")):
        assert tree_icons.tree_icon_for("child", file_backed_group=False).name == Icons.FOLDER
