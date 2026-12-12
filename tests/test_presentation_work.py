"""Measured redundant presentation work must not change selection or previews."""

from unittest import mock

import pytest

from tests.gtk_window_fixture import WindowSandbox, display_available


pytestmark = pytest.mark.skipif(not display_available(), reason="needs a display")


@pytest.fixture(params=[False, True])
def sandbox(request):
    owner = WindowSandbox(store=request.param)
    yield owner
    owner.close()


def test_destination_selection_reuses_complete_native_model(sandbox):
    from ophion.gtkui.dialogs.group_picker import GroupPickerDialog
    from ophion.gtkui.dialogs.group_picker_tree import DestinationTree

    rebuild = DestinationTree.rebuild
    with mock.patch.object(DestinationTree, "rebuild", autospec=True, side_effect=rebuild) as builds:
        dialog = GroupPickerDialog(sandbox.window, sandbox.window.manager, "Synthetic destination")
        try:
            tree = dialog._content.tree
            assert builds.call_count == 1
            assert tree.selected_id is None
            assert tree.view.get_selection().get_selected()[1] is None
            node = next(node for node in tree.snapshot.nodes if node.selectable and node.child)
            root = tree.snapshot.find(node.parent, "")
            tree.select_initial(node.parent, "")
            assert not tree.view.row_expanded(tree.store.get_path(tree._iters[root.id]))
            row = tree._iters[node.id]
            reference = tree.store.get_path(row).to_string()
            tree.select_initial(node.parent, node.child)
            assert builds.call_count == 1
            assert tree._iters[node.id] is row
            assert tree.selected_id == node.id
            model, selected = tree.view.get_selection().get_selected()
            assert model.get_value(selected, 0) == node.id
            assert model.get_path(selected).to_string() == reference
            tree.select_initial(None, None)
            assert tree.view.get_selection().get_selected()[1] is None
            assert tree.selected_id is None
            assert builds.call_count == 1
            tree.search.set_text("no-such-synthetic-folder")
            tree.rebuild()
            assert len(tree.store) == 0
            tree.search.set_text("")
            tree.select_initial(node.parent, node.child)
            assert node.id in tree._iters
            model, selected = tree.view.get_selection().get_selected()
            assert model.get_value(selected, 0) == node.id
        finally:
            dialog.destroy()


def test_cancel_unchanged_settings_does_not_recolor_inventory(sandbox):
    from gi.repository import Gtk
    from ophion.gtkui.dialogs.preferences import PreferencesDialog

    win = sandbox.window
    with mock.patch.object(PreferencesDialog, "run", return_value=Gtk.ResponseType.CANCEL), \
            mock.patch.object(win.tree, "recolor", wraps=win.tree.recolor) as recolor:
        win.app_dialogs.open_settings()
    recolor.assert_not_called()


def test_cancel_changed_preview_restores_colors_and_repaints(sandbox):
    from gi.repository import Gtk
    from ophion.gtkui.controllers.preferences_state import preview_tree_colors
    from ophion.gtkui.dialogs.preferences import PreferencesDialog

    win = sandbox.window
    initial = (win.colors.default_group_color, win.colors.default_host_color)

    def run(_dialog):
        preview_tree_colors(win.colors, group="#123456", host="#654321")
        return Gtk.ResponseType.CANCEL

    with mock.patch.object(PreferencesDialog, "run", run), \
            mock.patch.object(win.tree, "recolor", wraps=win.tree.recolor) as recolor:
        win.app_dialogs.open_settings()
    assert recolor.call_count == 2
    assert (win.colors.default_group_color, win.colors.default_host_color) == initial
