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
            result = apply_changes(win, [Change(("P", "c", "web"), "prod", "Production"),
                                         Change(("P", "c", "db"), "Staging", ""),
                                         Change(("P", "c", "ro"), "dev", "Production"),
                                         Change(("P", "c", "gone"), "x", "y")])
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
