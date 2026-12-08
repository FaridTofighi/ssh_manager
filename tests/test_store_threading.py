"""Store thread-safety (step 1.3): readers on other threads never see a transaction that has not committed.

``InventoryStore`` shares one SQLite connection between threads (``check_same_thread=False``); the export runs in
a worker thread while the main thread can write. A writer thread runs multi-statement transactions — a group plus
``HOSTS`` hosts, created in one ``transaction()`` — whose intermediate state breaks an invariant (a ``batch-*``
group with fewer than ``HOSTS`` hosts, or such a group not yet committed). Reader threads use the public API
meanwhile. Any torn or uncommitted read, an error ("cannot start a transaction within a transaction", …) or a
lost write fails the test.
"""

import random
import tempfile
import threading
import time
import unittest
from pathlib import Path

from ophion.inventory.store import InventoryStore, NewHost

ITERATIONS = 500
HOSTS = 5
READERS = 3


class StoreThreadingTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="ophion-store-threads-")
        self.addCleanup(tmp.cleanup)
        self.store = InventoryStore(Path(tmp.name) / "inventory.db")
        self.addCleanup(self.store.close)
        self.problems = []
        self.lock = threading.Lock()

    def problem(self, text: str) -> None:
        with self.lock:
            if len(self.problems) < 20:
                self.problems.append(text)

    def writer(self, name: str, iterations: int, rng: random.Random) -> None:
        try:
            for index in range(iterations):
                with self.store.transaction():
                    group = self.store.create_group(None, f"batch-{name}-{index}")
                    for number in range(HOSTS):
                        self.store.add_host(NewHost(group.id, f"h{number}", f"10.0.{index % 250}.{number}", None, ""))
                        if rng.random() < 0.3:
                            time.sleep(rng.random() / 5000)
        except Exception as exc:  # any error of the writer is a finding
            self.problem(f"writer {name}: {type(exc).__name__}: {exc}")

    def reader(self, stop: threading.Event, rng: random.Random, reads: list) -> None:
        while not stop.is_set():
            try:
                groups = {g.id: g.name for g in self.store.list_groups()}
                counts = {}
                for host in self.store.list_hosts():
                    counts[host.group_id] = counts.get(host.group_id, 0) + 1
                for group_id, name in groups.items():
                    if name.startswith("batch-") and counts.get(group_id, 0) != HOSTS:
                        self.problem(f"torn read: {name} has {counts.get(group_id, 0)} of {HOSTS} hosts")
                reads[0] += 1
            except Exception as exc:
                self.problem(f"reader: {type(exc).__name__}: {exc}")
            if rng.random() < 0.5:
                time.sleep(rng.random() / 5000)

    def run_threads(self, writers: int) -> None:
        stop = threading.Event()
        reads = [0]
        seed = random.randrange(1 << 30)
        readers = [threading.Thread(target=self.reader, args=(stop, random.Random(seed + i), reads), daemon=True)
                   for i in range(READERS)]
        workers = [threading.Thread(target=self.writer, args=(str(i), ITERATIONS // writers,
                                                              random.Random(seed + 100 + i)), daemon=True)
                   for i in range(writers)]
        for thread in readers + workers:
            thread.start()
        for thread in workers:
            thread.join(120)
        stop.set()
        for thread in readers:
            thread.join(30)
        self.assertGreater(reads[0], 0)
        committed = [g for g in self.store.list_groups() if g.name.startswith("batch-")]
        if len(committed) != (ITERATIONS // writers) * writers:
            self.problem(f"lost writes: {len(committed)} of {(ITERATIONS // writers) * writers} batches committed")
        self.assertEqual(self.problems, [], f"seed {seed}: " + "\n".join(self.problems))

    def test_readers_never_see_an_open_transaction(self) -> None:
        self.run_threads(writers=1)

    def test_two_writer_threads(self) -> None:
        self.run_threads(writers=2)


class StoreLockTests(unittest.TestCase):
    """Deterministic: another thread waits for an open transaction; the owning thread may nest freely."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="ophion-store-lock-")
        self.addCleanup(tmp.cleanup)
        self.store = InventoryStore(Path(tmp.name) / "inventory.db")
        self.addCleanup(self.store.close)

    def test_a_reader_waits_until_the_transaction_commits(self) -> None:
        inside, release, seen = threading.Event(), threading.Event(), []

        def writer() -> None:
            with self.store.transaction():
                group = self.store.create_group(None, "batch")
                self.store.add_host(NewHost(group.id, "h0", "10.0.0.1", None, ""))
                inside.set()
                release.wait(10)
                self.store.add_host(NewHost(group.id, "h1", "10.0.0.2", None, ""))

        def reader() -> None:
            seen.append(sorted(h.alias for h in self.store.list_hosts()))

        first = threading.Thread(target=writer, daemon=True)
        first.start()
        self.assertTrue(inside.wait(10))
        second = threading.Thread(target=reader, daemon=True)
        second.start()
        second.join(0.3)
        self.assertTrue(second.is_alive())  # blocked while the transaction is open
        self.assertEqual(seen, [])
        release.set()
        first.join(10)
        second.join(10)
        self.assertEqual(seen, [["h0", "h1"]])  # the committed state, never the half-written one

    def test_the_owning_thread_nests_without_deadlock(self) -> None:
        done = []

        def nested() -> None:
            with self.store.transaction():
                group = self.store.create_group(None, "outer")
                with self.store.transaction():
                    self.store.create_group(group.id, "inner")
                    self.store.add_host(NewHost(group.id, "h", "10.0.0.1", None, ""))
                self.assertEqual(self.store.count_hosts(group.id), 1)
                self.store.set_meta("k", "v")
            done.append(self.store.get_meta("k"))

        thread = threading.Thread(target=nested, daemon=True)
        thread.start()
        thread.join(10)
        self.assertFalse(thread.is_alive(), "deadlock")
        self.assertEqual(done, ["v"])
        self.assertEqual(sorted(g.name for g in self.store.list_groups()), ["inner", "outer"])

    def test_a_failed_transaction_releases_the_lock(self) -> None:
        with self.assertRaises(RuntimeError):
            with self.store.transaction():
                self.store.create_group(None, "rolled-back")
                raise RuntimeError("boom")
        result = []
        thread = threading.Thread(target=lambda: result.append(len(self.store.list_groups())), daemon=True)
        thread.start()
        thread.join(10)
        self.assertEqual(result, [0])


if __name__ == "__main__":
    unittest.main()
