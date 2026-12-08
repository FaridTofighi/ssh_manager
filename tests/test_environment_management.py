"""User-defined Environment management: persistence, live ownership, and real modal UI."""
from dataclasses import replace
import unittest
from unittest import mock

from ophion.environments import Environment, EnvironmentRegistry, EnvironmentSettings, edit_error, rename
from tests.gtk_window_fixture import WindowSandbox, display_available


class EditingIntegrityTests(unittest.TestCase):
    def test_full_alias_rename_is_rejected_without_losing_any_spelling(self):
        env = Environment('Original', aliases=tuple(f'alias{i}' for i in range(8)))
        settings = EnvironmentSettings(items=[env])
        with self.assertRaisesRegex(ValueError, 'previous name'):
            rename(settings, 'Original', 'Renamed')
        self.assertEqual(settings.items, [env])
        renamed = rename(settings, 'Original', 'alias7').items[0]
        self.assertEqual(len(renamed.aliases), 8)
        for spelling in env.keys():
            self.assertIsNotNone(EnvironmentRegistry(EnvironmentSettings(items=[renamed])).resolve(spelling))

    def test_alias_collision_invalid_name_and_limits_are_not_silently_trimmed(self):
        settings = EnvironmentSettings(items=[Environment('Production', aliases=('prod',))])
        for env in (Environment('Lab', aliases=('PROD',)), Environment('Lab', aliases=('bad\nvalue',)),
                    Environment('Lab', aliases=tuple(str(i) for i in range(9))), Environment('prod')):
            self.assertIsNotNone(edit_error(settings, env))
        self.assertIsNone(edit_error(settings, Environment('آزمایشگاه', aliases=('laboratory',))))

    def test_subscriber_failure_does_not_starve_other_windows(self):
        registry = EnvironmentRegistry()
        seen = []
        registry.subscribe(lambda _r: (_ for _ in ()).throw(RuntimeError('synthetic view failure')))
        registry.subscribe(lambda r: seen.append(r.items))
        with self.assertRaisesRegex(RuntimeError, 'synthetic view'):
            registry.set(EnvironmentSettings(items=[]))
        self.assertEqual(seen, [()])


@unittest.skipUnless(display_available(), 'needs a display')
class EnvironmentManagementTests(unittest.TestCase):
    store = True

    def setUp(self):
        self.sandbox = WindowSandbox(store=self.store)
        self.addCleanup(self.sandbox.close)
        self.win = self.sandbox.window

    def host(self, alias='web-01'):
        from ophion.inventory.openssh import iter_hosts
        return next(h for h in iter_hosts(self.win.manager.tree) if h.alias == alias)

    def settings(self, action, response=None, page=''):
        from gi.repository import Gtk
        from ophion.gtkui.dialogs.preferences import PreferencesDialog
        response = Gtk.ResponseType.OK if response is None else response
        attempted = False
        def run(dialog):
            nonlocal attempted
            if attempted:  # a failed checked save keeps the draft; this test then discards it
                return Gtk.ResponseType.CANCEL
            attempted = True
            action(dialog, self.win.app_dialogs._environments_page)
            return response
        with mock.patch.object(PreferencesDialog, 'run', run), \
                mock.patch('ophion.gtkui.dialogs.preferences_lifecycle.confirm_discard', return_value=True):
            self.win.app_dialogs.open_settings(page)

    def test_navigation_row_and_page_are_visible_before_dialog_runs(self):
        from gi.repository import Gtk
        def inspect(dialog, page):
            row = dialog.layout._rows['environments']
            self.assertTrue(row.get_visible())
            self.assertTrue(row.get_child().get_visible())
            self.assertTrue(page.page.get_visible())
            dialog.layout._sidebar.select_row(row)
            self.assertEqual(dialog.layout.current_page, 'environments')
        self.settings(inspect, Gtk.ResponseType.CANCEL)
        self.settings(lambda d, p: self.assertEqual(d.layout.current_page, 'environments'),
                      Gtk.ResponseType.CANCEL, 'environments')

    def test_failed_save_never_publishes_or_rewrites_hosts_or_reports_success(self):
        from ophion.settings import save_settings_checked
        owner = self.win.app_dialogs
        save_settings_checked(owner.settings)
        before = owner.settings.config_path.read_bytes()
        original = owner.settings.environments.copy()
        def edit(_dialog, page):
            old = page.settings.items[0]
            page.apply_edit(old, replace(old, name='Live'), update_hosts=True)
        with mock.patch('ophion.settings.write_json_atomic', side_effect=OSError('synthetic disk failure')), \
                mock.patch.object(owner, 'notify') as notices:
            self.settings(edit)
        self.assertEqual(owner.settings.config_path.read_bytes(), before)
        self.assertEqual(owner.settings.environments, original)
        self.assertEqual(self.win.environments.registry.settings, original)
        self.assertFalse(any('Settings saved' in str(call) for call in notices.call_args_list))
        self.assertTrue(any('could not be saved' in str(call) for call in notices.call_args_list))

    def test_controller_save_failure_keeps_live_registry_and_settings(self):
        initial = self.win.environments.registry.settings
        with mock.patch('ophion.settings.write_json_atomic', side_effect=OSError('synthetic')):
            with self.assertRaises(OSError):
                self.win.environments.apply(EnvironmentSettings(items=[]))
        self.assertIs(self.win.environments.registry.settings, initial)
        self.assertIs(self.win.app_dialogs.settings.environments, initial)

    def test_custom_badges_use_actual_theme_property(self):
        from types import SimpleNamespace
        from ophion.gtkui.dialogs.environments_page import _is_dark
        from ophion.gtkui.theme.environment_css import EnvironmentCss
        for dark in (False, True):
            with mock.patch('ophion.gtkui.theme.loader.get_theme_manager',
                            return_value=SimpleNamespace(is_dark=dark)):
                self.assertEqual(_is_dark(), dark)
                self.assertEqual(EnvironmentCss._dark(), dark)

    def test_open_combo_preserves_raw_alias_through_rename_and_delete(self):
        from ophion.gtkui.widgets.environment_combo import EnvironmentCombo, UNLISTED_ID
        registry = self.win.environments.registry
        combo = EnvironmentCombo('  prod  ', registry)
        self.addCleanup(combo.destroy)
        registry.set(rename(registry.settings, 'Production', 'Live'))
        self.assertEqual(combo.combo.get_active_id(), 'Live')
        self.assertEqual(combo.get_text(), '  prod  ')
        registry.set(EnvironmentSettings(items=[]))
        self.assertEqual(combo.combo.get_active_id(), UNLISTED_ID)
        self.assertEqual(combo.get_text(), '  prod  ')
        before = len(registry._subscribers)
        combo.destroy()
        self.assertEqual(len(registry._subscribers), before - 1)

    def test_registry_deletion_keeps_the_users_current_selection_not_original(self):
        from ophion.gtkui.widgets.environment_combo import EnvironmentCombo
        registry = self.win.environments.registry
        combo = EnvironmentCombo('legacy', registry)
        self.addCleanup(combo.destroy)
        combo.combo.set_active_id('Staging')
        registry.set(EnvironmentSettings(items=[]))
        self.assertEqual(combo.get_text(), 'Staging')

    def test_all_assignment_surfaces_use_live_custom_registry_and_raw_values(self):
        from ophion.gtkui.dialogs.bulk_tag import BulkTagDialog
        from ophion.gtkui.controllers.environment_actions import SetEnvironmentDialog
        self.win.environments.apply(EnvironmentSettings(items=[Environment('Custom')]))
        host = self.host()
        host.metadata['environment'] = '  legacy spelling  '
        edit = self.win.hosts.host_dialog(host)
        new = self.win.hosts.host_dialog()
        template = self.win.hosts.host_dialog(template_defaults={'environment': 'Custom'})
        bulk = BulkTagDialog(self.win, 2)
        folder = SetEnvironmentDialog(self.win, 'synthetic folder', lambda _sub: 2)
        for dialog in (edit, new, template, bulk, folder):
            self.addCleanup(dialog.destroy)
        self.assertEqual(edit.build_host(host.parent_group, host.child_group).metadata['environment'],
                         '  legacy spelling  ')
        self.assertEqual(template.environment_entry.get_text(), 'Custom')
        combos = [edit.environment_entry, new.environment_entry, template.environment_entry,
                  bulk.environment_combo, folder.combo]
        self.win.environments.apply(EnvironmentSettings(items=[Environment('Custom'), Environment('New custom')]))
        for combo in combos:
            self.assertIn('New custom', [row[0] for row in combo.store])

    def test_shortcut_listener_save_cannot_overwrite_new_environment_or_other_preferences(self):
        from ophion.settings import AppSettings, save_settings_checked
        from ophion.gtkui.dialogs.preferences import PreferencesDialog
        original_values = PreferencesDialog.values
        def values(dialog):
            result = original_values(dialog)
            result.shortcuts = {'settings': ['<Primary><Shift>comma']}
            result.local_shell.login_shell = not result.local_shell.login_shell
            return result
        def edit(_dialog, page):
            page.settings.items = [Environment('Persisted together')]
        with mock.patch.object(PreferencesDialog, 'values', values), \
                mock.patch('ophion.settings.save_settings_checked', wraps=save_settings_checked) as writes:
            self.settings(edit)
        self.assertGreaterEqual(writes.call_count, 1)
        loaded = AppSettings.load(self.win.app_dialogs.settings.config_path)
        self.assertEqual(loaded.environments, self.win.environments.registry.settings)
        self.assertEqual(loaded.local_shell, self.win.app_dialogs.settings.local_shell)
        self.assertEqual(loaded.shortcuts, self.win.shortcut_registry.to_dict())

    def test_same_profile_windows_share_registry_and_other_profiles_are_isolated(self):
        from ophion.gtk_app import SSHManagerWindow
        from ophion.settings import AppSettings
        from ophion.gtkui.widgets.environment_combo import environment_combo
        settings = AppSettings.load(self.win.app_dialogs.settings.config_path)
        second = SSHManagerWindow(self.sandbox.app, self.win.manager.base_dir, settings, manager=self.win.manager)
        self.addCleanup(second.destroy)
        second.host_page.latency.enabled = False
        self.assertIs(second.environments.registry, self.win.environments.registry)
        combo = environment_combo(second)
        self.addCleanup(combo.destroy)
        self.win.environments.apply(EnvironmentSettings(items=[Environment('Custom')]))
        self.assertEqual(settings.environments.items[0].name, 'Custom')
        self.assertIn('Custom', [row[0] for row in combo.store])
        self.assertEqual(second.environments.sidebar.registry.items[0].name, 'Custom')
        other = WindowSandbox(store=self.store)
        self.addCleanup(other.close)
        self.assertIsNot(other.window.environments.registry, self.win.environments.registry)
        self.assertNotEqual(other.window.environments.registry.items, self.win.environments.registry.items)

    def test_stale_settings_dialog_cannot_overwrite_newer_registry(self):
        def edit(_dialog, page):
            page.settings.items = [Environment('Older')]
            self.win.environments.apply(EnvironmentSettings(items=[Environment('Newer')]))
        with mock.patch.object(self.win.app_dialogs, 'notify') as notice:
            self.settings(edit)
        self.assertEqual(self.win.environments.registry.items[0].name, 'Newer')
        self.assertTrue(any('another window' in str(c) for c in notice.call_args_list))

    def test_explicit_alias_edits_round_trip_without_silent_loss_or_duplicates(self):
        from ophion.settings import AppSettings
        def edit(_dialog, page):
            old = page.settings.items[0]
            page.apply_edit(old, replace(old, name='Live', aliases=('prod', 'PROD', 'production')))
        self.settings(edit)
        current = self.win.environments.registry.settings
        loaded = AppSettings.load(self.win.app_dialogs.settings.config_path).environments
        self.assertEqual(current, loaded)
        self.assertEqual(current.items[0].aliases, ('prod', 'production'))
        self.assertEqual(EnvironmentRegistry(loaded).resolve('Production').name, 'Live')

    def test_closed_page_ignores_deferred_counts_and_match_results(self):
        from gi.repository import Gtk
        captured = []
        self.settings(lambda _d, page: captured.append(page), Gtk.ResponseType.CANCEL)
        page = captured[0]
        with mock.patch.object(page, '_refresh') as refresh, mock.patch.object(page, '_message') as message:
            page._counted({'Production': 100})
            page._matched([])
        refresh.assert_not_called()
        message.assert_not_called()

    def test_saved_definition_with_failed_publication_reports_no_host_rewrite(self):
        from ophion.settings import AppSettings
        registry = self.win.environments.registry
        registry.subscribe(lambda _r: (_ for _ in ()).throw(RuntimeError('synthetic view failure')))
        def edit(_dialog, page):
            old = page.settings.items[0]
            page.apply_edit(old, replace(old, name='Live'), update_hosts=True)
        with mock.patch.object(self.win.app_dialogs, 'notify') as notice:
            self.settings(edit)
        self.assertEqual(AppSettings.load(self.win.app_dialogs.settings.config_path).environments.items[0].name, 'Live')
        self.assertTrue(any('Requested host rewrites were not applied' in str(c) for c in notice.call_args_list))
        self.assertEqual(len(notice.call_args_list), 1)
        self.assertNotIn('Settings saved.', str(notice.call_args_list))

    def test_legacy_result_failure_is_one_partial_outcome_even_for_direct_apply(self):
        from types import SimpleNamespace
        from ophion.gtkui.controllers import environment_settings
        from ophion.gtkui.controllers.environment_writes import WriteResult
        owner = SimpleNamespace(win=self.win, notify=mock.Mock())
        page = SimpleNamespace(host_changes=lambda: [object()])
        with mock.patch('ophion.gtkui.controllers.environment_writes.apply_changes',
                        return_value=WriteResult(1, 2, 3, 4)):
            environment_settings.apply(owner, SimpleNamespace(environments=None), page)
        environment_settings.notify_saved(owner)
        owner.notify.assert_called_once()
        self.assertIn('1 written, 3 failed, 4 missing, 2 read-only', owner.notify.call_args.args[0])
        self.assertNotEqual(owner.notify.call_args.args[1].value, 'success')


class FolderEnvironmentManagementTests(EnvironmentManagementTests):
    store = False

    def test_failed_folder_rename_reports_partial_and_preserves_persisted_host(self):
        from ophion.config import ConfigManager
        from ophion.inventory.openssh import iter_hosts
        host = self.host()
        host.metadata['environment'] = 'prod'
        self.assertTrue(self.win.manager.update_host(host.parent_group, host.child_group, host.alias, host)[0])
        def edit(_dialog, page):
            old = page.settings.items[0]
            page.apply_edit(old, replace(old, name='Live'), update_hosts=True)
        with mock.patch.object(self.win.manager, 'update_host', return_value=(False, 'synthetic failure')), \
                mock.patch.object(self.win.app_dialogs, 'notify') as notice:
            self.settings(edit)
        self.assertEqual(len(notice.call_args_list), 1)
        self.assertIn('1 failed', str(notice.call_args_list))
        self.assertNotIn('Settings saved.', str(notice.call_args_list))
        hosts = {h.alias: h for h in iter_hosts(ConfigManager(self.win.manager.base_dir).tree)}
        self.assertEqual(hosts['web-01'].metadata['environment'], 'prod')
        self.assertEqual(self.win.environments.registry.resolve('prod').name, 'Live')


@unittest.skipUnless(display_available(), 'needs a display')
class MappedEnvironmentManagementTests(unittest.TestCase):
    """Real Settings/Editor/Host modal loops and their actual button callbacks."""
    store = True
    setUp = EnvironmentManagementTests.setUp
    host = EnvironmentManagementTests.host

    def record(self, label, widget):
        """External evidence drivers can capture the same mapped workflow here."""

    def settle(self, widget):
        import time
        from gi.repository import GLib
        clock = widget.get_frame_clock()
        self.assertIsNotNone(clock)
        frames = []
        stack = getattr(getattr(widget, 'layout', None), '_stack', None)
        def pending():
            return len(frames) < 3 or (stack is not None and stack.get_transition_running())
        handler = clock.connect('after-paint', lambda *_a: frames.append(True))
        widget.add_tick_callback(lambda *_a: pending())
        deadline = time.monotonic() + 3
        try:
            while pending() and time.monotonic() < deadline:
                GLib.MainContext.default().iteration(False)
            self.assertFalse(pending(), 'The mapped layout did not finish its transition')
        finally:
            clock.disconnect(handler)

    def modal(self, cls, invoke, action):
        from gi.repository import GLib, Gtk
        failures = []
        completed = []
        def drive():
            try:
                dialogs = [w for w in Gtk.Window.list_toplevels() if isinstance(w, cls) and w.get_visible()]
                self.assertEqual(len(dialogs), 1)
                dialog = dialogs[0]
                self.settle(dialog)
                self.assertTrue(dialog.get_mapped())
                action(dialog)
                completed.append(True)
            except BaseException as error:
                failures.append(error)
                for window in Gtk.Window.list_toplevels():
                    if isinstance(window, Gtk.Dialog):
                        window.response(Gtk.ResponseType.CANCEL)
            return False
        source = GLib.idle_add(drive)
        invoke()
        if failures:
            raise failures[0]
        if not completed:
            GLib.source_remove(source)
        self.assertTrue(completed, 'The actual modal workflow did not run')

    def test_mapped_create_assign_rename_delete_and_reload(self):
        from gi.repository import Gdk
        from ophion.config import ConfigManager
        from ophion.gtkui.dialogs.environments_page import EnvironmentEditDialog, EnvironmentRemoveDialog
        from ophion.gtkui.dialogs.host_dialog import HostDialog
        from ophion.gtkui.dialogs.preferences import PreferencesDialog
        from ophion.gtkui.widgets.environment_combo import UNLISTED_ID, environment_combo
        from ophion.inventory.openssh import iter_hosts
        from ophion.settings import AppSettings

        self.sandbox.show_patch.stop()
        self.win.resize(1200, 800)
        self.win.show_all()
        self.settle(self.win)
        self.win.environments.apply(EnvironmentSettings(items=[]))

        def page_of(dialog):
            row = dialog.layout._rows['environments']
            self.assertTrue(row.get_visible())
            dialog.layout._sidebar.select_row(row)
            self.settle(dialog)
            self.assertEqual(dialog.layout.current_page, 'environments')
            return self.win.app_dialogs._environments_page

        def add(page, name, protected=False, aliases=''):
            def edit(dialog):
                dialog.name_entry.set_text(name)
                dialog.badge_entry.set_text('CSTM' if name == 'آزمایشگاه' else name[:4])
                dialog.protected_check.set_active(protected)
                dialog.aliases_entry.set_text(aliases)
                dialog.automatic_check.set_active(False)
                rgba = Gdk.RGBA()
                rgba.parse('#1565C0')
                dialog.color_button.set_rgba(rgba)
                self.assertIsNone(dialog.error())
                self.record('editor-' + ('custom' if name == 'آزمایشگاه' else name), dialog)
                dialog.primary_button.clicked()
            self.modal(EnvironmentEditDialog, page.add_button.clicked, edit)

        def create(dialog):
            page = page_of(dialog)
            self.record('settings-empty', dialog)
            add(page, 'Production', True, 'prod')
            add(page, 'Staging')
            add(page, 'آزمایشگاه')
            self.record('settings-created', dialog)
            # Reach the bottom controls through keyboard focus in the actual scroller.
            last = page.safety_checks['confirm_connect']
            last.grab_focus()
            self.settle(dialog)
            self.assertIs(dialog.get_focus(), last)
            adjustment = page.page.get_vadjustment()
            self.assertGreater(adjustment.get_value(), 0)
            self.assertTrue(dialog.primary_button.get_mapped())
            self.record('settings-safety-scrolled', dialog)
            dialog.primary_button.clicked()
        # Same action as the persistent Sidebar Settings link, not a direct page constructor.
        self.modal(PreferencesDialog, self.win._sidebar.settings_link.clicked, create)
        registry = self.win.environments.registry
        self.assertEqual([e.name for e in registry.items], ['Production', 'Staging', 'آزمایشگاه'])
        self.assertEqual(registry.items[2].badge, 'CSTM')
        self.assertEqual(registry.items[2].color, '#1565C0')
        self.assertTrue(registry.items[0].protected)

        for alias, environment in [('web-01', 'Production'), ('web-02', 'Staging'), ('stage-app', 'آزمایشگاه')]:
            host = self.host(alias)
            self.win.tree.select_host(host.parent_group, host.child_group, host.alias)
            def assign(dialog):
                dialog.layout.show_page('tags')
                combo = dialog.environment_entry
                self.assertIn('آزمایشگاه', [row[0] for row in combo.store])
                combo.combo.set_active_id(environment)
                self.assertEqual(combo.get_text(), environment)
                self.record('assign-' + alias, dialog)
                dialog.primary_button.clicked()
            self.modal(HostDialog, self.win.hosts.edit_selected, assign)
            self.assertEqual(self.host(alias).metadata['environment'], environment)
        self.settle(self.win)
        self.record('sidebar-assigned', self.win)
        self.assertEqual(self.win.environments.sidebar.counts.get('Production'), 1)

        # A second real window and an already open dropdown follow the same profile immediately.
        from ophion.gtk_app import SSHManagerWindow
        second_settings = AppSettings.load(self.win.app_dialogs.settings.config_path)
        second = SSHManagerWindow(self.sandbox.app, self.win.manager.base_dir, second_settings,
                                  manager=self.win.manager)
        self.addCleanup(second.destroy)
        second.host_page.latency.enabled = False
        live_combo = environment_combo(second, 'prod')
        self.addCleanup(live_combo.destroy)
        def rename_assigned(dialog):
            page = page_of(dialog)
            page.list.select_row(page.list.get_row_at_index(0))
            def edit(editor):
                editor.name_entry.set_text('Live')
                editor.update_hosts_check.set_active(True)
                self.assertTrue(editor.update_hosts_check.get_sensitive())
                self.record('rename-assigned', editor)
                editor.primary_button.clicked()
            self.modal(EnvironmentEditDialog, page.edit_button.clicked, edit)
            dialog.primary_button.clicked()
        self.modal(PreferencesDialog, self.win._sidebar.settings_link.clicked, rename_assigned)
        self.assertEqual(self.host().metadata['environment'], 'Live')
        self.assertEqual(live_combo.combo.get_active_id(), 'Live')
        self.assertEqual(live_combo.get_text(), 'prod')
        self.assertEqual(second_settings.environments.items[0].name, 'Live')
        self.assertEqual(registry.resolve('Production').name, 'Live')

        def remove_assigned(dialog):
            page = page_of(dialog)
            page.list.select_row(page.list.get_row_at_index(0))
            def remove(editor):
                self.assertEqual(editor.move_combo.get_active_id(), '')
                self.record('remove-leave-unlisted', editor)
                editor.primary_button.clicked()
            self.modal(EnvironmentRemoveDialog, page.remove_button.clicked, remove)
            dialog.primary_button.clicked()
        self.modal(PreferencesDialog, self.win._sidebar.settings_link.clicked, remove_assigned)
        self.assertEqual(self.host().metadata['environment'], 'Live')
        self.assertIsNone(registry.resolve('Live'))
        self.assertEqual(live_combo.combo.get_active_id(), UNLISTED_ID)
        self.assertEqual(live_combo.get_text(), 'prod')

        def move_on_remove(dialog):
            page = page_of(dialog)
            page.list.select_row(page.list.get_row_at_index(0))
            def remove(editor):
                editor.move_combo.set_active_id('آزمایشگاه')
                self.record('remove-move-associated', editor)
                editor.primary_button.clicked()
            self.modal(EnvironmentRemoveDialog, page.remove_button.clicked, remove)
            dialog.primary_button.clicked()
        self.modal(PreferencesDialog, self.win._sidebar.settings_link.clicked, move_on_remove)
        self.assertEqual(self.host('web-02').metadata['environment'], 'آزمایشگاه')
        loaded = AppSettings.load(self.win.app_dialogs.settings.config_path)
        self.assertEqual(loaded.environments, registry.settings)
        if self.store:
            from ophion.inventory.store import InventoryStore
            reopened = InventoryStore(self.win.manager.base_dir)
            try:
                self.assertEqual(reopened.get_host(self.host().id).metadata['environment'], 'Live')
            finally:
                reopened.close()
        else:
            hosts = {h.alias: h for h in iter_hosts(ConfigManager(self.win.manager.base_dir).tree)}
            self.assertEqual(hosts['web-01'].metadata['environment'], 'Live')
            self.assertEqual(hosts['web-02'].metadata['environment'], 'آزمایشگاه')
        self.settle(self.win)
        self.record('final-persisted', self.win)


class MappedFolderEnvironmentManagementTests(MappedEnvironmentManagementTests):
    store = False
