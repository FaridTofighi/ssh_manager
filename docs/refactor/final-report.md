# The Ophion architecture refactor — final report

The whole refactor ran on branch `refactor/architecture`, from `pre-refactor` (83b820e) to
`refactor-phase-5-done`. It was strictly behaviour-preserving (rules R1–R15). Every commit was checked by
`tools/refactor_gate.sh`:
* compileall, patch targets, the API surface and the architecture ratchets;
* the full suite on a private X server;
* the security invariants and the cross-version persistence harness;
* smoke tests and the UI snapshots;
* at each phase end, the benchmarks against the `pre-refactor` build.

Each phase has its own detailed report (`phase-N-report.md`). This one summarises them and lists what is left for
the owner.

## Outcome

| | `pre-refactor` | Now |
|---|---|---|
| Suite | 1747 passed, 1 skipped (1748 collected) | **1901 passed, 1 skipped** (+158; −4 legacy UI tests, R4 (a)) |
| `TerminalTab` / `TerminalNotebook` | 2123 / 1187 lines | **1000 / 625** (code in 11 components, `gtkui/terminal/`) |
| `gtk_terminal.py` | 3612 lines | **1951** (now `ophion/gtkui/gtk_terminal.py`) |
| Core modules importing GTK at module level | 11 | **0** (the allowlist is empty) |
| … at any level (lazy) | 15 | 4 (`gtk_main`, `config_viewer`, `rdp.engines`, `legacy_paths`) |
| Runtime import cycles / module-level cycles | 4 / 0 | 3 / 0 |
| Controllers' reads of `win._…` | 361 | **70** |
| `except Exception` followed by only `pass` | 55 | 37 (15 now leave a debug trace; 3 went with the legacy UI) |
| Silent `except Exception: pass` (no log, no comment) | 46 (at the start of Phase 2) | 31, ratcheted |
| Modules starting threads / Thread+idle+timeout uses | 24 / 158 | 18 / 138 |
| Modules / LOC (`ophion/`) | 238 / 68 904 | 256 / 68 852 |
| `SSHManagerWindow`, `RdpSessionTab`, `FileBrowserTab` | 727, 1286, 942 | unchanged (not in scope; see follow-ups) |

**Benchmarks:** `pre-refactor` → `refactor-phase-5-done`, median of 7 alternating rounds, recorded after the
final phase-end gate. Every metric is within ±3 %.

| Operation | pre-refactor ms | now ms |
|---|---|---|
| startup (main window, 1,200 hosts, best of 5) | 104.0 | 104.2 |
| startup (new window) | 307.6 | 315.0 |
| search typing (5 keystrokes) | 698.6 | 710.0 |
| move host (there and back) | 481.5 | 490.2 |
| add host → rebuild → select | 303.4 | 309.7 |
| tree.rebuild() / (refresh=True) | 136.3 / 180.3 | 136.8 / 181.3 |
| manager.refresh | 42.7 | 42.8 |
| Preferences dialog | 140.4 | 141.8 |

**UI snapshots** (118 images) were within tolerance at every gate that rendered them. **The cross-version
harness** (pre-refactor data loads in the new build and the other way round) passed at every gate.

## Per phase

| Phase | Tag | Commits | Suite at the end | What it did | Detail |
|---|---|---|---|---|---|
| −1 safety net | `refactor-phase-m1-done` | 3 | 1775 | Tools (gate, metrics, API surface, cross-version, smoke, snapshots, benchmarks, coverage), characterization tests, goldens | `baseline.md` |
| 0 cleanup | `refactor-phase-0-done` | 9 (1 revert) | 1778 | The Textual UI removed; neutral `i18n` and `validation`; boundary ratchet; `pyproject.toml`; optional CI | `phase-0-report.md` |
| 1 contracts | `refactor-phase-1-done` | 10 (1 revert) | 1834 | `InventoryBackend` Protocols and a contract suite on both backends; colours by stable id (dual-write); the store made thread-safe (the bug was reproduced first) | `phase-1-report.md` |
| 2 background tasks | `refactor-phase-2-done` | 16 | 1871 | `TaskRunner`; 12 thread sites migrated after characterization; 15 swallowed exceptions leave a debug trace, with a ratchet | `phase-2-report.md` |
| 3 terminal split | `refactor-phase-3-done` | 55 (3 reverts) | 1886 | 174 methods moved verbatim into 11 components with one-line delegators; every patched target mutation-checked | `phase-3-report.md` |
| 4 controllers & relocation | `refactor-phase-4-done` | 42 (3 reverts) | 1892 | `ControllerBase` with call-time forwarders in 20 controllers; one cycle broken; five GUI modules moved into `gtkui/` behind alias shims; `docs/architecture.md` | `phase-4-report.md` |
| 5 typed views | `refactor-phase-5-done` | 4 | 1901 | `hostmodel.py` (read-only views, equal to the accessors over a corpus) and `Result`; design note for a typed model | `phase-5-report.md` |

## Test edits (R4), all listed in `test-edits.md`

* **(a), 0.1:** `tests/test_ui_helpers.py` deleted (4 tests of the deleted Textual UI).
* **(b), mechanical path updates where a file moved:**
  * `tests/rename_allowlist.txt`, twice (0.2 `i18n.py`; 4.3.6r `gtk_app.py`);
  * `tests/test_local_terminal.py` reads the moved `gtk_terminal.py` (4.3.5).
* **Owner's decisions:**
  * 1.2a.1: the class-size ratchet in `test_architecture_boundaries.py` reads a justified per-class allowlist.
  * 3.7j.0: `test_local_terminal`'s source scan also reads the moved notebook code. It had silently dropped from
    45 to 36 names as code moved; now it checks the same 45 again.
* **No test was weakened, skipped or loosened.** Every other change added tests.

## Found bugs (R3), all in `found-bugs.md`

1. A test patch with `create=True` that intercepts nothing (`test_base_dir_regression`). Not fixed.
2. An outer `SSHPASS` in the app's environment wins over the session's password (the child sees the first
   entry). Not fixed.
3. A read-only single-file folder inventory still accepts `add_host` / `delete_host` at the manager level (the
   UI guards it). Not fixed.
4. The store was not thread-safe. **Fixed in 1.3**, as the phase directed, after a test reproduced it.
5. The import workers call `manager.refresh()` off the main thread. Not fixed.
6. A key-generation error is overwritten at once, so the user never sees it. Not fixed.

## Gate failures and flakes (R13)

Nine gate runs failed. Eight commits were reverted and retried once with a smaller step, or unchanged when it
could not be smaller: 0.3, 1.2a, 3.5j, 3.7a, 3.7j, 4.1g, 4.2 and 4.3.6. Every retry passed, so no phase hit the
stop condition. The ninth was Phase 1's first end gate, which failed only its benchmark step: by the owner's
decision the benchmark moved to 7 rounds, and the rerun passed.

**Real problems found by the gate:**
* 0.3: a function-level relative import in a moved module.
* 1.2a: the class-size ratchet.
* 3.7j: a source-scanning test.
* 4.3.6: the rename-guard path.

**Flakes:** four tests failed once in a full suite, passed alone, and are recorded in `baseline.md`:
* 3.5j: unnamed. The gate has named failing tests since then.
* 3.7a: a pane-click test.
* 4.1g: a favorites timing test.
* 4.2: the dialog sweep.

All the Phase 3–4 flakes happened while the machine was running other heavy programs.

## Deviations (all phases; details in each report)

* **0:** the boundary allowlist started with 5 modules, not the spec's 8 (three imported GTK only inside
  functions).
* **1:**
  * Protocol membership follows "exactly the shared set" (store-only members are in `StoreBackedInventory`).
  * The id colour maps are scoped per inventory.
  * A class-growth allowlist was added (owner).
  * Benchmarks moved to 7 rounds (owner).
* **2:** `unlock_flow` and `latency` use an inline dispatcher. Unexpected worker errors are logged instead of
  printed by the thread hook.
* **3:**
  * State stayed on the classes (components are stateless).
  * Batches were 1–8 methods per commit.
  * Extra components were made (`hostkeys`, `labels`, `toolbar`, `pages`).
  * `new_local_terminal` was kept on the notebook (import cycle).
* **4:**
  * `config_viewer` and `rdp/engines` were not relocated.
  * Three cycles were kept.
  * 4.3.0–4.3.4 were gated with a pending, unrelated change in the working tree (a script error; the end
    state was gated).
* **5:** the transfer view shares the existing class's name in its own module.
* **Skipped:** Phase 3b (`RdpSessionTab`, `FileBrowserTab`), which was optional.

## Follow-ups for the owner

1. **`getattr(manager, "store", None)` sites (10)** could use `has_store()`:
   * `importers/mobaxterm.py:617`
   * `gtkui/gtk_app.py:744`
   * `gtkui/controllers/mobaxterm_import.py:38`
   * `host_actions.py:117`
   * `app_dialogs.py:86`
   * `inventory.py:54`
   * `native_transfer.py:95, 106, 224`
   * `store_actions.py:57`
2. **`ophion/launcher.py`** (`ConnectionLauncher`): only the deleted Textual UI used it. It is still exported from
   `ophion/__init__.py`; keep it or drop it.
3. **Path-keyed colour fields** (`inventory_colors` path maps and the legacy `group_colors` / `host_colors`) can
   be dropped in a future release, once no supported build reads only them. The id-keyed maps
   (`group_colors_by_id` / `host_colors_by_id`) are written next to them.
4. **The full typed host model** (`typed-host-model.md`): approve or decline step 1; the later steps change how
   data is written.
5. **`RdpSessionTab` (1286 lines) and `FileBrowserTab` (942)** can be split with the Phase 3 recipe and tools
   (`tools/refactor_extract.py`).
6. **Found bugs** #1, #2, #3, #5 and #6.
7. **Smaller items:**
   * No test observes `notify_info` / `notify_warning` from controllers.
   * Three runtime cycles remain.
   * The alias shims can go once nothing imports the old paths (packaging tests and the cross-tree tools do).
   * The delegators on `TerminalTab` / `TerminalNotebook` stay; removing them is a separate decision.
   * A stale comment remains in `inventory/manager.py:75`.
8. **Push:** all tags and the branch to `origin` (the later tags are local).
