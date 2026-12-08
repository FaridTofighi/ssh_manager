"""Inventory projection safety contracts; no widgets, display or application runs."""
import unittest
from types import SimpleNamespace

from ophion.gtkui.constants import GROUP_KINDS, Icons, RowKind
from ophion.gtkui.controllers.context_menus import group_menu, virtual_group_menu
from ophion.gtkui.controllers.drag_drop import DragDropController, _unique_items
from ophion.gtkui.controllers.environment_drop import allowed, target_for
from ophion.gtkui.tree_icons import tree_icon_for


class InventoryActionContracts(unittest.TestCase):
    def test_virtual_tag_never_gets_real_folder_actions(self):
        self.assertNotIn(RowKind.TAG.value, GROUP_KINDS)
        self.assertEqual(group_menu(object(), RowKind.TAG), [])
        self.assertEqual(group_menu(object(), RowKind.ENVIRONMENT), [])

    def test_virtual_navigation_menu_only_expands_or_collapses(self):
        events = []
        sections = virtual_group_menu(lambda: events.append("expand"), lambda: events.append("collapse"))
        self.assertEqual(events, [])
        items = [item for section in sections for item in section.items]
        self.assertEqual(len(items), 2)
        self.assertTrue(all(not item.destructive for item in items))
        for item in items:
            item.callback()
        self.assertEqual(events, ["expand", "collapse"])

    def test_tag_target_is_not_an_environment_assignment(self):
        row = SimpleNamespace(kind=RowKind.TAG, env_scope='["tag","production"]')
        view = SimpleNamespace(environment_row=lambda _path: row)
        owner = SimpleNamespace(win=SimpleNamespace(tree_view=view))
        self.assertIsNone(target_for(view, "0"))
        self.assertFalse(allowed(owner, ("0", "into")))

    def test_repeated_host_projections_produce_one_move_item(self):
        a = dict(kind="host", parent="p", child="a", alias="same")
        b = dict(kind="host", parent="p", child="b", alias="same")
        items = [a, dict(a), b, dict(a)]
        self.assertEqual(_unique_items(items), [a, b])
        self.assertEqual(len(items), 4)

    def test_tag_payload_cannot_invoke_a_folder_mutation(self):
        controller = SimpleNamespace()
        self.assertFalse(DragDropController.handle_drop(controller,
                         {"kind": "tag", "items": [{"tag": "production"}]},
                         {"type": "tag", "tag": "production"}))

    def test_environment_and_tag_icon_identities_are_distinct(self):
        self.assertEqual(tree_icon_for(RowKind.TAG).name, Icons.TAG)
        self.assertNotEqual(tree_icon_for(RowKind.ENVIRONMENT).name, tree_icon_for(RowKind.TAG).name)


if __name__ == "__main__":
    unittest.main()
