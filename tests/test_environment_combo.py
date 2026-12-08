"""The environment drop-down (host dialog, bulk dialog), the folder action and "Match to the list"."""

import unittest
from unittest import mock

from tests.gtk_window_fixture import WindowSandbox, display_available

if display_available():
    from ophion.environment_hosts import Change
    from ophion.environments import Environment, EnvironmentRegistry, EnvironmentSettings
    from ophion.gtkui.widgets.environment_combo import NONE_ID, UNLISTED_ID, EnvironmentCombo


@unittest.skipUnless(display_available(), "needs a display")
class ComboTests(unittest.TestCase):
    def ids(self, combo):
        return [row[0] for row in combo.store]

    def test_entries_and_order(self) -> None:
        combo = EnvironmentCombo("", EnvironmentRegistry())
        self.assertEqual(self.ids(combo), [NONE_ID, "Production", "Staging", "Development"])
        self.assertEqual(combo.get_text(), "")
        combo.combo.set_active_id("Staging")
        self.assertEqual(combo.get_text(), "Staging")

    def test_an_alias_is_kept_until_changed(self) -> None:
        combo = EnvironmentCombo("prod", EnvironmentRegistry())
        self.assertEqual(combo.combo.get_active_id(), "Production")
        self.assertEqual(combo.get_text(), "prod")  # not rewritten just by opening the dialog
        combo.combo.set_active_id("Staging")
        combo.combo.set_active_id("Production")
        self.assertEqual(combo.get_text(), "prod")  # back to the stored environment: still untouched

    def test_unlisted_value_is_preserved(self) -> None:
        combo = EnvironmentCombo("Lab", EnvironmentRegistry())
        self.assertEqual(self.ids(combo)[-1], UNLISTED_ID)
        self.assertEqual(combo.combo.get_active_id(), UNLISTED_ID)
        self.assertIn("Lab (not in list)", combo.store[-1][1])
        self.assertEqual(combo.get_text(), "Lab")
        combo.combo.set_active_id(NONE_ID)
        self.assertEqual(combo.get_text(), "")
        combo.combo.set_active_id("Production")
        self.assertEqual(combo.get_text(), "Production")  # the canonical name is written

    def test_empty_registry(self) -> None:
        combo = EnvironmentCombo("", EnvironmentRegistry(EnvironmentSettings(items=[])))
        self.assertFalse(combo.combo.get_sensitive())
        self.assertTrue(combo.hint.get_visible())

    def test_manage_refreshes_and_keeps_the_selection(self) -> None:
        registry = EnvironmentRegistry()
        combo = EnvironmentCombo("Staging", registry,
                                 manage=lambda: registry.set(EnvironmentSettings(items=[Environment("QA"),
                                                                                       *registry.items])))
        combo._on_manage()
        self.assertEqual(self.ids(combo)[1], "QA")
        self.assertEqual(combo.combo.get_active_id(), "Staging")

    def test_set_text_from_a_template(self) -> None:
        combo = EnvironmentCombo("", EnvironmentRegistry())
        combo.set_environment("stage")
        self.assertEqual(combo.combo.get_active_id(), "Staging")
        self.assertEqual(combo.environment_value(), "stage")


@unittest.skipUnless(display_available(), "needs a display")
class HostDialogTests(unittest.TestCase):
    def test_host_dialog_builds_the_metadata_from_the_combo(self) -> None:
        from ophion.config import HostEntry
        from ophion.gtkui.dialogs.host_dialog import HostDialog
        from ophion.gtkui.widgets.environment_combo import EnvironmentCombo as Combo

        dialog = HostDialog(None, HostEntry("web", {"hostname": "web.example"}, metadata={"environment": "Lab"}))
        try:
            self.assertIsInstance(dialog.environment_entry, Combo)
            self.assertEqual(dialog.environment_entry.get_text(), "Lab")
            dialog.environment_entry.combo.set_active_id("Production")
            self.assertEqual(dialog.environment_entry.get_text(), "Production")
        finally:
            dialog.destroy()

    def test_bulk_dialog_result_still_unpacks(self) -> None:
        from ophion.gtkui.dialogs.bulk_tag import BulkTagDialog, BulkTagResult

        result = BulkTagResult((["web"], None), "Staging")
        tags, color = result
        self.assertEqual((tags, color, result.environment), (["web"], None, "Staging"))
        self.assertEqual(result, (["web"], None))
        dialog = BulkTagDialog(None, 3)
        try:
            self.assertFalse(dialog.environment_combo.get_sensitive())
            dialog.set_environment_check.set_active(True)
            self.assertTrue(dialog.environment_combo.get_sensitive())
        finally:
            dialog.destroy()


@unittest.skipUnless(display_available(), "needs a display")
class FolderActionTests(unittest.TestCase):
    store = False

    def setUp(self) -> None:
        self.sandbox = WindowSandbox(store=self.store)
        self.addCleanup(self.sandbox.close)
        self.win = self.sandbox.window

    def envs(self):
        from ophion.inventory.openssh import iter_hosts

        return {h.alias: h.metadata.get("environment", "") for h in iter_hosts(self.win.manager.tree)}

    def test_folder_hosts(self) -> None:
        from ophion.gtkui.controllers.environment_actions import folder_hosts

        tree = self.win.manager.tree
        self.assertEqual(sorted(h.alias for h in folder_hosts(tree, "prod")), ["db-primary", "web-01", "web-02"])
        self.assertEqual(folder_hosts(tree, "nope"), [])

    def test_set_for_a_folder(self) -> None:
        from ophion.gtkui.controllers.environment_actions import set_folder_environment

        asked = []

        class Dialog:
            def __init__(self, _win, folder, count_for):
                asked.append((folder, count_for(True)))

            def ask(self):
                return "Production", True

        written = set_folder_environment(self.win.hosts, "prod", "", dialog_factory=Dialog)
        self.assertEqual(asked, [("prod", 3)])
        self.assertEqual(written, 3)
        envs = self.envs()
        self.assertEqual({envs["web-01"], envs["web-02"], envs["db-primary"]}, {"Production"})
        self.assertEqual(envs["stage-app"], "")

    def test_the_editable_guard_is_always_asked(self) -> None:
        from ophion.gtkui.controllers.environment_actions import set_folder_environment

        with mock.patch.object(self.win, "ensure_editable_inventory", return_value=False, create=True):
            self.assertEqual(set_folder_environment(self.win.hosts, "prod", "", dialog_factory=None), 0)

    def test_bulk_write_skips_read_only_hosts(self) -> None:
        from ophion.gtkui.controllers import environment_actions
        from ophion.inventory.openssh import iter_hosts

        hosts = list(iter_hosts(self.win.manager.tree))
        with mock.patch.object(self.win.creds, "host_is_read_only", lambda h: h.alias == "web-02"), \
                mock.patch.object(type(self.win.hosts), "notify") as notify:
            written = environment_actions.write(self.win.hosts, hosts, "Staging")
        self.assertEqual(written, 3)
        self.assertEqual(self.envs()["web-02"], "")
        notify.assert_called_once()

    def test_folder_menu_item(self) -> None:
        from ophion.gtkui.constants import RowKind
        from ophion.gtkui.controllers.context_menus import group_menu

        labels = [item.label for section in group_menu(self.win.actions, RowKind.PARENT) for item in section.items]
        self.assertIn("Set _Environment for All Hosts…", labels)


class FolderActionStoreTests(FolderActionTests):
    store = True


@unittest.skipUnless(display_available(), "needs a display")
class MatchTests(unittest.TestCase):
    def test_match_dialog_groups_spellings(self) -> None:
        from ophion.gtkui.dialogs.environments_page import MatchDialog

        changes = [Change(("p", "c", "a"), "prod", "Production"), Change(("p", "c", "b"), "prod", "Production"),
                   Change(("p", "c", "c"), "dev", "Development")]
        dialog = MatchDialog(None, changes)
        try:
            self.assertEqual(len(dialog.rows), 2)
            dialog.rows[0][0].set_active(False)  # Development is first (sorted by the new name)
            self.assertEqual(sorted(c.key[2] for c in dialog.chosen()), ["a", "b"])
        finally:
            dialog.destroy()

    def test_page_records_the_chosen_changes(self) -> None:
        from ophion.environment_hosts import HostValue
        from ophion.gtkui.dialogs.environments_page import EnvironmentsPage
        from ophion.gtkui.dialogs.settings_layout import SettingsPageLayout

        layout = SettingsPageLayout()
        page = EnvironmentsPage(layout, EnvironmentRegistry(), hosts=[HostValue(("p", "c", "a"), "PROD")])

        class Dialog:
            def __init__(self, _parent, changes):
                self.changes = changes

            def ask(self):
                return list(self.changes)

        page._matched([Change(("p", "c", "a"), "PROD", "Production")], Dialog)
        self.assertEqual([c.new for c in page.host_changes()], ["Production"])


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(display_available(), "needs a display")
class FoundInHostsDialogTests(unittest.TestCase):
    def test_choices(self) -> None:
        from ophion.gtkui.dialogs.environments_page import FoundInHostsDialog

        dialog = FoundInHostsDialog(None, [("Lab", 2), ("edge", 1)], list(EnvironmentRegistry().items))
        try:
            for _value, check, _combo in dialog.rows:
                check.set_active(True)
            dialog.rows[1][2].set_active_id("Production")
            self.assertEqual(dialog.choices(), [("Lab", None), ("edge", "Production")])
        finally:
            dialog.destroy()
