"""Settings → Environments (``gtkui/dialogs/environments_page.py``): list, edit, rename, remove, reset, found."""

import unittest

from tests.gtk_window_fixture import display_available as gtk_available

if gtk_available():
    from gi.repository import Gtk

    from ophion.environment_hosts import HostValue
    from ophion.environments import DEFAULT_ENVIRONMENTS, Environment, EnvironmentRegistry, EnvironmentSettings
    from ophion.gtkui.dialogs.environments_page import (
        EnvironmentEditDialog,
        EnvironmentRemoveDialog,
        EnvironmentsPage,
    )
    from ophion.gtkui.dialogs.settings_layout import SettingsPageLayout


def _drain() -> None:
    from ophion.gtkui.tasks import RUNNER

    for _ in range(200):
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        if not getattr(RUNNER, "_active", None):
            break


HOSTS = [HostValue(("p", "c", "a"), "prod"), HostValue(("p", "c", "b"), "Production"),
         HostValue(("p", "c", "d"), "Lab"), HostValue(("p", "c", "e"), "")]


@unittest.skipUnless(gtk_available(), "needs a display")
class EnvironmentsPageTests(unittest.TestCase):
    def make(self, settings=None):
        layout = SettingsPageLayout()
        layout.new_page("appearance", "Appearance")
        layout.new_page("terminal", "Terminal")
        page = EnvironmentsPage(layout, EnvironmentRegistry(settings or EnvironmentSettings()), hosts=HOSTS)
        return layout, page

    def test_placed_after_appearance_and_lists_the_environments(self) -> None:
        layout, page = self.make()
        self.assertEqual(layout.page_ids, ["appearance", "environments", "terminal"])
        self.assertEqual(len(page.list.get_children()), 3)
        self.assertIsNone(page.values())  # nothing changed

    def test_counts(self) -> None:
        _layout, page = self.make()
        page._counted(__import__("ophion.environment_hosts", fromlist=["counts"]).counts(HOSTS, page._registry()))
        self.assertEqual(page.host_count(DEFAULT_ENVIRONMENTS[0]), 2)

    def test_rename_keeps_an_alias_and_can_rewrite_hosts(self) -> None:
        _layout, page = self.make()
        old = page.settings.items[0]
        page.apply_edit(old, Environment("Live", old.color, old.badge, True, old.aliases), update_hosts=True)
        values = page.values()
        self.assertEqual(values.items[0].name, "Live")
        self.assertIn("Production", values.items[0].aliases)
        self.assertEqual(sorted((c.key[2], c.new) for c in page.host_changes()), [("a", "Live"), ("b", "Live")])

    def test_remove_with_and_without_moving(self) -> None:
        _layout, page = self.make()
        page.apply_remove(page.settings.items[1])
        self.assertEqual(page.host_changes(), [])
        page.apply_remove(page.settings.items[0], move_to="Development")
        self.assertEqual([e.name for e in page.values().items], ["Development"])
        self.assertEqual({c.new for c in page.host_changes()}, {"Development"})

    def test_move_reset_and_empty_state(self) -> None:
        _layout, page = self.make(EnvironmentSettings(items=[]))
        self.assertFalse(page.list.get_visible())
        self.assertEqual(page.values(), None)
        page.reset(confirm=False)
        self.assertEqual(page.values().items, list(DEFAULT_ENVIRONMENTS))
        page.list.select_row(page.list.get_row_at_index(2))
        page.move_selected(-1)
        self.assertEqual([e.name for e in page.settings.items], ["Production", "Development", "Staging"])

    def test_safety_toggles(self) -> None:
        _layout, page = self.make()
        page.safety_checks["confirm_connect"].set_active(True)
        self.assertTrue(page.values().confirm_connect)

    def test_edit_dialog_validation(self) -> None:
        dialog = EnvironmentEditDialog(None, EnvironmentSettings())
        try:
            dialog.name_entry.set_text("prod")  # an alias of Production
            self.assertIsNotNone(dialog.error())
            self.assertFalse(dialog.primary_button.get_sensitive())
            dialog.name_entry.set_text("Disaster Recovery")
            dialog.aliases_entry.set_text("dr, DR , ")
            dialog.badge_entry.set_text("dr")
            self.assertIsNone(dialog.error())
            self.assertEqual(dialog.environment(), Environment("Disaster Recovery", "", "DR", False, ("dr", "DR")))
        finally:
            dialog.destroy()

    def test_edit_dialog_rename_offers_the_host_update(self) -> None:
        env = DEFAULT_ENVIRONMENTS[0]
        dialog = EnvironmentEditDialog(None, EnvironmentSettings(), env, host_count=2)
        try:
            self.assertIsNone(dialog.error())  # its own name and aliases are not a clash
            self.assertFalse(dialog.update_hosts_check.get_sensitive())
            dialog.name_entry.set_text("Live")
            self.assertTrue(dialog.update_hosts_check.get_sensitive())
        finally:
            dialog.destroy()

    def test_remove_dialog(self) -> None:
        dialog = EnvironmentRemoveDialog(None, DEFAULT_ENVIRONMENTS[0], DEFAULT_ENVIRONMENTS[1:], 3)
        try:
            self.assertEqual(dialog.move_combo.get_active_id(), "")
        finally:
            dialog.destroy()


if __name__ == "__main__":
    unittest.main()
