# Phase 3 report — split TerminalTab and TerminalNotebook (R15)

Branch `refactor/architecture`, from `refactor-phase-2-done` (3631705) to `refactor-phase-3-done`.

**Prerequisites.**
* The prerequisite gate on 3631705 passed: 1871 passed, 1 skipped. It ran alone, before any change.
* The §2.4 characterization tests existed and passed: spawn plan, auth/host-key flow, signal-connection order,
  broadcast, and tile/focus/hit-area geometry.
* The owner's review of `phase-2-report.md` (recommended) could not be verified from here.

## Result

| | Baseline | Target | Now |
|---|---|---|---|
| `gtk_terminal.py` | 3612 lines | ≤ 2000 | **1951** |
| `TerminalTab` | 2123 lines, 174 methods | ≤ 1100 | **1000** (174 methods; 111 are one-line delegators) |
| `TerminalNotebook` | 1187 lines, 120 methods | ≤ 700 | **625** (120 methods; 63 are delegators) |
| largest new component | — | ≤ 600 | **577** (`TabAuth`) |

All targets are met. The components live in `ophion/gtkui/terminal/` (each module's lines, then its class's
lines):

| Module | Class | Module lines | Class lines |
|---|---|---|---|
| `stats.py` | `TabStats` | 266 | 213 |
| `spawn.py` | `TabSpawn` | 309 | 234 |
| `input.py` | `TabInput` | 262 | 208 |
| `broadcast.py` | `TabBroadcast`, `NotebookBroadcast` | 270 | 66, 123 |
| `hostkeys.py` | `TabHostKeys` | 227 | 174 |
| `auth.py` | `TabAuth` | 687 | 577 |
| `tiles.py` | `NotebookTiles` | 206 | 149 |
| `labels.py` | `NotebookLabels` | 108 | 73 |
| `toolbar.py` | `NotebookToolbar` | 269 | 190 |
| `pages.py` | `NotebookPages` | 308 | 228 |
| `__init__.py` | `Component`, `component_accessor` | 48 | — |

Module lines include each component's `…Host` Protocol, which lists the members of the tab or notebook that the
moved code reads.

## How the split works

**The recipe.** Methods moved with `tools/refactor_extract.py`:
* The text of each method moved **verbatim**, with only two kinds of change, both located from the AST rather
  than by text search:
  * the receiver `self` became `self._tab`;
  * every module-level name of `gtk_terminal` that the body reads became `self._g.<name>`. `self._g` is
    `gtk_terminal`'s module, looked up at call time, so `patch("ophion.gtk_terminal.<name>")` still
    intercepts, and shared objects such as `_HOST_KEY_WARNED` stay the same object.
* Signatures (defaults, annotations) are unchanged.
* The tool refuses decorated methods, `super()`, `global` and ambiguous names. Names used only in annotations
  are imported under `TYPE_CHECKING`.

**Delegators.** On the class, each method keeps its `def` line or lines (name, signature, annotations) and gets
a one-line body, `return _<component>_of(self).<method>(<the same arguments>)`. So all of these see no
difference:
* signal handlers, which are still connected to the tab's bound method;
* thread targets, whose default thread names are unchanged;
* tests that patch the class or an instance, or that call `TerminalTab.<method>(stand_in, …)`;
* other modules.

**Accessors.** `_<component>_of` is a module-level `component_accessor(Component, gtk_terminal)`. It creates the
component on first use and keeps it in the owner's `__dict__`, a stand-in object's included. Nothing is
created in `__init__`, so construction order and GObject initialisation are untouched (R7). Components never
import `gtk_terminal`.

**State.** All state stays on the tab or notebook, and moved code reads and writes `self._tab.<attribute>`. The
inventory shows that most attributes are shared by several components (for example `_attempt_password`: auth,
spawn, stats and the class itself). Keeping them on one object means nothing can diverge, and no forwarding
properties are needed. This deviates from the recipe's "move state into the component"; see Deviations.

**Moved methods stay moved.** Methods whose body moved are never called from the component directly: moved code
calls `self._tab.<method>()`, so a patch on the tab intercepts every call. Imports of `gtk_terminal` that only
components read are kept, with `noqa: F401 (components read it as self._g)`.

## Commits

| Commit | Subject | Gate | Suite |
|---|---|---|---|
| d0c849f | refactor(3.0): terminal inventory, extraction tool, missing characterization | ok | 1886 passed, 1 skipped |
| b3cfbaa | refactor(3.1a): move 5 stats method(s) into gtkui/terminal/stats.py | ok | 1886 passed, 1 skipped |
| cc548df | refactor(3.1b): move 5 stats method(s) into gtkui/terminal/stats.py | ok | 1886 passed, 1 skipped |
| ca5b9b6 | refactor(3.1c): move 3 stats method(s) into gtkui/terminal/stats.py | ok | 1886 passed, 1 skipped |
| 39e2797 | refactor(3.2a): move 3 spawn method(s) into gtkui/terminal/spawn.py | ok | 1886 passed, 1 skipped |
| 7e33269 | refactor(3.2.0): extraction tool: own-scope locals, def lines with comments | ok | 1886 passed, 1 skipped |
| db5ade9 | refactor(3.2b): move 3 spawn method(s) into gtkui/terminal/spawn.py | ok | 1886 passed, 1 skipped |
| a6175e6 | refactor(3.2c): move 3 spawn method(s) into gtkui/terminal/spawn.py | ok | 1886 passed, 1 skipped |
| 471daa2 | refactor(3.2d): move 4 spawn method(s) into gtkui/terminal/spawn.py | ok | 1886 passed, 1 skipped |
| 8de4e29 | refactor(3.3a): move 3 input method(s) into gtkui/terminal/input.py | ok | 1886 passed, 1 skipped |
| fffb8c7 | refactor(3.3b): move 5 input method(s) into gtkui/terminal/input.py | ok | 1886 passed, 1 skipped |
| 37bdb7a | refactor(3.3c): move 6 input method(s) into gtkui/terminal/input.py | ok | 1886 passed, 1 skipped |
| d183462 | refactor(3.3d): move 5 input method(s) into gtkui/terminal/input.py | ok | 1886 passed, 1 skipped |
| 3a2d3b1 | refactor(3.4a): move 8 broadcast method(s) into gtkui/terminal/broadcast.py | ok | 1886 passed, 1 skipped |
| 241d979 | refactor(3.5a): move 5 hostkeys method(s) into gtkui/terminal/hostkeys.py | ok | 1886 passed, 1 skipped |
| 564c0b5 | refactor(3.5b): move 5 hostkeys method(s) into gtkui/terminal/hostkeys.py | ok | 1886 passed, 1 skipped |
| b86b1b2 | refactor(3.5c): move 5 hostkeys method(s) into gtkui/terminal/hostkeys.py | ok | 1886 passed, 1 skipped |
| a5d9101 | refactor(3.5d): move 7 auth method(s) into gtkui/terminal/auth.py | ok | 1886 passed, 1 skipped |
| 11b3ebf | refactor(3.5e): move 5 auth method(s) into gtkui/terminal/auth.py | ok | 1886 passed, 1 skipped |
| 29e0d59 | refactor(3.5f): move 6 auth method(s) into gtkui/terminal/auth.py | ok | 1886 passed, 1 skipped |
| 462d454 | refactor(3.5g): move 5 auth method(s) into gtkui/terminal/auth.py | ok | 1886 passed, 1 skipped |
| 48ac221 | refactor(3.5h): move 4 auth method(s) into gtkui/terminal/auth.py | ok | 1886 passed, 1 skipped |
| f386a1b | refactor(3.5i): move 3 auth method(s) into gtkui/terminal/auth.py | ok | 1886 passed, 1 skipped |
| 85ee76b | refactor(3.5j): move 4 auth method(s) into gtkui/terminal/auth.py | FAILED | 1 failed, 1885 passed, 1 skipped |
| af3f18a | Revert "refactor(3.5j): move 4 auth method(s) into gtkui/terminal/auth.py" | (revert; the next commit's gate covers it) | — |
| 0a34bd6 | refactor(3.5j.0): the gate names failing tests; record an unidentified flake | ok | 1886 passed, 1 skipped |
| d810675 | refactor(3.5j1): move 2 auth method(s) into gtkui/terminal/auth.py | ok | 1886 passed, 1 skipped |
| 4ffd89c | refactor(3.5j2): move 2 auth method(s) into gtkui/terminal/auth.py | ok | 1886 passed, 1 skipped |
| f0e932c | refactor(3.5k): move 4 auth method(s) into gtkui/terminal/auth.py | ok | 1886 passed, 1 skipped |
| 9fcc3d5 | refactor(3.5l): move 5 auth method(s) into gtkui/terminal/auth.py | ok | 1886 passed, 1 skipped |
| 6261b39 | refactor(3.6a): move 5 tiles method(s) into gtkui/terminal/tiles.py | ok | 1886 passed, 1 skipped |
| 66311d7 | refactor(3.6b): move 3 tiles method(s) into gtkui/terminal/tiles.py | ok | 1886 passed, 1 skipped |
| e06e3f1 | refactor(3.6c): move 3 tiles method(s) into gtkui/terminal/tiles.py | ok | 1886 passed, 1 skipped |
| 90f93f0 | refactor(3.7a): move 5 broadcast method(s) into gtkui/terminal/broadcast.py | FAILED | 1 failed, 1885 passed, 1 skipped |
| 21f14b2 | Revert "refactor(3.7a): move 5 broadcast method(s) into gtkui/terminal/broadcast.py" | (revert; the next commit's gate covers it) | — |
| 0507ff9 | refactor(3.7a.0): record the pane-click flake; 3.7a retried smaller | ok | 1886 passed, 1 skipped |
| 8819a24 | refactor(3.7a1): move 3 broadcast method(s) into gtkui/terminal/broadcast.py | ok | 1886 passed, 1 skipped |
| 85246c5 | refactor(3.7a2): move 2 broadcast method(s) into gtkui/terminal/broadcast.py | ok | 1886 passed, 1 skipped |
| 5aabe01 | refactor(3.7b): move 4 broadcast method(s) into gtkui/terminal/broadcast.py | ok | 1886 passed, 1 skipped |
| d24d116 | refactor(3.7c): move 5 broadcast method(s) into gtkui/terminal/broadcast.py | ok | 1886 passed, 1 skipped |
| 35ff6af | refactor(3.7d): move 5 labels method(s) into gtkui/terminal/labels.py | ok | 1886 passed, 1 skipped |
| 5d63cc9 | refactor(3.7e): move 3 labels method(s) into gtkui/terminal/labels.py | ok | 1886 passed, 1 skipped |
| 337c096 | refactor(3.7f): move 4 toolbar method(s) into gtkui/terminal/toolbar.py | ok | 1886 passed, 1 skipped |
| 06cde68 | refactor(3.7g): move 5 toolbar method(s) into gtkui/terminal/toolbar.py | ok | 1886 passed, 1 skipped |
| b37f3f5 | refactor(3.7h): move 4 toolbar method(s) into gtkui/terminal/toolbar.py | ok | 1886 passed, 1 skipped |
| cc7d888 | refactor(3.7i): move 4 toolbar method(s) into gtkui/terminal/toolbar.py | ok | 1886 passed, 1 skipped |
| 40d238d | refactor(3.7j): move 3 pages method(s) into gtkui/terminal/pages.py | FAILED | 1 failed, 1885 passed, 1 skipped |
| 000d9ad | Revert "refactor(3.7j): move 3 pages method(s) into gtkui/terminal/pages.py" | (revert; the next commit's gate covers it) | — |
| 618fe3a | refactor(3.7j.0): the local-tab API test also reads the moved notebook code | ok | 1886 passed, 1 skipped |
| ca9d2f1 | refactor(3.7j1): move 1 pages method(s) into gtkui/terminal/pages.py | ok | 1886 passed, 1 skipped |
| 4a2b35c | refactor(3.7j2): move 2 pages method(s) into gtkui/terminal/pages.py | ok | 1886 passed, 1 skipped |
| 8fee4ca | refactor(3.7k): move 6 pages method(s) into gtkui/terminal/pages.py | ok | 1886 passed, 1 skipped |
| bafe823 | refactor(3.7l): move 4 pages method(s) into gtkui/terminal/pages.py | ok | 1886 passed, 1 skipped |
| 732bf45 | refactor(3.8): mutation checks and the after-split inventory | `--phase-end`: ok (snapshots ok, benchmarks ok) | 1886 passed, 1 skipped |

The suite only grew: 1886 passed, 1 skipped at the end, against 1871 at the start (+15 characterization tests).
The floor is 1743.

## Gate failures, reverts and retries (R13)

1. **3.5j (85ee76b): one unnamed test failed.** The four moved methods' own tests passed (96), and a full-suite
   rerun on the same commit passed all 1886. The gate did not keep the test's name.
   * Reverted (af3f18a).
   * 3.5j.0 made the gate print failing test names (`pytest -rfE`) and recorded the flake in `baseline.md`.
   * Retried as 3.5j1 and 3.5j2, both green.
2. **3.7a (90f93f0):
   `test_gtkui_pane_clicks::…::test_split_middle_and_right_click_activate_and_reach_vte`.** This is code 3.7a did
   not touch.
   * It passed 25 of 25 runs alone, and showed no failure in 3 full-suite runs each, alternating, on
     `refactor-phase-2-done` and on 90f93f0.
   * Reverted (21f14b2), and recorded in `baseline.md` with this evidence (3.7a.0).
   * Retried as 3.7a1 and 3.7a2, both green.
   * In about 30 gates in Phases 0–2 it never failed. In Phase 3, two gates failed with one test each (possibly
     the same one). This is rare and order- or timing-dependent, and it cannot yet be pinned to a phase.
3. **3.7j (40d238d): a real failure, `test_local_terminal::…::test_the_local_tab_has_everything_the_workspace_calls`
   ("25 not greater than 30").**
   * The test scans the notebook's *source* in `gtk_terminal.py` for `tab.<name>` and checks that a local tab has
     each one. Moved notebook code was out of its sight: it checked 45 names before the phase and 36 after
     3.7i, so 3.6a–3.7i had weakened it without failing.
   * Reverted (000d9ad).
   * Owner's decision, 3.7j.0: the test also reads the `Notebook*` component classes. Its assertions are
     unchanged, and it checks exactly the same 45 names as before Phase 3. Listed in `test-edits.md`, R4 (b).
   * Retried as 3.7j1 and 3.7j2, both green.
   * No other test reads `gtk_terminal.py`'s source; this was checked.

The reverts were not gated separately. Each restored a tree that had already passed its gate, and the fix
commit right after it was gated with the revert's tree in it.

## Tooling fixes found by dry runs

Every batch ran first in a scratch copy, which found these problems before they reached the repo. They were
committed as 3.2.0 and in the helpers:
* A parameter that shadows a module name (`_has_handler(self, signal)`) is local and must not be rewritten.
* A `def` line with a trailing comment lost its `def`.
* Names used only in annotations need imports under `TYPE_CHECKING`.
* `new_local_terminal` was kept on the notebook. Moving it would have made a runtime import cycle (gtk_terminal →
  pages → local_terminal → gtk_terminal) that the cycle ratchet refuses.
* `TabAuth` would have been 749 lines, so the host-key part became its own component (`hostkeys`).

## Per component: lines and coverage of the moved code

Coverage is the `tools/line_coverage.py` full-suite run before
(`tests/refactor/coverage_phase3_before.json`) and after (`coverage_phase3_after.json`). "Before" is from the
start of the phase. Coverage is higher afterwards where the 3.0 tests cover methods that had no test.

| Owner | Component | Class | Methods moved | Their lines on the owner before | Their lines in the component | Component class lines | Coverage before (run / lines) | Coverage after |
|---|---|---|---|---|---|---|---|---|
| TerminalTab | stats | `TabStats` | 13 | 198 | 198 | 213 | 136 / 177 (77 %) | 153 / 177 (86 %) |
| TerminalTab | spawn | `TabSpawn` | 13 | 219 | 219 | 234 | 142 / 209 (68 %) | 170 / 209 (81 %) |
| TerminalTab | input | `TabInput` | 19 (stayed: _pointer_window) | 187 | 187 | 208 | 135 / 161 (84 %) | 147 / 161 (91 %) |
| TerminalTab | broadcast | `TabBroadcast` | 8 | 56 | 56 | 66 | 44 / 47 (94 %) | 44 / 47 (94 %) |
| TerminalTab | hostkeys | `TabHostKeys` | 15 (stayed: host_key_banner) | 157 | 157 | 174 | 132 / 141 (94 %) | 132 / 141 (94 %) |
| TerminalTab | auth | `TabAuth` | 43 | 532 | 532 | 577 | 352 / 478 (74 %) | 400 / 478 (84 %) |
| TerminalNotebook | broadcast | `NotebookBroadcast` | 14 (stayed: broadcast_active) | 107 | 107 | 123 | 87 / 88 (99 %) | 87 / 88 (99 %) |
| TerminalNotebook | tiles | `NotebookTiles` | 11 (stayed: tile_mode) | 136 | 136 | 149 | 104 / 108 (96 %) | 104 / 108 (96 %) |
| TerminalNotebook | labels | `NotebookLabels` | 8 (stayed: label_mode) | 63 | 63 | 73 | 43 / 56 (77 %) | 46 / 56 (82 %) |
| TerminalNotebook | toolbar | `NotebookToolbar` | 17 (stayed: toolbar_in_strip) | 171 | 171 | 190 | 144 / 154 (94 %) | 152 / 154 (99 %) |
| TerminalNotebook | pages | `NotebookPages` | 13 | 213 | 213 | 228 | 168 / 192 (88 %) | 168 / 192 (88 %) |

## Signals, goldens, snapshots (R7, R8, R11)

* **Every gate** ran the spawn-plan and auth goldens (also in the security step, R8), the connection-order test,
  the broadcast characterization and the tile, focus and hit-area geometry goldens. All were green at the last
  commit of every component, and at every commit.
* **The UI snapshots** were within tolerance at every gate: all of them render snapshots, because
  `gtk_terminal.py` changed.

## Benchmarks (R10)

The phase-end gate (732bf45) passed its benchmark step (median of 7 alternating rounds, +10 % and +5 ms). The
numbers below were recorded right after it (`pre-refactor` → `refactor-phase-3-done`). Every metric is within
±3 %. The extra delegator call per moved method costs nothing measurable.

| Operation | pre-refactor ms | now ms |
|---|---|---|
| startup (main window, 1,200 hosts, best of 5) | 104.9 | 104.3 |
| startup (new window) | 300.7 | 302.2 |
| search typing (5 keystrokes) | 689.5 | 703.8 |
| move host (there and back) | 490.6 | 485.0 |
| add host → rebuild → select | 305.8 | 306.7 |
| tree.rebuild() / (refresh=True) | 134.8 / 178.7 | 135.6 / 180.1 |
| manager.refresh | 42.9 | 42.5 |
| Preferences dialog | 137.7 | 141.7 |
| edit RDP / SSH host dialog | 85.1 / 29.5 | 84.6 / 29.2 |

## Mutation checks (R6)

All 28 patched targets whose body moved are in `docs/refactor/patch-checks.md`. Each mutation makes a test fail,
so none passes vacuously. Where the test files that name a method only stub it, the check also ran the tests that
reach it indirectly: the split-pane tests for `_close_duplicate_pane`, and the whole suite for seven auth
methods.

## Test edits (R4)

* `tests/test_local_terminal.py` (3.7j.0): it also reads the moved notebook code; see above and `test-edits.md`.

New tests: `tests/refactor/test_terminal_components_characterization.py` (15), covering the 21 component methods
that had none.

## Found bugs (R3)

None new. Two flaky tests were recorded in `docs/refactor/baseline.md` (above).

## Deviations

1. **State stayed on the classes.** The recipe says "move state into the component", but components hold none
   (see "How the split works"). Most attributes are shared across components, tests and other modules, and one
   object holding them is the behaviour-preserving path. No forwarding properties were needed.
2. **Batches of 1–8 methods per commit**, within one component, instead of "one to three at a time". Phase 3 has
   54 commits before the report; each code commit was gated and stayed under ~300 moved lines.
3. **Extra components.** `hostkeys` was split out of `auth` (size), and `labels`, `toolbar` and `pages` hold the
   "remaining notebook methods".
4. **`self._g`: components read `gtk_terminal`'s namespace at call time,** through the module handed to the
   accessor, instead of importing those names. This keeps every patch target working. Moving module-level
   helpers out of `gtk_terminal` is left to Phase 4.
5. **Properties and one static method stay on the classes:** `stats_visible`, `host_key_banner`,
   `_pointer_window`, `label_mode`, `tile_mode`, `broadcast_active` and `toolbar_in_strip`. So do the
   constructors and appearance code, and `new_local_terminal` (import cycle).
6. **Prerequisite.** The owner's review of `phase-2-report.md` could not be confirmed.
7. **3b** (`RdpSessionTab`, `FileBrowserTab`) was not started; it is optional, and allowed only after Phases −1…4.

## Follow-ups

* Delegators stay; removing them is not part of this phase.
* The `…Host` Protocols list the members the moved code uses. Narrowing them is later work.
* The pane-click flake: watch it, now that the gate names failing tests.
* Carried over: found-bugs #3, #5 and #6, the `has_store()` call sites, `ophion/launcher.py`, and the stale
  comment in `inventory/manager.py:75`.
