"""``ophion/environments.py``: the environment model, its validation, seeding, resolve and the registry."""

import json
import tempfile
import time
import unittest
from pathlib import Path

from ophion.environments import (
    DEFAULT_ENVIRONMENTS,
    MAX_ENVIRONMENTS,
    Environment,
    EnvironmentRegistry,
    EnvironmentSettings,
    badge_text,
    fold,
    move,
    name_error,
    normalize_color,
    remove,
    rename,
)


def settings_with(*items) -> EnvironmentSettings:
    return EnvironmentSettings.from_dict(list(items))


class ValidationTests(unittest.TestCase):
    def test_names(self) -> None:
        self.assertIsNone(name_error("Production"))
        self.assertIsNone(name_error("محیط تولید"))  # Persian
        self.assertIsNone(name_error("می‌خواهم"))  # Persian with ZWNJ
        self.assertIsNotNone(name_error(""))
        self.assertIsNotNone(name_error("   "))
        self.assertIsNotNone(name_error("x" * 33))
        self.assertIsNone(name_error("x" * 32))
        self.assertIsNotNone(name_error("bad\nname"))
        self.assertIsNotNone(name_error("evil‮name"))  # a bidi override

    def test_entries_are_cleaned(self) -> None:
        settings = settings_with({"name": "  QA  ", "color": "#a1b2c3", "badge": "quality", "protected": "yes",
                                  "aliases": ["test", "TEST", "qa", 7, "", "x" * 40]})
        (env,) = settings.items
        self.assertEqual(env, Environment("QA", "#A1B2C3", "QUAL", False, ("test",)))
        self.assertEqual(settings_with({"name": "A", "color": "red"}).items[0].color, "")
        self.assertEqual(settings_with({"name": "A", "color": "#11223344"}).items[0].color, "#112233")
        self.assertEqual(normalize_color(None), "")

    def test_bad_entries_are_dropped_never_raising(self) -> None:
        with self.assertLogs("ophion.environments", level="WARNING"):
            settings = settings_with(None, 3, {"name": ""}, {"color": "#000000"}, {"name": "Ok"})
        self.assertEqual([env.name for env in settings.items], ["Ok"])
        for junk in ("text", 5, {"items": 1}, [[1]]):
            with self.subTest(junk=junk):
                EnvironmentSettings.from_dict(junk, junk)  # never raises

    def test_uniqueness_is_case_insensitive_and_includes_aliases(self) -> None:
        with self.assertLogs("ophion.environments", level="WARNING"):
            settings = settings_with({"name": "Production", "aliases": ["prod"]}, {"name": "PRODUCTION"},
                                     {"name": "prod"}, {"name": "Live", "aliases": ["Prod", "live2"]})
        self.assertEqual([env.name for env in settings.items], ["Production", "Live"])
        self.assertEqual(settings.items[1].aliases, ("live2",))  # "Prod" is taken by Production

    def test_limits(self) -> None:
        with self.assertLogs("ophion.environments", level="WARNING"):
            settings = settings_with(*({"name": f"E{n}"} for n in range(30)))
        self.assertEqual(len(settings.items), MAX_ENVIRONMENTS)
        many = settings_with({"name": "A", "aliases": [f"a{n}" for n in range(20)]})
        self.assertEqual(len(many.items[0].aliases), 8)

    def test_badges(self) -> None:
        self.assertEqual(badge_text(Environment("Production", badge="PROD")), "PROD")
        self.assertEqual(badge_text(Environment("Disaster Recovery")), "DISA")
        self.assertEqual(badge_text(Environment("qa")), "QA")


class SeedingAndPersistenceTests(unittest.TestCase):
    def test_missing_key_seeds_the_defaults_and_an_empty_list_stays_empty(self) -> None:
        self.assertEqual(EnvironmentSettings.from_settings({}).items, list(DEFAULT_ENVIRONMENTS))
        self.assertEqual(EnvironmentSettings.from_settings({"environments": []}).items, [])
        self.assertTrue(DEFAULT_ENVIRONMENTS[0].protected)
        self.assertFalse(any(env.protected for env in DEFAULT_ENVIRONMENTS[1:]))

    def test_the_seeded_aliases_keep_the_meaning_of_existing_data(self) -> None:
        """Every spelling the old badge colours knew (``_ENV_ALIASES``) resolves to the matching default."""

        from ophion.gtkui.theme.tokens import _ENV_ALIASES

        registry = EnvironmentRegistry()
        for spelling, kind in _ENV_ALIASES.items():
            with self.subTest(spelling=spelling):
                self.assertEqual(fold(registry.resolve(spelling).name), kind)

    def test_written_only_when_not_default(self) -> None:
        payload = {}
        EnvironmentSettings().write_into(payload)
        self.assertEqual(payload, {})
        changed = EnvironmentSettings(items=[], confirm_connect=True)
        changed.write_into(payload)
        self.assertEqual(payload["environments"], [])
        self.assertEqual(payload["environment_safety"]["confirm_connect"], True)
        again = EnvironmentSettings.from_settings(json.loads(json.dumps(payload)))
        self.assertEqual(again, changed)

    def test_safety_toggles(self) -> None:
        settings = EnvironmentSettings.from_dict(None, {"confirm_broadcast": False, "mark_tabs": "no"})
        self.assertFalse(settings.confirm_broadcast)
        self.assertTrue(settings.mark_tabs)
        defaults = EnvironmentSettings()
        self.assertEqual((defaults.mark_tabs, defaults.header_chip, defaults.terminal_strip, defaults.confirm_broadcast,
                          defaults.confirm_multirun, defaults.confirm_connect), (True, True, True, True, True, False))

    def test_app_settings_round_trip(self) -> None:
        from ophion.settings import AppSettings

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            settings = AppSettings(config_path=path)
            settings.save()
            self.assertNotIn("environments", json.loads(path.read_text()))  # defaults: not written
            self.assertEqual(AppSettings.load(path).environments, EnvironmentSettings())
            settings.environments = rename(settings.environments, "Staging", "Pre-production")
            settings.environments.confirm_multirun = False
            settings.save()
            loaded = AppSettings.load(path)
            self.assertEqual(loaded.environments, settings.environments)
            self.assertEqual(loaded.environments.items[1].aliases[0], "Staging")
            path.write_text(json.dumps({"environments": []}))
            self.assertEqual(AppSettings.load(path).environments.items, [])
            path.write_text(json.dumps({"environments": "junk", "environment_safety": [1]}))
            self.assertEqual(AppSettings.load(path).environments, EnvironmentSettings())


class ResolveAndRegistryTests(unittest.TestCase):
    def test_resolve(self) -> None:
        registry = EnvironmentRegistry(settings_with({"name": "Production", "aliases": ["prod", "PRD"]},
                                                     {"name": "محیط آزمایشی", "aliases": ["آزمایش"]}))
        self.assertEqual(registry.resolve("Production").name, "Production")
        self.assertEqual(registry.resolve("  PROD ").name, "Production")
        self.assertEqual(registry.resolve("prd").name, "Production")
        self.assertEqual(registry.resolve("آزمایش").name, "محیط آزمایشی")
        self.assertIsNone(registry.resolve("staging"))  # unlisted
        self.assertIsNone(registry.resolve(""))
        self.assertIsNone(registry.resolve(None))
        self.assertTrue(registry.is_protected("prod") is False)  # protected only when the flag is set
        self.assertFalse(registry.is_protected("unknown"))

    def test_fast_enough_for_large_inventories(self) -> None:
        registry = EnvironmentRegistry()
        values = ["prod", "Staging", "dev", "unlisted", ""] * 1000
        started = time.perf_counter()
        for value in values:
            registry.resolve(value)
        self.assertLess(time.perf_counter() - started, 0.05)

    def test_subscribers_are_told_once_per_change(self) -> None:
        registry = EnvironmentRegistry()
        calls = []
        unsubscribe = registry.subscribe(calls.append)
        registry.set(remove(registry.settings, "Staging"))
        self.assertEqual(calls, [registry])
        self.assertIsNone(registry.resolve("stage"))
        unsubscribe()
        registry.set(EnvironmentSettings())
        self.assertEqual(len(calls), 1)

    def test_colours(self) -> None:
        registry = EnvironmentRegistry(settings_with({"name": "A"}, {"name": "B", "color": "#123456"}))
        self.assertEqual(registry.color_of(registry.resolve("A")), "#C62828")  # the palette, by position
        self.assertEqual(registry.color_of(registry.resolve("B")), "#123456")


class EditingTests(unittest.TestCase):
    def test_rename_keeps_the_old_name_as_an_alias(self) -> None:
        settings = rename(EnvironmentSettings(), "Production", "Live production")
        registry = EnvironmentRegistry(settings)
        self.assertEqual(registry.resolve("Production").name, "Live production")
        self.assertEqual(registry.resolve("prod").name, "Live production")
        self.assertEqual(rename(settings, "Live production", "Live production").items, settings.items)
        back = rename(settings, "Live production", "production")  # renaming back to a spelling it had
        self.assertEqual(back.items[0].name, "production")
        self.assertNotIn("production", [fold(a) for a in back.items[0].aliases])

    def test_remove_and_move(self) -> None:
        settings = EnvironmentSettings()
        self.assertEqual([e.name for e in remove(settings, "staging").items], ["Production", "Development"])
        self.assertEqual([e.name for e in move(settings, "Development", -1).items],
                         ["Production", "Development", "Staging"])
        self.assertEqual([e.name for e in move(settings, "Production", -5).items],
                         ["Production", "Staging", "Development"])
        self.assertEqual(settings.items, list(DEFAULT_ENVIRONMENTS))  # the original is never changed


if __name__ == "__main__":
    unittest.main()


class FilterTests(unittest.TestCase):
    """``environment:`` resolves both sides through the registry; quoted values; other keys unchanged."""

    def test_parse_quotes(self) -> None:
        from ophion.gtkui.controllers.tree_controller import parse_filter

        self.assertEqual(parse_filter('environment:"Disaster Recovery" AND tag:web'),
                         ([("environment", "disaster recovery"), ("tag", "web")], ""))
        self.assertEqual(parse_filter('environment:"R AND D"'), ([("environment", "r and d")], ""))
        self.assertEqual(parse_filter("environment:Disaster Recovery"), ([("environment", "disaster recovery")], ""))
        self.assertEqual(parse_filter("tag:Prod AND owner:alice"), ([("tag", "prod"), ("owner", "alice")], ""))

    def test_names_and_aliases(self) -> None:
        from ophion.config import HostEntry
        from ophion.gtkui.controllers.tree_controller import filter_host, filter_host_resolved

        registry = EnvironmentRegistry()

        def key(value):
            env = registry.resolve(value)
            return env.name.casefold() if env else ""

        stored_alias = HostEntry("a", metadata={"environment": "prod"})
        stored_name = HostEntry("b", metadata={"environment": "Production"})
        unlisted = HostEntry("c", metadata={"environment": "Lab"})
        none = HostEntry("d")
        for host in (stored_alias, stored_name):
            for query in ("prod", "production", "live"):
                with self.subTest(host=host.alias, query=query):
                    self.assertTrue(filter_host_resolved(host, [("environment", query)], environment=key))
        self.assertFalse(filter_host_resolved(stored_alias, [("environment", "staging")], environment=key))
        self.assertTrue(filter_host_resolved(unlisted, [("environment", "lab")], environment=key))
        self.assertFalse(filter_host_resolved(unlisted, [("environment", "prod")], environment=key))
        self.assertFalse(filter_host_resolved(none, [("environment", "lab")], environment=key))
        # without a registry: exact lower-case equality, as before
        self.assertFalse(filter_host(stored_alias, [("environment", "production")]))
        self.assertTrue(filter_host(stored_alias, [("environment", "prod")]))


class FilterRecoveryTests(unittest.TestCase):
    def test_legacy_wrapper_keeps_signature_and_delegates(self) -> None:
        import inspect
        from unittest import mock

        from ophion.config import HostEntry
        from ophion.gtkui.controllers import tree, tree_controller

        wrapper = tree_controller.filter_host
        self.assertIs(tree.filter_host, wrapper)
        self.assertEqual(list(inspect.signature(wrapper).parameters), ["host", "terms", "favorite"])
        self.assertIsNone(inspect.signature(wrapper).parameters["favorite"].default)
        host = HostEntry("legacy", metadata={"environment": "prod"})
        with mock.patch.object(tree_controller, "filter_host_resolved", wraps=tree_controller.filter_host_resolved) as spy:
            self.assertTrue(wrapper(host, [("environment", "prod")]))
            spy.assert_called_once_with(host, [("environment", "prod")], None)
        self.assertFalse(wrapper(host, [("environment", "production")]))

    def test_resolved_queries_compose_without_changing_other_keys(self) -> None:
        from ophion.config import HostEntry
        from ophion.gtkui.controllers.tree_controller import filter_host_resolved, parse_filter

        registry = EnvironmentRegistry(EnvironmentSettings(items=[Environment("R AND D", aliases=("research",))]))

        def key(value):
            env = registry.resolve(value)
            return fold(env.name) if env else ""

        host = HostEntry("lab", {"hostname": "lab.invalid", "tags": "web,lab", "user": "alice"},
                         metadata={"environment": "research", "owner": "team", "service": "api"})
        cases = [
            ('environment:"R AND D" AND tag:web AND user:alice', True),
            ('environment:"R AND D" AND owner:team AND service:api AND protocol:ssh', True),
            ('environment:research AND hostname:lab.invalid AND is:favorite', True),
            ('environment:research AND tags:database', False),
            ('environment:missing', False),
        ]
        for query, expected in cases:
            with self.subTest(query=query):
                terms, error = parse_filter(query)
                self.assertFalse(error)
                self.assertEqual(filter_host_resolved(host, terms, lambda h: h is host, key), expected)
        self.assertFalse(filter_host_resolved(host, [("is", "favorite")], lambda _h: False, key))
        for invalid in ("environment", "environment:", 'environment:""', ":prod", 'environment:"R AND D'):
            with self.subTest(invalid=invalid):
                terms, error = parse_filter(invalid)
                self.assertIsNone(terms)
                self.assertTrue(error)
        self.assertEqual(parse_filter("  "), ([], ""))
        for value in ("", None):
            empty = HostEntry("empty", metadata={"environment": value})
            self.assertFalse(filter_host_resolved(empty, [("environment", "research")], environment=key))
        unknown = HostEntry("unknown", metadata={"environment": "Unlisted"})
        self.assertTrue(filter_host_resolved(unknown, [("environment", "unlisted")], environment=key))
        self.assertFalse(filter_host_resolved(unknown, [("environment", "other")], environment=key))
