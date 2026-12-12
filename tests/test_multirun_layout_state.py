"""Nonvisual output-state and GTK metadata contracts; no widgets or application launch."""

import ast
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from ophion.gtkui.multirun_presentation import result_summary
from ophion.multirun import engine as R
from tests.test_management_gtk_contract import methods

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "ophion/gtkui/dialogs/multirun_output.py"
LAYOUT = ROOT / "ophion/gtkui/dialogs/multirun_layout.py"
DIALOG = ROOT / "ophion/gtkui/dialogs/multirun.py"


def function(path, name, **namespace):
    tree = ast.parse(path.read_text())
    node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)
    module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
                             node], type_ignores=[])
    ast.fix_missing_locations(module)
    exec(compile(module, str(path), "exec"), namespace)
    return namespace[name]


@pytest.mark.parametrize("state,label", [
    (R.QUEUED, "Queued"), (R.RUNNING, "Running"), (R.SUCCESS, "Succeeded"),
    (R.FAILED, "Failed"), (R.TIMEOUT, "Failed"), (R.AUTH_FAILED, "Failed"),
    (R.HOST_KEY_CHANGED, "Failed"), (R.HOST_KEY_UNKNOWN, "Failed"),
    (R.UNREACHABLE, "Failed"), (R.CANCELLED, "Cancelled"), (R.SKIPPED, "Skipped"),
])
def test_summary_uses_actual_engine_states_only(state, label):
    result = R.HostResult("key", "synthetic-host", "synthetic-group", status=state,
                          stdout="output-must-not-appear", stderr="error-must-not-appear")
    assert result_summary([result]) == f"{label}: 1"
    assert result.stdout == "output-must-not-appear"


def test_summary_empty_and_mixed_states():
    assert result_summary([]) == ""
    results = [R.HostResult(str(i), "host", "group", status=state)
               for i, state in enumerate((R.RUNNING, R.QUEUED, R.SUCCESS, R.FAILED, R.TIMEOUT, R.CANCELLED))]
    assert result_summary(results) == "Queued: 1 · Running: 1 · Succeeded: 1 · Failed: 2 · Cancelled: 1"


def test_expanded_output_preserves_models_selection_stream_query_and_split():
    result = R.HostResult("key", "host", "group", stdout="exact\r\noutput", stderr="exact error")
    view = SimpleNamespace(tables=Mock(), results={"key": result}, selected="key", output_tabs=Mock(),
                           output_search=Mock(), stdout_view=Mock(), stderr_view=Mock())
    owner = SimpleNamespace(view=view, expanded=False, saved_position=0, paned=Mock(), expand_button=Mock())
    owner.paned.get_position.return_value = 317
    toggle = function(OUTPUT, "toggle_expanded", _=lambda value: value)
    toggle(owner)
    assert owner.expanded and owner.saved_position == 317
    view.tables.set_visible.assert_called_with(False)
    toggle(owner)
    assert not owner.expanded
    view.tables.set_visible.assert_called_with(True)
    owner.paned.set_position.assert_called_once_with(317)
    assert view.selected == "key" and view.results["key"] is result
    for port in (view.output_tabs, view.output_search, view.stdout_view, view.stderr_view):
        assert not port.mock_calls
    assert (result.stdout, result.stderr) == ("exact\r\noutput", "exact error")


@pytest.mark.parametrize("index,text,expected_empty", [(0, "", True), (0, "\n", False),
                                                      (1, "stderr", False), (1, "", True)])
def test_stream_empty_hint_does_not_alter_content_or_search(index, text, expected_empty):
    result = R.HostResult("key", "host", "group", stdout=text if index == 0 else "other",
                          stderr=text if index == 1 else "other")
    view = SimpleNamespace(results={"key": result}, selected="key", output_search=Mock())
    streams = [Mock(), Mock()]
    streams[index].get_active.return_value = True
    owner = SimpleNamespace(view=view, streams=streams, empty_stream=Mock())
    function(OUTPUT, "stream_changed", _=lambda value: value)(owner, None, None, index)
    owner.empty_stream.set_visible.assert_called_once_with(expected_empty)
    assert not view.output_search.mock_calls
    assert (result.stdout if index == 0 else result.stderr) == text


@pytest.mark.parametrize("populated,expanded", [(False, False), (True, False), (True, True)])
def test_results_transition_uses_data_and_never_rebuilds_output(populated, expanded):
    view = SimpleNamespace(results={"key": R.HostResult("key", "host", "group")} if populated else {},
                           selected=None, toolbar=Mock(), group_toggle=Mock(), notice=Mock(), output_tabs=Mock())
    view.output_tabs.get_current_page.return_value = 0
    owner = SimpleNamespace(view=view, expanded=expanded, stack=Mock(), summary=Mock(), progress=Mock(),
                            actions=Mock(), expand_button=Mock(), stream_changed=Mock())
    function(OUTPUT, "sync", result_summary=result_summary)(owner)
    owner.stack.set_visible_child_name.assert_called_once_with("results" if populated else "empty")
    for widget in (owner.summary, owner.progress, owner.actions, view.toolbar):
        widget.set_visible.assert_called_once_with(populated)
    owner.expand_button.set_sensitive.assert_called_once_with(expanded)


@pytest.mark.parametrize("orientation,span,ratio", [("horizontal", 1000, .37), ("vertical", 600, .48)])
def test_initial_split_disconnects_after_real_allocation(orientation, span, ratio):
    widget = Mock()
    widget.connect.side_effect = [42, 43]
    widget.get_orientation.return_value = orientation
    widget.get_mapped.return_value = False
    gtk = SimpleNamespace(Orientation=SimpleNamespace(HORIZONTAL="horizontal"))
    function(OUTPUT, "initial_split", Gtk=gtk)(widget, ratio)
    callback = widget.connect.call_args_list[0].args[1]
    callback(widget, SimpleNamespace(width=1, height=1))
    widget.set_position.assert_not_called()
    callback(widget, SimpleNamespace(width=span, height=span))
    widget.set_position.assert_not_called()  # Hidden Stack allocation is not the initial visible width.
    widget.connect.call_args_list[1].args[1](widget)
    widget.queue_resize.assert_called_once_with()
    widget.get_mapped.return_value = True
    callback(widget, SimpleNamespace(width=span, height=span))
    assert [call.args for call in widget.disconnect.call_args_list] == [(42,), (43,)]
    widget.set_position.assert_called_once_with(round(span * ratio))
    assert widget.method_calls.index(("disconnect", (42,), {})) < widget.method_calls.index(
        ("set_position", (round(span * ratio),), {}))


@pytest.mark.parametrize("receiver,gtk_type", [
    ("self.paned", "Paned"), ("self.expand_button", "Button"), ("widget", "Paned"),
    ("viewport", "ScrolledWindow"), ("self.stack", "Stack"), ("view.output_tabs", "Notebook"),
    ("view.output_search", "SearchEntry"), ("self.state", "Label"), ("output_area", "Overlay"),
])
def test_output_calls_exist_in_installed_gtk3_metadata(receiver, gtk_type):
    tree = ast.parse(OUTPUT.read_text())
    calls = {node.func.attr for node in ast.walk(tree) if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Attribute) and ast.unparse(node.func.value) == receiver}
    calls -= {"connect", "disconnect"}  # PyGObject overrides, absent from the C typelib.
    assert calls
    assert not (calls - methods(gtk_type))


def test_configuration_actions_are_outside_results_and_editor_is_expandable():
    # Structural source contracts, not rendered geometry assertions.
    dialog = ast.parse(DIALOG.read_text())
    layout = ast.parse(LAYOUT.read_text())
    calls = [ast.unparse(n) for n in ast.walk(dialog) if isinstance(n, ast.Call)]
    assert "setup.pack_start(self.tools, False, False, 0)" in calls
    assert "setup.pack_start(scroller, True, True, 0)" in calls
    assert calls.index("setup.pack_start(self.tools, False, False, 0)") < calls.index(
        "setup.pack_start(scroller, True, True, 0)")
    compose = next(n for n in layout.body if isinstance(n, ast.FunctionDef) and n.name == "compose_workspace")
    calls = [ast.unparse(n) for n in ast.walk(compose) if isinstance(n, ast.Call)]
    assert "setup.pack_start(run_row, False, False, 0)" in calls
    assert not any(call.startswith("dialog.add_body(run_row") for call in calls)
    assert not any("ScrolledWindow(" in call for call in calls)
    assert "workspace.pack1(setup, resize=True, shrink=False)" in calls
    assert "workspace.pack2(results, resize=True, shrink=False)" in calls


def test_compact_metadata_keeps_full_values_as_plain_text():
    owner = SimpleNamespace(state=Mock())
    fields = (("Host", "example"), ("Group", "long/<b>literal</b>/folder"),
              ("Status", "Failed"), ("Exit", "17"), ("Time", "1.2 s"))
    function(OUTPUT, "set_fields", _=lambda value: value)(owner, fields)
    text = "Group: long/<b>literal</b>/folder · Status: Failed · Exit: 17 · Time: 1.2 s"
    owner.state.set_text.assert_called_once_with(text)
    owner.state.set_tooltip_text.assert_called_once_with(text)
    owner.state.set_markup.assert_not_called()


def test_density_refresh_adjusts_viewport_bounds_without_replacing_content():
    viewport = Mock()
    child = object()
    viewport.get_child.return_value = child
    bounds = {"minimum": 0, "maximum": -1}

    def minimum(value):
        assert bounds["maximum"] < 0 or value <= bounds["maximum"]
        bounds["minimum"] = value

    def maximum(value):
        assert value < 0 or value >= bounds["minimum"]
        bounds["maximum"] = value

    viewport.set_min_content_height.side_effect = minimum
    viewport.set_max_content_height.side_effect = maximum
    text_type = type("TextView", (), {})
    gtk, pango = SimpleNamespace(TextView=text_type), SimpleNamespace(SCALE=1024)
    size = SimpleNamespace(BUTTON=28)
    bind = function(OUTPUT, "size_viewport", Size=size, Gtk=gtk, Pango=pango)
    bind(viewport, options=True)
    viewport.set_min_content_height.assert_called_with(84)
    viewport.set_max_content_height.assert_called_with(84)
    callback = viewport.connect.call_args.args[1]
    for button in (40, 64, 20):
        size.BUTTON = button
        callback(viewport)
        viewport.set_min_content_height.assert_called_with(3 * button)
        viewport.set_max_content_height.assert_called_with(3 * button)
        assert viewport.get_child() is child
    viewport.add.assert_not_called()
    viewport.remove.assert_not_called()

    text = text_type()
    text.get_pango_context = Mock()
    metrics = text.get_pango_context.return_value.get_metrics.return_value
    output = Mock()
    output.get_child.return_value = text
    metrics.get_height.return_value = 22 * 1024
    bind(output, rows=1)
    output.set_min_content_height.assert_called_with(44)
    metrics.get_height.return_value = 30 * 1024 + 1
    output.connect.call_args.args[1](output)
    output.set_min_content_height.assert_called_with(62)
    output.add.assert_not_called()
    output.remove.assert_not_called()


def test_maximize_check_is_a_real_gtk3_window_api():
    assert "is_maximized" in methods("Window")
