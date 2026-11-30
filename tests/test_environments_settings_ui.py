"""Settings → Environments in the real window: Apply updates the registry and settings, renames can rewrite the
hosts (both backends), Cancel changes nothing."""

import unittest
from unittest import mock

from tests.gtk_window_fixture import WindowSandbox, display_available


@unittest.skipUnless(display_available(), "needs a display")
class EnvironmentsSettingsTests(unittest.TestCase):
    store = False

    def setUp(self) -> None:
        self.sandbox = WindowSandbox(store=self.store)
        self.addCleanup(self.sandbox.close)
        self.win = self.sandbox.window
        host = self.host("web-01")
        host.metadata["environment"] = "prod"
        ok, message = self.win.manager.update_host(host.parent_group, host.child_group, host.alias, host)
        self.assertTrue(ok, message)

    def host(self, alias):
        from ophion.inventory.openssh import iter_hosts

        return next(h for h in iter_hosts(self.win.manager.tree) if h.alias == alias)

    def run_settings(self, act, response):
        from ophion.gtkui.dialogs.preferences import PreferencesDialog

        notifications = []

        def run(dialog):
            act(self.win.app_dialogs._environments_page)
            return response

        with mock.patch.object(PreferencesDialog, "run", run), \
                mock.patch.object(type(self.win.app_dialogs), "notify", lambda _s, *a, **k: notifications.append(a)):
            self.win.app_dialogs.open_settings()
        return notifications

    def rename(self, page) -> None:
        from ophion.environments import Environment

        old = page.settings.items[0]
        page.apply_edit(old, Environment("Live", old.color, old.badge, True, old.aliases), update_hosts=True)

    def test_cancel_changes_nothing(self) -> None:
        from gi.repository import Gtk

        self.run_settings(self.rename, Gtk.ResponseType.CANCEL)
        self.assertEqual(self.win.environments.registry.items[0].name, "Production")
        self.assertEqual(self.host("web-01").metadata["environment"], "prod")

    def test_apply_renames_and_rewrites_the_hosts(self) -> None:
        from gi.repository import Gtk

        from ophion.settings import AppSettings

        seen = []
        self.win.environments.registry.subscribe(seen.append)
        self.run_settings(self.rename, Gtk.ResponseType.OK)
        registry = self.win.environments.registry
        self.assertEqual(registry.items[0].name, "Live")
        self.assertEqual(len(seen), 1)  # subscribers were told once
        self.assertEqual(self.host("web-01").metadata["environment"], "Live")
        saved = AppSettings.load(self.win.app_dialogs.settings.config_path).environments
        self.assertEqual(saved.items[0].name, "Live")
        self.assertEqual(registry.resolve("Production").name, "Live")  # the old name is an alias

    def test_page_is_after_appearance(self) -> None:
        from gi.repository import Gtk

        from ophion.gtkui.dialogs.preferences import PreferencesDialog

        captured = []
        with mock.patch.object(PreferencesDialog, "run", lambda d: captured.append(d.layout.page_ids) or
                               Gtk.ResponseType.CANCEL):
            self.win.app_dialogs.open_settings()
        self.assertEqual(captured[0][:2], ["appearance", "environments"])


class EnvironmentsSettingsStoreTests(EnvironmentsSettingsTests):
    store = True


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(display_available(), "needs a display")
class EnvironmentFilterWindowTests(unittest.TestCase):
    def test_the_tree_filter_resolves_through_the_window_registry(self) -> None:
        sandbox = WindowSandbox()
        self.addCleanup(sandbox.close)
        tree = sandbox.window.tree
        self.assertEqual(tree._environment_key("live"), "production")
        self.assertEqual(tree._environment_key("Lab"), "")
