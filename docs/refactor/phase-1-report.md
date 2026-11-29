# Phase 1 report — data contracts and store safety (R15)

Branch `refactor/architecture`, from `refactor-phase-0-done` (3117fb2) to `refactor-phase-1-done`.

**Prerequisites.** The branch existed, the tree was clean and the tag was present. The prerequisite gate on 3117fb2
was started and then stopped: it overlapped with the first Phase 1 gate, and I had created files while it was
running, so its result would not have been clean. The first clean gate, on 96cd10f (1.1a, which only adds
modules), passed with the same 1778 tests as the end of Phase 0. Phase 0's end gate on 9ff777d had already
passed in full.

## Commits

| Commit | Subject | Gate | Suite (passed / skipped / failed) |
|---|---|---|---|
| 96cd10f | refactor(1.1a): InventoryBackend / StoreBackedInventory protocols | ok | 1778 / 1 / 0 |
| 9de657b | refactor(1.1b): inventory backend contract tests | ok | 1809 / 1 / 0 (+31) |
| dc68ba2 | refactor(1.2a): UiState id-keyed colour maps (additive) | **FAILED** (step 4 and one test: the class-size ratchet) | 1813 / 1 / **1** |
| ee34ba4 | Revert "refactor(1.2a): …" | (revert, R13) | — |
| a303974 | refactor(1.2a.1): class-growth allowlist for the size ratchet | ok | 1809 / 1 / 0 |
| 057eebe | refactor(1.2a): UiState id-keyed colour maps (additive, retry) | ok (snapshots ok) | 1814 / 1 / 0 (+5) |
| e822f7e | refactor(1.2b): tree colours by stable id, dual-write | ok (snapshots ok) | 1829 / 1 / 0 (+15) |
| 63ba6c0 | refactor(1.3): store thread-safety, proven then fixed | `--phase-end`: **FAILED** (step 10 only: benchmarks); all other steps ok | 1834 / 1 / 0 (+5) |
| e3a6d04 | refactor(1.3a): benchmarks compare medians of 7 alternating rounds | `--phase-end`: ok (all steps; benchmarks ok) | 1834 / 1 / 0 |
| (this commit) | refactor(1.4): phase 1 report | `--quick` (docs only) | — |

The floor is 1743 (1747 − 4 legacy tests removed in Phase 0). The suite only grew.

The revert commit carries git's default message, without the `refactor(…)` prefix or the attribution lines.
Amending is not allowed (R13), so it was left as is.

## Steps

### 1.1 `InventoryBackend` Protocol

* **Derivation.** `tools/backend_usage.py` is new. It derives the contract mechanically from the AST of
  `ophion/gtkui/**`, `gtk_app.py` and `gtk_terminal.py`: every member used on the inventory manager, whether it
  is used directly or only through `getattr` / `hasattr`, and whether `StoreConfigManager` and `ConfigManager`
  have it. The resulting table and its semantic notes are in `docs/refactor/backend-contract.md`.
* **Not counted.** A `TunnelManager` and a `Gtk.Button` called `manager` are excluded; they are not the
  inventory manager.
* **The Protocols.** `ophion/inventory/backend.py` is checked by mypy strict.
  * `InventoryBackend` has exactly the shared members.
  * `StoreBackedInventory(InventoryBackend)` has the store's extra members.
  * `has_store()` is a helper for new code.
  * No call site changed. The 11 existing `getattr(manager, "store", None)` sites are a follow-up (listed below).
* **Contract tests.** `tests/test_inventory_backend_contract.py` runs one behavioural suite on both backends,
  in temporary inventories. It covers creating, renaming, duplicating, deleting and moving groups; adding,
  updating, deleting and moving hosts; name validation; read-only mode; and a check that the shared signatures
  equal the Protocol's.
  * `StoreOnlyTests` cover `child_host_count`, `add_hosts_bulk`, ids, `transaction` and the duplicate map.
  * Mutation check: flipping each backend's traits makes the trait-dependent assertions fail (4 of 4).
* **Differences.** `docs/refactor/backend-differences.md` lists where the backends differ. These are recorded,
  not changed (R3): messages, case folding, display names, container entries in `tree`, read-only mode and the
  store-only members.

### 1.2 Colours by stable id (additive, dual-write)

* **`UiState`** (1.2a).
  * Two new fields, `group_colors_by_id` and `host_colors_by_id`: `{inventory scope: {id: colour}}`.
  * They are read tolerantly and written only when not empty, so a file without them round-trips byte for byte.
    The persistence golden is unchanged.
  * Before the first save that writes them, `save_ui_state` copies the file once to
    `.ui_state.json.pre-id-colors.bak` (0600, never overwritten).
* **`ColorController`** (1.2b). The id logic lives in a small helper, `_IdColors`, so the controller grows by
  only 19 lines.
  * Setting or clearing a colour writes both keys.
  * An item's colour is looked up by id first, then by path.
  * Renames and moves need no id remap; path keys are remapped exactly as before.
  * A delete drops the id keys of items that are gone, by pruning against the current tree.
  * Activating an inventory backfills id keys for path-keyed colours. This is idempotent, and existing id keys
    are kept.
  * Imported colours go through `apply_imported`, which writes both the path and the id key.
  * Folder inventories have no ids and behave exactly as before.
  * Export and import formats are unchanged: `exporters/native.py` and `importers/native.py` were not touched,
    and the export golden still passes.
* **Tests.**
  * `tests/test_ui_state_id_colors.py` (5): round trip, tolerant read, unchanged output without id colours, and
    the backup rules.
  * `tests/test_color_ids.py` (15): set, rename, move, delete, duplicate and clear on both backends; dual-write;
    a rename the path keys missed; id-first precedence; idempotent backfill; the rollback round trip; imported
    colours; per-inventory scoping; a folder inventory with no id maps.
  * Mutation checks: disabling id-first lookup, the host dual-write, the backfill, or the prune-and-save on a
    host delete each makes a test fail. The last needed a new test, added before the commit.
* **Rollback (R9).** The cross-version harness now writes the id maps with the new build. The pre-refactor build
  reads that file with its path-keyed colours intact: the old build reading new data gives the same result as
  the old build reading its own data.

### 1.3 Store thread-safety, proven then fixed

* **Step A.** `tests/test_store_threading.py` uses 500 iterations, randomised sleeps, 3 reader threads, and one or
  two writer threads. On the unchanged store it failed in the first iteration in both variants: readers saw
  uncommitted transactions ("torn read: batch-0-0 has 1 of 5 hosts"), and two writers got
  `sqlite3.InterfaceError: bad parameter or other API misuse`. This is found-bugs #4.
* **Step B.**
  * Each `InventoryStore` has its own `threading.RLock`.
  * Every public method takes the lock, through the `_serialized` class decorator, which sits outside the class.
  * `transaction()` holds the lock until commit or rollback, around the unchanged body (now `_transaction`).
  * The lock is re-entrant for the owning thread.
  * The store itself calls no GTK code and no user callback. The code inside a caller's `with transaction():`
    runs under the lock, as it must. The import's progress callback only queues `GLib.idle_add`, so the worker
    never waits on the main thread while it holds the lock.
* **Deterministic tests.** A reader on another thread waits until the transaction commits. The owning thread
  nests transactions and calls without deadlock. A failed transaction releases the lock. With the lock removed,
  three of the five threading tests fail.
* **Where the threads are.**
  * The spec names the export, but the export builds its document on the main thread; only encrypting and
    writing the file happen in its worker.
  * The real cross-thread users are the import commits: `commit_native`, and the MobaXterm `commit` in its worker
    thread. Meanwhile the main thread polls `data_version()` every 2 s and may read.
  * With the lock, that poll waits for an import's commit instead of reading half of it. An import commits in
    milliseconds up to about a second.
* **Benchmark.** See below.

## Metrics (baseline `tests/refactor/metrics_baseline.json` vs `refactor-phase-1-done`)

| Metric | Baseline | Now |
|---|---|---|
| modules (`ophion/`) | 238 | 238 (−3 legacy UI modules in Phase 0; +2 neutral modules; +1 `inventory/backend.py`) |
| LOC (`ophion/`) | 68 904 | 67 021 |
| core → GTK imports, module level / any level | 11 / 15 | 5 / 9 |
| runtime SCCs / module-level SCCs | 4 / 0 | 4 / 0 |
| `except Exception` / followed by `pass` | 204 / 55 | 196 / 52 |
| thread modules / Thread+idle_add+timeout_add uses | 24 / 158 | 24 / 158 |
| `win._…` reads in controllers | 361 | 361 |
| `getattr(manager, "store")` | 10 | 11 (the new `has_store()` helper itself; no call site added) |
| `InventoryStore` lines | 542 | 549 (allowlisted) |
| `ColorController` lines | 213 | 232 (allowlisted) |
| `UiState` lines | 109 | 120 (allowlisted) |
| `TerminalTab` / `TerminalNotebook` / `SSHManagerWindow` lines | 2123 / 1187 / 727 | unchanged |

**Class-growth allowlist** (`tests/refactor/class_growth_allowlist.txt`, owner's decision). There are three
entries, each pinned to its exact size and given a reason. Every other class keeps the strict ratchet.

## Benchmarks (R10)

**First phase-end gate (63ba6c0, 3 rounds): FAILED.** It flagged move host (there and back) at 520.5 → 633.1 ms
(+21.6 %) and startup (new window) at 341.3 → 379.5 ms (+11.2 %). I investigated without changing code or rerunning
until green:

* **1.3 against 1.2b** (`--tag e822f7e`): within limits. Move host was +3 %, and a new window +7.7 %.
* **The same tree against `pre-refactor`** (3 rounds): move host −2 % and a new window −4 %, but now
  `manager.refresh` was flagged (+15 %). The flagged metric changed between runs on the same code.
* **Direct measurements** (minimum of 60 or 30 repetitions on a 4,000-host store, each build in its own process,
  3 alternating rounds): `manager.refresh` was 33.7–36.4 ms in all three builds (`pre-refactor`, 1.2b, 1.3).
  A real `move_hosts` there and back was 75–84 ms in all three. Neither differs beyond the spread between runs.
* **The GUI benchmark uses no colours,** so the new colour-id code never runs in it.

Following the owner's decision, 1.3a raised the benchmark to 7 alternating rounds, with the rule unchanged
(median, +10 % **and** +5 ms). The phase-end gate was then run once: **ok**.

**The numbers** (`pre-refactor` → `refactor-phase-1-done`, median of 7 alternating rounds, recorded right after
that gate):

| Operation | pre-refactor ms | now ms |
|---|---|---|
| startup (main window, 1,200 hosts, best of 5) | 105.4 | 105.6 |
| startup (new window) | 315.4 | 315.1 |
| search typing (5 keystrokes) | 708.7 | 715.0 |
| move host (there and back) | 499.0 | 504.0 |
| add host → rebuild → select | 319.1 | 310.1 |
| tree.rebuild() / (refresh=True) | 137.1 / 185.0 | 141.5 / 188.7 |
| manager.refresh | 44.2 | 44.1 |
| Preferences dialog | 144.8 | 141.6 |
| edit RDP / SSH host dialog | 86.3 / 29.9 | 86.2 / 29.8 |
| tunnel_hosts | 5.3 | 5.5 |

Every metric is within ±3.3 %.

## Snapshots (R11)

The UI snapshots were within tolerance in every gate that rendered them: 1.2a (both attempts), 1.2b, 1.3 and the
phase end.

## Test edits (R4)

See `docs/refactor/test-edits.md`. `tests/test_architecture_boundaries.py` changed so that its class-size ratchet
also reads the class-growth allowlist, and it gained four non-vacuity cases. This was the owner's decision after
1.2a failed the ratchet. No other existing test was edited.

New test files:

* `tests/test_inventory_backend_contract.py` (31);
* `tests/test_ui_state_id_colors.py` (5);
* `tests/test_color_ids.py` (15);
* `tests/test_store_threading.py` (5).

## Found bugs (R3)

See `docs/refactor/found-bugs.md`.

* **#3:** a read-only single-file folder inventory still accepts `add_host` and `delete_host` at the manager
  level. The UI's guard stops these actions first. Not fixed.
* **#4:** the store was not thread-safe. This is fixed in 1.3, as the phase directs.
* **#5:** `commit_native` and the MobaXterm `commit` call `manager.refresh()` from their worker threads, which
  replaces `manager.tree` off the main thread. Not fixed; a candidate for Phase 2 (background tasks).

## Deviations

1. **Protocol membership.** The spec lists `read_only_reason`, `child_host_count` and `add_hosts_bulk` in the
   shared `InventoryBackend`, but also asks for "exactly the shared set". `ConfigManager` has none of the three,
   and the UI probes `child_host_count` with `getattr`, so adding them to the folder backend would change
   behaviour. They are in `StoreBackedInventory`.
2. **Colour id maps are per inventory scope.** The maps are `{scope: {id: colour}}` rather than flat
   `{id: colour}`. Colours have been per inventory since the earlier per-inventory change, and two copies of one
   database (a restored backup, or `--inventory copy.db`) share their ids; flat maps would leak colours between
   them.
3. **The class-size ratchet blocked 1.2.** 1.2a failed the ratchet and was reverted (R13). Following the owner's
   decision, the ratchet gained a justified per-class allowlist (1.2a.1), and the retry passed. `ColorController`
   and `InventoryStore` have entries for the same reason.
4. **The threading test was committed with the fix.** On the unchanged store the test fails, so committing it
   alone would have failed the gate. The failure before the fix is recorded in the 1.3 commit message, in
   found-bugs #4 and above.
5. **Benchmark methodology.** The first phase-end gate failed only its benchmark step. Following the owner's
   decision, the benchmark now compares medians of 7 alternating rounds instead of 3, with the rule unchanged
   (1.3a). The evidence is in the Benchmarks section.
6. **The prerequisite gate was replaced.** See the top of this report.

## Follow-ups (decisions for the owner)

* The existing `getattr(manager, "store", None)` sites could use `has_store()`:
  * `gtk_app.py:744`
  * `gtkui/controllers/inventory.py:52`
  * `native_transfer.py:93, 104, 230`
  * `store_actions.py:56`
  * `host_actions.py:116`
  * `mobaxterm_import.py:37`
  * `app_dialogs.py:85`
  * `importers/mobaxterm.py:617`
* found-bugs #3 and #5.
* Carried over from Phase 0: `ophion/launcher.py`, and the stale comment in `inventory/manager.py:75`.
