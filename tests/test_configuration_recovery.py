"""Source-extracted presentation contracts, with plain ports and no GTK widgets."""

import ast
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import warnings

import pytest

from tests.test_management_gtk_contract import methods


ROOT = Path(__file__).resolve().parents[1] / "ophion/gtkui"


def function(path, name, **namespace):
    source = ROOT / path
    node = next(n for n in ast.walk(ast.parse(source.read_text()))
                if isinstance(n, ast.FunctionDef) and n.name == name)
    module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
                             node], type_ignores=[])
    ast.fix_missing_locations(module)
    exec(compile(module, str(source), "exec"), namespace)
    return namespace[name]


def test_import_stack_owns_scroll_without_reparenting_or_rebuilding_pages():
    dialog = SimpleNamespace(stack=Mock(), use_owned_scrolling=Mock())
    gtk = SimpleNamespace(StackTransitionType=SimpleNamespace(NONE="none"))
    function("dialogs/import_layout.py", "configure_import_stack", Gtk=gtk)(dialog)
    dialog.use_owned_scrolling.assert_called_once_with()
    dialog.stack.set_hhomogeneous.assert_called_once_with(False)
    dialog.stack.set_vhomogeneous.assert_called_once_with(False)
    dialog.stack.set_vexpand.assert_called_once_with(True)
    dialog.stack.remove.assert_not_called()
    dialog.stack.set_visible_child.assert_not_called()


@pytest.mark.parametrize("name", ["file", "options", "conflicts", "result"])
def test_form_page_scroll_preserves_exact_widgets_and_hidden_state(name):
    viewport, page, stack = Mock(), Mock(), Mock()
    gtk = SimpleNamespace(ScrolledWindow=Mock(return_value=viewport),
                          PolicyType=SimpleNamespace(AUTOMATIC="auto"))
    function("dialogs/import_layout.py", "add_import_page", Gtk=gtk)(stack, page, name, scroll=True)
    viewport.add.assert_called_once_with(page)
    viewport.set_policy.assert_called_once_with("auto", "auto")
    stack.add_named.assert_called_once_with(viewport, name)
    page.show_all.assert_not_called()
    viewport.show_all.assert_not_called()


@pytest.mark.parametrize("name", ["select", "credentials", "review"])
def test_existing_table_and_report_viewports_remain_single_owned_viewports(name):
    page, stack = Mock(), Mock()
    gtk = SimpleNamespace(ScrolledWindow=Mock())
    function("dialogs/import_layout.py", "add_import_page", Gtk=gtk)(stack, page, name, scroll=False)
    gtk.ScrolledWindow.assert_not_called()
    stack.add_named.assert_called_once_with(page, name)
    page.show_all.assert_not_called()


@pytest.mark.parametrize("owned", [False, True])
def test_footer_mount_preserves_registered_buttons_and_generic_dialog_compatibility(owned):
    class OwnedDialog:
        def __init__(self):
            self.use_owned_scrolling = Mock()
            self.area = Mock()
        def get_action_area(self):
            return self.area

    dialog = OwnedDialog() if owned else SimpleNamespace(get_action_area=Mock(return_value=Mock()))
    area = dialog.get_action_area()
    layout = SimpleNamespace(footer=Mock())
    function("dialogs/preferences_layout.py", "mount_footer", BaseDialog=OwnedDialog, warnings=warnings)(layout, dialog)
    if owned:
        dialog.use_owned_scrolling.assert_called_once_with()
    area.get_parent().remove.assert_called_once_with(area)
    layout.footer.pack_end.assert_called_once_with(area, False, False, 0)
    area.show_all.assert_not_called()
    area.destroy.assert_not_called()


def test_host_picker_search_enter_commits_highlight_instead_of_dialog_response():
    picker = SimpleNamespace(list=Mock(), _choose=Mock())
    function("widgets/host_picker.py", "_configure_list", Space=SimpleNamespace(S=8))(picker)
    picker.list.entry.set_activates_default.assert_called_once_with(False)
    signal, callback = picker.list.entry.connect.call_args.args
    assert signal == "activate"
    callback(picker.list.entry)
    picker._choose.assert_called_once_with()


@pytest.mark.parametrize("selected", [None, ("stable-host-id", False)])
def test_host_picker_choose_uses_identity_and_never_row_text(selected):
    picker = SimpleNamespace(list=SimpleNamespace(selected=lambda: selected), set_active_id=Mock(), popover=Mock())
    function("widgets/host_picker.py", "_choose")(picker)
    if selected:
        picker.set_active_id.assert_called_once_with("stable-host-id")
    else:
        picker.set_active_id.assert_not_called()
    picker.popover.popdown.assert_called_once_with()


@pytest.mark.parametrize("width,wide", [(559, False), (560, True), (900, True)])
def test_form_label_constraint_reverses_when_leaving_wide_layout(width, wide):
    row = SimpleNamespace(label=Mock())
    field = SimpleNamespace(row=row, _wide=not wide, set_orientation=Mock())
    gtk = SimpleNamespace(Orientation=SimpleNamespace(HORIZONTAL="horizontal", VERTICAL="vertical"),
                          Align=SimpleNamespace(START="start"))
    orient = function("widgets/settings_forms.py", "_orient", Gtk=gtk)
    orient(field, width)
    assert field._wide == wide
    row.label.set_width_chars.assert_called_once_with(16 if wide else -1)
    row.label.set_max_width_chars.assert_called_once_with(16 if wide else -1)
    orient(field, width)  # Stable allocation does not repeat orientation changes.
    assert field.set_orientation.call_count == 1


@pytest.mark.parametrize("receiver,type_name", [("viewport", "ScrolledWindow"), ("stack", "Stack")])
def test_new_import_calls_exist_in_installed_gtk_typelib(receiver, type_name):
    tree = ast.parse((ROOT / "dialogs/import_layout.py").read_text())
    calls = {n.func.attr for n in ast.walk(tree) if isinstance(n, ast.Call)
             and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name)
             and n.func.value.id == receiver}
    assert calls
    assert calls <= methods(type_name)
