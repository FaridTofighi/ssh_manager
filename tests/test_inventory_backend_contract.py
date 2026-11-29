"""The inventory backend contract (``ophion/inventory/backend.py``): one behavioural suite run on both backends.

``StoreContractTests`` runs it on the app store (``StoreConfigManager`` over a temporary database),
``FolderContractTests`` on the legacy folder inventory (``ConfigManager`` over a temporary ``conf.d``). Where
the two legitimately differ, the suite asserts only the ``ok`` flag, or the shape per backend, and the
difference is listed in ``docs/refactor/backend-differences.md``. ``StoreOnlyTests`` covers the members only the
store has (``StoreBackedInventory``).
"""

import inspect
import tempfile
import unittest
from pathlib import Path

from ophion.config import ConfigManager, HostEntry
from ophion.inventory.backend import InventoryBackend, StoreBackedInventory, has_store
from ophion.inventory.manager import StoreConfigManager
from ophion.inventory.store import InventoryStore
from ophion.validation import validators_for


def host(alias: str, hostname: str = "10.0.0.1", **options: str) -> HostEntry:
    return HostEntry(alias=alias, options={"hostname": hostname, **options})


def shape(manager) -> dict:
    """``{parent: {child: [aliases]}}`` of ``manager.tree``, in the tree's own order."""

    return {parent: {child: [entry.alias for entry in group.hosts] for child, group in children.items()}
            for parent, children in manager.tree.items()}


class _Contract:
    """The shared suite; a subclass provides ``make()`` and ``make_read_only()`` and the backend's traits."""

    containers_are_entries = True  # a group that only holds subgroups is its own tree entry
    names_fold_case = True  # "PROD" clashes with "prod"
    display_names = True  # spaces and other readable text in names and aliases

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ophion-contract-")
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.m = self.make()

    def ok(self, result) -> bool:
        self.assertIsInstance(result, tuple)
        flag, message = result
        self.assertIsInstance(flag, bool)
        self.assertIsInstance(message, str)
        self.assertTrue(message)
        return flag

    def seed(self) -> None:
        self.assertTrue(self.ok(self.m.create_parent_group("prod")))
        self.assertTrue(self.ok(self.m.create_child_group("prod", "web")))
        self.assertTrue(self.ok(self.m.add_host("prod", "web", host("h1"))))
        self.assertTrue(self.ok(self.m.add_host("prod", "web", host("h2", "10.0.0.2", user="root", port="2222"))))

    # ------------------------------------------------------------- contract
    def test_implements_the_protocol(self) -> None:
        self.assertIsInstance(self.m, InventoryBackend)
        self.assertIsInstance(self.m.allows_display_names, bool)
        self.assertIsInstance(self.m.base_dir, Path)
        self.assertFalse(self.m.read_only)
        self.assertEqual(self.m.tree, {})

    def test_signatures_match_the_protocol(self) -> None:
        for name, member in vars(InventoryBackend).items():
            if name.startswith("_") or not inspect.isfunction(member):
                continue
            with self.subTest(member=name):
                expected = [(p.name, p.kind, p.default) for p in inspect.signature(member).parameters.values()]
                actual = [(p.name, p.kind, p.default)
                          for p in inspect.signature(getattr(type(self.m), name)).parameters.values()]
                self.assertEqual(actual, expected)

    # --------------------------------------------------------------- groups
    def test_create_groups(self) -> None:
        self.assertTrue(self.ok(self.m.create_parent_group("prod")))
        self.assertFalse(self.ok(self.m.create_parent_group("prod")))
        self.assertTrue(self.ok(self.m.create_child_group("prod", "web")))
        self.assertFalse(self.ok(self.m.create_child_group("prod", "web")))
        self.assertFalse(self.ok(self.m.create_child_group("missing", "x")))
        self.assertTrue(self.ok(self.m.create_child_group("prod", "eu/db")))
        expected = {"eu": [], "eu/db": [], "web": []} if self.containers_are_entries else {"eu/db": [], "web": []}
        self.assertEqual(shape(self.m), {"prod": expected})

    def test_rename_groups(self) -> None:
        self.seed()
        self.assertTrue(self.ok(self.m.rename_child_group("prod", "web", "app")))
        self.assertFalse(self.ok(self.m.rename_child_group("prod", "nope", "x")))
        self.assertTrue(self.ok(self.m.rename_parent_group("prod", "live")))
        self.assertFalse(self.ok(self.m.rename_parent_group("nope", "x")))
        self.assertTrue(self.ok(self.m.create_parent_group("stage")))
        self.assertFalse(self.ok(self.m.rename_parent_group("stage", "live")))
        self.assertEqual(shape(self.m), {"live": {"app": ["h1", "h2"]}, "stage": {}})

    def test_duplicate_groups(self) -> None:
        self.seed()
        self.assertTrue(self.ok(self.m.duplicate_child_group("prod", "web", "web2")))
        self.assertTrue(self.ok(self.m.duplicate_parent_group("prod", "copy")))
        self.assertFalse(self.ok(self.m.duplicate_parent_group("nope", "x")))
        self.assertEqual(shape(self.m), {"copy": {"web": ["h1", "h2"], "web2": ["h1", "h2"]},
                                         "prod": {"web": ["h1", "h2"], "web2": ["h1", "h2"]}})

    def test_delete_groups(self) -> None:
        self.seed()
        self.assertTrue(self.ok(self.m.create_parent_group("stage")))
        self.assertTrue(self.ok(self.m.delete_child_group("prod", "web")))
        self.assertFalse(self.ok(self.m.delete_child_group("prod", "web")))
        self.assertTrue(self.ok(self.m.delete_parent_group("stage")))
        self.assertFalse(self.ok(self.m.delete_parent_group("stage")))
        self.assertEqual(shape(self.m), {"prod": {}})

    def test_move_group(self) -> None:
        self.seed()
        self.assertTrue(self.ok(self.m.create_parent_group("stage")))
        self.assertTrue(self.ok(self.m.move_child_group("prod", "web", "stage")))
        self.assertFalse(self.ok(self.m.move_child_group("stage", "web", "stage")))
        self.assertTrue(self.ok(self.m.move_child_group("stage", "web", "prod", "renamed")))
        self.assertEqual(shape(self.m), {"prod": {"renamed": ["h1", "h2"]}, "stage": {}})

    # ---------------------------------------------------------------- hosts
    def test_add_and_update_hosts(self) -> None:
        self.seed()
        self.assertFalse(self.ok(self.m.add_host("prod", "web", host("h1", "10.9.9.9"))))
        self.assertFalse(self.ok(self.m.add_host("prod", "missing", host("h3"))))
        self.assertTrue(self.ok(self.m.update_host("prod", "web", "h2", host("h2b", "10.0.0.9"))))
        self.assertFalse(self.ok(self.m.update_host("prod", "web", "zz", host("zz"))))
        self.assertEqual(shape(self.m), {"prod": {"web": ["h1", "h2b"]}})
        entry = next(h for h in self.m.tree["prod"]["web"].hosts if h.alias == "h2b")
        self.assertEqual(entry.option("hostname"), "10.0.0.9")
        self.assertEqual((entry.parent_group, entry.child_group), ("prod", "web"))
        first = next(h for h in self.m.tree["prod"]["web"].hosts if h.alias == "h1")
        self.assertEqual(first.option("hostname"), "10.0.0.1")

    def test_delete_host(self) -> None:
        self.seed()
        self.assertTrue(self.ok(self.m.delete_host("prod", "web", "h1")))
        self.assertFalse(self.ok(self.m.delete_host("prod", "web", "h1")))
        self.assertEqual(shape(self.m), {"prod": {"web": ["h2"]}})

    def test_move_hosts(self) -> None:
        self.seed()
        self.assertTrue(self.ok(self.m.create_child_group("prod", "db")))
        self.assertFalse(self.ok(self.m.move_hosts([], "prod", "db")))
        self.assertFalse(self.ok(self.m.move_hosts([("prod", "web", "h1")], "prod", "web")))
        self.assertFalse(self.ok(self.m.move_hosts([("prod", "web", "h1")], "prod", "missing")))
        self.assertTrue(self.ok(self.m.move_hosts([("prod", "web", "h1")], "prod", "db")))
        self.assertTrue(self.ok(self.m.move_hosts([("prod", "web", "h2")], "prod", "new", create_child=True)))
        self.assertTrue(self.ok(self.m.add_host("prod", "web", host("h1"))))
        self.assertFalse(self.ok(self.m.move_hosts([("prod", "web", "h1")], "prod", "db")))  # alias taken there
        self.assertEqual(shape(self.m), {"prod": {"db": ["h1"], "new": ["h2"], "web": ["h1"]}})

    # ------------------------------------------------------- names, read-only
    def test_name_validation(self) -> None:
        self.assertFalse(self.ok(self.m.create_parent_group("")))
        self.assertFalse(self.ok(self.m.create_parent_group("a/b")))
        self.assertTrue(self.ok(self.m.create_parent_group("prod")))
        self.assertEqual(self.ok(self.m.create_parent_group("PROD")), not self.names_fold_case)
        self.assertEqual(self.ok(self.m.create_parent_group("bad name")), self.display_names)
        self.assertTrue(self.ok(self.m.create_child_group("prod", "web")))
        self.assertEqual(self.ok(self.m.add_host("prod", "web", host("a b"))), self.display_names)
        validators = validators_for(self.m)
        self.assertEqual(sorted(validators), ["alias", "child_path", "group"])
        self.assertIsNone(validators["group"]("prod"))
        self.assertIsNotNone(validators["group"](""))
        self.assertEqual(validators["group"]("bad name") is None, self.display_names)

    def test_read_only(self) -> None:
        self.seed()
        before = shape(self.m)
        read_only = self.make_read_only()
        self.assertTrue(read_only.read_only)
        self.assertIsInstance(read_only, InventoryBackend)
        self.assertFalse(self.ok(read_only.create_parent_group("x")))
        parent = next(iter(read_only.tree))
        self.assertFalse(self.ok(read_only.create_child_group(parent, "y")))
        self.assertFalse(self.ok(read_only.rename_parent_group(parent, "zz")))
        self.assertEqual(shape(read_only), self.read_only_shape(before))


class StoreContractTests(_Contract, unittest.TestCase):
    def make(self):
        self.store = InventoryStore(self.tmp / "inventory.db")
        self.store.open()
        self.addCleanup(self.store.close)
        return StoreConfigManager(self.store)

    def make_read_only(self):
        self.store.close()
        store = InventoryStore(self.tmp / "inventory.db", read_only=True)
        store.open()
        self.addCleanup(store.close)
        return StoreConfigManager(store)

    def read_only_shape(self, before: dict) -> dict:
        return before

    def test_read_only_refuses_host_changes(self) -> None:
        self.seed()
        read_only = self.make_read_only()
        self.assertFalse(self.ok(read_only.add_host("prod", "web", host("z"))))
        self.assertFalse(self.ok(read_only.delete_host("prod", "web", "h1")))
        self.assertEqual(read_only.read_only_reason, "The inventory is open read-only.")
        self.assertEqual(shape(read_only), {"prod": {"web": ["h1", "h2"]}})


class FolderContractTests(_Contract, unittest.TestCase):
    containers_are_entries = False
    names_fold_case = False
    display_names = False

    def make(self):
        return ConfigManager(self.tmp / "conf.d")

    def make_read_only(self):
        """A single OpenSSH config file (``--base-dir`` pointing at a file) is the folder backend's read-only mode."""

        single = self.tmp / "single_config"
        single.write_text("Host h1\n    HostName 10.0.0.1\n", encoding="utf-8")
        return ConfigManager(single)

    def read_only_shape(self, _before: dict) -> dict:
        return {self.tmp.name: {"single_config": ["h1"]}}


class StoreOnlyTests(unittest.TestCase):
    """``StoreBackedInventory``: the members the UI reaches only when the manager has a store."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="ophion-contract-")
        self.addCleanup(tmp.cleanup)
        self.store = InventoryStore(Path(tmp.name) / "inventory.db")
        self.store.open()
        self.addCleanup(self.store.close)
        self.m = StoreConfigManager(self.store)
        self.folder = ConfigManager(Path(tmp.name) / "conf.d")

    def test_protocols_and_has_store(self) -> None:
        self.assertIsInstance(self.m, StoreBackedInventory)
        self.assertNotIsInstance(self.folder, StoreBackedInventory)
        self.assertTrue(has_store(self.m))
        self.assertFalse(has_store(self.folder))
        self.assertFalse(has_store(None))

    def test_signatures_match_the_protocol(self) -> None:
        for name, member in vars(StoreBackedInventory).items():
            if name.startswith("_") or not inspect.isfunction(member):
                continue
            with self.subTest(member=name):
                expected = [(p.name, p.kind, p.default) for p in inspect.signature(member).parameters.values()]
                actual = [(p.name, p.kind, p.default)
                          for p in inspect.signature(getattr(StoreConfigManager, name)).parameters.values()]
                self.assertEqual(actual, expected)

    def test_child_host_count(self) -> None:
        self.m.create_parent_group("prod")
        self.m.create_child_group("prod", "eu/db")
        self.m.add_host("prod", "eu/db", host("h1"))
        self.m.add_host("prod", "eu", host("h2"))
        self.assertEqual(self.m.child_host_count("prod"), 2)
        self.assertEqual(self.m.child_host_count("prod", "eu"), 2)
        self.assertEqual(self.m.child_host_count("prod", "eu/db"), 1)
        self.assertEqual(self.m.child_host_count("missing"), 0)

    def test_add_hosts_bulk_and_ids(self) -> None:
        self.m.create_parent_group("prod")
        group = self.m.create_group_path("prod", "web")
        self.assertEqual(self.m.group_id("prod", "web"), group)
        added = self.m.add_hosts_bulk([(group, host("h1")), (group, host("h2"))])
        self.assertEqual([h.alias for h in added], ["h1", "h2"])
        self.assertTrue(all(h.id for h in added))
        self.m.refresh()
        self.assertEqual(shape(self.m), {"prod": {"web": ["h1", "h2"]}})
        self.assertEqual(self.m.all_host_ids(), {h.id for h in added})
        self.assertEqual(self.m.host_id("prod", "web", "h1"), added[0].id)
        self.assertFalse(self.m.changed_externally())

    def test_transaction_refreshes_once_at_the_end(self) -> None:
        self.m.create_parent_group("prod")
        with self.m.transaction() as store:
            store.create_group(self.m.group_id("prod"), "web")
            self.assertEqual(shape(self.m), {"prod": {}})
        self.assertEqual(shape(self.m), {"prod": {"web": []}})

    def test_duplicate_map(self) -> None:
        self.m.create_parent_group("prod")
        self.m.create_child_group("prod", "web")
        self.m.add_host("prod", "web", host("h1"))
        self.assertTrue(self.m.duplicate_child_group("prod", "web", "web2")[0])
        old, new = self.m.host_id("prod", "web", "h1"), self.m.host_id("prod", "web2", "h1")
        self.assertEqual(self.m.last_duplicate_map, {old: new})


if __name__ == "__main__":
    unittest.main()
