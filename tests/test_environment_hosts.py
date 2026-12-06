"""Hosts and environments: counts, unlisted values, rewrite plans, and writing them on both backends."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from ophion.config import HostEntry
from ophion.environment_hosts import (
    NONE_KEY,
    Change,
    HostValue,
    canonical,
    counts,
    rewrite,
    set_all,
    snapshot,
    unlisted,
)
from ophion.environments import EnvironmentRegistry, EnvironmentSettings, rename


def hv(alias: str, value: str) -> HostValue:
    return HostValue(("p", "c", alias), value)


VALUES = [hv("a", "Production"), hv("b", "prod"), hv("c", " PROD "), hv("d", "Staging"), hv("e", ""),
          hv("f", "Lab"), hv("g", "lab"), hv("h", "Edge")]


class PlanTests(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = EnvironmentRegistry()

    def test_snapshot(self) -> None:
        host = HostEntry("web", metadata={"environment": " prod "}, parent_group="P", child_group="C")
        self.assertEqual(snapshot([host, HostEntry("x")]),
                         [HostValue(("P", "C", "web"), "prod"), HostValue(("", "", "x"), "")])

    def test_counts(self) -> None:
        self.assertEqual(counts(VALUES, self.registry), {"Production": 3, "Staging": 1, NONE_KEY: 1})

    def test_unlisted(self) -> None:
        self.assertEqual(unlisted(VALUES, self.registry), [("Lab", 2), ("Edge", 1)])

    def test_rename_rewrite_uses_the_registry_before_the_rename(self) -> None:
        changes = rewrite(VALUES, self.registry, "Production", "Live")
        self.assertEqual([(c.key[2], c.old, c.new) for c in changes],
                         [("a", "Production", "Live"), ("b", "prod", "Live"), ("c", " PROD ", "Live")])
        after = EnvironmentRegistry(rename(self.registry.settings, "Production", "Live"))
        self.assertEqual(after.resolve("Production").name, "Live")  # even without the rewrite

    def test_canonical(self) -> None:
        changes = canonical(VALUES, self.registry)
        self.assertEqual([(c.key[2], c.new) for c in changes], [("b", "Production"), ("c", "Production")])

    def test_set_all(self) -> None:
        self.assertEqual(len(set_all(VALUES, "Staging")), 7)
        self.assertEqual(set_all(VALUES, "", only=[("p", "c", "a")]), [Change(("p", "c", "a"), "Production", "")])


class WriteTests(unittest.TestCase):
    """``apply_changes`` on the app store and on a legacy folder inventory (same results)."""

    def _store_manager(self, tmp: Path):
        from ophion.inventory.manager import StoreConfigManager
        from ophion.inventory.store import InventoryStore

        store = InventoryStore(tmp / "inventory.db")
        store.open()
        self.addCleanup(store.close)
        manager = StoreConfigManager(store)
        manager.create_parent_group("P")
        manager.create_child_group("P", "c")
        return manager

    def _folder_manager(self, tmp: Path):
        from ophion.config import ConfigManager

        base = tmp / "folders"
        base.mkdir()
        manager = ConfigManager(base)
        manager.create_parent_group("P")
        manager.create_child_group("P", "c")
        return manager

    def _check(self, factory) -> None:
        from ophion.gtkui.controllers.environment_writes import apply_changes

        with tempfile.TemporaryDirectory() as tmp:
            manager = factory(Path(tmp))
            for alias, env in (("web", "prod"), ("db", "Staging"), ("ro", "dev")):
                ok, message = manager.add_host("P", "c", HostEntry(alias, {"HostName": f"{alias}.example"},
                                                                   metadata={"environment": env}))
                self.assertTrue(ok, message)
            win = SimpleNamespace(manager=manager, creds=SimpleNamespace(host_is_read_only=lambda h: h.alias == "ro"))
            changes = [Change(("P", "c", "web"), "prod", "Production"),
                       Change(("P", "c", "db"), "Staging", ""),
                       Change(("P", "c", "ro"), "dev", "Production"),
                       Change(("P", "c", "gone"), "x", "y")]
            from ophion.inventory.backend import has_store
            if has_store(manager):
                from ophion.inventory.environment_mutation import capture
                self.assertTrue(manager.add_host("P", "c", HostEntry("gone", {"hostname": "gone.invalid"},
                                                                   metadata={"environment": "x"}))[0])
                values = {v.key: v for v in capture(manager, manager.tree["P"]["c"].hosts,
                                                    win.creds.host_is_read_only)}
                changes = [planned for change in changes for planned in set_all([values[change.key]], change.new)]
                self.assertTrue(manager.delete_host("P", "c", "gone")[0])
            result = apply_changes(win, changes)
            self.assertEqual((result.written, result.skipped_read_only, result.missing, result.failed), (2, 1, 1, 0))
            manager.refresh()
            hosts = {h.alias: h for h in manager.tree["P"]["c"].hosts}
            self.assertEqual(hosts["web"].metadata.get("environment"), "Production")
            self.assertNotIn("environment", hosts["db"].metadata)
            self.assertEqual(hosts["ro"].metadata.get("environment"), "dev")
            self.assertEqual(hosts["web"].option("hostname"), "web.example")  # nothing else changed

    def test_store(self) -> None:
        self._check(self._store_manager)

    def test_folders(self) -> None:
        self._check(self._folder_manager)


class FoundInHostsTests(unittest.TestCase):
    def test_add_found(self) -> None:
        from ophion.gtkui.dialogs.environments_page import add_found

        result = add_found(EnvironmentSettings(), [("Lab", None), ("edge", "Production"), ("prod", None)])
        registry = EnvironmentRegistry(result)
        self.assertEqual(registry.resolve("lab").name, "Lab")
        self.assertEqual(registry.resolve("Edge").name, "Production")
        self.assertEqual(len(result.items), 4)  # "prod" already resolves: nothing added


if __name__ == "__main__":
    unittest.main()


class StoreIntegrityTests(unittest.TestCase):
    """B1: persisted-row checks, independent connections and deterministic fault boundaries."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.manager = self.manager_at(Path(self.tmp.name) / 'inventory.db')
        self.store = self.manager.store
        self.host = self.manager.tree['P']['c'].hosts[0]

    def manager_at(self, path):
        from ophion.inventory.manager import StoreConfigManager
        from ophion.inventory.store import InventoryStore
        store = InventoryStore(path)
        self.addCleanup(store.close)
        manager = StoreConfigManager(store)
        if not store.host_ids():
            manager.create_parent_group('P')
            manager.create_child_group('P', 'c')
            self.assertTrue(manager.add_host('P', 'c', HostEntry('web', {'hostname': 'web.invalid'},
                            metadata={'environment': 'Production', 'notes': 'original'}))[0])
        return manager

    def values(self, hosts=None, read_only=lambda _: False):
        from ophion.inventory.environment_mutation import capture
        if hosts is None:
            hosts = [h for children in self.manager.tree.values() for group in children.values()
                     for h in group.hosts if h.id == self.host.id]
        return capture(self.manager, hosts, read_only)

    def plan(self, new='Development'):
        return set_all(self.values(), new)

    def apply(self, changes, manager=None, read_only=lambda _: False):
        from ophion.inventory.environment_mutation import apply_store
        return apply_store(manager or self.manager, changes, read_only)

    def persisted(self, host_id=None):
        import json
        import sqlite3
        from contextlib import closing
        with closing(sqlite3.connect(self.store.path)) as connection:
            row = connection.execute('SELECT metadata_json FROM hosts WHERE id=?',
                                     (host_id or self.host.id,)).fetchone()
            return None if row is None else json.loads(row[0])

    def assert_status(self, result, *statuses):
        self.assertEqual([o.status.value for o in result.outcomes], list(statuses))

    def test_valid_identity_and_repeat_is_not_a_second_write(self):
        plan = self.plan()
        self.assert_status(self.apply(plan), 'written')
        self.assertEqual(self.persisted()['environment'], 'Development')
        self.assert_status(self.apply(plan), 'already_satisfied')

    def test_stale_plan_preserves_newer_value_and_note(self):
        plan = self.plan()
        self.store.update_host(self.host.id, metadata={'environment': 'Staging', 'notes': 'newer'})
        self.assert_status(self.apply(plan), 'stale')
        self.assertEqual(self.persisted(), {'environment': 'Staging', 'notes': 'newer'})

    def test_unrelated_current_fields_survive_environment_merge(self):
        plan = self.plan()
        self.store.update_host(self.host.id, hostname='new.invalid', user='synthetic',
                               metadata={'environment': 'Production', 'notes': 'newer', 'tags': ['new'],
                                         'nested': {'keep': [1, 2]}}, options={'compression': 'yes'})
        self.assert_status(self.apply(plan), 'written')
        self.assertEqual(self.persisted(), {'environment': 'Development', 'notes': 'newer', 'tags': ['new'],
                                           'nested': {'keep': [1, 2]}})
        row = self.store.get_host(self.host.id)
        self.assertEqual((row.hostname, row.user, row.options), ('new.invalid', 'synthetic', {'compression': 'yes'}))

    def test_deleted_and_replaced_target_is_never_retargeted(self):
        plan = self.plan()
        self.store.delete_hosts([self.host.id])
        self.assertTrue(self.manager.add_host('P', 'c', HostEntry('web', {'hostname': 'replacement.invalid'},
                                                               metadata={'environment': 'Production'}))[0])
        replacement = self.manager.tree['P']['c'].hosts[0]
        self.assertNotEqual(replacement.id, self.host.id)
        self.assert_status(self.apply(plan), 'missing')
        self.assertIsNone(self.persisted())
        self.assertEqual(self.persisted(replacement.id)['environment'], 'Production')

    def test_rename_and_move_follow_uuid_not_path(self):
        plan = self.plan()
        self.store.update_host(self.host.id, alias='renamed')
        self.manager.create_child_group('P', 'other')
        self.store.move_hosts([self.host.id], self.manager.group_id('P', 'other'))
        self.assert_status(self.apply(plan), 'written')
        self.assertEqual(self.persisted()['environment'], 'Development')
        self.assertEqual(self.manager.tree['P']['other'].hosts[0].id, self.host.id)

    def test_cross_inventory_even_same_uuid_is_rejected(self):
        from ophion.inventory.store import NewHost
        plan = self.plan()
        other = self.manager_at(Path(self.tmp.name) / 'other.db')
        other.store.delete_hosts(list(other.store.host_ids()))
        other.store.add_host(NewHost(other.group_id('P', 'c'), 'web', 'other.invalid',
                                    id=self.host.id, metadata={'environment': 'Production'}))
        self.assert_status(self.apply(plan, other), 'identity_mismatch')
        self.assertEqual(other.store.get_host(self.host.id).metadata['environment'], 'Production')

    def test_reopened_database_is_a_different_owner_and_connection(self):
        plan = self.plan()
        other = self.manager_at(self.store.path)
        self.assert_status(self.apply(plan, other), 'identity_mismatch')
        self.store.close()
        self.store.open()
        self.assert_status(self.apply(plan), 'identity_mismatch')
        self.assertEqual(self.persisted()['environment'], 'Production')

    def test_foreign_or_shared_snapshot_cannot_claim_current_inventory(self):
        from dataclasses import replace
        clone = replace(self.host)
        self.assert_status(self.apply(set_all(self.values([clone]), 'Development')), 'identity_mismatch')
        self.assert_status(self.apply(set_all(self.values(read_only=lambda _: True), 'Development')), 'read_only')
        self.assertEqual(self.persisted()['environment'], 'Production')

    def test_current_permissions_are_read_inside_transaction(self):
        plan = self.plan()
        self.store.update_host(self.host.id, metadata={'environment': 'Production', 'permissions': {'can_edit': False}})
        self.assert_status(self.apply(plan), 'read_only')
        self.assertEqual(self.persisted()['environment'], 'Production')

    def test_read_only_manager_and_callback_are_enforced(self):
        from unittest.mock import patch
        plan = self.plan()
        self.assert_status(self.apply(plan, read_only=lambda _: True), 'read_only')
        with patch.object(self.store, 'read_only', True):
            self.assert_status(self.apply(plan), 'read_only')
        self.assertEqual(self.persisted()['environment'], 'Production')

    def test_exact_raw_presence_null_whitespace_and_unknown_values(self):
        states = [{}, {'environment': ''}, {'environment': None}, {'environment': ' Production '},
                  {'environment': 'prod'}, {'environment': 'Unknown'}]
        for expected in states:
            for current in states:
                with self.subTest(expected=expected, current=current):
                    self.store.update_host(self.host.id, metadata=expected)
                    self.manager.refresh()
                    self.host = self.manager.tree['P']['c'].hosts[0]
                    plan = self.plan()
                    self.store.update_host(self.host.id, metadata=current)
                    self.assert_status(self.apply(plan), 'written' if expected == current else 'stale')
                    self.assertEqual(self.persisted(), {'environment': 'Development'} if expected == current else current)

    def test_malformed_environment_is_rejected_without_stringification(self):
        for raw in (False, 0, 1.2, [], {}, ['Production']):
            with self.subTest(raw=raw):
                self.store.update_host(self.host.id, metadata={'environment': raw})
                self.manager.refresh()
                self.host = self.manager.tree['P']['c'].hosts[0]
                self.assert_status(self.apply(self.plan()), 'stale')
                self.assertEqual(self.persisted()['environment'], raw)

    def test_unchanged_guard_and_removal(self):
        from dataclasses import replace
        plan = [replace(self.plan()[0], new='Production')]
        self.assert_status(self.apply(plan), 'unchanged')
        self.assert_status(self.apply(self.plan('')), 'written')
        self.assertNotIn('environment', self.persisted())

    def test_unguarded_legacy_change_cannot_silently_bind_a_store_target(self):
        self.assert_status(self.apply([Change(('P', 'c', 'web'), 'Production', 'Development')]), 'identity_mismatch')
        self.assertEqual(self.persisted()['environment'], 'Production')

    def test_rollback_removes_attempted_success_counts(self):
        from unittest.mock import patch
        from ophion.inventory.store import InventoryError
        self.manager.add_host('P', 'c', HostEntry('second', {'hostname': 'second.invalid'},
                                                metadata={'environment': 'Production'}))
        hosts = self.manager.tree['P']['c'].hosts
        plan = set_all(self.values(hosts), 'Development')
        original = self.store.update_host
        calls = []
        def fail_second(host_id, **kw):
            calls.append(host_id)
            if len(calls) == 2:
                raise InventoryError('synthetic write failure')
            return original(host_id, **kw)
        with patch.object(self.store, 'update_host', fail_second):
            self.assert_status(self.apply(plan), 'failed', 'failed')
        for host in hosts:
            self.assertEqual(self.persisted(host.id)['environment'], 'Production')
        self.assert_status(self.apply(plan), 'written', 'written')

    def test_commit_followed_by_publication_failure_is_still_written(self):
        from unittest.mock import patch
        plan = self.plan()
        with patch.object(self.manager, 'refresh', side_effect=RuntimeError('synthetic publication')):
            result = self.apply(plan)
        self.assert_status(result, 'written')
        self.assertTrue(result.publication_failed)
        self.assertTrue(result.reopen_required)
        self.assertEqual(self.persisted()['environment'], 'Development')
        self.assert_status(self.apply(plan), 'failed')

    def test_uncertain_commit_blocks_retry_without_claiming_rollback(self):
        from contextlib import contextmanager
        from unittest.mock import patch
        from ophion.inventory.store import InventoryError
        plan = self.plan()
        original = self.store.transaction
        @contextmanager
        def commit_then_error():
            outer = not self.store.conn.in_transaction
            with original() as store:
                yield store
            if outer:
                raise InventoryError('synthetic lost commit acknowledgement')
        with patch.object(self.store, 'transaction', commit_then_error):
            result = self.apply(plan)
        self.assert_status(result, 'uncertain')
        self.assertTrue(result.reopen_required)
        self.assertEqual(self.persisted()['environment'], 'Development')
        self.assert_status(self.apply(plan), 'uncertain')

    def test_failed_rollback_leaves_authority_uncertain_and_blocks_retries(self):
        import sqlite3
        from unittest.mock import patch
        real = self.store.conn
        class Connection:
            def __getattr__(self, name):
                return getattr(real, name)
            def execute(self, sql, *args):
                if sql == 'ROLLBACK':
                    raise sqlite3.OperationalError('synthetic rollback failure')
                return real.execute(sql, *args)
        with patch.object(self.store, '_conn', Connection()):
            plan = self.plan()
            with patch.object(self.store, 'update_host', side_effect=RuntimeError('synthetic body failure')):
                result = self.apply(plan)
            self.assert_status(result, 'uncertain')
            self.assertTrue(real.in_transaction)
            self.assert_status(self.apply(plan), 'uncertain')
            real.rollback()
        self.assertEqual(self.persisted()['environment'], 'Production')

    def test_existing_outer_transaction_is_not_misreported_as_committed(self):
        plan = self.plan()
        with self.store.transaction():
            self.assert_status(self.apply(plan), 'busy')
        self.assertEqual(self.persisted()['environment'], 'Production')

    def test_independent_connection_cannot_enter_check_write_gap(self):
        import json
        import subprocess
        import sys
        from unittest.mock import patch
        plan = self.plan()
        original = self.store.update_host
        observations = []
        script = '''import json,sys
from pathlib import Path
from ophion.inventory.store import InventoryStore, InventoryLocked
s=InventoryStore(Path(sys.argv[1]));s.open();s.conn.execute('PRAGMA busy_timeout=0')
try:
 try:
  s.update_host(sys.argv[2],metadata={'environment':'Staging'})
  print(json.dumps({'outcome':'written'}))
 except InventoryLocked:
  print(json.dumps({'outcome':'busy'}))
finally: s.close()
'''
        def competitor():
            result = subprocess.run([sys.executable, '-c', script, str(self.store.path), self.host.id],
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)['outcome']
        def interleave(host_id, **kw):
            self.assertTrue(self.store.conn.in_transaction)
            observations.append(competitor())  # nonblocking Busy; child never waits for our transaction
            return original(host_id, **kw)
        with patch.object(self.store, 'update_host', interleave):
            self.assert_status(self.apply(plan), 'written')
        self.assertEqual(observations, ['busy'])
        self.assertEqual(self.persisted()['environment'], 'Development')
        self.assertEqual(competitor(), 'written')
        self.assert_status(self.apply(plan), 'stale')
        self.assertEqual(self.persisted()['environment'], 'Staging')

    def test_current_read_only_callback_uses_authoritative_moved_path(self):
        plan = self.plan()
        self.manager.create_child_group('P', 'restricted')
        self.store.move_hosts([self.host.id], self.manager.group_id('P', 'restricted'))
        self.assert_status(self.apply(plan, read_only=lambda h: h.child_group == 'restricted'), 'read_only')
        self.assertEqual(self.persisted()['environment'], 'Production')

    def test_guard_is_immutable_and_pure_plan_builders_keep_it(self):
        from dataclasses import FrozenInstanceError
        values = self.values()
        for plan in (set_all(values, 'Live'), rewrite(values, EnvironmentRegistry(), 'Production', 'Live')):
            self.assertIs(plan[0].guard, values[0].guard)
            with self.assertRaises(FrozenInstanceError):
                plan[0].guard.host_id = 'other'
        self.assertEqual(self.persisted()['environment'], 'Production')  # planning/cancellation writes nothing

    def test_folder_capture_rejects_observed_stale_behavior(self):
        from ophion.config import ConfigManager
        from ophion.inventory.environment_mutation import capture
        from ophion.gtkui.controllers.environment_writes import apply_changes
        folder = ConfigManager(Path(self.tmp.name) / 'folder')
        folder.create_parent_group('P'); folder.create_child_group('P', 'c')
        folder.add_host('P', 'c', HostEntry('web', {'hostname': 'web.invalid'}, metadata={'environment': 'Production'}))
        host = folder.tree['P']['c'].hosts[0]
        values = capture(folder, [host], lambda _: False)
        self.assertEqual([(v.key, v.value) for v in values], [(v.key, v.value) for v in snapshot([host])])
        plan = set_all(values, 'Development')
        host.metadata['environment'] = 'Staging'
        folder.update_host('P', 'c', 'web', host)
        result = apply_changes(SimpleNamespace(manager=folder), plan)
        self.assertEqual(result.written, 0)  # stale/reloaded identity must not be retargeted
        reloaded = ConfigManager(folder.base_dir)
        self.assertEqual(reloaded.tree['P']['c'].hosts[0].metadata['environment'], 'Staging')
        self.assert_status(self.apply(plan), 'identity_mismatch')  # a Folder plan cannot cross into Store

    def test_store_plan_cannot_cross_into_folder_legacy_path(self):
        from ophion.config import ConfigManager
        from ophion.gtkui.controllers.environment_writes import apply_changes
        folder = ConfigManager(Path(self.tmp.name) / 'folder')
        result = apply_changes(SimpleNamespace(manager=folder), self.plan())
        self.assertEqual(result.written, 0)
        self.assertEqual(result.detail.outcomes[0].status.value, 'identity_mismatch')


class FolderEnvironmentIntegrityTests(unittest.TestCase):
    """Observed-state protection and detached writes, without cross-process guarantees."""

    def setUp(self):
        from ophion.config import ConfigManager
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.manager = ConfigManager(Path(self.tmp.name) / 'inventory')
        self.manager.create_parent_group('P')
        self.manager.create_child_group('P', 'c')
        for alias in ('one', 'two'):
            self.manager.add_host('P', 'c', HostEntry(alias, {'hostname': alias + '.invalid'},
                metadata={'environment': 'prod', 'notes': 'keep'}))

    def plan(self):
        from ophion.inventory.environment_mutation import capture
        return set_all(capture(self.manager, self.manager.tree['P']['c'].hosts, lambda _: False), 'Development')

    def apply(self, plan):
        from ophion.gtkui.controllers.environment_writes import apply_changes
        return apply_changes(SimpleNamespace(manager=self.manager), plan)

    def persisted(self):
        from ophion.config import ConfigManager
        return ConfigManager(self.manager.base_dir).tree['P']['c'].hosts

    def test_batch_advances_only_its_own_file_revision(self):
        plan = self.plan()
        self.assertEqual(self.apply(plan).written, 2)
        self.assertEqual([h.metadata for h in self.persisted()],
                         [{'environment': 'Development', 'notes': 'keep'}] * 2)
        self.assertEqual(self.apply(plan).written, 0)  # old objects are no longer current

    def test_failed_write_does_not_contaminate_memory_or_later_success(self):
        from unittest.mock import patch
        plan = self.plan()
        original = self.manager.tree['P']['c'].hosts[0]
        with patch('ophion.config._write_group_file', side_effect=OSError('synthetic pre-write failure')):
            result = self.apply(plan)
        self.assertEqual((result.written, result.failed), (0, 2))
        self.assertEqual(original.metadata['environment'], 'prod')
        self.assertEqual([h.metadata['environment'] for h in self.persisted()], ['prod', 'prod'])
        host = self.manager.tree['P']['c'].hosts[1]
        host.options['tags'] = 'unrelated'
        self.assertTrue(self.manager.update_host('P', 'c', host.alias, host)[0])
        rows = self.persisted()
        self.assertEqual([h.metadata['environment'] for h in rows], ['prod', 'prod'])
        self.assertEqual(rows[1].option('tags'), 'unrelated')
        self.assertEqual(self.apply(self.plan()).written, 2)

    def test_atomic_replace_failure_keeps_disk_and_memory(self):
        from unittest.mock import patch
        with patch('ophion.persistence.os.replace', side_effect=OSError('synthetic replacement failure')):
            result = self.apply(self.plan())
        self.assertEqual((result.written, result.failed), (0, 2))
        self.assertEqual([h.metadata['environment'] for h in self.persisted()], ['prod', 'prod'])
        self.assertEqual([h.metadata['environment'] for h in self.manager.tree['P']['c'].hosts], ['prod', 'prod'])
        self.assertEqual(list(self.manager.base_dir.rglob('*.tmp')), [])

    def test_post_replace_refresh_failure_reconciles_without_claiming_rollback(self):
        from unittest.mock import patch
        refresh = self.manager.refresh
        calls = []
        def fail_once():
            calls.append(True)
            if len(calls) == 1:
                raise OSError('synthetic publication failure')
            refresh()
        plan = self.plan()
        with patch.object(self.manager, 'refresh', side_effect=fail_once):
            result = self.apply(plan[:1])
        self.assertEqual(result.written, 0)
        self.assertEqual(result.detail.outcomes[0].status.value, 'uncertain')
        self.assertEqual(self.persisted()[0].metadata['environment'], 'Development')
        self.assertEqual(self.manager.tree['P']['c'].hosts[0].metadata['environment'], 'Development')
        host = self.manager.tree['P']['c'].hosts[1]
        host.options['tags'] = 'later'
        self.assertTrue(self.manager.update_host('P', 'c', host.alias, host)[0])
        self.assertEqual(self.persisted()[0].metadata['environment'], 'Development')

    def test_failed_reconciliation_blocks_further_environment_plans(self):
        from unittest.mock import patch
        plan = self.plan()
        with patch.object(self.manager, 'refresh', side_effect=OSError('synthetic reload failure')):
            result = self.apply(plan)
        self.assertTrue(result.detail.reopen_required)
        self.assertEqual(result.written, 0)
        self.assertEqual(self.apply(plan).written, 0)
        self.assertEqual([h.metadata['environment'] for h in self.persisted()], ['Development', 'prod'])

    def test_refresh_and_same_representation_replacement_invalidate_identity(self):
        plan = self.plan()
        self.manager.refresh()
        self.assertEqual(self.apply(plan).written, 0)
        plan = self.plan()
        host = self.manager.tree['P']['c'].hosts[0]
        self.manager.delete_host('P', 'c', host.alias)
        self.manager.add_host('P', 'c', host)
        self.assertEqual(self.apply(plan).written, 0)
        self.assertEqual([h.metadata['environment'] for h in self.persisted()], ['prod', 'prod'])

    def test_observed_external_file_change_without_refresh_is_rejected(self):
        plan = self.plan()
        path = self.manager.tree['P']['c'].path
        path.write_text(path.read_text().replace('notes=keep', 'notes=newer'))
        result = self.apply(plan)
        self.assertEqual(result.written, 0)
        self.assertEqual([o.status.value for o in result.detail.outcomes], ['stale', 'stale'])
        self.assertEqual([h.metadata['notes'] for h in self.persisted()], ['newer', 'newer'])

    def test_raw_change_in_cache_is_not_normalized_for_comparison(self):
        plan = self.plan()
        self.manager.tree['P']['c'].hosts[0].metadata['environment'] = ' prod '
        result = self.apply(plan[:1])
        self.assertEqual(result.written, 0)
        self.assertEqual(result.detail.outcomes[0].status.value, 'stale')
        self.assertEqual(self.persisted()[0].metadata['environment'], 'prod')

    def test_cross_manager_and_readonly_rejection(self):
        from ophion.config import ConfigManager
        plan = self.plan()
        original = self.manager
        self.manager = ConfigManager(original.base_dir)
        self.assertEqual(self.apply(plan).written, 0)
        self.manager = original
        from ophion.gtkui.controllers.environment_writes import apply_changes
        result = apply_changes(SimpleNamespace(manager=self.manager,
            creds=SimpleNamespace(host_is_read_only=lambda _: True)), plan)
        self.assertEqual(result.skipped_read_only, 2)
        self.assertEqual([h.metadata['environment'] for h in self.persisted()], ['prod', 'prod'])

    def test_external_change_before_capture_does_not_bless_stale_cache(self):
        path = self.manager.tree['P']['c'].path
        path.write_text(path.read_text().replace('notes=keep', 'notes=newer'))
        self.assertEqual(self.apply(self.plan()).written, 0)
        self.assertEqual([h.metadata['notes'] for h in self.persisted()], ['newer', 'newer'])
