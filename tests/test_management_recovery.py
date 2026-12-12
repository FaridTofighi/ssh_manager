"""Management allocation contracts without GTK initialization or widget construction."""

import ast
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from tests.test_management_gtk_contract import methods


ROOT = Path(__file__).resolve().parents[1]
GTKUI = ROOT / "ophion/gtkui"


def function(path, name, **namespace):
    tree = ast.parse(path.read_text())
    node = next(node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == name)
    module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
                             node], type_ignores=[])
    ast.fix_missing_locations(module)
    exec(compile(module, str(path), "exec"), namespace)
    return namespace[name]


class Viewport:
    """Strict bounds port: exposes unsafe update order without making a GTK object."""

    def __init__(self):
        self.minimum = 0
        self.maximum = -1
        self.signals = []
        self.content = object()
        self.position = 87
        self.propagated = False

    def connect(self, signal, callback):
        self.signals.append((signal, callback))

    def set_min_content_height(self, value):
        assert self.maximum < 0 or value <= self.maximum
        self.minimum = value

    def set_max_content_height(self, value):
        assert value < 0 or value >= self.minimum
        self.maximum = value

    def set_propagate_natural_height(self, value):
        self.propagated = value


@pytest.mark.parametrize("minimum_rows,maximum_rows", [(0, 5), (5, None)])
def test_density_updates_keep_content_scroll_and_valid_bound_order(minimum_rows, maximum_rows):
    size = SimpleNamespace(TREE_ROW=30)
    viewport = Viewport()
    original_content = viewport.content
    bind = function(GTKUI / "dialogs/management_layout.py", "bind_viewport_height", Size=size)
    bind(viewport, minimum_rows=minimum_rows, maximum_rows=maximum_rows)
    assert len(viewport.signals) == 1 and viewport.signals[0][0] == "style-updated"
    callback = viewport.signals[0][1]
    # Includes large growth where a new minimum would exceed the old maximum.
    for height in (41, 90, 30):
        size.TREE_ROW = height
        callback(viewport)
        assert viewport.minimum == minimum_rows * height
        assert viewport.maximum == (maximum_rows * height if maximum_rows is not None else -1)
        assert viewport.content is original_content and viewport.position == 87
        assert len(viewport.signals) == 1  # no listener added by repeated updates


@pytest.mark.parametrize("heights,separator", [((18, 18), 0), ((30, 35), 2), ((70, 75), 4)])
def test_picker_height_uses_native_text_requests_and_keeps_effective_selection(heights, separator):
    viewport = Viewport()
    viewport.maximum = 160  # preceding compact allocation
    cells = [Mock(), Mock()]
    for cell, height in zip(cells, heights):
        cell.get_preferred_height.return_value = (height, height)
    state = object()
    view = Mock()
    view.style_get_property.return_value = separator
    owner = SimpleNamespace(_cells=cells, view=view, scroller=viewport, catalog=Mock(),
                            set_spacing=Mock(), state=state)
    density = function(GTKUI / "widgets/credential_picker.py", "_density",
                       Size=SimpleNamespace(ICON=16), Space=SimpleNamespace(S=8, XS=4))
    density(owner)
    row = max(48, sum(heights)) + separator
    assert (viewport.minimum, viewport.maximum) == (3 * row, 4 * row)
    assert viewport.propagated and owner.state is state
    for cell in cells:
        cell.get_preferred_height.assert_called_once_with(view)
        cell.set_padding.assert_called_once_with(8, 4)
    view.style_get_property.assert_called_once_with("vertical-separator")


@pytest.mark.parametrize("filename,owner", [
    ("credential_presentation.py", "dialog"),
    ("known_hosts_presentation.py", "dialog"),
    ("ssh_keys_layout.py", "dialog"),
    ("tunnels_layout.py", "dialog"),
    ("ssh_deploy_content.py", "dialog"),
])
def test_management_composition_explicitly_owns_its_scrollers(filename, owner):
    source = ast.parse((GTKUI / "dialogs" / filename).read_text())
    calls = [ast.unparse(node) for node in ast.walk(source) if isinstance(node, ast.Call)]
    assert calls.count(f"{owner}.use_owned_scrolling()") == 1
    # The new opt-in must not itself force visibility of conditional content.
    assert not any("use_owned_scrolling().show_all" in call for call in calls)


def test_deployment_surplus_height_reaches_table_through_form_grid():
    source = ast.parse((GTKUI / "dialogs/ssh_deploy_content.py").read_text())
    calls = {ast.unparse(node) for node in ast.walk(source) if isinstance(node, ast.Call)}
    assert "content.pack_start(remote, True, True, 0)" in calls
    assert "remote.set_child_packing(remote.grid, True, True, 0, Gtk.PackType.START)" in calls
    assert "remote.add_widget(scroller)" in calls
    assert "scroller.set_vexpand(True)" in calls
    assert "scroller.add(dialog.view)" in calls
    # Bounded initial list size and persistent action group remain explicit.
    assert "scroller.set_min_content_height(140)" in calls
    assert "dialog.add_body(ActionBar(dialog.install_button, dialog.retry_button, dialog.copy_button))" in calls


@pytest.mark.parametrize("filename,call", [
    ("views/macro_management.py", "configure_plain_tooltip(self.tree, 4)"),
    ("widgets/macro_launcher.py", "configure_plain_tooltip(self.list.view, COL_LABEL)"),
])
def test_macro_name_tooltips_use_plain_text_adapter(filename, call):
    source = ast.parse((GTKUI / filename).read_text())
    calls = {ast.unparse(node) for node in ast.walk(source) if isinstance(node, ast.Call)}
    assert call in calls
    assert not any(".set_tooltip_column(" in value for value in calls)


@pytest.mark.parametrize("keyboard", [False, True])
def test_plain_tooltip_preserves_literal_macro_metadata_and_selection(keyboard):
    text = "<b>literal macro</b> & نام\nShortcut: Ctrl+M\nSteps: 3"
    model, tooltip = Mock(), Mock()
    model.get_iter.return_value = "stable-iter"
    model.get_value.return_value = text
    view = SimpleNamespace(_management_tooltip_column=4, get_cursor=lambda: ("stable-path", None),
                           get_path_at_pos=lambda *_: ("stable-path", None),
                           convert_widget_to_bin_window_coords=lambda x, y: (x, y),
                           get_model=lambda: model, set_tooltip_row=Mock())
    show = function(GTKUI / "widgets/management.py", "_plain_tooltip")
    assert show(view, 8, 8, keyboard, tooltip)
    tooltip.set_text.assert_called_once_with(text)
    tooltip.set_markup.assert_not_called()
    model.get_value.assert_called_once_with("stable-iter", 4)
    assert [call[0] for call in model.mock_calls] == ["get_iter", "get_value"]


@pytest.mark.parametrize("path,receiver,gtk_type", [
    ("dialogs/management_layout.py", "viewport", "ScrolledWindow"),
    ("widgets/credential_picker.py", "cell", "CellRendererText"),
    ("widgets/credential_picker.py", "self.view", "TreeView"),
    ("dialogs/ssh_deploy_content.py", "remote", "Box"),
])
def test_allocation_calls_have_native_gtk3_api_contract(path, receiver, gtk_type):
    source = ast.parse((GTKUI / path).read_text())
    names = {node.func.attr for node in ast.walk(source) if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Attribute) and ast.unparse(node.func.value) == receiver}
    names -= {"connect", "set_property", "add_widget"}  # PyGObject / SettingsSection methods
    assert names and not names - methods(gtk_type)
