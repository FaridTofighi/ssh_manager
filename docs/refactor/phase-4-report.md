# Phase 4 report — decouple controllers, relocate GTK modules (R15)

Branch `refactor/architecture`, from `refactor-phase-3-done` (794901e) to `refactor-phase-4-done`.
Prerequisite gate on 794901e: ok (1886 passed, 1 skipped). It ran alone, before any change.

## Result

| | Baseline | Now |
|---|---|---|
| core modules importing `gi` / `gtkui` at module level | 11 | **0** (`tests/architecture_allowlist.txt` is empty) |
| … at any level (lazy imports inside functions) | 15 | 4: `gtk_main`, `config_viewer`, `rdp.engines`, `legacy_paths` (see Deviations) |
| runtime import cycles | 4 | **3** |
| controllers' reads of `win._…` | 361 | **70** |
| modules (`ophion/`) | 238 | 254 |
| suite | 1886 passed at the start of the phase | 1892 passed, 1 skipped |

## 4.1 `ControllerBase`

* **`ophion/gtkui/controllers/base.py`** has the forwarders `notify`, `notify_error`, `notify_info`,
  `notify_warning`, `log_event` and `save_ui_state`, and the properties `settings`, `credential_store`,
  `secure_store` and `ui`.
  * Each forwarder looks the window's attribute up **when called**, so a test that patches `win._notify` still
    intercepts.
  * Nothing on the window was renamed or removed.
* **`controllers/ports.py`** has the runtime-checkable `Notifier`, `SettingsAccess`, `CredentialAccess`,
  `UiStateAccess`, `EventLog` and `AppContext`.
* **`tests/test_controller_base.py`** shows that the real window and a minimal fake both satisfy every port, and
  that forwarding happens at call time.
* **The migration was mechanical** (`tools/refactor_forward.py`, AST-located): one controller per commit, smallest
  first, ending with `host_actions`, `session_controller` and `tree`.
  * Calls of the forwarded methods, and reads of the four properties, became `self.<helper>`.
  * A bare `self.win._notify` handed on as a value was left alone, because it is bound when read. Assignments were
    left alone too.
  * `notifications` reads none of them and was not touched.
  * `_confirm` and `_prompt_text` are not forwarded: `self.confirm` already means something else in two
    controllers.
* **`tools/arch_metrics.py`** does not count `base.py`'s own forwarders as controller reads. They are the seam.

**`win._…` reads in controllers, per commit.** The total went down at every commit and never rose; the gate's
ratchet also checks each attribute against its baseline.

| Commit | Controller | Before | After | Removed |
|---|---|---|---|---|
| 4.1b | `layout` | 361 | 359 | 2 |
| 4.1c | `colors` | 359 | 348 | 11 |
| 4.1d | `host_page` | 348 | 346 | 2 |
| 4.1e | `mobaxterm_import` | 346 | 342 | 4 |
| 4.1f | `ssh_keys_controller` | 342 | 338 | 4 |
| 4.1g2 | `multirun` | 338 | 332 | 6 |
| 4.1h | `tunnels` | 332 | 324 | 8 |
| 4.1i | `favorites` | 324 | 315 | 9 |
| 4.1j | `rdp_files` | 315 | 305 | 10 |
| 4.1k | `native_transfer` | 305 | 294 | 11 |
| 4.1l | `store_actions` | 294 | 281 | 13 |
| 4.1m | `group_actions` | 281 | 268 | 13 |
| 4.1n | `security` | 268 | 253 | 15 |
| 4.1o | `macro_controller` | 253 | 237 | 16 |
| 4.1p | `inventory` | 237 | 218 | 19 |
| 4.1q | `app_dialogs` | 218 | 187 | 31 |
| 4.1r | `credentials_controller` | 187 | 139 | 48 |
| 4.1s | `host_actions` | 139 | 113 | 26 |
| 4.1t | `session_controller` | 113 | 73 | 40 |
| 4.1u | `tree` | 73 | 70 | 3 |

The 70 reads that are left:
* bare references, and reads through a local `win = self.win`;
* names that are not forwarded: `_sidebar` 12, `_paned` 9, `_prompt_text` 9, `_header` 7, `_confirm` 5,
  `_sidebar_container` 3 and a few single uses;
* the remaining `_log_event` 4, `_ui` 7, `_notify_info` 4 and `_secure_store` 1 are such references, aliases or
  assignments.

**Patch effectiveness** (`docs/refactor/patch-checks.md`). Each forwarder was made a no-op in turn:
* For `notify`, `notify_error`, `log_event`, `save_ui_state` and the four properties, an **existing** test fails,
  so the patches still intercept.
* `notify_info` and `notify_warning` are observed by no existing test: nothing patches them, and no test watches
  a controller's info or warning toast. That gap existed before this phase. The new test covers their
  forwarding.

## 4.2 Runtime cycles

* **Broken:** `controllers.tree → views.sidebar → views.favorites → controllers.tree`. The Favorites view
  imported `is_favorite_key`, a pure keyboard check, from the tree controller. It moved verbatim to the new leaf
  `gtkui/shortcut_keys.py`, and `controllers/tree.py` re-exports it (allowlisted, R5).
* **Left as they are** (the allowlist and the baseline already tolerate them):
  * `config_viewer ↔ gtkui.dialogs.config_viewer`. `ophion.config_viewer` lazily re-exports
    `ConfigViewerDialog` (API). Folding the helpers into the dialog would make importing the GTK-free helpers load
    GTK.
  * `gtk_terminal ↔ gtkui.local_terminal`. `LocalTerminalTab` subclasses `TerminalTab`, and the notebook creates
    one. Breaking it needs a design change, not a move.
  * `theme.accent ↔ theme.tokens`. `tokens.palette_for` lazily uses `accent.accent_palette`, while `accent`
    imports `tokens`. Moving `palette_for` would make the cycle module-level.

## 4.3 Relocation

`ophion/{password_dialog, vte_bridge, connector, gtk_terminal, gtk_app}.py` moved to `ophion/gtkui/` with
`git mv`. Each module's own relative imports changed (one more level), and nothing else did. Each old path is an
alias shim:

```python
import sys

from ophion.gtkui import gtk_app as _impl

sys.modules[__name__] = _impl
```

* **Same module object.** `import ophion.gtk_app` is the same object as `ophion.gtkui.gtk_app`. So packaging (the
  AppImage self-check and e2e tests import the old paths), `gtk_main`, the tools that run against the
  pre-refactor tree too (benchmarks, snapshots) and every test patch string keep working, and they patch the
  module the code uses.
* **Pre-checks.** No old dotted path appears in `install.sh`, the `.desktop` file or `AppRun`. Tools that read
  these files *by path* (`line_coverage`, `backend_usage`, `refactor_terminal_inventory`) now use the new paths.
* **Logger names (4.3.1).** `connector`, `gtk_terminal` and `gtk_app` used `logging.getLogger(__name__)`, which
  would have become `ophion.gtkui.…`. The name was written out first, as its current value, in a commit of its
  own, so the moves stayed pure.
* **Tools (4.3.0).** `api_surface` gives a shim's old name the moved module's surface. `arch_metrics` measures a
  moved module where it lives, so it leaves the core→GTK list, but under its old name, so it still compares
  with its baseline entry (classes, cycles).
* **`tests/refactor/test_alias_shims.py`** checks every shim: the same module object, and a patch through the
  old path changes what the moved code reads. It also tests the shim recogniser.
* **Interception on three samples** (`patch-checks.md`): `ophion.gtk_terminal.SavePasswordDialog`,
  `ophion.gtk_app.confirm` and `ophion.gtk_app.StartupFlow`. With the real object sabotaged in the moved module,
  the tests that patch it through the old path still pass.
* **`tests/architecture_allowlist.txt` is empty.** The ratchet removed each entry as its module moved.
* **Not relocated:**
  * `config_viewer.py`: GTK-free at module level, and not on the allowlist.
  * `rdp/engines.py`: a core module, `rdp/command.py`, uses it, and the spec moves it only if every consumer is
    GTK.

## 4.4 Documentation

* **`docs/architecture.md`** (new): the layers, the rule and its exceptions, the shims, every rule the tests and
  the gate enforce, the seams (`InventoryBackend`, `TaskRunner`, `ControllerBase`, the terminal components), and
  how to add a controller, terminal behaviour, a background job or inventory code without touching
  `TerminalTab`.
* **`docs/ui-architecture.md`**: the file map follows the relocation and points to the new doc.
* **`docs/passwords.md`**: names the moved file.

## Commits

| Commit | Subject | Gate | Suite |
|---|---|---|---|
| 5253720 | refactor(4.1a): ControllerBase seam and controller ports | ok | 1890 passed, 1 skipped |
| 9f93d48 | refactor(4.1b): layout uses ControllerBase's forwarders | ok | 1890 passed, 1 skipped |
| 5f4f443 | refactor(4.1c): colors uses ControllerBase's forwarders | ok | 1890 passed, 1 skipped |
| f321cb8 | refactor(4.1d): host_page uses ControllerBase's forwarders | ok | 1890 passed, 1 skipped |
| ccf9b6f | refactor(4.1e): mobaxterm_import uses ControllerBase's forwarders | ok | 1890 passed, 1 skipped |
| 38f6eb1 | refactor(4.1f): ssh_keys_controller uses ControllerBase's forwarders | ok | 1890 passed, 1 skipped |
| c27e347 | refactor(4.1g): multirun uses ControllerBase's forwarders | FAILED | 1 failed, 1889 passed, 1 skipped |
| 7606a4b | Revert "refactor(4.1g): multirun uses ControllerBase's forwarders" | (revert) | — |
| f1d6103 | refactor(4.1g.0): record the favorites timing flake; 4.1g retried | ok | 1890 passed, 1 skipped |
| dc9ef5a | refactor(4.1g2): multirun uses ControllerBase's forwarders | ok | 1890 passed, 1 skipped |
| 3583a7d | refactor(4.1h): tunnels uses ControllerBase's forwarders | ok | 1890 passed, 1 skipped |
| 115bf2d | refactor(4.1i): favorites uses ControllerBase's forwarders | ok | 1890 passed, 1 skipped |
| fa8b3d1 | refactor(4.1j): rdp_files uses ControllerBase's forwarders | ok | 1890 passed, 1 skipped |
| 533566d | refactor(4.1k): native_transfer uses ControllerBase's forwarders | ok | 1890 passed, 1 skipped |
| 2ef0725 | refactor(4.1l): store_actions uses ControllerBase's forwarders | ok | 1890 passed, 1 skipped |
| e50d9c1 | refactor(4.1m): group_actions uses ControllerBase's forwarders | ok | 1890 passed, 1 skipped |
| fdc86c9 | refactor(4.1n): security uses ControllerBase's forwarders | ok | 1890 passed, 1 skipped |
| b9d8cbb | refactor(4.1o): macro_controller uses ControllerBase's forwarders | ok | 1890 passed, 1 skipped |
| c0bb477 | refactor(4.1p): inventory uses ControllerBase's forwarders | ok | 1890 passed, 1 skipped |
| c32ef71 | refactor(4.1q): app_dialogs uses ControllerBase's forwarders | ok | 1890 passed, 1 skipped |
| 542dd23 | refactor(4.1r): credentials_controller uses ControllerBase's forwarders | ok | 1890 passed, 1 skipped |
| 6eca403 | refactor(4.1s): host_actions uses ControllerBase's forwarders | ok | 1890 passed, 1 skipped |
| d304470 | refactor(4.1t): session_controller uses ControllerBase's forwarders | ok | 1890 passed, 1 skipped |
| 48e3012 | refactor(4.1u.0): forward tool: the import goes after a wrapped import | ok | 1890 passed, 1 skipped |
| c06a5d0 | refactor(4.1u): tree uses ControllerBase's forwarders | ok | 1890 passed, 1 skipped |
| aba452e | refactor(4.1v): patch checks for the ControllerBase forwarders | `--quick` ok (docs only) | — |
| abae8f2 | refactor(4.2): break the tree/favorites/sidebar import cycle | FAILED | 1 failed, 1889 passed, 1 skipped |
| 3a3580b | Revert "refactor(4.2): break the tree/favorites/sidebar import cycle" | (revert) | — |
| 69533e6 | refactor(4.2.0): record the dialog-sweep flake; 4.2 retried | ok | 1890 passed, 1 skipped |
| 583165f | refactor(4.3.0): the static tools understand alias shims | ok | 1892 passed, 1 skipped |
| f737aa0 | refactor(4.3.1): pin the logger names of the modules that move | ok | 1892 passed, 1 skipped |
| 37dc98c | refactor(4.3.2): move ophion/password_dialog.py into ophion/gtkui/ behind an alias shim | ok | 1892 passed, 1 skipped |
| c349d90 | refactor(4.3.3): move ophion/vte_bridge.py into ophion/gtkui/ behind an alias shim | ok | 1892 passed, 1 skipped |
| ec5c8ce | refactor(4.3.4): move ophion/connector.py into ophion/gtkui/ behind an alias shim | ok | 1892 passed, 1 skipped |
| c73219b | refactor(4.3.5): move ophion/gtk_terminal.py into ophion/gtkui/ behind an alias shim | ok | 1892 passed, 1 skipped |
| fd9bce0 | refactor(4.3.6): move ophion/gtk_app.py into ophion/gtkui/ behind an alias shim | FAILED | 2 failed, 1890 passed, 1 skipped |
| 5b0ea3c | Revert "refactor(4.3.6): move ophion/gtk_app.py into ophion/gtkui/ behind an alias shim" | (revert) | — |
| 2b4a6b5 | refactor(4.2r): break the tree/favorites/sidebar import cycle (retry) | ok | 1892 passed, 1 skipped |
| 325e1a9 | refactor(4.3.6r): move ophion/gtk_app.py into ophion/gtkui/ behind an alias shim (retry) | ok | 1892 passed, 1 skipped |
| 5e906ae | refactor(4.4): architecture doc | docs only; covered by the phase-end gate on 9f7f331 | — |
| 9f7f331 | refactor(4.5): patch checks for the relocated modules | `--phase-end`: ok (snapshots, benchmarks) | 1892 passed, 1 skipped |

## Gate failures, reverts and retries (R13)

1. **4.1g (c27e347).** `test_favorites_ui::…::test_starring_never_rebuilds_and_stays_fast` failed. It is a
   wall-clock test (the minimum of 3 runs must stay under 5 ms) and passed 5 of 5 times alone. The commit only
   changed `multirun`'s controller, and the machine was busy with other programs.
   * Reverted (7606a4b) and recorded in `baseline.md` (4.1g.0).
   * Retried once as 4.1g2, unchanged: one controller is the smallest step. Green.
2. **4.2 (abae8f2).** `test_dialog_sweep::…::test_fixed_content_fits_the_standard_width_too` failed; it passed 3
   of 3 times alone.
   * Reverted (3a3580b) and recorded (4.2.0).
   * The retry was meant to be committed right after that, but its commit command failed silently in my chained
     script, and the change stayed **uncommitted** in the working tree. **So the gates of 4.3.0 to 4.3.5 ran with
     it present.**
   * It was then committed as 4.2r (2b4a6b5). Its tree is exactly the one the 4.3.5 gate tested (`git diff
     c73219b 2b4a6b5` shows only the four 4.2 files), and its own gate was green.
   * The committed trees of 4.3.0–4.3.4, without the 4.2 change, were not gated individually. The 4.2 change is
     independent of them (another module, a function move).
3. **4.3.6 (fd9bce0), a real failure.** `test_rename_guard` failed because `tests/rename_allowlist.txt` names the
   file that holds the CSS widget name `ssh-manager-window`, and the file had moved.
   * Reverted (5b0ea3c).
   * Retried as 4.3.6r with the path updated (R4 (b), `test-edits.md`). Green.

Phases 3 and 4 have now seen three different full-suite flakes: pane clicks, favorites timing and the dialog
sweep. Each failed once, passed alone, and was recorded in `baseline.md`. All happened while the machine ran
other heavy programs. They are worth watching; the gate names failing tests now.

## Tooling fixes found on the way

* `tools/refactor_forward.py` put its import inside a parenthesised multi-line import in `tree.py`. ruff caught
  it before any commit; fixed in 4.1u.0.

## Benchmarks (R10) and snapshots (R11)

The phase-end gate (9f7f331) passed both. Recorded right after it (`pre-refactor` → now, median of 7 alternating
rounds), every metric is within ±3.5 %:

| Operation | pre-refactor ms | now ms |
|---|---|---|
| startup (main window, 1,200 hosts, best of 5) | 105.2 | 106.5 |
| startup (new window) | 315.5 | 315.1 |
| search typing (5 keystrokes) | 701.5 | 707.0 |
| move host (there and back) | 497.7 | 495.6 |
| add host → rebuild → select | 311.0 | 311.4 |
| tree.rebuild() / (refresh=True) | 138.0 / 183.5 | 136.0 / 183.1 |
| manager.refresh | 43.8 | 43.2 |
| Preferences dialog | 142.0 | 143.3 |

Every GTK commit's gate rendered the UI snapshots, and all were within tolerance.

## Test edits (R4)

See `test-edits.md`. Both are R4 (b) path updates: the moved file's text cannot stay at the old path.
* `tests/test_local_terminal.py` reads `ophion/gtkui/gtk_terminal.py` (4.3.5).
* `tests/rename_allowlist.txt` names `ophion/gtkui/gtk_app.py` (4.3.6r).

New tests: `tests/test_controller_base.py` (4) and `tests/refactor/test_alias_shims.py` (2).

## Found bugs (R3)

None new.

## Deviations

1. **The forwarded set.** It is the spec's list plus `notify_info` and `notify_warning`. Bare references and
   assignments were not rewritten (see 4.1).
2. **Two modules were not relocated:** `config_viewer` and `rdp/engines` (reasons above). The spec allows leaving
   `rdp/engines`; `config_viewer` is GTK-free at module level.
3. **Three cycles were left.** Each needs more than a mechanical move.
4. **4.3.0–4.3.4 were not gated as committed** (see failure 2).
5. **GType names of classes without `__gtype_name__`** derive from the module path, so they changed with the
   moves. Nothing in the app uses them; the CSS uses widget names and classes, and the snapshots match.
6. **The logger names were pinned to their old strings**, so log output and filters are unchanged.

## Follow-ups

* `notify_info` / `notify_warning` from controllers have no test that observes them.
* Possible later forwarders: `_confirm` (it clashes with existing `confirm` attributes), `_prompt_text` and
  `_sidebar`.
* The three remaining cycles.
* The alias shims can go once nothing imports the old paths. That includes packaging tests and the
  benchmark/snapshot tools, which must also run against the pre-refactor tree.
* Carried over: found-bugs #3, #5 and #6, the `has_store()` call sites, `ophion/launcher.py`, and the stale comment
  in `inventory/manager.py:75`.
