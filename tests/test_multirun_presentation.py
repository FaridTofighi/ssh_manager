"""Pure Run Command metadata and target guards; no GTK, jobs, sockets or subprocesses."""

import ast
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from ophion.config import HostEntry
from ophion.gtkui.multirun_context import (
    TargetsChanged, close_run_dialog, confirmed_targets, ensure_target_unchanged, guarded_connection,
)
from ophion.gtkui.multirun_presentation import folder_paths, host_matches, result_fields
from ophion.inventory.store import InventoryError
from ophion.multirun import engine as R
from ophion.multirun.safety import needs_confirmation


@pytest.mark.parametrize("query,tag,protocol,ssh_only,expected", [
    ("", "", "ssh", True, True),
    (" ALPHA ", "", "ssh", True, True),
    ("example.test", "", "ssh", True, True),
    ("missing", "", "ssh", True, False),
    ("", " WEB ", "ssh", True, True),
    ("", "we", "ssh", True, False),
    ("", "web,prod", "ssh", True, True),
    ("alpha", "prod", "sftp", True, False),
    ("alpha", "prod", "sftp", False, True),
    ("missing", "prod", "ssh", True, False),
    ("alpha", "missing", "ssh", True, False),
])
def test_target_filter_preserves_existing_normalization(query, tag, protocol, ssh_only, expected):
    assert host_matches("alpha example.test", ",web,prod,", protocol, query, tag, ssh_only) is expected


@pytest.mark.parametrize("status", [
    R.QUEUED, R.RUNNING, R.SUCCESS, R.FAILED, R.TIMEOUT, R.AUTH_FAILED,
    R.HOST_KEY_CHANGED, R.HOST_KEY_UNKNOWN, R.UNREACHABLE, R.CANCELLED, R.SKIPPED,
])
def test_result_identity_has_truthful_state_and_completed_duration(status):
    result = R.HostResult("k", "example", "Group/Sub", status=status, duration=1.25)
    fields = dict(result_fields(result))
    assert fields["Host"] == "example"
    assert fields["Group"] == "Group/Sub"
    assert fields["Status"] == R.status_label(result)
    assert fields["Exit"] == ""
    assert fields["Time"] == ("1.2 s" if result.finished and status != R.SKIPPED else "")


def test_result_inspector_never_serializes_output_or_transport_details():
    class NotMetadata:
        def __str__(self):
            raise AssertionError("transport objects must not enter the metadata inspector")

    result = R.HostResult("k", "<b>Example & ü</b>", "Folder & path", status=R.FAILED,
                          exit_code=12, stdout="synthetic-output", stderr="synthetic-error",
                          message="synthetic-reason", hint="synthetic-hint", host_key_error=NotMetadata())
    fields = dict(result_fields(result))
    assert fields == {"Host": "<b>Example & ü</b>", "Group": "Folder & path",
                      "Status": "Failed (exit 12)", "Exit": "12", "Time": "0.0 s"}
    assert result.stdout == "synthetic-output"
    assert result_fields(None) == ()


def target():
    return R.Target("saved-id", "example", "example.test", port=2222, user="demo", group="Group")


def host():
    return HostEntry("example", options={"HostName": "example.test", "Port": "2222", "User": "demo"})


@pytest.mark.parametrize("changed", [
    {"hostname": "other.test"}, {"port": 22}, {"user": "other"}, {"protocol": "sftp"},
    {"alias": "renamed"}, {"key": "other-id"}, {"group": "Other"},
])
def test_modal_revalidation_rejects_each_changed_target_field(changed):
    before = target()
    resolve = Mock(side_effect=[[before], [replace(before, **changed)]])
    with pytest.raises(TargetsChanged):
        confirmed_targets((before.key,), "synthetic-command", resolve, lambda *_: True, lambda: True)
    assert resolve.call_args_list[0].args == ((before.key,),)
    assert resolve.call_args_list[1].args == ((before.key,),)


def test_modal_revalidation_rejects_removed_target():
    resolve = Mock(side_effect=[[target()], []])
    with pytest.raises(TargetsChanged):
        confirmed_targets((target().key,), "synthetic-command", resolve, lambda *_: True, lambda: True)


@pytest.mark.parametrize("targets,accepted", [([], True), ([target()], False)])
def test_empty_or_cancelled_review_never_revalidates_or_runs(targets, accepted):
    resolve = Mock(return_value=targets)
    approve = Mock(return_value=accepted)
    assert confirmed_targets((target().key,), "synthetic-command", resolve, approve, lambda: True) is None
    assert resolve.call_count == 1
    assert approve.call_count == bool(targets)


def test_retry_keys_are_captured_and_never_broadened_by_modal_callback():
    keys = [target().key]
    resolve = Mock(return_value=[target()])

    def approve(targets, _command):
        keys.append("unreviewed")
        targets.append(replace(target(), key="unreviewed"))
        return True

    assert confirmed_targets(keys, "synthetic-command", resolve, approve, lambda: True) == [target()]
    assert [call.args for call in resolve.call_args_list] == [((target().key,),), ((target().key,),)]


def test_modal_owner_or_selection_change_aborts_before_reresolution():
    resolve = Mock(return_value=[target()])
    with pytest.raises(TargetsChanged):
        confirmed_targets((target().key,), "synthetic-command", resolve, lambda *_: True, lambda: False)
    assert resolve.call_count == 1


@pytest.mark.parametrize("option,value", [("HostName", "other.test"), ("Port", "22"), ("User", "other")])
def test_resolved_endpoint_change_is_rejected(option, value):
    entry = host()
    entry.options[option] = value
    with pytest.raises(TargetsChanged):
        ensure_target_unchanged(target(), entry)


def test_protocol_change_is_rejected_and_matching_identity_is_retained():
    entry = host()
    assert ensure_target_unchanged(target(), entry) is entry
    entry.protocol = "sftp"
    with pytest.raises(TargetsChanged):
        ensure_target_unchanged(target(), entry)


def controller_double():
    manager = SimpleNamespace(store=object(), base_dir="synthetic-inventory")
    return SimpleNamespace(win=SimpleNamespace(manager=manager), connect=Mock(return_value="transport"))


@pytest.mark.parametrize("change", ["manager", "store", "base"])
def test_job_source_replacement_fails_before_delegate(change):
    controller = controller_double()
    connect = guarded_connection(controller)
    if change == "manager":
        controller.win.manager = SimpleNamespace(store=connect.store, base_dir=connect.base_dir)
    elif change == "store":
        controller.win.manager.store = object()
    else:
        controller.win.manager.base_dir = "other-inventory"
    assert not connect.current()
    with pytest.raises(TargetsChanged):
        connect(target(), 3.5)
    controller.connect.assert_not_called()


def test_guarded_connection_delegates_current_target_without_credentials_or_caching():
    controller = controller_double()
    connect = guarded_connection(controller)
    assert connect(target(), 3.5) == "transport"
    controller.connect.assert_called_once_with(target(), 3.5)
    assert connect.manager is controller.win.manager
    assert connect.store is controller.win.manager.store
    assert not {"password", "username", "credential"}.intersection(vars(connect))


@pytest.mark.parametrize("count,command,expected", [(5, "uptime", False), (6, "uptime", True),
                                                   (1, "reboot", True)])
def test_confirmation_threshold_and_dangerous_pattern_policy_remains(count, command, expected):
    assert needs_confirmation(count, command) is expected


@pytest.mark.parametrize("change", ["endpoint", "protocol", "effective-user", "removed"])
def test_controller_refuses_retarget_before_password_or_backend(monkeypatch, change):
    from ophion.gtkui.controllers.multirun import MultiRunController

    entry = host()
    resolved = host()
    if change == "endpoint":
        resolved.options["HostName"] = "other.test"
    elif change == "protocol":
        resolved.protocol = "sftp"
    elif change == "effective-user":
        resolved.options["User"] = "other"
    creds = SimpleNamespace(host_with_resolved_identity=Mock(return_value=resolved), resolve_password=Mock())
    controller = MultiRunController(SimpleNamespace(creds=creds))
    controller.host_by_key = Mock(return_value={} if change == "removed" else {target().key: entry})
    backend = Mock(side_effect=AssertionError("no backend should be constructed"))
    monkeypatch.setattr("ophion.transfer.sftp.backend_for", backend)
    with pytest.raises(LookupError):
        controller.connect(target(), 5)
    creds.resolve_password.assert_not_called()
    backend.assert_not_called()


def test_nested_folder_placement_shares_ancestors_and_keeps_same_named_leaves_distinct():
    paths = folder_paths(["west/app", "east/app", "east", "west/app/data", ""])
    assert paths == (("east", "", "east"), ("east/app", "east", "app"),
                     ("west", "", "west"), ("west/app", "west", "app"),
                     ("west/app/data", "west/app", "data"))
    assert len({path for path, _, _ in paths}) == len(paths)


def test_folder_case_and_unicode_identity_are_not_normalized_or_merged():
    paths = folder_paths(["North/app", "north/app", "北/应用"])
    assert {path for path, _, _ in paths} == {"North", "North/app", "north", "north/app", "北", "北/应用"}


def test_folder_placement_is_parent_first_for_large_inventory_and_root_hosts():
    paths = folder_paths([""] + [f"region/service-{index}/node" for index in range(1200)])
    seen = {""}
    for path, parent, _label in paths:
        assert parent in seen
        assert path not in seen
        seen.add(path)
    assert len(paths) == 2401


def test_full_folder_path_can_find_hosts_without_matching_alias():
    assert host_matches("example example.test inventory/region/service", ",web,", "ssh",
                        "REGION/SERVICE", "web", True)


def test_same_store_reopened_connection_is_rejected():
    controller = controller_double()
    controller.win.manager.store = SimpleNamespace(conn=object())
    connect = guarded_connection(controller)
    controller.win.manager.store.conn = object()
    with pytest.raises(TargetsChanged):
        connect(target(), 5)
    controller.connect.assert_not_called()


@pytest.mark.parametrize("already_closed", [False, True])
def test_closed_store_is_unavailable_without_reopening(already_closed):
    class Store:
        closed = already_closed

        @property
        def conn(self):
            if self.closed:
                raise InventoryError("synthetic closed store")
            return self

    controller = controller_double()
    store = controller.win.manager.store = Store()
    connect = guarded_connection(controller)
    store.closed = True
    assert not connect.current()
    with pytest.raises(TargetsChanged):
        connect(target(), 5)
    controller.connect.assert_not_called()


def test_owner_closing_prevents_future_worker_connection():
    controller = controller_double()
    connect = guarded_connection(controller)
    controller.win.closing = True
    with pytest.raises(TargetsChanged):
        connect(target(), 5)
    controller.connect.assert_not_called()


def source_start():
    """Compile the actual coordinator method without importing GTK or a dialog class."""
    path = Path(__file__).parents[1] / "ophion/gtkui/dialogs/multirun.py"
    module = ast.parse(path.read_text())
    cls = next(node for node in module.body if isinstance(node, ast.ClassDef) and node.name == "MultiRunDialog")
    method = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == "start")
    future = ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0)
    isolated = ast.fix_missing_locations(ast.Module(body=[future, method], type_ignores=[]))
    engine = Mock()
    namespace = {"R": SimpleNamespace(MultiRun=engine), "TargetsChanged": TargetsChanged,
                 "confirmed_targets": confirmed_targets, "guarded_connection": guarded_connection,
                 "Level": SimpleNamespace(WARNING="warning")}
    exec(compile(isolated, str(path), "exec"), namespace)
    return namespace["start"], engine


@pytest.mark.parametrize("closing", ["dialog", "window"])
def test_actual_start_never_creates_job_after_owner_closes_in_approval(closing):
    start, engine = source_start()
    controller = controller_double()
    controller.targets = Mock(return_value=[target()])
    controller.win._notify = Mock()
    dialog = SimpleNamespace(controller=controller, keys=[target().key], command_text="synthetic-command",
                             running=False, _closed=False, _stop_drain=Mock())

    def approve(_targets, _command):
        if closing == "dialog":
            close_run_dialog(dialog)
        else:
            controller.win.closing = True
        return True

    dialog.approve = approve
    assert start(dialog) is None
    engine.assert_not_called()
    controller.connect.assert_not_called()
    controller.win._notify.assert_not_called()
    if closing == "dialog":
        assert dialog._closed
        dialog._stop_drain.assert_called_once()
