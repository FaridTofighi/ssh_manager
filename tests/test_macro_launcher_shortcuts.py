"""Macro launcher uses the existing editable shortcut registry and Settings draft."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ophion.gtkui.controllers.shortcut_registry import ExtraEntry, ShortcutRegistry, canonical
from ophion.gtkui.controllers.shortcuts import ACTIONS, G_MACROS
from ophion.settings import AppSettings
from tests.gtk_window_fixture import WindowSandbox, display_available
from tests import test_broadcast_input_policy as broadcast_fixture


ACTION = "macro-launcher"
CONFIGURED = "<Primary><Alt><Shift>F12"
DEFAULT = "<Primary><Alt><Shift>m"
FOCUS_MODE = "<Primary><Shift>m"


class MacroLauncherRegistryTests(unittest.TestCase):
    def test_action_is_editable_without_stealing_existing_focus_mode_default(self):
        registry = ShortcutRegistry()
        spec = registry.spec(ACTION)
        self.assertIsNotNone(spec)
        self.assertEqual(spec.title, "Open macro launcher")
        self.assertEqual(spec.group, G_MACROS)
        self.assertEqual(spec.detailed_name, "win.macro-launcher")
        self.assertFalse(spec.parameter)
        self.assertEqual(registry.effective_accels(ACTION), (canonical(DEFAULT),))
        self.assertEqual(registry.conflicts(FOCUS_MODE), ["toggle-maximize"])
        self.assertEqual(registry.effective_accels("toggle-maximize"),
                         (canonical("F11"), canonical(FOCUS_MODE)))
        self.assertEqual(sum(s.name == ACTION for s in ACTIONS), 1)

    def test_existing_user_and_macro_bindings_are_not_replaced_on_upgrade(self):
        overrides = {"macro-manage": [DEFAULT], "toggle-maximize": ["F11"]}
        registry = ShortcutRegistry(overrides=overrides)
        registry.set_extras({"macro:existing": ExtraEntry(
            "Synthetic saved macro", G_MACROS, "win.run-macro('existing')", (CONFIGURED,))})
        self.assertEqual(registry.conflicts(DEFAULT), ["macro-manage"])
        self.assertEqual(registry.conflicts(CONFIGURED), ["macro:existing"])
        self.assertEqual(registry.effective_accels(ACTION), ())
        self.assertEqual(registry.to_dict(), {
            "macro-manage": [canonical(DEFAULT)], "toggle-maximize": [canonical("F11")]})

    def test_default_yields_to_unlocked_macro_without_changing_saved_settings(self):
        registry = ShortcutRegistry()
        application = mock.Mock()
        registry.apply(application, [ACTION])
        application.set_accels_for_action.assert_called_with("win.macro-launcher", [canonical(DEFAULT)])
        registry.set_extras({"macro:existing": ExtraEntry(
            "Synthetic saved macro", G_MACROS, "win.run-macro('existing')", (DEFAULT,))})
        self.assertEqual(registry.conflicts(DEFAULT), ["macro:existing"])
        self.assertEqual(registry.effective_accels(ACTION), ())
        self.assertEqual(registry.to_dict(), {})
        application.reset_mock()
        registry.apply(application, [ACTION])
        self.assertIn(mock.call("win.macro-launcher", []), application.set_accels_for_action.call_args_list)
        registry.set_extras({})
        self.assertEqual(registry.effective_accels(ACTION), (canonical(DEFAULT),))

    def test_conflicting_application_binding_requires_explicit_replace(self):
        from ophion.gtkui.dialogs.shortcuts_page import ShortcutEditor

        registry = ShortcutRegistry()
        editor = ShortcutEditor(registry)
        denied = editor.assign(ACTION, FOCUS_MODE)
        self.assertFalse(denied.ok)
        self.assertEqual(denied.conflicts, ["toggle-maximize"])
        self.assertEqual(editor.to_dict(), {})
        accepted = editor.assign(ACTION, FOCUS_MODE, replace=True)
        self.assertTrue(accepted.ok)
        self.assertEqual(editor.registry.effective_accels("toggle-maximize"), (canonical("F11"),))
        self.assertEqual(editor.registry.effective_accels(ACTION), (canonical(FOCUS_MODE),))
        self.assertEqual(registry.to_dict(), {})  # a Settings draft has not been applied
        editor.reset(ACTION)
        self.assertEqual(editor.registry.effective_accels(ACTION), (canonical(DEFAULT),))
        editor.reset_all()
        self.assertEqual(editor.to_dict(), {})
        self.assertEqual(editor.registry.conflicts(FOCUS_MODE), ["toggle-maximize"])

    def test_existing_encrypted_macro_key_cannot_be_taken_even_with_replace(self):
        from ophion.gtkui.dialogs.shortcuts_page import ShortcutEditor

        registry = ShortcutRegistry()
        registry.set_extras({"macro:existing": ExtraEntry(
            "Synthetic saved macro", G_MACROS, "win.run-macro('existing')", (CONFIGURED,))})
        editor = ShortcutEditor(registry)
        result = editor.assign(ACTION, CONFIGURED, replace=True)
        self.assertFalse(result.ok)
        self.assertEqual(result.conflicts, ["macro:existing"])
        self.assertEqual(editor.registry.effective_accels("macro:existing"), (canonical(CONFIGURED),))
        self.assertEqual(editor.to_dict(), {})

    def test_plain_terminal_control_key_still_requires_existing_warning(self):
        from ophion.gtkui.dialogs.shortcuts_page import ShortcutEditor

        editor = ShortcutEditor(ShortcutRegistry())
        result = editor.assign(ACTION, "<Primary>m")
        self.assertFalse(result.ok)
        self.assertTrue(result.steals_input)
        self.assertEqual(editor.to_dict(), {})

    def test_custom_binding_and_disabled_state_survive_settings_reload(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            settings = AppSettings.load(path)
            registry = ShortcutRegistry(overrides=settings.shortcuts)
            registry.set_accels(ACTION, [CONFIGURED])
            settings.shortcuts = registry.to_dict()
            settings.save()
            reopened = ShortcutRegistry(overrides=AppSettings.load(path).shortcuts)
            self.assertEqual(reopened.effective_accels(ACTION), (canonical(CONFIGURED),))
            reopened.set_accels(ACTION, [])
            settings.shortcuts = reopened.to_dict()
            settings.save()
            self.assertEqual(ShortcutRegistry(overrides=AppSettings.load(path).shortcuts)
                             .effective_accels(ACTION), ())
            self.assertEqual(reopened.conflicts(FOCUS_MODE), ["toggle-maximize"])


@unittest.skipUnless(display_available(), "needs a display")
class MacroLauncherSettingsTests(unittest.TestCase):
    def setUp(self):
        self.sandbox = WindowSandbox(store=True)
        self.addCleanup(self.sandbox.close)
        self.win = self.sandbox.window

    def test_existing_user_override_immediately_reapplies_without_new_default_collision(self):
        registry = self.win.shortcut_registry
        app = self.win.get_application()
        registry.from_dict({"macro-manage": [DEFAULT]})
        self.assertEqual(app.get_accels_for_action("win.macro-launcher"), [])
        self.assertEqual(app.get_accels_for_action("win.macro-manage"), [canonical(DEFAULT)])
        self.assertEqual(AppSettings.load(self.win._settings.config_path).shortcuts,
                         {"macro-manage": [canonical(DEFAULT)]})
        registry.reset("macro-manage")
        self.assertEqual(app.get_accels_for_action("win.macro-launcher"), [canonical(DEFAULT)])

    def test_encrypted_macro_unlock_reapplies_accels_without_stealing_its_key(self):
        from ophion.macros import Macro, MacroStore
        from ophion.gtkui.controllers.macro_controller import macro_action, macro_key

        # WindowSandbox shares one Gtk.Application across synthetic profiles.
        # Remove this fixture's encrypted macro accelerator before destroying it.
        self.addCleanup(self.win.shortcut_registry.set_extras, {})
        box = self.sandbox.use_keybox("synthetic-unlock-shortcut-test")
        writer = MacroStore(self.win.macros.store.path)
        writer.unlock_with_key(box.subkey("macros"), box.id)
        saved = writer.add(Macro(name="Existing encrypted binding", shortcut=[DEFAULT],
                                 steps=[{"type": "text", "text": "synthetic status"}]))
        writer.save()
        encrypted = writer.path.read_bytes()
        writer.lock()
        app = self.win.get_application()
        self.assertEqual(app.get_accels_for_action("win.macro-launcher"), [canonical(DEFAULT)])
        self.win.macros.unlock_with_keybox(box)
        self.assertEqual(self.win.macros.state, "ready")
        self.assertEqual(app.get_accels_for_action("win.macro-launcher"), [])
        self.assertEqual(app.get_accels_for_action(macro_action(saved.id)), [canonical(DEFAULT)])
        self.assertEqual(self.win.shortcut_registry.conflicts(DEFAULT), [macro_key(saved.id)])
        self.assertEqual(self.win.shortcut_registry.to_dict(), {})
        self.assertEqual(self.win.macros.store.path.read_bytes(), encrypted)

    def test_actual_settings_page_lists_searches_and_edits_launcher_in_draft(self):
        from gi.repository import Gtk
        from ophion.gtkui.dialogs.preferences import PreferencesDialog

        def run(dialog):
            dialog.layout.show_page("shortcuts")
            page = dialog.shortcuts_page
            row = page.rows[ACTION]
            self.assertEqual(row.title, "Open macro launcher")
            self.assertEqual(row.group, G_MACROS)
            self.assertNotEqual(row.accel_label.get_text(), "Disabled")
            page.search.set_text("launcher")
            page.search.emit("search-changed")
            self.assertTrue(page._filter(row))
            self.assertFalse(page._filter(page.rows["paste"]))
            self.assertIn("Open macro launcher", row.get_accessible().get_name())
            self.assertTrue(page.assign_interactively(ACTION, CONFIGURED).ok)
            self.assertEqual(dialog.values().shortcuts[ACTION], [canonical(CONFIGURED)])
            self.assertEqual(self.win.shortcut_registry.effective_accels(ACTION), (canonical(DEFAULT),))
            page.clear(ACTION)
            self.assertEqual(page.editor.registry.effective_accels(ACTION), ())
            page.reset(ACTION)
            self.assertNotIn(ACTION, dialog.values().shortcuts)
            return Gtk.ResponseType.CANCEL

        with mock.patch.object(PreferencesDialog, "run", run):
            self.win.app_dialogs.open_settings()

    def test_apply_persists_and_publishes_binding_cancel_discards_next_draft(self):
        from gi.repository import Gtk
        from ophion.gtkui.dialogs.preferences import PreferencesDialog

        def apply(dialog):
            self.assertTrue(dialog.shortcuts_page.assign_interactively(ACTION, CONFIGURED).ok)
            return Gtk.ResponseType.OK

        with mock.patch.object(PreferencesDialog, "run", apply):
            self.win.app_dialogs.open_settings()
        self.assertEqual(self.win.shortcut_registry.effective_accels(ACTION), (canonical(CONFIGURED),))
        path = self.win._settings.config_path
        before = path.read_bytes()
        saved = AppSettings.load(path)
        self.assertEqual(saved.shortcuts[ACTION], [canonical(CONFIGURED)])

        def cancel(dialog):
            dialog.shortcuts_page.clear(ACTION)
            return Gtk.ResponseType.CANCEL

        with mock.patch.object(PreferencesDialog, "run", cancel), \
                mock.patch("ophion.gtkui.dialogs.preferences_lifecycle.confirm_discard", return_value=True):
            self.win.app_dialogs.open_settings()
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(self.win.shortcut_registry.effective_accels(ACTION), (canonical(CONFIGURED),))
        reopened = ShortcutRegistry(overrides=AppSettings.load(path).shortcuts)
        self.assertEqual(reopened.effective_accels(ACTION), (canonical(CONFIGURED),))

    def test_settings_conflict_cancel_preserves_focus_mode_and_registry(self):
        from gi.repository import Gtk
        from ophion.gtkui.dialogs.preferences import PreferencesDialog

        def run(dialog):
            with mock.patch("ophion.gtkui.dialogs.shortcuts_page.confirm", return_value=False) as confirm:
                result = dialog.shortcuts_page.assign_interactively(ACTION, FOCUS_MODE)
            self.assertFalse(result.ok)
            self.assertEqual(result.conflicts, ["toggle-maximize"])
            confirm.assert_called_once()
            self.assertEqual(dialog.values().shortcuts, {})
            return Gtk.ResponseType.CANCEL

        with mock.patch.object(PreferencesDialog, "run", run):
            self.win.app_dialogs.open_settings()
        self.assertEqual(self.win.shortcut_registry.conflicts(FOCUS_MODE), ["toggle-maximize"])


@unittest.skipUnless(display_available(), "needs a display")
class MacroLauncherMappedShortcutTests(unittest.TestCase):
    # Reuse the real mapped three-terminal PTY fixture and native GTK key delivery.
    focus = broadcast_fixture.BroadcastInputPolicyTests.focus
    read = broadcast_fixture.BroadcastInputPolicyTests.read
    expect = broadcast_fixture.BroadcastInputPolicyTests.expect
    key = broadcast_fixture.BroadcastInputPolicyTests.key

    def setUp(self):
        from ophion.macros import Macro

        broadcast_fixture.BroadcastInputPolicyTests.setUp(self)
        self.sandbox.use_keybox("synthetic-launcher-shortcut-test")
        self.win.macros.start()
        self.assertTrue(broadcast_fixture.wait_for(lambda: self.win.macros.state == "ready"))
        self.win.macros.store.add(Macro(name="Synthetic status", steps=[{"type": "text", "text": "status"}]))
        self.win.macros.sync()
        self.assertIsNotNone(self.win.lookup_action(ACTION))
        self.focus(self.tabs[0])

    def press_accel(self, accel):
        key, modifiers = self.Gtk.accelerator_parse(accel)
        self.key(key, modifiers)

    def assert_launcher_open_without_terminal_input(self):
        from ophion.gtkui.widgets.searchable_list import COL_LABEL

        self.assertTrue(broadcast_fixture.wait_for(
            lambda: getattr(self.win.macros, "_quick_launcher", None) is not None))
        launcher = self.win.macros._quick_launcher
        self.assertTrue(broadcast_fixture.wait_for(launcher.widget.get_mapped))
        self.assertIs(self.win.get_focus(), launcher.widget.list.entry)
        self.assertEqual(launcher.widget.list.store[0][COL_LABEL], "Synthetic status")
        self.assertIs(launcher.context.tab, self.tabs[0])
        self.assertEqual(self.read(), [b"", b"", b""])
        self.press_accel("Escape")
        self.assertTrue(broadcast_fixture.wait_for(lambda: self.win.macros._quick_launcher is None))
        self.assertIs(self.win.get_focus(), self.tabs[0].active_terminal)
        self.assertEqual(self.read(), [b"", b"", b""])

    def test_default_native_shortcut_opens_real_launcher_without_broadcast_bytes(self):
        self.assertEqual(self.win.shortcut_registry.effective_accels(ACTION), (canonical(DEFAULT),))
        self.press_accel(DEFAULT)
        self.assert_launcher_open_without_terminal_input()
        self.key(self.Gdk.KEY_q)
        self.expect([b"q", b"q", b"q"])

    def test_settings_configured_shortcut_applies_live_and_dispatches_real_launcher(self):
        from gi.repository import Gtk
        from ophion.gtkui.dialogs.preferences import PreferencesDialog

        def run(dialog):
            self.assertTrue(dialog.shortcuts_page.assign_interactively(ACTION, CONFIGURED).ok)
            return Gtk.ResponseType.OK

        with mock.patch.object(PreferencesDialog, "run", run):
            self.win.app_dialogs.open_settings()
        self.assertEqual(self.win.get_application().get_accels_for_action("win.macro-launcher"),
                         [canonical(CONFIGURED)])
        self.assertEqual(AppSettings.load(self.win._settings.config_path).shortcuts[ACTION],
                         [canonical(CONFIGURED)])
        self.focus(self.tabs[0])
        self.press_accel(CONFIGURED)
        self.assert_launcher_open_without_terminal_input()
