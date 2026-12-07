"""Native Settings preserves real fields and services while changing its shell."""

import time
import unittest
from unittest import mock

from tests.gtk_window_fixture import WindowSandbox, display_available


# Explicit preservation inventory: these are working controls, including fields
# omitted from the visual prototype. Moving a field is a product decision.
FIELDS = {
    'appearance': ('_theme_combo', 'accent_picker', 'group_color_picker', 'host_color_picker',
                   '_density_combo', '_tab_label_combo', '_ui_font_spin', '_font_spin'),
    'terminal': ('_use_system_font', '_font_button', '_font_size_spin', '_scheme_combo',
                 '_custom_colors_check', '_fg_button', '_bg_button', '_middle_click_combo',
                 '_right_click_combo', '_copy_select_clipboard_check', '_shell_entry',
                 '_login_shell_check', '_start_in_combo', '_on_exit_combo', '_cursor_combo',
                 '_cursor_blink_check', '_bold_is_bright_check', '_preview_term'),
    'connection': ('_connect_timeout_spin', '_auth_timeout_spin', '_banner_timeout_spin',
                   '_paramiko_check', '_latency_check'),
    'ssh_security': ('_policy_strict', '_policy_auto', '_cipher_entry', '_kex_entry'),
    'secrets': ('_allow_plaintext_check', '_warn_plaintext_check', '_rotation_spin'),
    'security': ('security_page', 'agent_section'),
    'file_transfer': ('_download_dir_entry', '_conflict_combo', '_show_hidden_check',
                      '_remember_dirs_check', '_open_default_check', '_clean_temp_check',
                      '_concurrency_spin', '_bandwidth_spin', '_warn_ftp_check', '_protocol_log_check'),
    'remote_desktop': ('_rdp_engine_combo', '_rdp_binary_entry', '_rdp_sessions_spin'),
    'git': ('_git_watch_enable', '_git_path_entry', '_git_interval_spin'),
    'audit': ('_audit_enable', '_audit_path_entry'),
    'shortcuts': ('shortcuts_page',),
}
PAGES = set(FIELDS) | {'environments', 'inventory'}


class SettingsPaletteTests(unittest.TestCase):
    def test_settings_text_selection_and_focus_roles_meet_scoped_contrast(self):
        """Default Relay roles used by Settings; not full accessibility acceptance."""
        from ophion.gtkui.theme.tokens import contrast_ratio, palette_for

        # Settings body/cards/field labels, header/footer/navigation help,
        # selected navigation and radio cards, then focus on adjacent surfaces.
        pairs = (
            ('text_primary', 'bg_surface', 4.5),
            ('text_primary', 'bg_surface_raised', 4.5),
            ('text_secondary', 'bg_surface', 4.5),
            ('text_secondary', 'bg_surface_raised', 4.5),
            ('text_secondary', 'bg_window', 4.5),
            ('accent_text', 'accent_tint', 4.5),
            ('focus_ring', 'bg_window', 3.0),
            ('focus_ring', 'bg_input', 3.0),
            ('focus_ring', 'bg_surface_raised', 3.0),
        )
        for dark in (False, True):
            palette = palette_for(dark)
            for foreground, background, minimum in pairs:
                with self.subTest(dark=dark, foreground=foreground, background=background):
                    ratio = contrast_ratio(getattr(palette, foreground), getattr(palette, background))
                    self.assertGreaterEqual(ratio, minimum)


def descendants(widget):
    from gi.repository import Gtk

    yield widget
    if isinstance(widget, Gtk.Container):
        for child in widget.get_children():
            yield from descendants(child)


@unittest.skipUnless(display_available(), 'needs a display')
class SettingsRedesignTests(unittest.TestCase):
    def setUp(self):
        self.sandbox = WindowSandbox(store=True)
        self.addCleanup(self.sandbox.close)
        self.win = self.sandbox.window

    def dialog(self):
        from ophion.gtkui.controllers.environment_settings import attach_page
        from ophion.gtkui.dialogs.preferences import PreferencesDialog

        win = self.win
        dialog = PreferencesDialog(
            win, win._theme_mode, win.terminal_tabs.default_font_scale, win._ui_font_size,
            win._settings, density=win.density, tab_label_mode=win._ui.tab_label_mode,
            inventory=win.app_dialogs.inventory_info(), shortcuts=win.shortcut_registry,
            security=win.security, ssh_keys=win.ssh_keys, tree_colors=win.colors)
        self.addCleanup(dialog.destroy)
        self.environment_page = attach_page(win, dialog)
        return dialog

    def search(self, layout, query):
        layout.search.set_text(query)
        # SearchEntry normally emits this after its debounce; exercise that same
        # signal deterministically without waiting for a wall-clock timeout.
        layout.search.emit('search-changed')
        return {name for name, row in layout._rows.items()
                if row.get_visible() and row.get_child_visible()}

    def settle(self, widget):
        from gi.repository import GLib

        clock = widget.get_frame_clock()
        self.assertIsNotNone(clock)
        paints = []
        stack = getattr(getattr(widget, 'layout', None), '_stack', None)
        def pending():
            return len(paints) < 3 or bool(stack and stack.get_transition_running())
        handler = clock.connect('after-paint', lambda *_: paints.append(True))
        tick = widget.add_tick_callback(lambda *_: pending())
        deadline = time.monotonic() + 4
        try:
            while pending() and time.monotonic() < deadline:
                GLib.MainContext.default().iteration(False)
            self.assertFalse(pending(), 'Mapped Settings did not settle within four seconds')
        finally:
            clock.disconnect(handler)
            widget.remove_tick_callback(tick)

    def record(self, label, widget):
        """An external evidence driver may capture this mapped acceptance step."""

    def test_all_thirteen_pages_and_every_original_field_are_retained(self):
        from gi.repository import Gtk

        dialog = self.dialog()
        layout = dialog.layout
        self.assertEqual(set(layout.page_ids), PAGES)
        self.assertEqual(len(layout.page_ids), 13)
        self.assertEqual(layout.page_ids[layout.page_ids.index('appearance') + 1], 'environments')
        for page_id, names in FIELDS.items():
            layout.show_page(page_id)
            self.assertEqual(layout.current_page, page_id)
            for name in names:
                with self.subTest(page=page_id, control=name):
                    control = getattr(dialog, name)
                    self.assertIsInstance(control, Gtk.Widget)
                    self.assertTrue(control.is_ancestor(layout.page(page_id)))
                    self.assertTrue(control.get_visible())
        self.assertEqual(set(dialog.inventory_buttons), {'backup', 'reveal', 'export'})
        self.assertEqual(len(layout._stack.get_children()), 13)

    def test_search_title_category_and_keyword_never_indexes_private_values(self):
        dialog = self.dialog()
        layout = dialog.layout
        self.assertIn('appearance', self.search(layout, 'aPpEaRaNcE'))
        self.assertIn('terminal', self.search(layout, 'personalization'))
        self.assertIn('file_transfer', self.search(layout, 'workspace'))
        self.assertIn('terminal', self.search(layout, 'cursor'))
        sentinel = 'synthetic-private-value-97231'
        dialog._git_path_entry.set_text('/tmp/' + sentinel)
        dialog._audit_path_entry.set_text('/tmp/' + sentinel + '.log')
        self.assertEqual(self.search(layout, sentinel), set())
        self.assertTrue(layout.empty.get_visible())
        self.assertEqual(self.search(layout, ''), PAGES)
        self.assertFalse(layout.empty.get_visible())

    def test_search_whitespace_enter_and_keyboard_navigation_select_real_page(self):
        from gi.repository import Gdk

        dialog = self.dialog()
        layout = dialog.layout
        self.assertEqual(self.search(layout, '  REMOTE DESKTOP  '), {'remote_desktop'})
        layout.search.emit('activate')
        self.assertEqual(layout.current_page, 'remote_desktop')
        self.assertEqual(layout.heading.get_text(), layout.page('remote_desktop').title)
        self.assertTrue(layout.category.get_text())
        self.assertTrue(layout.description.get_text())
        self.assertEqual(self.search(layout, 'ssh security'), {'ssh_security'})
        event = Gdk.Event.new(Gdk.EventType.KEY_PRESS)
        event.key.keyval = Gdk.KEY_Down
        layout.search.emit('key-press-event', event)
        self.assertEqual(layout.current_page, 'ssh_security')

    def test_no_results_search_preserves_minimum_dialog_and_navigation_width(self):
        from ophion.gtkui.theme import density

        self.sandbox.show_patch.stop()
        self.addCleanup(self.win.set_density, self.win.density)
        self.win.show_all()
        for preset in (density.Density.COMPACT, density.Density.COMFORTABLE):
            with self.subTest(density=preset.value):
                self.win.set_density(preset)
                dialog = self.dialog()
                width = int(round(760 * density.active().dialog_scale))
                dialog.resize(width, 527)
                dialog.show_all()
                self.settle(dialog)
                layout = dialog.layout
                baseline = (dialog.get_allocated_width(), layout.navigation.get_allocated_width())
                self.assertLessEqual(baseline[0], width)
                original_page = layout.page(layout.current_page)
                for query in ('no-settings-match-آزمایشگاه', 'terminal', ''):
                    self.search(layout, query)
                    self.settle(dialog)
                    self.assertEqual((dialog.get_allocated_width(), layout.navigation.get_allocated_width()),
                                     baseline, query)
                    self.assertIs(layout.page(layout.current_page), original_page)
                    self.assertEqual(layout.empty.get_visible(), query.startswith('no-settings-match'))
                dialog.destroy()

    def test_audit_field_stays_inside_card_after_wide_to_narrow_search(self):
        from ophion.environments import Environment, EnvironmentSettings
        from ophion.gtkui.theme.density import Density
        from ophion.gtkui.theme.loader import ThemeMode
        from ophion.gtkui.widgets.settings_forms import SettingsField, SettingsSection

        self.sandbox.show_patch.stop()
        self.addCleanup(self.win._apply_theme_mode, self.win._theme_mode)
        self.addCleanup(self.win.set_density, self.win.density)
        self.win._apply_theme_mode(ThemeMode.DARK)
        self.win.set_density(Density.COMFORTABLE)
        self.win.environments.registry.set(EnvironmentSettings(items=[
            Environment(f'Environment {i:02d} — محیط', protected=i % 3 == 0) for i in range(24)]))
        self.win._settings.audit_log_path = str(
            self.sandbox.root / ('Synthetic-記録-long-directory-' * 5) / 'audit.log')
        self.win.resize(1280, 900)
        self.win.show_all()
        dialog = self.dialog()
        dialog.resize(1040, 760)
        dialog.layout.show_page('audit')
        dialog.show_all()
        self.settle(dialog)
        entry = dialog._audit_path_entry
        original = entry.get_text()
        card = next(widget for widget in descendants(dialog.layout.page('audit'))
                    if isinstance(widget, SettingsSection) and entry.is_ancestor(widget))
        field = next(widget for widget in descendants(card)
                     if isinstance(widget, SettingsField) and entry.is_ancestor(widget))
        measured = []
        for state in ('wide', 'narrow', 'filtered'):
            if state == 'narrow':
                dialog.resize(760, 600)
            elif state == 'filtered':
                self.search(dialog.layout, 'environment')
            self.settle(dialog)
            x, y = entry.translate_coordinates(card, 0, 0)
            fx, fy = entry.translate_coordinates(field, 0, 0)
            measured.append((state, card.get_allocated_width(), card.get_allocated_height(),
                             x, y, entry.get_allocated_width(), entry.get_allocated_height(),
                             field.get_allocated_width(), field.get_allocated_height(), fx, fy))
        self.assertEqual(dialog.layout.current_page, 'audit')
        self.assertTrue(entry.get_mapped())
        self.assertEqual(entry.get_text(), original)
        self.record('dark-comfortable-audit-wide-narrow-search', dialog)
        for state, card_width, card_height, x, y, width, height, field_width, field_height, fx, fy in measured:
            with self.subTest(state=state, geometry=measured):
                self.assertGreaterEqual(x, 0)
                self.assertGreaterEqual(y, 0)
                self.assertLessEqual(x + width, card_width)
                self.assertLessEqual(y + height, card_height)
                self.assertGreaterEqual(fx, 0)
                self.assertGreaterEqual(fy, 0)
                self.assertLessEqual(fx + width, field_width)
                self.assertLessEqual(fy + height, field_height)

    def test_labeled_controls_retain_mnemonic_targets_and_accessible_names(self):
        from gi.repository import Gtk

        dialog = self.dialog()
        for name in ('_theme_combo', '_density_combo', '_tab_label_combo', '_ui_font_spin',
                     '_font_spin', '_middle_click_combo', '_right_click_combo', '_shell_entry',
                     '_connect_timeout_spin', '_auth_timeout_spin', '_banner_timeout_spin',
                     '_cipher_entry', '_kex_entry', '_rotation_spin', '_conflict_combo',
                     '_bandwidth_spin', '_rdp_engine_combo', '_rdp_sessions_spin', '_git_interval_spin'):
            with self.subTest(control=name):
                control = getattr(dialog, name)
                self.assertTrue(control.get_accessible().get_name())
                labels = [w for w in descendants(dialog) if isinstance(w, Gtk.Label)
                          and w.get_mnemonic_widget() is control]
                self.assertEqual(len(labels), 1)

    def test_direct_navigation_clears_query_without_duplicating_or_losing_drafts(self):
        dialog = self.dialog()
        layout = dialog.layout
        original = {name: layout.page(name) for name in layout.page_ids}
        dialog._connect_timeout_spin.set_value(37)
        dialog._shell_entry.set_text('/bin/sh')
        for _ in range(3):
            self.search(layout, 'no-such-settings-page')
            layout.show_page('environments')
            self.assertEqual(layout.search.get_text(), '')
            self.assertEqual(layout.current_page, 'environments')
            layout.show_page('connection')
        self.assertEqual(len(layout._stack.get_children()), 13)
        for name, page in original.items():
            self.assertIs(layout.page(name), page)
        self.assertEqual(dialog.values().connect_timeout, 37)
        self.assertEqual(dialog.values().local_shell.command, '/bin/sh')

    def test_values_include_fields_missing_from_visual_prototype(self):
        dialog = self.dialog()
        dialog._middle_click_combo.set_active_id('paste_clipboard')
        dialog._right_click_combo.set_active_id('paste_primary')
        dialog._copy_select_clipboard_check.set_active(True)
        dialog._shell_entry.set_text('/bin/sh')
        dialog._login_shell_check.set_active(True)
        dialog._start_in_combo.set_active_id('home')
        dialog._on_exit_combo.set_active_id('hold')
        dialog._cursor_combo.set_active_id('underline')
        dialog._cursor_blink_check.set_active(False)
        dialog._bold_is_bright_check.set_active(False)
        dialog._warn_ftp_check.set_active(False)
        dialog._protocol_log_check.set_active(True)
        dialog._conflict_combo.set_active_id('resume')
        dialog._concurrency_spin.set_value(7)
        dialog._bandwidth_spin.set_value(512)
        values = dialog.values()
        self.assertEqual(values.terminal_input.middle_click, 'paste_clipboard')
        self.assertEqual(values.terminal_input.right_click, 'paste_primary')
        self.assertTrue(values.terminal_input.copy_on_select_clipboard)
        self.assertEqual(values.local_shell.command, '/bin/sh')
        self.assertTrue(values.local_shell.login_shell)
        self.assertEqual((values.local_shell.start_in, values.local_shell.on_exit), ('home', 'hold'))
        self.assertEqual(values.terminal_appearance.cursor_shape, 'underline')
        self.assertFalse(values.terminal_appearance.cursor_blink)
        self.assertFalse(values.terminal_appearance.bold_is_bright)
        self.assertFalse(values.file_transfer.warn_plain_ftp)
        self.assertTrue(values.file_transfer.protocol_log)
        self.assertEqual((values.file_transfer.conflict_policy, values.file_transfer.concurrency,
                          values.file_transfer.bandwidth_limit_kbps), ('resume', 7, 512))

    def test_cancel_from_actual_settings_entry_discards_cross_page_draft(self):
        from gi.repository import Gtk
        from ophion.gtkui.dialogs.preferences import PreferencesDialog

        path = self.win._settings.config_path
        before = path.read_bytes() if path.exists() else None
        original = self.win._settings.connect_timeout
        def run(dialog):
            dialog._connect_timeout_spin.set_value(79)
            dialog._protocol_log_check.set_active(True)
            self.search(dialog.layout, 'terminal')
            dialog.layout.show_page('connection')
            return Gtk.ResponseType.CANCEL
        with mock.patch.object(PreferencesDialog, 'run', run), \
                mock.patch('ophion.gtkui.dialogs.preferences_lifecycle.confirm_discard',
                           return_value=True) as confirm_discard:
            self.win._sidebar.settings_link.clicked()
        confirm_discard.assert_called_once()
        self.assertEqual(self.win._settings.connect_timeout, original)
        self.assertEqual(path.read_bytes() if path.exists() else None, before)

    def test_shared_host_layout_does_not_acquire_settings_only_shell(self):
        from ophion.gtkui.dialogs.settings_layout import SettingsPageLayout

        layout = SettingsPageLayout()
        self.addCleanup(layout.destroy)
        page = layout.new_page('host', 'Host')
        layout.show_page('host')
        self.assertIs(layout.page('host'), page)
        for name in ('search', 'header', 'footer', 'empty'):
            self.assertFalse(hasattr(layout, name), name)

    def test_stacked_field_preserves_validation_error_and_mnemonic_ownership(self):
        from gi.repository import Gtk
        from ophion.gtkui.widgets.forms import FormRow
        from ophion.gtkui.widgets.settings_forms import SettingsSection

        card = SettingsSection('Synthetic settings')
        self.addCleanup(card.destroy)
        entry = Gtk.Entry()
        row = FormRow('_Synthetic path', entry, help_text='Choose a synthetic location.',
                      validator=lambda value: None if value.startswith('/') else 'Absolute path required')
        card.add_row(row)
        card.show_all()
        self.assertIs(row.label.get_mnemonic_widget(), entry)
        self.assertEqual(entry.get_accessible().get_name(), 'Synthetic path')
        self.assertEqual(card.rows, [row])
        entry.set_text('relative')
        self.assertFalse(row.validate())
        self.assertTrue(row.error.get_visible())
        self.assertEqual(row.error.get_text(), 'Absolute path required')
        entry.set_text('/synthetic/location')
        self.assertTrue(row.validate())
        self.assertFalse(row.error.get_visible())

    def test_native_theme_radio_choices_preserve_ids_names_and_exclusive_selection(self):
        from gi.repository import Gtk

        dialog = self.dialog()
        choices = dialog._theme_combo
        self.assertEqual(set(choices.buttons), {'system', 'light', 'dark'})
        for key, button in choices.buttons.items():
            with self.subTest(choice=key):
                self.assertIsInstance(button, Gtk.RadioButton)
                self.assertTrue(button.get_can_focus())
                self.assertTrue(button.get_accessible().get_name())
                button.clicked()
                self.assertEqual(choices.get_active_id(), key)
                self.assertEqual(dialog.values().theme_mode.value, key)
                self.assertEqual(sum(item.get_active() for item in choices.buttons.values()), 1)
        before = choices.get_active_id()
        self.assertFalse(choices.set_active_id('unknown-theme'))
        self.assertEqual(choices.get_active_id(), before)

    def test_footer_reset_is_scoped_and_has_no_global_fallback(self):
        dialog = self.dialog()
        for page_id in dialog.layout.page_ids:
            dialog.layout.show_page(page_id)
            with self.subTest(page=page_id):
                supported = page_id in ('appearance', 'shortcuts', 'environments')
                self.assertEqual(dialog.layout.reset_button.get_sensitive(), supported)
                self.assertTrue(dialog.layout.reset_button.get_tooltip_text())
                if not supported:
                    before = dialog.values()
                    # Even programmatic activation on a disabled control must not
                    # dispatch another page's destructive operation.
                    dialog.layout.reset_button.clicked()
                    self.assertEqual(dialog.values(), before)

    def test_appearance_footer_reset_changes_only_confirmed_color_draft(self):
        from ophion.gtkui.theme import accent

        dialog = self.dialog()
        dialog._connect_timeout_spin.set_value(47)
        dialog._ui_font_spin.set_value(17)
        dialog._theme_combo.set_active_id('light')
        dialog.accent_picker.set_value('#123456')
        dialog.group_color_picker.set_value('#234567')
        dialog.host_color_picker.set_value('#345678')
        dialog.layout.show_page('appearance')
        with mock.patch('ophion.gtkui.dialogs.confirm.confirm', return_value=False) as confirmation:
            dialog.layout.reset_button.clicked()
        confirmation.assert_called_once()
        self.assertEqual(dialog.accent_picker.value, '#123456')
        with mock.patch('ophion.gtkui.dialogs.confirm.confirm', return_value=True) as confirmation:
            dialog.layout.reset_button.clicked()
        confirmation.assert_called_once()
        self.assertEqual(dialog.accent_picker.value, accent.DEFAULT)
        self.assertEqual((dialog.group_color_picker.value, dialog.host_color_picker.value), ('', ''))
        values = dialog.values()
        self.assertEqual((values.connect_timeout, values.ui_font_size, values.theme_mode.value), (47, 17, 'light'))

    def test_shortcut_and_environment_footer_resets_use_existing_confirmed_draft_actions(self):
        from ophion.environments import Environment, DEFAULT_ENVIRONMENTS

        dialog = self.dialog()
        editor = dialog.shortcuts_page.editor
        editor.clear('paste-primary')
        original_registry = self.win.shortcut_registry.to_dict()
        dialog.layout.show_page('shortcuts')
        with mock.patch('ophion.gtkui.dialogs.shortcuts_page.confirm', return_value=False):
            dialog.layout.reset_button.clicked()
        self.assertNotEqual(editor.to_dict(), {})
        with mock.patch('ophion.gtkui.dialogs.shortcuts_page.confirm', return_value=True):
            dialog.layout.reset_button.clicked()
        self.assertEqual(editor.to_dict(), {})
        self.assertEqual(self.win.shortcut_registry.to_dict(), original_registry)
        page = self.environment_page
        original_environments = self.win.environments.registry.items
        page.settings.items = [Environment('Synthetic custom')]
        dialog.layout.show_page('environments')
        with mock.patch.object(page, '_confirm', return_value=False):
            dialog.layout.reset_button.clicked()
        self.assertEqual(page.settings.items, [Environment('Synthetic custom')])
        with mock.patch.object(page, '_confirm', return_value=True):
            dialog.layout.reset_button.clicked()
        self.assertEqual(page.settings.items, list(DEFAULT_ENVIRONMENTS))
        self.assertEqual(self.win.environments.registry.items, original_environments)

    def test_adaptive_field_reflows_without_replacing_control_or_validation(self):
        from gi.repository import Gtk
        from ophion.gtkui.widgets.forms import FormRow
        from ophion.gtkui.widgets.settings_forms import SettingsSection

        self.sandbox.show_patch.stop()
        window = Gtk.Window()
        self.addCleanup(window.destroy)
        card = SettingsSection('Synthetic adaptive card')
        entry = Gtk.Entry()
        entry.set_text('/synthetic/Unicode/آزمایشگاه')
        row = FormRow('_Synthetic Unicode path', entry, validator=lambda value: None if value else 'Required')
        card.add_row(row)
        field = row.label.get_parent()
        window.add(card)
        window.show_all()
        for width in (480, 800, 480):
            with self.subTest(width=width):
                window.resize(width, 240)
                self.settle(window)
                wide = field.get_allocated_width() >= 560
                self.assertEqual(wide, width >= 560)
                self.assertEqual(field.get_orientation(), Gtk.Orientation.HORIZONTAL if wide else Gtk.Orientation.VERTICAL)
                self.assertIs(row.control, entry)
                self.assertIs(row.label.get_mnemonic_widget(), entry)
                self.assertEqual(entry.get_text(), '/synthetic/Unicode/آزمایشگاه')
                self.assertTrue(row.validate())
                lx, ly = row.label.translate_coordinates(field, 0, 0)
                ex, ey = entry.translate_coordinates(field, 0, 0)
                if wide:
                    self.assertGreaterEqual(ex, lx + row.label.get_allocated_width())
                else:
                    self.assertGreaterEqual(ey, ly + row.label.get_allocated_height())

    def test_live_theme_density_reflows_existing_widgets_and_destroys_owned_listeners(self):
        from ophion.gtkui.dialogs.preferences_layout import PreferencesLayout
        from ophion.gtkui.theme import density
        from ophion.gtkui.theme.loader import ThemeMode
        from ophion.gtkui.theme.settings import geometry
        from ophion.gtkui.widgets.settings_forms import SettingsSection

        self.sandbox.show_patch.stop()
        self.addCleanup(self.win._apply_theme_mode, self.win._theme_mode)
        self.addCleanup(self.win.set_density, self.win.density)
        self.win.show_all()
        calls = []
        shell_callback = PreferencesLayout._density_changed
        card_callback = SettingsSection._density_changed
        def shell_changed(widget, emitter):
            calls.append(('shell', id(widget)))
            shell_callback(widget, emitter)
        def card_changed(widget, emitter):
            calls.append(('card', id(widget)))
            card_callback(widget, emitter)
        listeners = tuple(density._LISTENERS)
        with mock.patch.object(PreferencesLayout, '_density_changed', shell_changed), \
                mock.patch.object(SettingsSection, '_density_changed', card_changed):
            dialog = self.dialog()
            dialog.resize(1040, 760)
            dialog.show_all()
            self.settle(dialog)
            layout = dialog.layout
            pages = {name: layout.page(name) for name in layout.page_ids}
            cards = [widget for widget in descendants(layout) if isinstance(widget, SettingsSection)]
            self.assertTrue(cards)
            dialog._connect_timeout_spin.set_value(53)
            colors = []
            for mode, preset in ((ThemeMode.LIGHT, density.Density.COMPACT),
                                 (ThemeMode.DARK, density.Density.COMFORTABLE),
                                 (ThemeMode.LIGHT, density.Density.COMPACT)):
                self.win._apply_theme_mode(mode)
                self.win.set_density(preset)
                self.settle(dialog)
                current = geometry(density.active())
                self.assertEqual(layout.navigation.get_size_request()[0], current.navigation)
                for name, page in pages.items():
                    self.assertIs(layout.page(name), page)
                    self.assertEqual(page.body.get_border_width(), current.page_padding)
                    self.assertEqual(page.body.get_spacing(), current.gap)
                # Visit each page: GTK updates hidden-page styles lazily.
                for name in pages:
                    layout.show_page(name)
                    self.settle(dialog)
                    for card in cards:
                        if card.is_ancestor(pages[name]):
                            self.assertEqual(card.get_spacing(), current.gap)
                            self.assertEqual(card.grid.get_row_spacing(), current.gap)
                self.assertEqual(dialog._connect_timeout_spin.get_value(), 53)
                colors.append(layout.heading.get_style_context().get_color(0).to_string())
            self.assertNotEqual(colors[0], colors[1])
            self.assertEqual(colors[0], colors[2])
            self.assertTrue(any(kind == 'shell' for kind, _ in calls))
            self.assertTrue(any(kind == 'card' for kind, _ in calls))
            self.assertEqual(tuple(density._LISTENERS), listeners)
            dialog.destroy()
            calls.clear()
            self.win._apply_theme_mode(ThemeMode.DARK)
            self.win.set_density(density.Density.COMFORTABLE)
            self.settle(self.win)
            self.assertEqual(calls, [], 'Destroyed Settings widgets received a style callback')
            self.assertEqual(tuple(density._LISTENERS), listeners)

    def test_mapped_all_pages_keep_header_footer_reachable_in_both_densities_and_themes(self):
        from gi.repository import Gtk
        from ophion.gtkui.theme import density
        from ophion.gtkui.theme.loader import ThemeMode

        self.sandbox.show_patch.stop()
        initial_mode = self.win._theme_mode
        initial_density = self.win.density
        self.addCleanup(self.win._apply_theme_mode, initial_mode)
        self.addCleanup(self.win.set_density, initial_density)
        self.win.show_all()
        for mode in (ThemeMode.LIGHT, ThemeMode.DARK):
            self.win._apply_theme_mode(mode)
            for preset in (density.Density.COMPACT, density.Density.COMFORTABLE):
                with self.subTest(theme=mode.value, density=preset.value):
                    self.win.set_density(preset)
                    dialog = self.dialog()
                    width = int(round(760 * density.active().dialog_scale))
                    dialog.resize(width, 527)
                    dialog.show_all()
                    self.settle(dialog)
                    self.assertLessEqual(dialog.get_allocated_width(), width)
                    layout = dialog.layout
                    self.assertTrue(layout.search.get_mapped())
                    self.assertTrue(layout.search.get_accessible().get_name())
                    for name in layout.page_ids:
                        layout.show_page(name)
                        self.settle(dialog)
                        self.assertLessEqual(dialog.get_allocated_width(), width, name)
                        self.assertTrue(layout.header.get_mapped())
                        self.assertTrue(layout.footer.get_mapped())
                        self.assertEqual(layout.heading.get_text(), layout.page(name).title)
                        for control in (layout.header, layout.footer):
                            x, y = control.translate_coordinates(dialog, 0, 0)
                            self.assertGreaterEqual(x, 0)
                            self.assertGreaterEqual(y, 0)
                            self.assertLessEqual(y + control.get_allocated_height(), dialog.get_allocated_height())
                        page = layout.page(name)
                        adj = page.get_vadjustment()
                        header_pos = layout.header.translate_coordinates(dialog, 0, 0)
                        footer_pos = layout.footer.translate_coordinates(dialog, 0, 0)
                        adj.set_value(max(adj.get_lower(), adj.get_upper() - adj.get_page_size()))
                        self.settle(dialog)
                        self.assertEqual(layout.header.translate_coordinates(dialog, 0, 0), header_pos)
                        self.assertEqual(layout.footer.translate_coordinates(dialog, 0, 0), footer_pos)
                        self.assertTrue(any(isinstance(w, Gtk.Button) and w.get_mapped()
                                            for w in descendants(layout.footer)))
                        if name in ('appearance', 'terminal'):
                            self.record(f'{mode.value}-{preset.value}-{name}-bottom', dialog)
                    dialog.destroy()
