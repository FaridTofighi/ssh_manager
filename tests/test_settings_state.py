"""Settings owns a reversible draft; confirmed persistence is not retried as failure."""

from copy import deepcopy
from dataclasses import replace
import json
import unittest
from unittest import mock

from tests.gtk_window_fixture import WindowSandbox, display_available


@unittest.skipUnless(display_available(), 'needs a display')
class SettingsStateTests(unittest.TestCase):
    store = True

    def setUp(self):
        self.sandbox = WindowSandbox(store=self.store)
        self.addCleanup(self.sandbox.close)
        self.win = self.sandbox.window
        self.owner = self.win.app_dialogs
        from ophion.gtkui.theme.loader import get_theme_manager
        self.theme = get_theme_manager()
        self.addCleanup(self.theme.set_accent, self.theme.accent)
        self.theme.set_accent('default')

    def run_settings(self, run, *, discard=True):
        from ophion.gtkui.dialogs.preferences import PreferencesDialog
        with mock.patch.object(PreferencesDialog, 'run', run), \
                mock.patch('ophion.gtkui.dialogs.preferences_lifecycle.confirm_discard', return_value=discard) as confirm:
            self.owner.open_settings()
        return confirm

    def test_failed_save_keeps_same_draft_then_retry_persists_once(self):
        from gi.repository import Gtk
        from ophion import settings
        original = settings.write_json_atomic
        writes = []
        dialogs = []
        def write(path, payload, **kwargs):
            writes.append(deepcopy(payload))
            if len(writes) == 1:
                raise OSError('synthetic disk failure')
            return original(path, payload, **kwargs)
        def run(dialog):
            dialogs.append(dialog)
            if len(dialogs) == 1:
                dialog._connect_timeout_spin.set_value(43)
                dialog.accent_picker.set_value('orange', notify=True)
            else:
                self.assertEqual(len(dialogs), 2)
                self.assertIs(dialog, dialogs[0])
                self.assertEqual(dialog._connect_timeout_spin.get_value(), 43)
                self.assertIn('could not be saved', dialog.layout.error.get_text())
                self.assertEqual(self.owner.settings.connect_timeout, 10)
            return Gtk.ResponseType.OK
        with mock.patch('ophion.settings.write_json_atomic', side_effect=write), \
                mock.patch.object(self.owner, 'notify') as notices:
            self.run_settings(run)
        self.assertEqual(len(writes), 2)
        self.assertEqual(settings.AppSettings.load(self.owner.settings.config_path).connect_timeout, 43)
        self.assertEqual(sum('Settings saved.' in str(c) for c in notices.call_args_list), 1)

    def test_failed_save_then_discard_restores_previews_without_disk_write(self):
        from gi.repository import Gtk
        before = self.win._ui_state_path.read_bytes() if self.win._ui_state_path.exists() else None
        initial = (self.win.colors.default_group_color, self.win.colors.default_host_color)
        calls = []
        def run(dialog):
            calls.append(dialog)
            if len(calls) == 1:
                dialog.accent_picker.set_value('orange', notify=True)
                dialog.group_color_picker.set_value('#2F6FEB', notify=True)
                self.assertEqual(self.win.colors.default_group_color, '#2F6FEB')
                self.assertEqual(self.win._ui.default_group_color, initial[0])
                self.assertEqual(self.win._ui_state_path.read_bytes() if self.win._ui_state_path.exists() else None, before)
                return Gtk.ResponseType.OK
            self.assertEqual(len(calls), 2)
            return Gtk.ResponseType.CANCEL
        with mock.patch('ophion.settings.write_json_atomic', side_effect=OSError('synthetic')):
            confirm = self.run_settings(run)
        confirm.assert_called_once()
        self.assertEqual(self.theme.accent, 'default')
        self.assertEqual((self.win.colors.default_group_color, self.win.colors.default_host_color), initial)
        self.assertEqual(self.win._ui_state_path.read_bytes() if self.win._ui_state_path.exists() else None, before)

    def test_cancel_clean_does_not_confirm(self):
        from gi.repository import Gtk
        self.run_settings(lambda _dialog: Gtk.ResponseType.CANCEL).assert_not_called()

    def test_dirty_close_can_continue_editing_and_save(self):
        from gi.repository import Gtk
        calls = []
        def run(dialog):
            calls.append(dialog)
            if len(calls) == 1:
                dialog._connect_timeout_spin.set_value(55)
                return Gtk.ResponseType.DELETE_EVENT
            self.assertEqual(len(calls), 2)
            self.assertIs(calls[0], dialog)
            self.assertEqual(dialog._connect_timeout_spin.get_value(), 55)
            return Gtk.ResponseType.OK
        confirm = self.run_settings(run, discard=False)
        confirm.assert_called_once()
        self.assertEqual(self.owner.settings.connect_timeout, 55)

    def test_escape_discard_does_not_publish_cross_page_draft(self):
        from gi.repository import Gtk
        initial = deepcopy(self.owner.settings)
        def run(dialog):
            dialog._connect_timeout_spin.set_value(51)
            dialog._protocol_log_check.set_active(True)
            dialog.layout.show_page('terminal')
            return Gtk.ResponseType.CLOSE
        self.run_settings(run).assert_called_once()
        self.assertEqual(self.owner.settings, initial)

    def test_confirmed_commit_with_ui_save_failure_is_single_partial_and_closes(self):
        from gi.repository import Gtk
        from ophion.settings import AppSettings
        runs = []
        def run(dialog):
            runs.append(dialog)
            self.assertEqual(len(runs), 1)
            dialog._connect_timeout_spin.set_value(31)
            dialog._ui_font_spin.set_value(16)
            return Gtk.ResponseType.OK
        with mock.patch.object(self.owner, 'persist_ui', return_value=False), \
                mock.patch.object(self.owner, 'notify') as notices:
            self.run_settings(run)
        self.assertEqual(AppSettings.load(self.owner.settings.config_path).connect_timeout, 31)
        self.assertEqual(len(notices.call_args_list), 1)
        self.assertIn('interface preferences could not be saved', str(notices.call_args_list))
        self.assertNotIn('Settings saved.', str(notices.call_args_list))

    def test_post_commit_refresh_failure_does_not_repeat_or_lose_settings(self):
        from gi.repository import Gtk
        from ophion.settings import AppSettings
        def run(dialog):
            dialog._connect_timeout_spin.set_value(29)
            dialog._rdp_sessions_spin.set_value(13)
            return Gtk.ResponseType.OK
        with mock.patch.object(self.win.sessions, 'refresh_rdp_engines', side_effect=RuntimeError('synthetic')), \
                mock.patch.object(self.owner, 'notify') as notices:
            self.run_settings(run)
        persisted = AppSettings.load(self.owner.settings.config_path)
        self.assertEqual((persisted.connect_timeout, persisted.remote_desktop.max_sessions), (29, 13))
        self.assertEqual(self.owner.settings, persisted)
        self.assertEqual(len(notices.call_args_list), 1)
        self.assertIn('live preferences could not be applied', str(notices.call_args_list))
        self.assertNotIn('Settings saved.', str(notices.call_args_list))

    def test_changed_shortcuts_and_environment_persist_coherent_candidate(self):
        from gi.repository import Gtk
        from ophion.settings import AppSettings
        def run(dialog):
            page = self.owner._environments_page
            old = page.settings.items[0]
            page.apply_edit(old, replace(old, name='Operations'), False)
            dialog.shortcuts_page.editor.clear('copy')
            dialog._connect_timeout_spin.set_value(44)
            return Gtk.ResponseType.OK
        self.run_settings(run)
        persisted = AppSettings.load(self.owner.settings.config_path)
        self.assertEqual(persisted.environments.items[0].name, 'Operations')
        self.assertEqual(persisted.shortcuts, self.win.shortcut_registry.to_dict())
        self.assertEqual(persisted.connect_timeout, 44)

    def test_concurrent_untouched_setting_is_preserved(self):
        from gi.repository import Gtk
        from ophion.settings import AppSettings
        def run(dialog):
            self.owner.settings.auth_timeout = 71
            dialog._connect_timeout_spin.set_value(34)
            return Gtk.ResponseType.OK
        self.run_settings(run)
        persisted = AppSettings.load(self.owner.settings.config_path)
        self.assertEqual((persisted.connect_timeout, persisted.auth_timeout), (34, 71))

    def test_concurrent_changed_setting_is_rejected_without_overwrite(self):
        from gi.repository import Gtk
        calls = []
        def run(dialog):
            calls.append(dialog)
            if len(calls) == 1:
                self.owner.settings.auth_timeout = 71
                dialog._auth_timeout_spin.set_value(33)
                return Gtk.ResponseType.OK
            self.assertEqual(len(calls), 2)
            self.assertIn('changed elsewhere', dialog.layout.error.get_text())
            return Gtk.ResponseType.CANCEL
        with mock.patch('ophion.settings.save_settings_checked') as writer:
            self.run_settings(run)
        writer.assert_not_called()
        self.assertEqual(self.owner.settings.auth_timeout, 71)

    def test_preview_publishes_only_on_save(self):
        from gi.repository import Gtk
        before = self.win._ui_state_path.read_bytes() if self.win._ui_state_path.exists() else None
        def run(dialog):
            dialog.group_color_picker.set_value('#2F6FEB', notify=True)
            dialog.host_color_picker.set_value('#AA4455', notify=True)
            self.assertEqual(self.win._ui_state_path.read_bytes() if self.win._ui_state_path.exists() else None, before)
            return Gtk.ResponseType.OK
        self.run_settings(run)
        state = json.loads(self.win._ui_state_path.read_text())
        self.assertEqual((state['default_group_color'], state['default_host_color']), ('#2F6FEB', '#AA4455'))

    def test_dirty_tracks_environment_host_plan_and_resets_after_revert(self):
        from ophion.gtkui.dialogs.preferences import PreferencesDialog
        from ophion.gtkui.dialogs.preferences_lifecycle import PreferencesDraft
        from ophion.gtkui.controllers.environment_settings import attach_page
        from ophion.environment_hosts import Change
        dialog = PreferencesDialog(self.win, self.win._theme_mode, 1.0, 11, self.owner.settings, tree_colors=self.win.colors)
        page = attach_page(self.win, dialog)
        draft = PreferencesDraft(self.owner, dialog, page)
        try:
            self.assertFalse(draft.dirty())
            dialog._connect_timeout_spin.set_value(91)
            self.assertTrue(draft.dirty())
            dialog._connect_timeout_spin.set_value(10)
            self.assertFalse(draft.dirty())
            key = ('p', 'c', 'h')
            page.changes[key] = Change(key, 'old', 'new')
            self.assertTrue(draft.dirty())
            page.changes.clear()
            self.assertFalse(draft.dirty())
            # Immediate security state is not a deferred preference or reset target.
            self.owner.settings.passwords_off = not self.owner.settings.passwords_off
            self.assertFalse(draft.dirty())
        finally:
            draft.close()
            dialog.destroy()

    def test_dirty_observers_release_removed_widgets_and_queued_refresh(self):
        from gi.repository import GLib, Gtk
        from ophion.gtkui.dialogs.preferences import PreferencesDialog
        from ophion.gtkui.dialogs.preferences_lifecycle import PreferencesDraft
        dialog = PreferencesDialog(self.win, self.win._theme_mode, 1.0, 11, self.owner.settings)
        draft = PreferencesDraft(self.owner, dialog, None)
        try:
            page = dialog.layout.page('connection')
            label = Gtk.Label(label='Synthetic transient row')
            page.body.add(label)  # Gtk.Container.add emits the dynamic-child signal (Box.pack_start does not)
            self.assertIn(label, draft.widgets)
            label.get_parent().remove(label)
            self.assertNotIn(label, draft.widgets)
            self.assertFalse(any(widget is label for widget, _handler in draft.connections))
            dialog._connect_timeout_spin.set_value(32)
            source = draft.pending
            self.assertGreater(source, 0)
            draft.refresh()  # a synchronous error refresh must not lose the queued source id
            self.assertEqual(draft.pending, source)
            draft.close()
            self.assertIsNone(GLib.MainContext.default().find_source_by_id(source))
            self.assertFalse(draft.connections)
        finally:
            draft.close()
            dialog.destroy()


class FolderSettingsStateTests(SettingsStateTests):
    store = False


@unittest.skipUnless(display_available(), 'needs a display')
class MappedSettingsStateTests(unittest.TestCase):
    """Actual modal buttons, failure display, discard dialog and successful retry."""
    store = True
    setUp = SettingsStateTests.setUp

    def record(self, label, widget):
        """External evidence driver records the actual mapped native widgets."""

    def test_mapped_failed_save_keep_editing_and_retry(self):
        import time
        from gi.repository import GLib, Gtk
        from ophion import settings
        from ophion.gtkui.dialogs.confirm import ConfirmDialog
        from ophion.gtkui.dialogs.preferences import PreferencesDialog
        from tests.test_environment_management import MappedEnvironmentManagementTests

        self.sandbox.show_patch.stop()
        self.win.resize(1200, 800)
        self.win.show_all()
        MappedEnvironmentManagementTests.settle(self, self.win)
        writes, seen, errors = [], [], []
        stage = [0]
        initial_dialog = []
        original = settings.write_json_atomic
        deadline = time.monotonic() + 12
        emergency = []
        def write(path, payload, **kwargs):
            writes.append(deepcopy(payload))
            if len(writes) == 1:
                raise OSError('synthetic checked-write failure')
            return original(path, payload, **kwargs)
        def capture(label, widget):
            MappedEnvironmentManagementTests.settle(self, widget)
            self.assertTrue(widget.get_mapped())
            seen.append(label)
            self.record(label, widget)
        def drive():
            try:
                self.assertLess(time.monotonic(), deadline, 'Mapped Settings state did not reach the required transition')
                dialogs = [w for w in Gtk.Window.list_toplevels() if isinstance(w, PreferencesDialog) and w.get_visible()]
                confirmations = [w for w in Gtk.Window.list_toplevels() if isinstance(w, ConfirmDialog) and w.get_visible()]
                if stage[0] == 0 and dialogs:
                    dialog = dialogs[0]
                    initial_dialog.append(dialog)
                    dialog.layout.show_page('connection')
                    dialog._connect_timeout_spin.set_value(67)
                    capture('dirty-before-save', dialog)
                    stage[0] = 1
                    dialog.primary_button.clicked()
                elif stage[0] == 1 and dialogs and dialogs[0].layout.error.get_visible():
                    dialog = dialogs[0]
                    self.assertIs(dialog, initial_dialog[0])
                    self.assertEqual(dialog._connect_timeout_spin.get_value(), 67)
                    self.assertEqual(self.owner.settings.connect_timeout, 10)
                    self.assertIn('could not be saved', dialog.layout.error.get_text())
                    capture('failed-save-draft-retained', dialog)
                    stage[0] = 2
                    dialog.get_widget_for_response(Gtk.ResponseType.CANCEL).clicked()
                elif stage[0] == 2 and confirmations:
                    capture('discard-confirmation', confirmations[0])
                    stage[0] = 3
                    confirmations[0].cancel_button.clicked()
                elif stage[0] == 3 and dialogs and not confirmations:
                    dialog = dialogs[0]
                    self.assertIs(dialog, initial_dialog[0])
                    self.assertEqual(dialog._connect_timeout_spin.get_value(), 67)
                    capture('continued-editing-before-retry', dialog)
                    stage[0] = 4
                    dialog.primary_button.clicked()
                    return False
                return True
            except BaseException as error:
                errors.append(error)
                patch = mock.patch('ophion.gtkui.dialogs.preferences_lifecycle.confirm_discard', return_value=True)
                emergency.append(patch)
                patch.start()
                for window in Gtk.Window.list_toplevels():
                    if isinstance(window, Gtk.Dialog):
                        window.response(Gtk.ResponseType.CANCEL)
                return False
        source = GLib.timeout_add(20, drive)  # bounded state readiness; not an arbitrary screenshot delay
        try:
            with mock.patch('ophion.settings.write_json_atomic', side_effect=write):
                self.win._sidebar.settings_link.clicked()
            if errors:
                raise errors[0]
            self.assertEqual(stage[0], 4)
            self.assertEqual(len(writes), 2)
            self.assertEqual(settings.AppSettings.load(self.owner.settings.config_path).connect_timeout, 67)
            self.assertEqual(seen, ['dirty-before-save', 'failed-save-draft-retained',
                                    'discard-confirmation', 'continued-editing-before-retry'])
        finally:
            if stage[0] < 4 and not errors:
                GLib.source_remove(source)
            for patch in emergency:
                patch.stop()


class MappedFolderSettingsStateTests(MappedSettingsStateTests):
    store = False
