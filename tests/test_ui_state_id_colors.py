"""Id-keyed tree colours in the UI state (step 1.2): ``group_colors_by_id`` / ``host_colors_by_id``.

Additive: ``{inventory scope: {id: colour}}`` next to the path-keyed maps, written only when not empty, read
tolerantly, and a one-time copy of the file (``.ui_state.json.pre-id-colors.bak``) before the first save that
writes them. Older versions ignore the new keys (``tools/refactor_crossversion.sh`` reads a file with them in
the pre-refactor build).
"""

import json
import os
import stat
import tempfile
import unittest
from pathlib import Path

from ophion.gtkui.controllers.ui_state import (
    ID_COLORS_BACKUP_SUFFIX,
    UiState,
    backup_before_id_colors,
    load_ui_state,
    save_ui_state,
)


class IdColorStateTests(unittest.TestCase):
    def test_not_written_when_empty(self) -> None:
        state = UiState(group_colors={"Prod": "#aa0000"})
        self.assertNotIn("group_colors_by_id", state.to_dict())
        self.assertNotIn("host_colors_by_id", state.to_dict())
        state.group_colors_by_id = {"/inv.db": {}}
        self.assertNotIn("group_colors_by_id", state.to_dict())

    def test_round_trip(self) -> None:
        state = UiState(group_colors={"Prod": "#aa0000"}, host_colors={"Prod::::web": "#00aa00"},
                        group_colors_by_id={"/inv.db": {"g1": "#aa0000"}, "/empty.db": {}},
                        host_colors_by_id={"/inv.db": {"h1": "#00aa00"}})
        data = json.loads(json.dumps(state.to_dict()))
        self.assertEqual(data["group_colors_by_id"], {"/inv.db": {"g1": "#aa0000"}})
        self.assertEqual(data["host_colors_by_id"], {"/inv.db": {"h1": "#00aa00"}})
        loaded = UiState.from_dict(data)
        self.assertEqual(loaded.group_colors_by_id, {"/inv.db": {"g1": "#aa0000"}})
        self.assertEqual(loaded.host_colors_by_id, {"/inv.db": {"h1": "#00aa00"}})
        self.assertEqual(loaded.group_colors, {"Prod": "#aa0000"})  # the path-keyed maps are unchanged

    def test_tolerant_read(self) -> None:
        loaded = UiState.from_dict({"group_colors_by_id": {"/a": {"g1": "#aa0000", "g2": 3}, "/b": "junk", 4: {}},
                                    "host_colors_by_id": ["junk"]})
        self.assertEqual(loaded.group_colors_by_id, {"/a": {"g1": "#aa0000"}, "/b": {}})
        self.assertEqual(loaded.host_colors_by_id, {})
        self.assertEqual(UiState.from_dict({}).group_colors_by_id, {})


class PreIdColorsBackupTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="ophion-ui-state-")
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / ".ui_state.json"
        self.backup = self.path.with_name(self.path.name + ID_COLORS_BACKUP_SUFFIX)

    def with_ids(self) -> dict:
        return UiState(group_colors={"Prod": "#aa0000"}, group_colors_by_id={"/inv.db": {"g1": "#aa0000"}}).to_dict()

    def test_made_once_before_the_first_save_with_id_maps(self) -> None:
        before = UiState(group_colors={"Prod": "#aa0000"}).to_dict()
        self.assertTrue(save_ui_state(self.path, before))
        self.assertFalse(self.backup.exists())  # no id maps written: no copy
        original = self.path.read_bytes()
        self.assertTrue(save_ui_state(self.path, self.with_ids()))
        self.assertEqual(self.backup.read_bytes(), original)
        self.assertEqual(stat.S_IMODE(os.stat(self.backup).st_mode), 0o600)
        self.assertIn("group_colors_by_id", load_ui_state(self.path))
        changed = UiState(group_colors={"Prod": "#bb0000"}).to_dict()
        self.assertTrue(save_ui_state(self.path, changed))  # an older version's kind of file again …
        self.assertTrue(save_ui_state(self.path, self.with_ids()))  # … then id maps again
        self.assertEqual(self.backup.read_bytes(), original)  # never overwritten

    def test_nothing_without_a_file_or_when_it_already_has_id_maps(self) -> None:
        backup_before_id_colors(self.path, self.with_ids())
        self.assertFalse(self.backup.exists())  # first run: nothing to keep
        self.assertTrue(save_ui_state(self.path, self.with_ids()))
        self.assertFalse(self.backup.exists())
        backup_before_id_colors(self.path, self.with_ids())
        self.assertFalse(self.backup.exists())  # the file already carries id maps


if __name__ == "__main__":
    unittest.main()
