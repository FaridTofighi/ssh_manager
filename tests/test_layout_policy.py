"""Nonvisual allocation ownership contracts using plain ports, not GTK widgets."""
import ast
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "ophion/gtkui/dialogs/layout_policy.py"
BASE = ROOT / "ophion/gtkui/dialogs/base.py"
ACTIONS = ROOT / "ophion/gtkui/widgets/action_groups.py"


def function(path, name, **namespace):
    node = next(n for n in ast.walk(ast.parse(path.read_text()))
                if isinstance(n, ast.FunctionDef) and n.name == name)
    module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
                             node], type_ignores=[])
    ast.fix_missing_locations(module)
    exec(compile(module, str(path), "exec"), namespace)
    return namespace[name]


@pytest.mark.parametrize("width,maximum,pixels,char,expected", [
    (80, 80, 100, 10, (10, 10)), (80, 80, 500, 10, (50, 50)),
    (1, 16, 500, 10, (1, 16)), (-1, -1, 240, 10, (-1, 24)),
    (16, 16, 240, 20, (12, 12)), (1, 1, 240, 20, (1, 1)),
    (16, 32, 240, 0, (16, 32)), (1, -1, -20, 10, (1, 8)),
])
def test_label_limits_preserve_caller_caps_and_font_budget(width, maximum, pixels, char, expected):
    assert function(POLICY, "label_limits")(width, maximum, pixels, char) == expected


class Container:
    def __init__(self, children=()):
        self.children = list(children)

    def forall(self, fn):
        for child in self.children:
            fn(child)

    def get_children(self):
        return list(self.children)

    def get_border_width(self):
        return 0


class Label:
    def __init__(self, width=1, maximum=80, allocated=100):
        self.width, self.maximum, self.allocated = width, maximum, allocated
        self.char = 10
        self.connect = Mock()

    def get_width_chars(self):
        return self.width

    def get_max_width_chars(self):
        return self.maximum

    def set_width_chars(self, value):
        self.width = value

    def set_max_width_chars(self, value):
        self.maximum = value

    def get_line_wrap(self):
        return True

    def get_mapped(self):
        return True

    def get_allocated_width(self):
        return self.allocated

    def get_pango_context(self):
        return SimpleNamespace(get_metrics=lambda *_: SimpleNamespace(
            get_approximate_char_width=lambda: self.char, get_approximate_digit_width=lambda: self.char))


def fitter(label):
    import warnings
    body = Container([Container([label])])
    dialog = SimpleNamespace(width_limit=lambda: 400, get_mapped=lambda: True,
                             get_allocated_width=lambda: 400, get_content_area=lambda: body,
                             get_action_area=lambda: None, get_preferred_width=lambda: (100, 400))
    fit = function(POLICY, "fit_labels", Gtk=SimpleNamespace(Label=Label, Container=Container),
                   Pango=SimpleNamespace(SCALE=1), Size=SimpleNamespace(DIALOG_PADDING=0), warnings=warnings,
                   label_limits=function(POLICY, "label_limits"), _local_width=Mock())
    return fit, dialog


def test_local_container_budget_recovers_on_enlargement_and_font_change():
    label = Label(width=1, maximum=80)
    fit, dialog = fitter(label)
    assert fit(dialog) == 1 and label.maximum == 10
    label.allocated = 300
    assert fit(dialog) == 1 and label.maximum == 30
    label.char = 20
    assert fit(dialog) == 1 and label.maximum == 15
    label.char = 5
    assert fit(dialog) == 1 and label.maximum == 60
    label.connect.assert_called_once()  # no accumulating allocation listeners


def test_deliberate_caller_cap_supersedes_automatic_limit():
    label = Label(maximum=80)
    fit, dialog = fitter(label)
    fit(dialog)
    label.maximum = 12
    label.allocated = 300
    fit(dialog)
    assert label.maximum == 12
    label.allocated = 700
    fit(dialog)
    assert label.maximum == 12


def test_small_local_cap_is_not_promoted_to_global_dialog_width():
    label = Label(maximum=1, allocated=80)
    fit, dialog = fitter(label)
    assert fit(dialog) == 0
    assert (label.width, label.maximum) == (1, 1)


@pytest.mark.parametrize("mapped,height,allocated,default", [(False, 720, 720, 544),
                                                           (True, 720, 720, 544),
                                                           (True, 400, 400, None)])
def test_owned_policy_clamps_without_reparenting(mapped, height, allocated, default):
    dialog = SimpleNamespace(_work_area_height=lambda: 640, get_default_size=lambda: (760, height),
                             get_mapped=lambda: mapped, get_allocated_height=lambda: allocated,
                             get_allocated_width=lambda: 760, set_default_size=Mock(), resize=Mock())
    function(POLICY, "clamp_owned_height")(dialog, .85)
    if default:
        dialog.set_default_size.assert_called_once_with(760, default)
    else:
        dialog.set_default_size.assert_not_called()
    if mapped and allocated > 544:
        dialog.resize.assert_called_once_with(760, 544)
    else:
        dialog.resize.assert_not_called()


def test_optin_owned_content_never_calls_form_fallback_before_or_after_mapping():
    clamp = Mock()
    dialog = SimpleNamespace(get_mapped=lambda: True, _scroll_body=Mock())
    function(BASE, "use_owned_scrolling")(dialog)
    function(BASE, "_fit_to_screen", clamp_owned_height=clamp, MAX_SCREEN_FRACTION=.85)(dialog)
    assert function(BASE, "_check_height_after_map", clamp_owned_height=clamp, MAX_SCREEN_FRACTION=.85)(dialog) is False
    assert clamp.call_count == 2
    dialog._scroll_body.assert_not_called()


def test_resize_style_callbacks_coalesce_and_destroy_cancels_pending_fit():
    callbacks = {}
    dialog = SimpleNamespace(connect=lambda name, fn: callbacks.__setitem__(name, fn),
                             get_mapped=lambda: True, fit_wrapping_labels=Mock())
    glib = Mock()
    glib.idle_add.return_value = 91
    queue = function(POLICY, "queue_fit", GLib=glib)
    function(POLICY, "watch_layout", GLib=glib, queue_fit=queue)(dialog)
    callbacks["size-allocate"](dialog, SimpleNamespace(width=500))
    callbacks["style-updated"](dialog)
    assert glib.idle_add.call_count == 1
    delayed = glib.idle_add.call_args.args[0]
    callbacks["destroy"](dialog)
    glib.source_remove.assert_called_once_with(91)
    assert delayed() is False
    dialog.fit_wrapping_labels.assert_not_called()
    queue(dialog)
    assert glib.idle_add.call_count == 1


def test_unmapped_dialog_does_not_schedule_width_callbacks():
    glib = Mock()
    function(POLICY, "queue_fit", GLib=glib)(SimpleNamespace(get_mapped=lambda: False))
    glib.idle_add.assert_not_called()


@pytest.mark.parametrize("nested_footer", [False, True])
def test_form_wrapper_preserves_hidden_children_and_focus_without_show_all(nested_footer):
    import warnings
    visible, hidden, footer = Mock(), Mock(), Mock()
    content = Mock()
    footer_branch = Mock() if nested_footer else footer
    footer_branch.get_parent.return_value = content
    footer.get_parent.return_value = footer_branch if nested_footer else content
    content.get_children.return_value = [visible, hidden, footer_branch]
    content.query_child_packing.return_value = (True, True, 0, None)
    body, scroller, viewport = Mock(), Mock(), Mock()
    scroller.get_child.return_value = viewport
    focus = Mock()
    focus.get_visible.return_value = True
    dialog = SimpleNamespace(get_content_area=lambda: content, get_focus=lambda: focus,
                             get_action_area=lambda: footer, get_default_size=lambda: (500, 900),
                             set_default_size=Mock())
    gtk = SimpleNamespace(Box=Mock(return_value=body), ScrolledWindow=Mock(return_value=scroller),
                          Orientation=SimpleNamespace(VERTICAL=1), PolicyType=SimpleNamespace(NEVER=0, AUTOMATIC=1))
    wrap = function(POLICY, "scroll_form_body", Gtk=gtk, warnings=warnings,
                    content_branch=function(POLICY, "content_branch"))
    wrap(dialog, 600)
    assert content.remove.call_count == 2
    content.remove.assert_any_call(hidden)
    assert body.pack_start.call_count == 2
    for widget in (visible, hidden, body, scroller):
        widget.show_all.assert_not_called()
    hidden.show.assert_not_called()
    body.show.assert_called_once_with()
    viewport.show.assert_called_once_with()
    focus.grab_focus.assert_called_once_with()
    wrap(dialog, 600)
    assert content.remove.call_count == 2  # no duplicate outer wrapper


def test_action_labels_wrap_at_words_including_native_image_button_containers():
    direct, nested = Mock(spec=["set_line_wrap", "set_line_wrap_mode", "set_max_width_chars"]), Mock(
        spec=["set_line_wrap", "set_line_wrap_mode", "set_max_width_chars"])
    class Text:
        pass
    direct.__class__ = Text
    nested.__class__ = Text
    class Box:
        def get_children(self):
            return [nested]
    wrap = function(ACTIONS, "wrap_action", Gtk=SimpleNamespace(Label=Text, Container=Box),
                    Pango=SimpleNamespace(WrapMode=SimpleNamespace(WORD="word")))
    for child in (direct, Box()):
        button = SimpleNamespace(get_child=lambda child=child: child)
        assert wrap(button) is button
    for label in (direct, nested):
        label.set_line_wrap_mode.assert_called_once_with("word")
