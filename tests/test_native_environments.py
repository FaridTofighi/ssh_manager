"""Environment export additions preserve legacy bytes, audited hosts and UI contracts."""
import json
import tempfile
import unittest
from pathlib import Path

from ophion import native_format as F
from ophion.environments import Environment, EnvironmentSettings
from ophion.exporters.native import ExportOptions, build_export, build_export_environments, render_export_report
from ophion.inventory.store import InventoryStore, NewHost
from tests.gtk_window_fixture import display_available


def hosts(document):
    def walk(groups):
        for group in groups:
            yield from group['hosts']
            yield from walk(group['children'])
    return list(walk(document['groups']))


class EnvironmentExportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = InventoryStore(Path(self.tmp.name) / 'inventory.db')
        self.addCleanup(self.store.close)
        self.group = self.store.create_group(None, 'Production hosts')
        self.other = self.store.create_group(None, 'Other')
        self.web = self.store.add_host(NewHost(self.group.id, 'web', 'web.invalid',
            metadata={'environment': 'prd', 'notes': 'keep', 'password': 'synthetic-secret'}))
        self.unlisted = self.store.add_host(NewHost(self.group.id, 'unlisted', 'unknown.invalid',
            metadata={'environment': '  مرکز بازیابی  '}))
        self.dev = self.store.add_host(NewHost(self.other.id, 'dev', 'dev.invalid',
            metadata={'environment': 'development'}))
        self.items = [Environment('Unused', '#bad'), Environment('Development', '#abcdef'),
                      Environment('Production', '#ff0000', 'PROD', True, ('prod', 'prd')),
                      Environment('password', '#123456', 'KEY', False, ('token',))]

    def export(self, **kwargs):
        return build_export_environments(self.store, environments=self.items, now=1000, **kwargs)

    def test_no_definitions_argument_preserves_legacy_bytes_and_constructor_positions(self):
        old, _ = build_export(self.store, now=1000)
        new, _ = build_export_environments(self.store, now=1000)
        self.assertEqual(F.dump_document(old), F.dump_document(new))
        self.assertNotIn('environments', new)
        self.assertNotIn('environments', new['options'])
        options = ExportOptions(False, False, False, True)
        self.assertEqual((options.colors, options.notes, options.credential_refs, options.smart_groups,
                          options.environments), (False, False, False, True, True))

    def test_all_definitions_order_fields_normalization_and_report(self):
        doc, report = self.export()
        self.assertEqual(doc['version'], 1)
        self.assertTrue(doc['options']['environments'])
        self.assertEqual(list(doc).index('environments'), list(doc).index('credentials') + 1)
        self.assertEqual([d['name'] for d in doc['environments']], [e.name for e in self.items])
        for item in doc['environments']:
            self.assertEqual(list(item), ['name', 'color', 'badge', 'protected', 'aliases'])
        self.assertEqual(doc['environments'][1]['color'], '#ABCDEF')
        self.assertEqual(doc['environments'][2], self.items[2].to_dict() | {'color': '#FF0000'})
        self.assertEqual((report.environments, report.hosts_unlisted_environment), (4, 1))
        self.assertIn('Environments: 4', render_export_report(report))
        self.assertIn('not in the list: 1', render_export_report(report))
        self.assertNotIn('confirm_broadcast', json.dumps(doc))

    def test_invalid_colors_counted_and_empty_colors_automatic(self):
        self.items = [Environment('Invalid', 'not-a-color'), Environment('Auto')]
        doc, report = self.export()
        self.assertEqual([d['color'] for d in doc['environments']], ['', ''])
        self.assertEqual(report.colors_invalid, 1)
        self.assertEqual(report.colors, 0)

    def test_group_scope_resolves_aliases_and_omits_unused_definitions(self):
        doc, report = self.export(scope='groups', group_id=self.group.id)
        self.assertEqual([e['name'] for e in doc['environments']], ['Production'])
        self.assertEqual((report.hosts, report.environments, report.hosts_unlisted_environment), (2, 1, 1))

    def test_host_scope_keeps_registry_order_not_host_order(self):
        doc, _ = self.export(scope='hosts', host_ids=[self.web.id, self.dev.id])
        self.assertEqual([e['name'] for e in doc['environments']], ['Development', 'Production'])

    def test_option_off_omits_definitions_and_all_host_environment_keys(self):
        doc, report = self.export(options=ExportOptions(environments=False))
        self.assertNotIn('environments', doc)
        self.assertFalse(doc['options']['environments'])
        self.assertTrue(all('environment' not in h.get('metadata', {}) for h in hosts(doc)))
        self.assertEqual(report.hosts_environment_omitted, 3)
        self.assertIn('assignments omitted: 3', render_export_report(report))
        self.assertIn('prd', str(self.store.get_host(self.web.id).metadata))
        self.assertEqual(next(h for h in hosts(doc) if h['alias'] == 'web')['metadata'], {'notes': 'keep'})

    def test_unlisted_text_and_secret_audit_are_preserved(self):
        doc, _ = self.export(options=ExportOptions(notes=False))
        self.assertEqual(next(h for h in hosts(doc) if h['alias'] == 'unlisted')['metadata']['environment'],
                         '  مرکز بازیابی  ')
        self.assertNotIn('synthetic-secret', json.dumps(doc))
        self.assertEqual(doc['environments'][-1]['name'], 'password')
        self.assertNotIn('notes', next(h for h in hosts(doc) if h['alias'] == 'web')['metadata'])

    def test_empty_registry_keeps_unlisted_assignments(self):
        self.items = []
        doc, report = self.export()
        self.assertEqual(doc['environments'], [])
        self.assertEqual(report.hosts_unlisted_environment, 3)
        self.assertEqual(len(hosts(doc)), 3)

    def test_integrity_covers_definitions(self):
        doc, _ = self.export()
        self.assertEqual(doc['integrity']['sha256'], F.integrity_hash(doc))
        doc['environments'][0]['protected'] = True
        self.assertNotEqual(doc['integrity']['sha256'], F.integrity_hash(doc))

    def test_plain_and_encrypted_documents_keep_definitions(self):
        doc, _ = self.export()
        plain = F.dump_document(doc)
        self.assertEqual(json.loads(plain)['environments'], doc['environments'])
        encrypted = F.encrypt_document(plain, 'synthetic test passphrase')
        self.assertEqual(F.decrypt_document(json.loads(encrypted), 'synthetic test passphrase'), plain)
        from ophion.importers.native import read_native
        # Step6: existing importer ignores the additive definitions, keeps host text.
        incoming = read_native(plain)
        self.assertIsNotNone(incoming)

    def test_determinism_except_export_time(self):
        first, _ = build_export_environments(self.store, environments=self.items, now=1000)
        second, _ = build_export_environments(self.store, environments=self.items, now=2000)
        first.pop('exported_at'); second.pop('exported_at')
        self.assertEqual(F.dump_document(first), F.dump_document(second))


@unittest.skipUnless(display_available(), 'needs a display')
class EnvironmentExportUiTests(unittest.TestCase):
    def setUp(self):
        from tests.gtk_window_fixture import WindowSandbox
        self.sandbox = WindowSandbox(store=True)
        self.addCleanup(self.sandbox.close)
        self.win = self.sandbox.window

    def dialog(self):
        from ophion.gtkui.dialogs.native_export import NativeExportDialog
        dialog = NativeExportDialog(self.win)
        self.addCleanup(dialog.destroy)
        return dialog

    def test_option_default_and_empty_registry_tooltip(self):
        dialog = self.dialog()
        self.assertTrue(dialog.environments_check.get_active())
        self.assertTrue(dialog.environments_check.get_sensitive())
        self.assertTrue(dialog.values()[1].environments)
        dialog.environments_check.set_active(False)
        self.assertFalse(dialog.values()[1].environments)
        self.win.environments.registry.set(EnvironmentSettings(items=[]))
        empty = self.dialog()
        self.assertFalse(empty.environments_check.get_sensitive())
        self.assertTrue(empty.environments_check.get_active())
        self.assertIn('Existing host environment text', empty.environments_check.get_tooltip_text())

    def test_actual_export_passes_definitions_and_option(self):
        self.win.environments.registry.set(EnvironmentSettings(items=[Environment('Custom', '#123456', 'C', True)]))
        target = self.sandbox.root / 'synthetic.ophion'
        self.win.native.choose_path = lambda _: str(target)
        dialog = self.dialog()
        self.win.native.ask_export = lambda **_: dialog.values()
        self.win.native.export()
        self.win.native.wait()
        doc = json.loads(target.read_bytes())
        self.assertEqual([e['name'] for e in doc['environments']], ['Custom'])
        self.assertEqual(self.win.native.last_report.environments, 1)
        dialog.environments_check.set_active(False)
        self.win.native.export()
        self.win.native.wait()
        doc = json.loads(target.read_bytes())
        self.assertNotIn('environments', doc)
        self.assertTrue(all('environment' not in h.get('metadata', {}) for h in hosts(doc)))
