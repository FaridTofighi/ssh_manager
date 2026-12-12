"""Source-isolated shell presentation checks; no GTK initialization or widgets."""

import ast
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from tests.test_management_gtk_contract import methods

ROOT = Path(__file__).resolve().parents[1] / "ophion/gtkui"
HELPER = ROOT / "shell_presentation.py"


def function(path, name, **namespace):
    node = next(n for n in ast.walk(ast.parse(path.read_text()))
                if isinstance(n, ast.FunctionDef) and n.name == name)
    module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
                             node], type_ignores=[])
    ast.fix_missing_locations(module)
    exec(compile(module, str(path), "exec"), namespace)
    return namespace[name]


@pytest.mark.parametrize("text", ["", "Connected", "<b>literal</b> " * 40, "اتصال — example.invalid"])
def test_full_status_is_plain_text_and_empty_status_clears_tooltip(text):
    label = Mock(spec=["set_text", "set_tooltip_text"])
    function(HELPER, "set_full_text")(label, text)
    label.set_text.assert_called_once_with(text)
    label.set_tooltip_text.assert_called_once_with(text or None)


@pytest.mark.parametrize("message", ["", "Connection failed: synthetic reason", "<literal>& نام"])
def test_terminal_status_keeps_authoritative_state_and_exposes_complete_message(message):
    label = Mock(spec=["set_text", "set_tooltip_text"])
    owner = SimpleNamespace(dot=Mock(), status_label=label)
    coerce = Mock(return_value="coerced-state")
    function(ROOT / "views/statusbar.py", "set_status",
             ConnectionStatus=SimpleNamespace(coerce=coerce), status_text=lambda state: "Connection state",
             set_full_text=function(HELPER, "set_full_text"))(owner, "input-state", message)
    coerce.assert_called_once_with("input-state")
    owner.dot.set_status.assert_called_once_with("coerced-state")
    label.set_text.assert_called_once_with(message or "Connection state")
    label.set_tooltip_text.assert_called_once_with(message or "Connection state")


@pytest.mark.parametrize("text", ["", "Connected", "<untrusted server text> " * 60])
def test_rdp_status_update_has_no_operation_side_effect(text):
    label = Mock(spec=["set_text", "set_tooltip_text"])
    owner = SimpleNamespace(status=label)
    function(ROOT / "rdp/toolbar.py", "set_status",
             set_full_text=function(HELPER, "set_full_text"))(owner, text)
    label.set_text.assert_called_once_with(text)
    label.set_tooltip_text.assert_called_once_with(text or None)


def test_rdp_status_has_shrinkable_width_without_changing_action_widgets():
    label = Mock(spec=["set_ellipsize", "set_width_chars", "get_style_context"])
    factory = Mock(return_value=label)
    result = function(HELPER, "status_label", Gtk=SimpleNamespace(Label=factory),
                      Pango=SimpleNamespace(EllipsizeMode=SimpleNamespace(END="end")))()
    assert result is label
    factory.assert_called_once_with(xalign=0.0)
    label.set_ellipsize.assert_called_once_with("end")
    label.set_width_chars.assert_called_once_with(1)
    label.get_style_context().add_class.assert_called_once_with("dim-label")


class LabelPort:
    def __init__(self, char_width, maximum=-1, size=(-1, -1)):
        self.char_width = char_width
        self.maximum = maximum
        self.size = size
        self.writes = []

    def get_pango_context(self):
        return SimpleNamespace(get_metrics=lambda *_: SimpleNamespace(
            get_approximate_char_width=lambda: self.char_width * 1024))

    def get_max_width_chars(self):
        return self.maximum

    def set_max_width_chars(self, value):
        self.maximum = value
        self.writes.append(("maximum", value))

    def get_size_request(self):
        return self.size

    def set_size_request(self, width, height):
        self.size = (width, height)
        self.writes.append(("size", self.size))


@pytest.mark.parametrize("char_width,maximum,minimum,expected", [
    (8, 220, 96, 27), (16, 220, 96, 13), (8, 160, 72, 20),
    (0, 220, 96, 220), (100, 220, 96, 4),
])
def test_tab_budget_uses_current_metrics_and_existing_tokens(char_width, maximum, minimum, expected):
    label = LabelPort(char_width)
    fit = function(HELPER, "fit_tab_label", Pango=SimpleNamespace(SCALE=1024),
                   Size=SimpleNamespace(TAB_LABEL_MAX=maximum, TAB_LABEL_MIN=minimum))
    fit(label)
    assert label.maximum == expected
    assert label.size == (minimum, -1)
    writes = list(label.writes)
    fit(label)
    assert label.writes == writes  # a repeated style signal cannot queue another geometry change


def test_font_and_density_updates_refit_same_label_in_both_directions():
    size = SimpleNamespace(TAB_LABEL_MAX=220, TAB_LABEL_MIN=96)
    label = LabelPort(8)
    fit = function(HELPER, "fit_tab_label", Pango=SimpleNamespace(SCALE=1024), Size=size)
    fit(label)
    assert label.maximum == 27
    label.char_width = 16
    fit(label)
    assert label.maximum == 13
    size.TAB_LABEL_MIN, size.TAB_LABEL_MAX = 72, 160
    fit(label)
    assert (label.maximum, label.size) == (10, (72, -1))
    label.char_width = 8
    size.TAB_LABEL_MIN, size.TAB_LABEL_MAX = 96, 220
    fit(label)
    assert (label.maximum, label.size) == (27, (96, -1))


def test_style_callback_is_owned_by_existing_tab_label_and_only_refits():
    tree = ast.parse((ROOT / "views/workspace.py").read_text())
    tab = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "SessionTab")
    signals = [n for n in ast.walk(tab) if isinstance(n, ast.Call)
               and ast.unparse(n.func) == "self.label.connect" and n.args[0].value == "style-updated"]
    assert len(signals) == 1
    owner = SimpleNamespace(_fit_label_width=Mock())
    callback = eval(compile(ast.Expression(signals[0].args[1]), "<style callback>", "eval"), {"self": owner})
    callback(object())
    owner._fit_label_width.assert_called_once_with()
    label = object()
    fitter = Mock()
    function(ROOT / "views/workspace.py", "_fit_label_width", fit_tab_label=fitter)(SimpleNamespace(label=label))
    fitter.assert_called_once_with(label)


def test_changed_helpers_use_installed_label_api_without_loading_gtk():
    tree = ast.parse(HELPER.read_text())
    calls = {n.func.attr for n in ast.walk(tree) if isinstance(n, ast.Call)
             and isinstance(n.func, ast.Attribute) and ast.unparse(n.func.value) == "label"}
    assert calls
    assert not (calls - methods("Label"))
