"""Execute the exact export orchestration method with plain ports, never GTK.

AST isolation avoids importing the GTK controller or initializing widgets. Every
document/encryption/write/service boundary is a mock; no export is performed.
"""

import ast
from pathlib import Path
import sqlite3
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from ophion.gtkui.export_scope import ExportScopeUnavailable, capture_selection
from ophion.inventory.store import InventoryError, InventoryUnavailable
from tests.test_export_scope import MemoryRows


@pytest.fixture
def operation(monkeypatch):
    source = Path(__file__).resolve().parents[1] / "ophion/gtkui/controllers/native_transfer.py"
    tree = ast.parse(source.read_text())
    controller = next(node for node in tree.body if isinstance(node, ast.ClassDef)
                      and node.name == "NativeTransferController")
    export = next(node for node in controller.body if isinstance(node, ast.FunctionDef) and node.name == "export")
    builder = Mock(return_value=({}, object()))
    namespace = {"__package__": "ophion.gtkui.controllers", "Path": Path, "_": lambda text: text,
                 "capture_selection": capture_selection, "ExportScopeUnavailable": ExportScopeUnavailable,
                 "InventoryError": InventoryError, "sqlite3": sqlite3,
                 "default_file_name": lambda: "synthetic.ophion", "EXTENSION": ".ophion",
                 "build_export": builder, "app_version": lambda: "test",
                 "attach_environments": Mock(return_value={}), "normalize_color": Mock(),
                 "registry_of": lambda _win: SimpleNamespace(items=[]), "dump_document": Mock(return_value=b""),
                 "encrypt_document": Mock(), "write_bytes_private": Mock()}
    exec(compile(ast.Module(body=[export], type_ignores=[]), str(source), "exec"), namespace)
    monkeypatch.setattr("ophion.smart_groups.load_smart_groups", lambda: [])
    manager = SimpleNamespace(store=MemoryRows())
    options = object()
    owner = SimpleNamespace(win=SimpleNamespace(manager=manager,
                                               colors=SimpleNamespace(group_colors={}, host_colors={})),
                            busy=False, _store=lambda: manager.store,
                            _selected_group_id=lambda: ("child", "Example / Nested"),
                            _selected_host_ids=lambda: ["h1", "h2"],
                            ask_export=Mock(return_value=("hosts", options, None)),
                            choose_path=Mock(return_value="synthetic.ophion"), notify_error=Mock(),
                            _credential_for=Mock(), _run=Mock(), _exported=Mock(), last_report=None)
    return namespace["export"], owner, namespace


@pytest.mark.parametrize("boundary", ("options", "chooser"))
def test_cancel_does_not_build_or_schedule(operation, boundary):
    run, owner, namespace = operation
    (owner.ask_export if boundary == "options" else owner.choose_path).return_value = None
    run(owner, "hosts")
    namespace["build_export"].assert_not_called()
    namespace["write_bytes_private"].assert_not_called()
    owner._run.assert_not_called()
    owner.notify_error.assert_not_called()


@pytest.mark.parametrize("boundary", ("options", "chooser"))
@pytest.mark.parametrize("change", ("host_deleted", "store_replaced", "manager_replaced", "connection_replaced"))
def test_modal_stale_identity_rejected_before_document(operation, boundary, change):
    run, owner, namespace = operation

    def changed(*_args, **_kwargs):
        manager = owner.win.manager
        if change == "host_deleted":
            del manager.store.hosts["h2"]
        elif change == "store_replaced":
            manager.store = MemoryRows()
        elif change == "manager_replaced":
            owner.win.manager = SimpleNamespace(store=manager.store)
        else:
            manager.store.conn = object()
        return ("hosts", object(), None) if boundary == "options" else "synthetic.ophion"

    (owner.ask_export if boundary == "options" else owner.choose_path).side_effect = changed
    run(owner, "hosts")
    owner.notify_error.assert_called_once()
    namespace["build_export"].assert_not_called()
    owner._run.assert_not_called()
    assert owner.last_report is None


@pytest.mark.parametrize("scope", ("hosts", "groups", "nonsense"))
def test_missing_requested_scope_never_opens_all_dialog(operation, scope):
    run, owner, namespace = operation
    owner._selected_group_id = lambda: (None, "")
    owner._selected_host_ids = lambda: []
    run(owner, scope)
    owner.ask_export.assert_not_called()
    namespace["build_export"].assert_not_called()
    owner.notify_error.assert_called_once()


@pytest.mark.parametrize("scope", ("hosts", "groups", "nonsense"))
def test_dialog_cannot_return_unavailable_scope(operation, scope):
    run, owner, namespace = operation
    owner._selected_group_id = lambda: (None, "")
    owner._selected_host_ids = lambda: []
    owner.ask_export.return_value = (scope, object(), None)
    run(owner, "all")
    namespace["build_export"].assert_not_called()
    owner._run.assert_not_called()
    owner.notify_error.assert_called_once()


@pytest.mark.parametrize("scope", ("all", "groups", "hosts"))
def test_accepted_scope_preserves_options_and_only_schedules_existing_worker(operation, scope):
    run, owner, namespace = operation
    options = object()
    owner.ask_export.return_value = (scope, options, "synthetic-passphrase")
    run(owner, scope)
    arguments = namespace["build_export"].call_args.kwargs
    assert arguments["scope"] == scope
    assert arguments["group_id"] == "child"
    assert arguments["host_ids"] == ["h1", "h2"]
    assert arguments["options"] is options
    assert arguments["credential_for"] is owner._credential_for
    owner._credential_for.assert_not_called()
    owner._run.assert_called_once()
    namespace["encrypt_document"].assert_not_called()
    namespace["write_bytes_private"].assert_not_called()


def test_closed_store_during_initial_selection_shows_safe_error(operation):
    run, owner, namespace = operation
    owner._selected_group_id = Mock(side_effect=InventoryUnavailable("synthetic"))
    run(owner, "all")
    owner.ask_export.assert_not_called()
    namespace["build_export"].assert_not_called()
    assert "synthetic" not in owner.notify_error.call_args.args[0]


def test_exporter_failure_never_schedules_write_or_publishes_report(operation):
    run, owner, namespace = operation
    namespace["build_export"].side_effect = LookupError("Selection unavailable")
    run(owner, "hosts")
    owner._run.assert_not_called()
    assert owner.last_report is None
    owner.notify_error.assert_called_once_with("Selection unavailable")


@pytest.mark.parametrize("boundary", ("options", "chooser"))
@pytest.mark.parametrize("change", ("closing", "busy"))
def test_modal_lifetime_change_stops_before_build_or_schedule(operation, boundary, change):
    run, owner, namespace = operation
    previous_report = owner.last_report = object()

    def changed(*_args, **_kwargs):
        if change == "closing":
            owner.win.closing = True
        else:
            owner.busy = True
        return ("hosts", object(), None) if boundary == "options" else "synthetic.ophion"

    (owner.ask_export if boundary == "options" else owner.choose_path).side_effect = changed
    run(owner, "hosts")
    if boundary == "options":
        owner.choose_path.assert_not_called()
    namespace["build_export"].assert_not_called()
    namespace["write_bytes_private"].assert_not_called()
    owner._run.assert_not_called()
    owner._exported.assert_not_called()
    owner.notify_error.assert_not_called()
    assert owner.last_report is previous_report


@pytest.mark.parametrize("error", (InventoryUnavailable("synthetic-internal-detail"),
                                  sqlite3.OperationalError("synthetic-internal-detail"),
                                  OSError("synthetic-internal-detail")))
def test_expected_build_failure_is_contextual_and_preserves_previous_report(operation, error):
    run, owner, namespace = operation
    previous_report = owner.last_report = object()
    namespace["build_export"].side_effect = error
    run(owner, "hosts")
    namespace["attach_environments"].assert_not_called()
    namespace["write_bytes_private"].assert_not_called()
    owner._run.assert_not_called()
    owner._exported.assert_not_called()
    owner.notify_error.assert_called_once_with(
        "The export could not be prepared because the inventory is unavailable. Try again.")
    assert owner.last_report is previous_report
