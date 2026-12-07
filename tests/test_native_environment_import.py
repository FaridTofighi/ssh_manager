"""Native Environment import: pure reconciliation, committed rows and GTK publication."""
import json
import tempfile
import threading
import unittest
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from unittest import mock

from ophion import native_format as F
from ophion.environments import DEFAULT_ENVIRONMENTS, Environment, EnvironmentSettings, badge_text
from ophion.exporters.native import build_export_environments
from ophion.importers import native as N
from ophion.importers.native_environments import EnvironmentPolicy as Policy, plan_environments
from ophion.inventory.manager import StoreConfigManager
from ophion.inventory.store import InventoryStore, NewHost
from tests.gtk_window_fixture import display_available
from tests.test_native_commit import FakeCredentialStore, snapshot


def document(items=(), value="dr", *, hosts=True):
    return {"format": F.FORMAT, "version": 1, "environments": list(items),
            "groups": [{"name": "Imported", "hosts": [
                {"ref": "one", "alias": "server", "hostname": "server.invalid", "protocol": "ssh",
                 "metadata": {"environment": value, "notes": "incoming note", "tags": ["incoming"]}}
            ] if hosts else []}] if hosts else []}


CUSTOM = Environment("Disaster Recovery", "#123456", "DR", True, ("dr", "recovery"))


class EnvironmentReadTests(unittest.TestCase):
    def read(self, items):
        return N.read_native(F.dump_document(document(items)))

    def test_valid_alpha_color_and_unicode(self):
        incoming = self.read([CUSTOM.to_dict(), {"name": "  بازیابی  ", "color": "#abcdef80", "aliases": ["پشتیبان"]}])
        self.assertEqual(incoming.environments[0].to_dict(), CUSTOM.to_dict())
        self.assertEqual((incoming.environments[1].name, incoming.environments[1].color), ("بازیابی", "#ABCDEF"))

    def test_unicode_uppercase_expansion_keeps_badges_within_four_characters(self):
        incoming = self.read([{"name": "Unicode", "badge": "ßßßß"}])
        self.assertEqual(incoming.environments[0].badge, "SSSS")
        self.assertEqual(badge_text(incoming.environments[0]), "SSSS")
        self.assertEqual(badge_text(Environment("ß ß ß ß")), "SSSS")
        self.assertEqual(badge_text(Environment("Unicode", badge="ßßßß")), "SSSS")

    def test_invalid_entries_and_optional_fields_are_reported_without_values(self):
        incoming = self.read([None, {"name": "x" * 33}, {"name": "Valid", "protected": "secret-value",
                              "aliases": [False, "ok", "OK"], "color": "secret-color", "badge": "TOOLONG"}])
        self.assertEqual(len(incoming.environments), 1)
        env = incoming.environments[0]
        self.assertFalse(env.protected)
        self.assertEqual((env.aliases, env.color, env.badge), (("ok",), "", "TOOL"))
        warnings = [i for i in incoming.issues if i.code is N.Code.INVALID_ENVIRONMENT]
        self.assertEqual(len(warnings), 3)
        self.assertNotIn("secret", str(warnings))

    def test_limits_duplicates_and_alias_collisions(self):
        incoming = self.read([{"name": "École", "aliases": ["school"]}, {"name": "E\u0301COLE"},
                              {"name": "SCHOOL"}, *({"name": f"env{i}"} for i in range(30))])
        self.assertEqual(len(incoming.environments), 22)
        self.assertTrue(any("Too many" in issue.message for issue in incoming.issues))

    def test_old_file_and_sshm_and_newer_version(self):
        value = document(); value.pop("environments")
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "old.sshm"; path.write_bytes(F.dump_document(value))
            incoming = N.read_native(path)
        self.assertEqual(incoming.environments, [])
        self.assertFalse(any(i.code is N.Code.INVALID_ENVIRONMENT for i in incoming.issues))
        value["version"] = 2
        with self.assertRaises(N.NativeFormatError):
            N.read_native(F.dump_document(value))

    def test_plain_encrypted_and_integrity(self):
        value = document([CUSTOM.to_dict()]); value["integrity"] = {"sha256": F.integrity_hash(value)}
        plain = F.dump_document(value)
        encrypted = F.encrypt_document(plain, "synthetic passphrase")
        incoming = N.read_native(encrypted, "synthetic passphrase")
        self.assertEqual(incoming.environments[0].name, CUSTOM.name)
        self.assertEqual(incoming.integrity, "ok")
        value["environments"][0]["protected"] = False
        self.assertEqual(N.read_native(F.dump_document(value)).integrity, "mismatch")

    def test_checked_settings_save_preserves_legacy_best_effort_contract(self):
        from ophion.settings import AppSettings, save_settings_checked
        with tempfile.TemporaryDirectory() as root:
            settings = AppSettings.load(Path(root) / "settings.json")
            with mock.patch('ophion.settings.write_json_atomic', side_effect=OSError('synthetic disk full')):
                self.assertIsNone(settings.save())
                with self.assertRaises(OSError):
                    save_settings_checked(settings)


class EnvironmentPlanTests(unittest.TestCase):
    def test_default_local_wins_and_aliases_map_to_local_name(self):
        local = Environment("Production", "#FF0000", "PROD", True, ("live",))
        incoming = Environment("Live", "#00FF00", "NEW", False, ("release",))
        plan = plan_environments([incoming, CUSTOM], [local], Policy.ADD_MISSING)
        self.assertEqual(plan.final, (local, CUSTOM))
        self.assertEqual(plan.add, [CUSTOM]); self.assertEqual(plan.update, [])
        self.assertEqual(plan.host_value_map["release"], "Production")

    def test_update_never_removes_protection_and_preserves_local_aliases(self):
        local = Environment("Production", "#FF0000", "PROD", True, ("live", "old"))
        incoming = Environment("Live", "#00FF00", "NEW", False, ("release",))
        plan = plan_environments([incoming], [local], Policy.UPDATE_EXISTING)
        updated = plan.update[0]
        self.assertEqual((updated.name, updated.color, updated.badge, updated.protected),
                         ("Production", "#00FF00", "NEW", True))
        self.assertEqual(updated.aliases, ("live", "old", "release"))

    def test_two_file_entries_merge_to_one_local_and_protection_increases(self):
        local = Environment("Prod", aliases=("live", "release"))
        plan = plan_environments([Environment("Live", protected=True), Environment("Release", "#ABCDEF")],
                                 [local], Policy.UPDATE_EXISTING)
        self.assertEqual(len(plan.final), 1)
        self.assertTrue(plan.final[0].protected)
        self.assertEqual(plan.final[0].color, "#ABCDEF")

    def test_skip_maps_existing_only(self):
        plan = plan_environments([CUSTOM, Environment("live")], DEFAULT_ENVIRONMENTS, Policy.SKIP)
        self.assertEqual(plan.final, DEFAULT_ENVIRONMENTS)
        self.assertEqual((plan.add, plan.update), ([], []))
        self.assertNotIn("dr", plan.host_value_map)
        self.assertEqual(plan.host_value_map["live"], "Production")

    def test_limit_adds_only_what_fits(self):
        plan = plan_environments([Environment("last"), CUSTOM], [Environment(f"env{i}") for i in range(23)],
                                 Policy.ADD_MISSING)
        self.assertEqual(len(plan.final), 24)
        self.assertEqual([e.name for e in plan.add], ["last"])
        self.assertIn("TOO_MANY", plan.conflicts[0])

    def test_nfc_case_and_persian_matches(self):
        local = [Environment("École"), Environment("بازیابی", aliases=("پشتیبان",))]
        plan = plan_environments([Environment("E\u0301COLE"), Environment("پشتیبان")], local, Policy.ADD_MISSING)
        self.assertFalse(plan.add)
        self.assertEqual(plan.host_value_map["پشتیبان"], "بازیابی")

    def test_ambiguous_match_does_not_merge_local_identities(self):
        local = [Environment("One", protected=True), Environment("Two")]
        plan = plan_environments([Environment("Incoming", aliases=("one", "two"))], local, Policy.UPDATE_EXISTING)
        self.assertEqual(plan.final, tuple(local))
        self.assertEqual(len(plan.conflicts), 1)
        self.assertNotIn("incoming", plan.host_value_map)

    def test_full_alias_list_never_loses_an_existing_alias(self):
        local = Environment("One", aliases=tuple(f"alias{i}" for i in range(8)))
        plan = plan_environments([Environment("One", aliases=("new",))], [local], Policy.UPDATE_EXISTING)
        self.assertEqual(plan.final[0].aliases, local.aliases)
        self.assertEqual(len(plan.conflicts), 1)


class EnvironmentCommitTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.store = InventoryStore(Path(self.tmp.name) / "inventory.db"); self.addCleanup(self.store.close)
        self.manager = StoreConfigManager(self.store)
        self.credentials = FakeCredentialStore()

    def job(self, value=None, options=N.NativeImportOptions(), local=DEFAULT_ENVIRONMENTS):
        incoming = N.read_native(F.dump_document(value or document([CUSTOM.to_dict()])))
        plan = N.plan_native_environments(incoming, options, existing=N.ExistingInventory.from_store(self.store),
                                          local_environments=local)
        return N.apply_mapping(plan, {}, {})

    def commit(self, job, **kw):
        return N.commit_native(job, self.manager, self.credentials, **kw)

    def test_commit_returns_definitions_and_canonical_host(self):
        job = self.job(); report = self.commit(job)
        self.assertEqual(report.status, N.ImportStatus.SUCCESS)
        self.assertEqual(self.store.list_hosts()[0].metadata["environment"], CUSTOM.name)
        self.assertEqual(report.environments_to_add, [CUSTOM])
        self.assertEqual(report.environment_hosts_mapped, 1)
        self.assertIn("Protected", N.render_native_report(job.plan, job, report))

    def test_unlisted_text_kept_exactly_and_counted(self):
        job = self.job(document([CUSTOM.to_dict()], "  unknown بازیابی  "))
        report = self.commit(job)
        self.assertEqual(self.store.list_hosts()[0].metadata["environment"], "  unknown بازیابی  ")
        self.assertEqual(report.environment_hosts_unlisted, 1)
        self.assertTrue(any(i.code is N.Code.ENVIRONMENT_UNLISTED and i.severity is N.Severity.INFO for i in job.issues))

    def test_option_off_new_host_drops_environment_only(self):
        job = self.job(options=N.NativeImportOptions(import_environments=False))
        report = self.commit(job); metadata = self.store.list_hosts()[0].metadata
        self.assertNotIn("environment", metadata)
        self.assertEqual(metadata["notes"], "incoming note")
        self.assertEqual((report.environments_to_add, report.environments_to_update), ([], []))

    def test_overwrite_off_preserves_authoritative_current_raw_environment(self):
        self.commit(self.job())
        options = N.NativeImportOptions(import_environments=False, conflict_policy=N.ConflictPolicy.OVERWRITE)
        for current in (None, "", "  live  ", {"unknown": True}):
            job = self.job(options=options)
            row = self.store.list_hosts()[0]
            self.store.update_host(row.id, metadata={"environment": current, "notes": "old"})
            self.assertEqual(self.commit(job).status, N.ImportStatus.SUCCESS)
            self.assertEqual(self.store.get_host(row.id).metadata["environment"], current)
            self.assertEqual(self.store.get_host(row.id).metadata["notes"], "incoming note")
        row = self.store.list_hosts()[0]; self.store.update_host(row.id, metadata={})
        self.commit(self.job(options=options))
        self.assertNotIn("environment", self.store.get_host(row.id).metadata)

    def test_copy_and_skip_keep_existing_host(self):
        self.commit(self.job()); before = snapshot(self.store)
        options = N.NativeImportOptions(import_environments=False)
        self.assertEqual(self.commit(self.job(options=options)).status, N.ImportStatus.NOTHING)
        self.assertEqual(snapshot(self.store), before)
        copied = self.commit(self.job(options=replace(options, conflict_policy=N.ConflictPolicy.RENAME)))
        self.assertEqual(copied.hosts, 1)
        rows = self.store.list_hosts()
        self.assertEqual(sum("environment" in row.metadata for row in rows), 1)

    def test_definitions_only_is_not_nothing(self):
        job = self.job(document([CUSTOM.to_dict()], hosts=False))
        self.assertFalse(job.nothing_to_do)
        report = self.commit(job)
        self.assertEqual((report.status, report.hosts, report.environments_to_add), (N.ImportStatus.SUCCESS, 0, [CUSTOM]))

    def test_cancel_or_transaction_failure_returns_no_definitions(self):
        before = snapshot(self.store)
        report = self.commit(self.job(), should_cancel=lambda: True)
        self.assertEqual(report.status, N.ImportStatus.CANCELLED)
        self.assertEqual(report.environments_to_add, [])
        with mock.patch.object(self.store, "add_hosts_bulk", side_effect=OSError("synthetic failure")):
            report = self.commit(self.job())
        self.assertEqual(report.status, N.ImportStatus.FAILED)
        self.assertEqual(report.environments_to_add, [])
        self.assertEqual(snapshot(self.store), before)

    def test_refresh_failure_keeps_confirmed_commit_and_definitions(self):
        with mock.patch.object(self.manager, "refresh", side_effect=RuntimeError("publication")):
            report = self.commit(self.job())
        self.assertEqual(report.status, N.ImportStatus.SUCCESS)
        self.assertEqual(len(self.store.list_hosts()), 1)
        self.assertEqual(report.environments_to_add, [CUSTOM])
        self.assertIn("refreshed", report.warnings[0])

    def test_uncertain_commit_is_not_reported_as_rollback_or_retried(self):
        transaction = self.store.transaction
        @contextmanager
        def uncertain():
            outer = self.store._depth == 0
            with transaction() as store:
                yield store
            if outer:
                raise OSError("after commit")
        job = self.job()
        with mock.patch.object(self.store, "transaction", uncertain):
            report = N.commit_native_deferred(job, self.manager, self.credentials)
        self.assertEqual(report.status, N.ImportStatus.FAILED)
        self.assertIn("uncertain", report.message)
        self.assertNotIn("no changes", report.message)
        self.assertEqual(len(self.store.list_hosts()), 1)
        self.assertEqual(report.environments_to_add, [])
        self.assertIn("Reopen", self.commit(job).message)

    def test_worker_commit_does_not_publish_manager_tree(self):
        job = self.job(); results = []
        with mock.patch.object(self.manager, "refresh", wraps=self.manager.refresh) as refresh:
            thread = threading.Thread(target=lambda: results.append(N.commit_native_deferred(job, self.manager, self.credentials)))
            thread.start(); thread.join(5)
            self.assertFalse(thread.is_alive()); refresh.assert_not_called()
            N.publish_native(results[0], self.manager)
            refresh.assert_called_once()
        self.assertEqual(results[0].status, N.ImportStatus.SUCCESS)

    def test_cancel_without_confirmed_rollback_is_uncertain(self):
        @contextmanager
        def failed_rollback():
            self.store.conn.execute("BEGIN IMMEDIATE")
            self.store._depth = 1
            try:
                yield self.store
            finally:
                self.store._depth = 0  # simulate the existing rollback failure path
        try:
            with mock.patch.object(self.store, "transaction", failed_rollback):
                report = N.commit_native_deferred(self.job(), self.manager, self.credentials, should_cancel=lambda: True)
            self.assertEqual(report.status, N.ImportStatus.FAILED)
            self.assertIn("uncertain", report.message)
            self.assertEqual(report.environments_to_add, [])
            self.assertTrue(self.manager._native_import_uncertain)
        finally:
            if self.store.conn.in_transaction:
                self.store.conn.execute("ROLLBACK")

    def test_custom_and_unlisted_round_trip_then_skip_is_idempotent(self):
        self.commit(self.job())
        group = self.store.list_groups()[0]
        self.store.add_host(NewHost(group.id, "unlisted", "unlisted.invalid", metadata={"environment": "  old text  "}))
        exported, _ = build_export_environments(self.store, environments=[CUSTOM], now=0)
        target = InventoryStore(Path(self.tmp.name) / "fresh.db"); self.addCleanup(target.close)
        manager = StoreConfigManager(target)
        plan = N.plan_native_environments(N.read_native(F.dump_document(exported)), local_environments=DEFAULT_ENVIRONMENTS)
        report = N.commit_native(N.apply_mapping(plan, {}, {}), manager, self.credentials)
        self.assertEqual(report.environments_to_add, [CUSTOM])
        self.assertEqual({h.metadata["environment"] for h in target.list_hosts()}, {CUSTOM.name, "  old text  "})
        before = snapshot(target)
        plan = N.plan_native_environments(N.read_native(F.dump_document(exported)),
            existing=N.ExistingInventory.from_store(target), local_environments=(*DEFAULT_ENVIRONMENTS, CUSTOM))
        report = N.commit_native(N.apply_mapping(plan, {}, {}), manager, self.credentials)
        self.assertEqual(report.status, N.ImportStatus.NOTHING)
        self.assertEqual(snapshot(target), before)

    def test_new_environment_roundtrip_golden(self):
        from tests.refactor import golden
        report = self.commit(self.job())
        exported, _ = build_export_environments(self.store, environments=report.environment_plan.final,
                                                now=0, app_version="environment-fixture")
        golden.check(self, "persist_environment_roundtrip", json.loads(F.dump_document(exported)))

    def test_nested_transaction_cannot_publish_uncommitted_definitions(self):
        job = self.job()
        with self.store.transaction():
            report = self.commit(job)
            self.assertEqual(report.status, N.ImportStatus.FAILED)
            self.assertEqual(report.environments_to_add, [])
            self.assertEqual(self.store.list_hosts(), [])


@unittest.skipUnless(display_available(), "needs a display")
class EnvironmentImportUITests(unittest.TestCase):
    def setUp(self):
        from tests.gtk_window_fixture import WindowSandbox
        self.sandbox = WindowSandbox(store=True); self.addCleanup(self.sandbox.close)
        self.win = self.sandbox.window

    def wizard(self, value):
        from ophion.gtkui.dialogs.native_import import NativeImportDialog
        from tests.test_native_ui import pump
        dialog = NativeImportDialog(self.win, self.win.manager, FakeCredentialStore(), report_dir=self.sandbox.root)
        self.addCleanup(dialog.destroy)
        path = self.sandbox.root / "synthetic.ophion"; path.write_bytes(F.dump_document(value))
        dialog.load_file(path); self.assertTrue(pump(5, until=lambda: not dialog.busy))
        return dialog

    def test_options_visibility_disabled_policy_and_review(self):
        from tests.test_native_ui import pump
        dialog = self.wizard(document([CUSTOM.to_dict()]))
        controls = dialog.environment_controls
        self.assertTrue(controls.get_visible()); self.assertTrue(controls.check.get_active())
        controls.check.set_active(False); self.assertFalse(controls.policy.get_sensitive())
        controls.check.set_active(True)
        controls.policy.set_active_id(Policy.UPDATE_EXISTING.value)
        self.assertIs(dialog.options().environment_policy, Policy.UPDATE_EXISTING)
        self.assertEqual(controls.policy.get_accessible().get_name(), "If an environment already exists here")
        dialog._enter_credentials(); self.assertTrue(pump(5, until=lambda: not dialog.busy))
        dialog._enter_review()
        self.assertIn(CUSTOM.name, dialog.report_text); self.assertIn("Protected", dialog.report_text)
        self.assertIn("Environments: 1", dialog.file_summary.get_text())
        old = document(); old.pop("environments"); old['groups'][0]['hosts'][0]['metadata'].pop('environment')
        self.assertFalse(self.wizard(old).environment_controls.get_visible())

    def test_after_commit_saves_on_main_thread_and_notifies_once(self):
        from tests.test_native_ui import pump
        dialog = self.wizard(document([CUSTOM.to_dict()]))
        dialog.after_commit = self.win.native.apply_after_commit
        dialog._enter_credentials(); self.assertTrue(pump(5, until=lambda: not dialog.busy))
        dialog._enter_review()
        callbacks = []; self.win.environments.registry.subscribe(lambda registry: callbacks.append(threading.get_ident()))
        main = threading.get_ident()
        self.assertTrue(dialog.start_import()); self.assertTrue(pump(5, until=lambda: not dialog.busy))
        self.assertEqual(dialog.report.status, N.ImportStatus.SUCCESS)
        self.assertEqual(callbacks, [main]); self.assertTrue(dialog.after_commit_applied)
        self.assertEqual(self.win.environments.registry.resolve("dr").name, CUSTOM.name)
        saved = json.loads(Path(self.win.native.settings.config_path).read_text())
        self.assertIn(CUSTOM.to_dict(), saved['environments'])
        self.assertEqual(dialog.report.environments_added, 1)

    def test_save_failure_keeps_committed_host_and_reports_warning(self):
        from tests.test_native_ui import pump
        dialog = self.wizard(document([CUSTOM.to_dict()]))
        dialog.after_commit = self.win.native.apply_after_commit
        dialog._enter_credentials(); self.assertTrue(pump(5, until=lambda: not dialog.busy)); dialog._enter_review()
        before = self.win.environments.registry.items
        with mock.patch('ophion.settings.write_json_atomic', side_effect=OSError('synthetic disk full')):
            self.assertTrue(dialog.start_import()); self.assertTrue(pump(5, until=lambda: not dialog.busy))
        self.assertEqual(dialog.report.status, N.ImportStatus.SUCCESS)
        self.assertEqual(self.win.environments.registry.items, before)
        self.assertTrue(any(h.metadata.get('environment') == CUSTOM.name for h in self.win.manager.store.list_hosts()))
        self.assertIn('their environments could not be saved', dialog.report_text)
        self.assertEqual(getattr(dialog.report, 'environments_added', 0), 0)

    def test_changed_local_registry_is_not_overwritten_after_commit(self):
        job = N.apply_mapping(N.plan_native_environments(N.read_native(F.dump_document(document([CUSTOM.to_dict()]))),
                              local_environments=self.win.environments.registry.items), {}, {})
        report = N.commit_native(job, self.win.manager, FakeCredentialStore())
        newer = EnvironmentSettings(items=[Environment('New local')])
        self.win.environments.registry.set(newer)
        warnings = self.win.native.apply_after_commit(report)
        self.assertIn('list changed', warnings[0])
        self.assertEqual(self.win.environments.registry.items, tuple(newer.items))

    def test_empty_registry_receives_definitions_after_commit(self):
        empty = EnvironmentSettings(items=[])
        self.win.native.settings.environments = empty
        self.win.environments.registry.set(empty)
        plan = N.plan_native_environments(N.read_native(F.dump_document(document([CUSTOM.to_dict()]))))
        report = N.commit_native(N.apply_mapping(plan, {}, {}), self.win.manager, FakeCredentialStore())
        self.assertEqual(self.win.native.apply_after_commit(report), [])
        self.assertEqual(self.win.environments.registry.items, (CUSTOM,))

    def test_definition_only_wizard_can_advance_and_cancel_is_unchanged(self):
        from ophion.gtkui.dialogs.native_import import Step
        dialog = self.wizard(document([CUSTOM.to_dict()], hosts=False))
        before = snapshot(self.win.manager.store), self.win.environments.registry.items
        dialog._go(Step.SELECT)
        self.assertTrue(dialog.next_button.get_sensitive())
        dialog.cancel_button.clicked()
        self.assertEqual((snapshot(self.win.manager.store), self.win.environments.registry.items), before)

    def test_commit_patch_target_intercepts_and_cancel_changes_no_registry(self):
        from tests.test_native_ui import pump
        dialog = self.wizard(document([CUSTOM.to_dict()]))
        dialog.after_commit = self.win.native.apply_after_commit
        dialog._enter_credentials(); self.assertTrue(pump(5, until=lambda: not dialog.busy)); dialog._enter_review()
        before = snapshot(self.win.manager.store), self.win.environments.registry.items
        with mock.patch('ophion.gtkui.dialogs.native_import.commit_native',
                        return_value=N.NativeImportReport(N.ImportStatus.CANCELLED, 'Synthetic cancellation')) as commit:
            self.assertTrue(dialog.start_import()); self.assertTrue(pump(5, until=lambda: not dialog.busy))
        commit.assert_called_once()
        self.assertEqual((snapshot(self.win.manager.store), self.win.environments.registry.items), before)
