# Phase 2 report — background tasks and error visibility (R15)

Branch `refactor/architecture`, from `refactor-phase-1-done` (d96bbba) to `refactor-phase-2-done`.
Prerequisite gate on d96bbba: ok (1834 passed, 1 skipped). That gate ran alone, before any change.

## Commits

| Commit | Subject | Gate | Suite (passed / skipped / failed) |
|---|---|---|---|
| 665c3e8 | refactor(2.1): TaskRunner for background tasks | ok (snapshots ok) | 1846 / 1 / 0 (+12) |
| 4cb6152 | refactor(2.2.0): characterization of the threads that move to TaskRunner | ok | 1869 / 1 / 0 (+23) |
| 342f9b7 | refactor(2.2.1): native_transfer threads via TaskRunner | ok (snapshots ok) | 1869 / 1 / 0 |
| 5ff9c8d | refactor(2.2.2): inventory threads via TaskRunner | ok (snapshots ok) | 1869 / 1 / 0 |
| 685496e | refactor(2.2.3): known_hosts threads via TaskRunner | ok (snapshots ok) | 1869 / 1 / 0 |
| 823ca3c | refactor(2.2.4): secrets threads via TaskRunner | ok (snapshots ok) | 1869 / 1 / 0 |
| 929e0da | refactor(2.2.5): ssh_keys threads via TaskRunner | ok (snapshots ok) | 1869 / 1 / 0 |
| ee90aef | refactor(2.2.6): ssh_agent_section threads via TaskRunner | ok (snapshots ok) | 1869 / 1 / 0 |
| d618bff | refactor(2.2.7): transfer_page threads via TaskRunner | ok (snapshots ok) | 1869 / 1 / 0 |
| 8be9f93 | refactor(2.2.8): native_import threads via TaskRunner | ok (snapshots ok) | 1869 / 1 / 0 |
| 06201b9 | refactor(2.2.9): mobaxterm_import threads via TaskRunner | ok (snapshots ok) | 1869 / 1 / 0 |
| e61d656 | refactor(2.2.10): rdp_page threads via TaskRunner | ok (snapshots ok) | 1869 / 1 / 0 |
| 944b613 | refactor(2.2.11): unlock_flow threads via TaskRunner | ok (snapshots ok) | 1869 / 1 / 0 |
| f7b3281 | refactor(2.2.12): latency threads via TaskRunner | ok (snapshots ok) | 1869 / 1 / 0 |
| ee79aa8 | refactor(2.3): swallowed exceptions leave a debug trace where they matter | `--phase-end`: ok (snapshots ok, benchmarks ok) | 1871 / 1 / 0 (+2) |
| (this commit) | refactor(2.4): phase 2 report | `--quick` (docs only) | — |

No commit failed its gate, and nothing was reverted. The floor is 1743. The suite only grew.

## 2.1 `TaskRunner`

* **`ophion/tasks.py`** (GTK-free, mypy strict) provides:
  * `CancelToken`, which is cooperative: the task checks `is_set()`, so it can also be passed as `should_cancel`.
  * `TaskHandle`: the started `threading.Thread`, plus `done`, `join`, `result` (which re-raises the task's
    error) and `cancel`.
  * `TaskRunner.submit(fn, *args, name, on_result, on_error, on_finally, cancel, daemon=True)`.
  * Dispatchers: `QueueDispatcher` (a thread-safe queue, for tests) and `inline_dispatcher`.
* **Semantics.**
  * Each task gets one daemon thread with the caller's name.
  * An unnamed task gets Python's default name for the function (`Thread-N (worker)`), as a bare
    `Thread(target=worker)` would.
  * After the function ends, **one** dispatch runs `on_result` or `on_error`, then `on_finally`, each at most
    once.
  * An error without an `on_error` is logged at `warning` with its traceback.
  * Nothing is dispatched when there is no callback to run, so a migrated site gains no extra idle source.
* **`ophion/gtkui/tasks.py`**: `GlibDispatcher` uses exactly `GLib.idle_add(lambda: (callback(), False)[1])`, at
  the default idle priority unless one is given. `run_task()` submits to the app's shared runner.
* **Tests.** `tests/test_tasks.py` has 12 tests: result, error, an error without `on_error`, finally (also when a
  callback raises), no dispatch without callbacks, cooperative cancel, once-only delivery, ordering, thread
  name, daemon flag and default name, the inline dispatcher, and `GlibDispatcher` priority and single run.
  They were stable over 4 runs.

## 2.2 Migrated call sites

**Characterization first.** `tests/refactor/test_task_sites.py` (23 tests) was committed and gated before any
migration (4cb6152), after passing three runs on the unchanged code. For each site it checks:
* the worker thread's name and daemon flag;
* that the main-thread callback runs on the main thread, exactly once (checked again after extra main-loop time);
* the state afterwards, and the error path.

The slow part of each worker is replaced by a recorder: no network, no key derivation, no `ssh-add`. The
suite passed unchanged after every migration commit.

| # | Module | Thread name | Delivery before → after | Notes |
|---|---|---|---|---|
| 1 | `gtkui/controllers/native_transfer.py` (export) | `ophion-export` | `idle_add(lambda: (done(error), False)[1])` → `on_result`/`on_error` → `done` | `wait()` and `worker` (the thread) unchanged; any `BaseException` still reaches `done`. |
| 2 | `gtkui/controllers/inventory.py` (Check for Git updates now) | unnamed (`Thread-N (worker)`) | `idle_add(self.report_git_check)` → `on_result` | The check still posts `set_git_updates` at `PRIORITY_DEFAULT` first, so the report still reads the fresh state. |
| 3 | `gtkui/dialogs/known_hosts.py` (load, Verify) | `sshm-known-hosts`, `sshm-verify-host-key` | `idle_add(self._loaded / _verified, …)` → `on_result` | The progress `idle_add` calls stay inside the worker, and FIFO order at equal priority keeps them ahead of the result. |
| 4 | `gtkui/dialogs/secrets.py` (unlock dialog) | `unlock` | `idle_add(self._checked, ok, text)` → `on_result` | Local import, as before. |
| 5 | `gtkui/dialogs/ssh_keys.py` (generate) | `sshm-keys-generate` | `idle_add(self._generated, …)` → `on_result` | |
| 6 | `gtkui/dialogs/ssh_agent_section.py` (`ssh-add`) | `ssh-add` | `idle_add(self._added, ok, message)` → `on_result` | |
| 7 | `gtkui/dialogs/transfer_page.py` (Test Connection) | `sshm-test-connection` | `idle_add(self._show_test, ok, text)` → `on_result` | `backend.close()` still runs in the worker. |
| 8 | `gtkui/dialogs/native_import.py` (each step) | `ophion-import` | `idle_add(self._finish_worker, done, value, error)` → `on_result`/`on_error` | `_worker` is still the thread (`busy`, `join`, `wait()`). |
| 9 | `gtkui/dialogs/mobaxterm_import.py` (each step) | `mobaxterm-import` | as 8 | as 8 |
| 10 | `gtkui/dialogs/rdp_page.py` (Test Connection) | `sshm-rdp-test` | `idle_add(self._show_test, ok, text)` → `on_result` | Still runs through `gc_guard.worker(...)`. |
| 11 | `gtkui/unlock_flow.py` (`run_off_thread`) | `key-derivation` | no idle; the outcome was stored by the worker → an inline dispatcher stores it | The nested main loop and re-raising are unchanged, and nothing is logged for an error (it goes back to the caller). |
| 12 | `gtkui/latency.py` (`_thread_runner`) | `sshm-latency` | no idle (a probe reports through its own `dispatch`) → inline runner, no callbacks | |

**Same idiom.** Every replaced main-thread callback returned `False` / `GLib.SOURCE_REMOVE`, so
`idle_add(callback, *args)` and `idle_add(lambda: (callback(), False)[1])` behave the same. Both use the
default idle priority and run once.

**Removed imports.** Imports that became unused were removed and allowlisted in `api_allowlist.txt`, each with a
reason (R5). No test patched them.
* `threading` in `known_hosts`, `ssh_keys`, `ssh_agent_section`, `transfer_page`, `rdp_page` and `unlock_flow`;
* `GLib` in `native_transfer`, `ssh_keys`, `ssh_agent_section`, `native_import` and `mobaxterm_import`.

**Not migrated in these modules.** `inventory.git_watch_loop` is a long-running loop thread, not
fire-and-deliver. The `threading.Lock` / `Event` objects in the import dialogs stay as well.

**Excluded on purpose** (each has its own pools, PTY or process lifetimes, or protocol semantics):
* `gtk_terminal`, `vte_bridge`, `connector`;
* `multirun/engine`, `transfer/engine`, `tunnels/engine`;
* `rdp/*` and `gtkui/rdp/*`;
* `ssh_keys.py` (PTY);
* `gtkui/file_browser/worker.py`.

Also not migrated, because they are outside the spec's list: `gtkui/controllers/session_controller.py`
(audit-log writer thread), `gtkui/controllers/inventory.py` (Git watch loop) and `ssh_keys.py` (deploy).

**One observable difference.** It concerns only an *unexpected* exception escaping a worker that does not catch
every error itself: the Git check, known-hosts loading (it catches `OSError`), key generation (`KeyError_`) and
`ssh-add` (`agent_add` returns `(ok, message)`).
* **Before:** Python's `threading.excepthook` printed the traceback to stderr from the worker.
* **Now:** the runner logs it at `warning`, with the traceback.
* **In both cases** the main-thread callback is not called, so the UI is in the same state. For the Git check,
  the characterization test asserts exactly this: no "up to date", and the failure surfaces once, either way.
  The spec asks for this ("never silently dropped").

## 2.3 Swallowed exceptions

* `docs/refactor/swallowed-exceptions.md` classifies all **52** `except Exception: pass` sites, using the AST rule
  of `tools/arch_metrics.py`. The spec says 49 and the Phase 0 baseline 55; three of those were in the Textual
  UI deleted in 0.1, and the spec's number came from the review's own count.
  * **37 are intentional best-effort cleanup** and stay unchanged. These are `close()`, `disconnect`, `destroy`
    and keyring probing; 6 of them already carry a comment. `secure_store.py` and `unlock.py` are never edited
    (R8).
  * **15 should leave a trace.** At each, `pass` became `LOGGER.debug("<what>", exc_info=True)`. The exception is
    still swallowed and the flow is the same; nothing new reaches the user; class line counts are unchanged.
    The messages are fixed strings, so no secret is logged (R8).
  * `rdp/process.py` and `transfer/copy.py` gained a module `LOGGER`.
* **Ratchet.** `tests/test_swallowed_exceptions.py` counts the silent handlers: no log call and no explanatory
  comment. The count must equal `SILENT_MAX` = 31 (down from 46 silent at the start of the phase) and may only
  go down. A non-vacuity test pins the rule.

## Metrics (baseline `tests/refactor/metrics_baseline.json` vs `refactor-phase-2-done`)

| Metric | Baseline | Now |
|---|---|---|
| modules (`ophion/`) | 238 | 240 (+`tasks.py`, +`gtkui/tasks.py`) |
| LOC (`ophion/`) | 68 904 | 67 203 |
| core → GTK imports, module level / any level | 11 / 15 | 5 / 9 |
| runtime SCCs / module-level SCCs | 4 / 0 | 4 / 0 |
| `except Exception` / followed by only `pass` | 204 / 55 | 196 / **37** |
| silent `except Exception: pass` (no log, no comment) | — | 31 (46 at the start of the phase) |
| modules starting threads | 24 | **17** (8 dialogs/helpers moved to the runner; `ophion.tasks` added) |
| Thread + `idle_add` + `timeout_add` uses | 158 | **138** |
| `win._…` reads in controllers / `getattr(manager, "store")` | 361 / 10 | 361 / 11 |
| `TerminalTab` / `TerminalNotebook` / `SSHManagerWindow` lines | 2123 / 1187 / 727 | unchanged |

The class-growth allowlist is unchanged; no class grew in this phase.

## Benchmarks (R10) and snapshots (R11)

The phase-end gate (ee79aa8) passed its benchmark step (median of 7 alternating rounds, +10 % and +5 ms). The
numbers below were recorded right after it (`pre-refactor` → `refactor-phase-2-done`). Every metric is within
±2.6 %.

| Operation | pre-refactor ms | now ms |
|---|---|---|
| startup (main window, 1,200 hosts, best of 5) | 105.2 | 107.2 |
| startup (new window) | 314.5 | 317.3 |
| search typing (5 keystrokes) | 713.6 | 716.9 |
| move host (there and back) | 504.5 | 502.4 |
| add host → rebuild → select | 318.0 | 325.0 |
| tree.rebuild() / (refresh=True) | 139.4 / 187.8 | 138.6 / 187.2 |
| manager.refresh | 45.2 | 44.4 |
| Preferences dialog | 141.5 | 145.1 |
| edit RDP / SSH host dialog | 85.8 / 29.8 | 86.2 / 29.9 |

Snapshots: every GTK commit's gate rendered the 118 images, and all were within tolerance.

## Test edits (R4)

None. No existing test was edited.

New test files:

* `tests/test_tasks.py` (12);
* `tests/refactor/test_task_sites.py` (23);
* `tests/test_swallowed_exceptions.py` (2).

## Found bugs (R3)

* **#6:** a key-generation error is overwritten at once (`GenerateKeyDialog._generated` calls `_update()` after
  setting the error), so the user never sees the reason. Found by the characterization test; not fixed.

## Patch checks (R6)

No patched target lies in moved code: this phase moved no symbol, it only rewired how threads start. The
characterization tests patch the slow call inside each worker and the callbacks at class level. They passed
before and after each migration, so they intercept the real code in both versions.

## Deviations

1. **The spec's site count.** The spec counts 49 `except Exception: pass` sites; the AST rule finds 52 (see 2.3).
2. **Delivery for `unlock_flow` and `latency`.** These two use an inline dispatcher instead of the GLib one.
   Neither had a main-loop delivery before, and adding one would change timing.
3. **Unexpected errors in the Git check** are logged instead of printed by `threading.excepthook` (see 2.2).
4. **One characterization commit for all twelve sites** (4cb6152), before the first migration. The spec says
   "for each: a characterization test first". The order is kept, and each migration commit's gate re-ran all
   of them.

## Follow-ups

* found-bugs #3, #5 and #6.
* Possible later migrations: the audit-log writer in `session_controller`, the Git watch loop, and the deploy
  thread in `ssh_keys.py`.
* Carried over: `has_store()` call sites, `ophion/launcher.py`, the stale comment in `inventory/manager.py:75`.
