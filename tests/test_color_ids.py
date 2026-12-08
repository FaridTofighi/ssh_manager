"""Tree colours by stable id (step 1.2): dual-write, id-first resolution, rename/move/delete/duplicate, backfill.

The store inventory has ids; the folder inventory has none and must behave exactly as before (path keys only).
The path-keyed maps stay complete in every case, so an older build (which reads only them) keeps every colour.
"""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ophion.config import ConfigManager, HostEntry
from ophion.gtkui.favorites import scope_for
from ophion.inventory.manager import StoreConfigManager
from ophion.inventory.store import InventoryStore


def host(alias: str) -> HostEntry:
    return HostEntry(alias=alias, options={"hostname": "10.0.0.1"})


class _Colors:
    def setUp(self) -> None:
        from ophion.gtkui.controllers.ui_state import UiState

        tmp = tempfile.TemporaryDirectory(prefix="ophion-color-ids-")
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.manager = self.make_manager()
        m = self.manager
        self.assertTrue(m.create_parent_group("prod")[0])
        self.assertTrue(m.create_child_group("prod", "web")[0])
        self.assertTrue(m.add_host("prod", "web", host("h1"))[0])
        self.assertTrue(m.add_host("prod", "web", host("h2"))[0])
        self.ui = UiState()
        self.win = mock.Mock()
        self.win.manager = m
        self.win._ui = self.ui
        self.win.tree.make_host_key = lambda parent, child, alias: f"{parent}::{child}::{alias}"
        self.colors = self.controller()

    def controller(self):
        from ophion.gtkui.controllers.colors import ColorController

        return ColorController(self.win)

    @property
    def scope(self) -> str:
        return scope_for(self.manager.base_dir)

    def by_id(self) -> tuple:
        return (self.ui.group_colors_by_id.get(self.scope, {}), self.ui.host_colors_by_id.get(self.scope, {}))

    def test_set_rename_move_delete_keep_path_keys_as_before(self) -> None:
        c, m = self.colors, self.manager
        c.set_group_color("prod", "web", "#aa0000")
        c.set_host_color("prod", "web", "h1", "#00aa00")
        self.assertEqual(c.group_colors, {"prod/web": "#aa0000"})
        self.assertEqual(c.host_colors, {"prod::web::h1": "#00aa00"})
        self.assertTrue(m.rename_child_group("prod", "web", "app")[0])
        c.move_group("prod", "web", "prod", "app")
        self.assertEqual(c.item_color_for("prod", "app"), "#aa0000")
        self.assertEqual(c.item_color_for("prod", "app", "h1"), "#00aa00")
        self.assertEqual(c.item_color_for("prod", "app", "h2"), "#aa0000")  # inherited from its group
        self.assertTrue(m.create_child_group("prod", "db")[0])
        self.assertTrue(m.move_hosts([("prod", "app", "h1")], "prod", "db")[0])
        c.move_host(("prod", "app", "h1"), ("prod", "db", "h1"))
        self.assertEqual(c.item_color_for("prod", "db", "h1"), "#00aa00")
        self.assertEqual(c.host_colors, {"prod::db::h1": "#00aa00"})
        self.assertTrue(m.delete_host("prod", "db", "h1")[0])
        c.forget_host("prod", "db", "h1")
        self.assertTrue(m.delete_child_group("prod", "app")[0])
        c.forget_group("prod", "app")
        self.assertEqual((c.group_colors, c.host_colors), ({}, {}))
        self.assertEqual(self.by_id(), ({}, {}))
        self.assertTrue(m.create_child_group("prod", "app")[0])  # a new group of the old name: no colour
        self.assertEqual(c.item_color_for("prod", "app"), "")

    def test_duplicate_gets_no_colour_of_its_own(self) -> None:
        c, m = self.colors, self.manager
        c.set_group_color("prod", "web", "#aa0000")
        c.set_host_color("prod", "web", "h1", "#00aa00")
        self.assertTrue(m.duplicate_child_group("prod", "web", "web2")[0])
        self.assertEqual(c.group_color_for("prod", "web2"), "")
        self.assertEqual(c.host_color_for("prod", "web2", "h1"), "")
        self.assertEqual(c.item_color_for("prod", "web2", "h1"), "")
        self.assertEqual(c.item_color_for("prod", "web", "h1"), "#00aa00")

    def test_clear_removes_both_keys(self) -> None:
        c = self.colors
        c.set_group_color("prod", "", "#aa0000")
        c.set_host_color("prod", "web", "h2", "#00aa00")
        c.set_group_color("prod", "", None)
        c.set_host_color("prod", "web", "h2", None)
        self.assertEqual((c.group_colors, c.host_colors), ({}, {}))
        self.assertEqual(self.by_id(), ({}, {}))
        self.assertEqual(c.item_color_for("prod", "web", "h2"), "")


class StoreColorIdTests(_Colors, unittest.TestCase):
    def make_manager(self):
        store = InventoryStore(self.tmp / "inventory.db")
        store.open()
        self.addCleanup(store.close)
        return StoreConfigManager(store)

    def ids(self) -> tuple:
        m = self.manager
        return m.group_id("prod"), m.group_id("prod", "web"), m.host_id("prod", "web", "h1")

    def test_dual_write(self) -> None:
        top, web, h1 = self.ids()
        self.colors.set_group_color("prod", "", "#111111")
        self.colors.set_group_color("prod", "web", "#aa0000")
        self.colors.set_host_color("prod", "web", "h1", "#00aa00")
        self.assertEqual(self.colors.group_colors, {"prod": "#111111", "prod/web": "#aa0000"})
        self.assertEqual(self.by_id(), ({top: "#111111", web: "#aa0000"}, {h1: "#00aa00"}))
        written = self.ui.to_dict()
        self.assertEqual(written["group_colors_by_id"], {self.scope: {top: "#111111", web: "#aa0000"}})
        self.assertEqual(written["inventory_colors"][self.scope]["groups"], {"prod": "#111111", "prod/web": "#aa0000"})

    def test_id_keys_survive_a_rename_the_path_keys_missed(self) -> None:
        """An item renamed where no colour remap ran (another window, an import) keeps its colour by id."""

        self.colors.set_group_color("prod", "web", "#aa0000")
        self.colors.set_host_color("prod", "web", "h1", "#00aa00")
        self.assertTrue(self.manager.rename_child_group("prod", "web", "app")[0])  # no colors.move_group
        self.assertEqual(self.colors.item_color_for("prod", "app"), "#aa0000")
        self.assertEqual(self.colors.item_color_for("prod", "app", "h1"), "#00aa00")

    def test_deleting_a_host_drops_its_id_key_and_saves(self) -> None:
        """A host renamed where no remap ran has its colour only by id; deleting it drops that key (one save)."""

        self.colors.set_host_color("prod", "web", "h1", "#00aa00")
        self.assertTrue(self.manager.update_host("prod", "web", "h1", host("renamed"))[0])  # no colors.move_host
        self.assertEqual(self.colors.item_color_for("prod", "web", "renamed"), "#00aa00")
        self.win._save_ui_state.reset_mock()
        self.assertTrue(self.manager.delete_host("prod", "web", "renamed")[0])
        self.colors.forget_host("prod", "web", "renamed")
        self.assertEqual(self.by_id(), ({}, {}))
        self.win._save_ui_state.assert_called_once_with()
        self.assertEqual(self.colors.host_colors, {"prod::web::h1": "#00aa00"})  # the stale path key, as before

    def test_id_first_then_path(self) -> None:
        _top, web, h1 = self.ids()
        self.colors.group_colors["prod/web"] = "#aa0000"
        self.colors.host_colors["prod::web::h1"] = "#00aa00"
        self.colors.by_id.maps["groups"][web] = "#bb0000"
        self.assertEqual(self.colors.item_color_for("prod", "web"), "#bb0000")  # the id key wins
        self.assertEqual(self.colors.item_color_for("prod", "web", "h1"), "#00aa00")  # no id key: the path
        self.colors.by_id.maps["hosts"][h1] = "#00bb00"
        self.assertEqual(self.colors.item_color_for("prod", "web", "h1"), "#00bb00")

    def test_backfill_on_activate_is_idempotent(self) -> None:
        top, web, h1 = self.ids()
        maps = self.ui.inventory_colors[self.scope]
        maps["groups"].update({"prod": "#111111", "prod/web": "#aa0000", "prod/gone": "#222222"})
        maps["hosts"].update({"prod::web::h1": "#00aa00", "prod::web::nobody": "#333333"})
        self.colors.activate()
        expected = ({top: "#111111", web: "#aa0000"}, {h1: "#00aa00"})
        self.assertEqual(self.by_id(), expected)  # keys that match no item get no id key
        self.colors.activate()
        self.assertEqual(self.by_id(), expected)
        self.ui.group_colors_by_id[self.scope][web] = "#bb0000"  # an existing id key is kept
        self.colors.activate()
        self.assertEqual(self.by_id()[0][web], "#bb0000")
        self.assertEqual(maps["groups"]["prod/gone"], "#222222")  # path keys are never touched

    def test_rollback_file_keeps_every_colour_by_path(self) -> None:
        """What an older build reads (path keys only) has every colour the id maps have."""

        from ophion.gtkui.controllers.ui_state import UiState

        self.colors.set_group_color("prod", "web", "#aa0000")
        self.colors.set_host_color("prod", "web", "h2", "#00aa00")
        data = self.ui.to_dict()
        old = {key: value for key, value in data.items() if not key.endswith("_by_id")}
        reread = UiState.from_dict(old)
        self.assertEqual(reread.inventory_colors[self.scope],
                         {"groups": {"prod/web": "#aa0000"}, "hosts": {"prod::web::h2": "#00aa00"}})
        win = mock.Mock(manager=self.manager, _ui=reread)
        win.tree.make_host_key = self.win.tree.make_host_key
        from ophion.gtkui.controllers.colors import ColorController

        again = ColorController(win)  # back on the new build: the id keys are made again
        _top, web, _h1 = self.ids()
        self.assertEqual(again.by_id.maps["groups"], {web: "#aa0000"})
        self.assertEqual(again.item_color_for("prod", "web", "h2"), "#00aa00")

    def test_imported_colours_replace_by_path_and_id(self) -> None:
        _top, web, h1 = self.ids()
        self.colors.set_group_color("prod", "web", "#aa0000")
        self.colors.apply_imported({"prod/web": "#cc0000"}, {"prod::web::h1": "#00cc00"})
        self.assertEqual(self.colors.group_colors["prod/web"], "#cc0000")
        self.assertEqual(self.by_id(), ({web: "#cc0000"}, {h1: "#00cc00"}))
        self.assertEqual(self.colors.item_color_for("prod", "web", "h1"), "#00cc00")

    def test_two_inventories_keep_their_own_id_maps(self) -> None:
        self.colors.set_group_color("prod", "web", "#aa0000")
        store = InventoryStore(self.tmp / "other.db")
        store.open()
        self.addCleanup(store.close)
        other = StoreConfigManager(store)
        self.assertTrue(other.create_parent_group("prod")[0])
        self.assertTrue(other.create_child_group("prod", "web")[0])
        self.win.manager = other
        self.colors.activate()
        self.assertEqual(self.colors.item_color_for("prod", "web"), "")
        self.assertEqual(self.ui.group_colors_by_id.get(scope_for(other.base_dir), {}), {})


class FolderColorTests(_Colors, unittest.TestCase):
    def make_manager(self):
        return ConfigManager(self.tmp / "conf.d")

    def test_no_id_maps(self) -> None:
        self.colors.set_group_color("prod", "web", "#aa0000")
        self.colors.set_host_color("prod", "web", "h1", "#00aa00")
        self.assertEqual(self.ui.group_colors_by_id, {})
        self.assertEqual(self.ui.host_colors_by_id, {})
        self.assertNotIn("group_colors_by_id", self.ui.to_dict())
        self.assertEqual(self.colors.item_color_for("prod", "web", "h1"), "#00aa00")


if __name__ == "__main__":
    unittest.main()
