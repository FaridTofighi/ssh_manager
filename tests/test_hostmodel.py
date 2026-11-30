"""``ophion/hostmodel.py`` (phase 5.1): the typed views equal the existing accessors over a corpus of hosts.

The corpus is the hosts of ``tests/refactor/fixtures/rich.ophion`` plus generated hosts (seeded), with option keys
in every case, empty and blank values, invalid ports, every protocol and ``metadata["transfer"]`` values that are
valid, invalid, unknown or not a dict. For each host the views are compared with ``HostEntry.option``,
``host_utils.host_connection_params``, ``details_presenter.host_tags`` and ``TransferSettings.for_host``.
"""

import dataclasses
import random
import unittest
from pathlib import Path

from ophion.config import HostEntry
from ophion.host_utils import host_connection_params
from ophion.hostmodel import HostFacts, SshSettings, TransferSettings
from ophion.inventory.manager import entry_options
from ophion.transfer.settings import TransferSettings as ExistingTransferSettings

FIXTURE = Path(__file__).parent / "refactor" / "fixtures" / "rich.ophion"
KEYS = {"hostname": ["HostName", "hostname", "HOSTNAME", "Host", "host"], "port": ["Port", "port", "PORT"],
        "user": ["User", "user"], "identityfile": ["IdentityFile", "identityfile"], "proxyjump": ["ProxyJump"],
        "proxycommand": ["ProxyCommand", "proxycommand"], "tags": ["Tags", "tags", "TAGS"]}
VALUES = ["", "   ", "x", " web.internal ", "22", " 2222 ", "0", "70000", "abc", "a, b, ,c", None, "10.0.0.1"]
TRANSFER = [None, "", "junk", 7, {}, {"v": 1, "passive": False, "encoding": "latin-1"},
            {"passive": "no", "timeout_read": "slow"}, {"encoding": "bogus", "max_connections": 99},
            {"unknown_key": [1, 2], "ascii_extensions": ["txt", "log"]}, {"tls_mode": "implicit", "anonymous": True}]
PROTOCOLS = ["ssh", "sftp", "ftp", "ftps", "rdp", "", "unknown"]


def corpus():
    from ophion.importers.native import read_native

    hosts = []
    for item in read_native(FIXTURE.read_bytes()).hosts():
        options = entry_options(item.hostname or "", item.port, item.user or "", dict(item.options or {}))
        hosts.append(HostEntry(alias=item.alias, options=options, metadata=dict(item.metadata or {}),
                               protocol=item.protocol or "ssh", parent_group="p", child_group="c", id="fixture"))
    rng = random.Random(20261130)
    for index in range(600):
        options = {}
        for _key, spellings in KEYS.items():
            for spelling in rng.sample(spellings, k=rng.randint(0, min(2, len(spellings)))):
                options[spelling] = rng.choice(VALUES)
        metadata = {}
        if rng.random() < 0.7:
            metadata["transfer"] = rng.choice(TRANSFER)
        for key in ("environment", "notes"):
            if rng.random() < 0.5:
                metadata[key] = rng.choice(["", "prod", None, 0, "line\nbreak"])
        hosts.append(HostEntry(alias=f"h{index}", options=options, metadata=metadata,
                               protocol=rng.choice(PROTOCOLS), parent_group="g", child_group=rng.choice(["", "c"]),
                               id=rng.choice(["", f"id{index}"])))
    return hosts


class HostModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.hosts = corpus()

    def test_the_corpus(self) -> None:
        self.assertGreater(len(self.hosts), 600)
        self.assertTrue(any(h.metadata.get("transfer") for h in self.hosts[:9]))  # the fixture's hosts

    def test_ssh_settings_equal_the_existing_accessors(self) -> None:
        for host in self.hosts:
            with self.subTest(alias=host.alias):
                view = SshSettings.from_entry(host)
                self.assertEqual((view.hostname, view.port, view.user, view.identity_file, view.proxy_jump,
                                  view.proxy_command),
                                 (host.option("hostname", "host"), host.option("port"), host.option("user"),
                                  host.option("identityfile"), host.option("proxyjump"), host.option("proxycommand")))
                target, port, _user = host_connection_params(host, default_user="someone")
                self.assertEqual((view.target, view.port_number), (target, port))

    def test_host_facts_equal_the_existing_accessors(self) -> None:
        from ophion.gtkui.controllers.details_presenter import host_tags

        for host in self.hosts:
            with self.subTest(alias=host.alias):
                facts = HostFacts.from_entry(host)
                self.assertEqual(list(facts.tags), host_tags(host))
                self.assertEqual(facts.title, host.display_title())
                self.assertEqual((facts.alias, facts.id, facts.parent_group, facts.child_group),
                                 (host.alias, host.id, host.parent_group, host.child_group))
                # what the details panel shows for them (details_presenter.host_detail)
                self.assertEqual(facts.environment, str(host.metadata.get("environment", "") or ""))
                self.assertEqual(facts.notes, str(host.metadata.get("notes", "") or ""))

    def test_transfer_settings_equal_the_existing_parser(self) -> None:
        for host in self.hosts:
            with self.subTest(alias=host.alias):
                existing, warnings = ExistingTransferSettings.for_host(host)
                view = TransferSettings.from_entry(host)
                got = {f.name: getattr(view, f.name) for f in dataclasses.fields(view) if f.name != "warnings"}
                got["ascii_extensions"] = list(got["ascii_extensions"])
                got["extra"] = dict(got["extra"])
                self.assertEqual(got, dataclasses.asdict(existing))
                self.assertEqual(list(view.warnings), warnings)

    def test_read_only(self) -> None:
        host = self.hosts[0]
        for view in (SshSettings.from_entry(host), HostFacts.from_entry(host), TransferSettings.from_entry(host)):
            with self.subTest(view=type(view).__name__), self.assertRaises(dataclasses.FrozenInstanceError):
                view.alias = "x" if hasattr(view, "alias") else None  # type: ignore[misc]
                view.passive = False  # type: ignore[misc]
        with self.assertRaises(TypeError):
            TransferSettings.from_entry(host).extra["new"] = 1  # type: ignore[index]

    def test_no_existing_code_uses_them_yet(self) -> None:
        """Phase 5 introduces the views and Result only; migrating call sites needs the owner's approval."""

        root = Path(__file__).resolve().parents[1] / "ophion"
        users = sorted(str(p.relative_to(root)) for p in root.rglob("*.py")
                       if p.name not in ("hostmodel.py", "results.py")
                       and any(word in p.read_text(encoding="utf-8") for word in ("hostmodel", "ophion.results",
                                                                                  "from .results", "from ..results")))
        self.assertEqual(users, [])


if __name__ == "__main__":
    unittest.main()
