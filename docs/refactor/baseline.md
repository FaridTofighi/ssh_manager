# Refactor baseline (Phase −1: the safety net)

The state the refactor starts from, and the net that must notice any behaviour change. Branch
`refactor/architecture`, starting commit tag `pre-refactor` (`83b820e`). No production code changes in this
phase: only `tools/`, `tests/refactor/` and `docs/refactor/`.

## Environment

| | |
|---|---|
| Python | 3.13.5 |
| GTK | 3.24.49 (`libgtk-3-0t64` 3.24.49-3) |
| VTE | 0.80.1 (`gir1.2-vte-2.91` 0.80.1-1) |
| PyGObject | 3.50.0 |
| paramiko / cryptography / pytest | 3.5.1 / 43.0.0 / 8.4.2 |
| X server for tests | Xvfb 21.1.16 through `tools/run_gtk_tests.py` (1920 × 1200, 96 dpi, Adwaita, Sans 10) |
| Not installed | `coverage` (see deviations), `shellcheck` |

## Test suite at the baseline (§2.1)

Three runs of the full suite with `tools/run_gtk_tests.py` in a checkout of `pre-refactor`:

| Run | Collected | Passed | Skipped | Failed | xfail | Wall time |
|---|---|---|---|---|---|---|
| 1 | 1748 | 1747 | 1 | 0 | 0 | 455 s |
| 2 | 1748 | 1747 | 1 | 0 | 0 | 455 s |
| 3 | 1748 | 1747 | 1 | 0 | 0 | 455 s |

- The skip: `tests/test_installer.py:56` (shellcheck is not installed; `bash -n` passed).
- **Flaky tests: none.** The per-test results of the three runs are identical (and of three more runs
  of a `git archive` export of the same commit, where three app-icon tests skip as "not a git checkout":
  1744 passed, 4 skipped, identical again).
- Machine-readable: `tests/refactor/baseline_counts.json` (the gate's floor: passed ≥ 1747).
- With the safety net in place the suite has **1775 passed, 1 skipped** (28 new tests under
  `tests/refactor/`).

## Architecture metrics (§2.2): `tools/arch_metrics.py` → `tests/refactor/metrics_baseline.json`

AST only, nothing imported. Compared with Appendix A:

| Item | Appendix A | Measured | Note |
|---|---|---|---|
| Modules / lines of `ophion/` | 238 / ≈ 68 900 | 238 / 68 904 | |
| `TerminalTab` | 2123 lines, 174 methods | 2123, 174 | |
| `TerminalNotebook` | 1187, 120 | 1187, 120 | |
| `RdpSessionTab` / `FileBrowserTab` / `SSHManagerWindow` | 1286 / 942 / 727 | 1286 / 942 / 727 | |
| `ui.py` / `SSHManagerApp` | 1912 / 1477 | 1912 / 1477 | |
| Runtime import cycles | 4 SCCs, no module-level cycle | the same 4, none at module level | `theme.accent↔theme.tokens`, `config_viewer↔gtkui.dialogs.config_viewer`, `gtk_terminal↔gtkui.local_terminal`, `controllers.tree↔views.favorites↔views.sidebar` |
| Core modules importing `gi` / `gtkui` | 14 listed | 11 at module level, 15 at any level | the appendix's list includes function-level imports; the 15th is `legacy_paths` (inside a function) |
| `except Exception` | 204 | 204 | |
| … whose body is only `pass` | 49 | **55** | the appendix used a text search (`except Exception:` newline `pass`), which misses six handlers with a comment on the `except` line (`connector.py:461`, `:472`, `credentials.py:222`, `gtk_terminal.py:720`, `gtkui/theme/loader.py:149`, `secure_store.py:55`). The AST count is the baseline. |
| Modules using `threading.Thread` | 24 | 24 | |
| `Thread` / `idle_add` / `timeout_add` uses | 164 | 158 (code), 165 (all text) | the AST counts code only; the other 7 are mentions in docstrings and comments; no definition gives exactly 164 |
| `win._<name>` in `gtkui/controllers` | `_notify` 93, `_settings` 49, `_credential_store` 34, `_log_event` 29, `_ui` 23, `_notify_error` 21, `_secure_store` 19, `_save_ui_state` 17 | the same; 361 in all (23 names) | |
| `getattr(…manager, "store", None)` | — | 10 | |
| Classes over 600 lines | — | 12 | |
| Functions over 100 lines | — | 16 | |

## API surface (§2.3): `tools/api_surface.py` → `tests/refactor/api_surface.json`

240 modules (`ophion/` and the `ssh_manager` shim), 6 277 top-level names (including names bound by
imports), 479 classes with 7 298 members (methods with their signatures, class attributes, `self.<name>`
attributes; underscore names included). `tests/refactor/test_api_surface.py`: the current surface contains the
snapshot; the allowlist `tests/refactor/api_allowlist.txt` is empty. String patch targets
(`tests/refactor/test_patch_targets.py`): 92 distinct targets in 182 uses, all resolve; one is patched with
`create=True` and intercepts nothing (`found-bugs.md` #1).

## Characterization tests (§2.4): `tests/refactor/`, goldens in `tests/refactor/golden/`

Goldens are written once on the baseline (`OPHION_UPDATE_GOLDENS=1`) and compared afterwards; each was run
at least twice more without a difference, alone and in the full suite.

| Area | Test | What is pinned |
|---|---|---|
| Spawn plan (1) | `test_spawn_golden.py` | 15 host cases (credential / prompted / legacy password, without sshpass, key file, agent, ProxyJump, ProxyCommand, forwards, extra options, `PermitLocalCommand no`, own `LocalCommand`, alias only, profile env), the split pane, the local shell, protocols: path (pre-flight / spawn / prompt), argv, env **in order**, spawn and pty flags, log lines; R8 asserted for each |
| Auth / host keys (2) | `test_auth_golden.py` | the 5 `ssh_output` captures and 6 typical messages through `classify_exit` (exit 0, 5, 6, 255, killed), `detect_changed` / `detect_unknown`, prompts; a real tab ending with each code after that output: status, banner, log, retry, host-key bar, `session-closed` |
| Connection order (3, R7) | `test_connect_order.py` | the ordered `connect` / `connect_after` calls on the window (6), the notebook (1), a tab (6) and its terminals (14, then 12 for a split) |
| Broadcast (4) | `test_broadcast_characterization.py` | typing mirrored to the included, connected sessions (off / on / excluded / disconnected), `close_current`, the Paramiko remote close; `q` / `r` / Close / chips were already covered (`test_broadcast_ended.py` and others) |
| Tiles (5) | `test_tile_geometry_golden.py` | 1, 2, 4, 7 sessions in both densities: tile frames, header buttons, the window a press reaches at the zoom button's centre and 3 px inside each edge (all 75 on the button's own input window), and a zoomed tile |
| Persistence (6) | `test_persistence_golden.py` | `settings.json`, `ui_state.json`, `smart_groups.json` round trips; the populated database (schema, counts, `user_version` 2, content); plain and encrypted `.ophion` import and re-export; keybox, `passwords.json`, `macros.enc` with the known master password; frozen identifiers (keybox and export formats, schema version, keyring service, HKDF info) |
| Security (R8) | `test_security_invariants.py` | `aead.py`, `keybox.py`, `secure_store.py`, `unlock.py` byte-identical to the tag; no passphrase in error texts |

Fixtures (inputs written once by `tests/refactor/make_fixtures.py`) are in `tests/refactor/fixtures/`.

### Coverage (7): `tools/line_coverage.py` → `tests/refactor/coverage_baseline.json`

| Area | Lines run / executable |
|---|---|
| `gtk_terminal.py` | 2367 / 2828 (83.7 %) |
| `gtk_app.py` | 650 / 797 (81.6 %) |
| `gtkui/controllers/*` | 5546 / 7189 (77.1 %) |
| `inventory/*` | 1138 / 1280 (88.9 %) |
| `gtkui/controllers/native_transfer.py` | 164 / 222 (73.9 %) |

Per function in the JSON; per method of `TerminalTab` / `TerminalNotebook` in `terminal-inventory.md`
(147 of 174 and 97 of 120 methods run by a test at the baseline, before the broadcast tests were added). Of the
broadcast-area methods without a test, `feed_input`, `close_current` and `_on_paramiko_remote_closed` are now
covered; `_on_reconnect_clicked` and `_on_close_button_clicked` are **connected nowhere** (dead handlers at the
baseline; Phase 0 decides).

## The gate (§2.7): `tools/refactor_gate.sh`

| Step | Tool | Time |
|---|---|---|
| 1 compileall | `python3 -m compileall` | 1 s |
| 2 patch targets | `tests/refactor/test_patch_targets.py` | 2 s |
| 3 API surface | `tools/api_surface.py --check` | 1 s |
| 4 ratchets | `tools/arch_metrics.py --check` | 2 s |
| 5 full suite | `tools/run_gtk_tests.py` (floor 1747 passed) | 485 s |
| 6 security | `test_security_invariants`, the spawn and persistence goldens, 10 existing security test files | 10 s |
| 7 cross-version | `tools/refactor_crossversion.sh` | 3 s |
| 8 smoke | `tools/refactor_smoke.sh` | 8 s |
| 9 snapshots | `tools/refactor_snapshots.py` (with `--snapshots`, `--phase-end`, or a GTK change in the last commit) | 71 s |
| 10 benchmarks | `tools/refactor_bench.py check` (with `--phase-end`) | 97 s |

On the safety-net commit `8f881ef` with `--phase-end`: **all ten steps ok, 11 min 20 s**.

## Deviations from the phase document

1. **Coverage without `coverage`.** It is not installed and the refactor adds no dependency (nothing is
   downloaded): `tools/line_coverage.py` is a pytest plugin on `sys.monitoring` (Python 3.12+, standard
   library) that records executed lines of the watched files, threads included.
2. **AppImage smoke skipped** ("skipped: tooling"): `packaging/appimage/tests/smoke.sh` runs in fresh Docker /
   Podman containers it pulls, on an AppImage built from the tree; it runs only with `OPHION_SMOKE_APPIMAGE=1`.
3. **Smoke start through the tests' `WindowSandbox`**, not `python3 -m ophion`: the real start opens the unlock
   or first-run dialog and waits. The window is built as the app builds it, in a temporary HOME, shown ~5 s.
4. **Snapshots and benchmarks are compared with the tag, live.** Both export `pre-refactor` (`git archive`)
   and measure it next to the working tree, instead of committed images or numbers: two renders of unchanged
   code differ by up to 0.45 % of an image's bytes in about 17 of 118 images (times, paths, animation state
   rendered by `tools/ui_snapshots.py`, which this phase may not change), so the tolerance is 1 % per image;
   stored benchmark numbers drifted by 11–14 % on unchanged code, so the two builds are measured alternately
   (3 rounds, medians). A metric regresses at +10 % **and** +5 ms (operations of a few milliseconds vary more
   than 10 %). `tests/refactor/bench_baseline.json` records the baseline numbers.
5. **Stable names instead of line numbers in the connection-order golden:** a handler is named by
   `__name__` (`<lambda>` for lambdas), so a method moved to a helper class keeps its record while a reordered
   or dropped connection shows.
6. **The review document** `ophion-architecture-review-v2.md` is not in the repository; Appendix A of the
   phase document was used and re-verified (table above).

## What could not be made deterministic

Nothing in the characterization tests: two fixes were needed and are in place. The tile geometry depended
on whether an earlier test had loaded the app's stylesheet (the test now loads it at a fixed font size); the
auth captures must be read as bytes (raw terminal output). The UI snapshot noise above is handled by the
tolerance, not removed (the renderer is out of this phase's scope).

## The net detects damage (deliberate mutations)

Each mutation was applied to the working tree of `8f881ef` (the gate green on it), the full gate run, and the
file restored with `git checkout -- <file>` (the tree clean afterwards; a gate run on it is green again):

| Mutation | Change | Gate | Caught by |
|---|---|---|---|
| An argv flag | `ophion/ssh_command.py`: `port_flag="-p"` → `"-P"` in `build_ssh_command` | **red** (exit 1): steps 5 and 6 | suite: 18 failed (1757 passed), among them `test_spawn_golden` (`spawn_credential_password.json`, `spawn_secondary_pane.json`); security step: 2 failed |
| Two `connect` calls reordered | `ophion/gtk_terminal.py` `_connect_mouse`: `button-press-event` and `button-release-event` swapped | **red** (exit 1): step 5 | suite: 1 failed (1774 passed): `test_connect_order` (`connect_order.json`) |
| A colour key dropped | `ophion/gtkui/controllers/ui_state.py` `UiState.to_dict`: the `host_colors` entry removed | **red** (exit 1): steps 5, 6 and 7 | suite: 9 failed (1766 passed), among them `test_persistence_golden` (`persist_ui_state.json`); security step: 1 failed; cross-version: all three reads differ from the old build's |

Gate run times on the mutations: 644 s, 518 s and 517 s (steps 9 and 10 skipped: no GTK commit, not a phase end).

## Flaky tests found later (R13)

* **Phase 3, commit 85ee76b (3.5j), unidentified.** The gate's full suite reported 1 failed, 1885 passed. The
  four methods moved in that commit have their tests (`test_auth_flow`, `test_password_recovery`,
  `test_gtk_terminal_helpers`, `refactor/test_auth_golden`), and all 96 of them passed. A full-suite rerun on
  the same commit passed all 1886. The gate did not keep the failing test's name, so it cannot be
  named. Per R13 the commit was reverted (af3f18a) and retried in two smaller steps, not rerun until green.
  Since then the gate prints the names of failing tests (`pytest -rfE`), so a recurrence will be named here.
* **Phase 3, commit 90f93f0 (3.7a):
  `tests/test_gtkui_pane_clicks.py::PaneClickTests::test_split_middle_and_right_click_activate_and_reach_vte`.**
  It failed once in the gate's full suite (1 failed, 1885 passed). 3.7a only moved notebook broadcast methods.
  * Alone, the test passed 25 of 25 times on `refactor-phase-2-done` and 25 of 25 on 90f93f0.
  * The full suite passed with no failure in 3 alternating runs on each of the two trees.

  So it is rare and order- or timing-dependent. In Phases 0–2 (about 30 gates) it never failed; in Phase 3 two
  gates failed with one test each (this one and the unnamed one above, possibly the same). Per R13, 3.7a was
  reverted (21f14b2) and retried in two smaller steps; a second failure on that step stops the phase.
* **Phase 4, commit c27e347 (4.1g):
  `tests/test_favorites_ui.py::SectionPerformanceTests::test_starring_never_rebuilds_and_stays_fast`.**
  A wall-clock test: the minimum of 3 runs must stay under 5 ms. It failed once in the gate's full suite, on a
  commit that only changed `multirun`'s controller. Alone it passed 5 of 5 times. At the time the machine was
  busy with other programs (a web browser near 40 % CPU), and the gates' suite time had grown from 498 to 534 s.
  Per R13, 4.1g was reverted and retried once. The step was already one controller, so it could not be made
  smaller.
* **Phase 4, commit abae8f2 (4.2): `tests/test_dialog_sweep.py::DialogSweepTests::test_fixed_content_fits_the_standard_width_too`.**
  It failed once in the gate's full suite, on a commit that only moved `is_favorite_key` into a leaf module.
  Alone it passed 3 of 3 times. This is the third different full-suite flake in Phases 3–4 (with the pane-click
  and favorites-timing tests above), all while the machine ran other heavy programs. Per R13, 4.2 was reverted
  and retried once, unchanged; it is the smallest step there is.

## Package Q — mandatory static checks (2026-12-06, implementation pending acceptance)

The earlier refactor timings and report-only history above remain historical records. Package Q makes the existing Ruff/mypy scope mandatory; it does not expand that scope or replace the full gate with lint.

Authoritative local entry point, from the repository root:

```sh
bash tools/refactor_gate.sh --lint-only
```

It executes the same commands as mandatory full-gate stage11:

```sh
ruff check --no-cache ophion ssh_manager tools tests main.py
mypy --no-incremental --cache-dir=/dev/null
```

Both tools must succeed. Missing tools fail with exit127 and a required-tool diagnostic. Analyzer findings, execution errors and terminated analyzers remain failures; the first failing tool's status is retained by `--lint-only`, while the complete gate returns1 if any mandatory stage fails. Both analyzers are attempted, so one failure does not hide the other's diagnostics. Stage11 failure output is preserved in full rather than truncated to40 lines. Existing stages1–10, thresholds, API/architecture ratchets, optional AppImage policy and phase-end benchmark policy are unchanged.

Approved tool versions are Ruff0.14.2 and mypy1.18.2, now exact development-extra declarations in `pyproject.toml`. Runtime dependencies, Ruff E9/F rules, ignores/exclusions, Python3.10 target and the existing eight strict mypy modules are unchanged. These top-level declarations alone are **not a reproducible transitive lock**. Existing pytest/coverage declarations are not newly locked by this work.

**Dependency and CI prerequisite remains blocked:** `requirements-dev.lock` has not been created. Trusted artifact retrieval and temporary-environment installation approval is pending; no hashes have been invented and no package has been installed. The installed metadata identifies typing_extensions, mypy_extensions, pathspec, and conditional tomli for Python<3.11 as mypy dependencies. The conditional dependency must be covered for the supported Python3.10 policy even though this machine runs3.13.5. The current CI uses Ubuntu24.04's distribution Python and has no new version matrix.

Proposed installation, **not currently executable because the verified lock is absent**: create a temporary virtual environment with `python3 -m venv <temporary-directory>`, then use that environment's Python to run `-m pip install --require-hashes --only-binary=:all: -r requirements-dev.lock` once the verified lock exists. Do not install globally or change an existing Python environment. Use only the static-tool executables on PATH so the existing GTK tests keep their system Python/GI dependencies. Exact platform/artifact coverage and actual isolated-install evidence must be established before claiming reproducibility.

The GitHub workflow has deliberately not been wired to a missing/unverified lock. Its private-X test step remains unchanged; mandatory CI static installation/enforcement remains unfinished. Do not push or accept this partial Package Q state as complete. The new real-tool regression tests require working Ruff and mypy, so CI setup must be completed before the changed suite is ready for CI. No remote workflow was run.

`tests/test_refactor_gate.py` adds13 tests with21 exit-code scenarios: both tools succeed; configured violations; either/both missing; execution errors; terminated analyzers; complete-gate propagation/full diagnostics; unchanged unrelated stage failure and ordering/options; actual Ruff F821 and mypy return-value errors on synthetic copies of the existing configured scope. Controlled tool stubs test shell propagation, not analyzer correctness. Real-tool fixtures preserve the invoking interpreter's user package base when a synthetic HOME is active, without restoring a real profile or altering the existing snapshot fixtures. Missing required analyzers are failures, not test skips.

Validation evidence and the failed first full run are retained outside Git at `/home/farid/Documents/ophion-evidence/package-q-20261205/`. Consult [development state](../development-state.md) for the latest complete-gate result and remaining blockers. No static rule, historical visual threshold, source archive or one-time historical Markdown exception has been changed or made permanent.

## Package Q completion — locked static toolchain (2026-12-06)

This section supersedes the dependency/CI blockers in the preceding historical Package Q checkpoint. Owner authorization now permits official PyPI metadata/artifacts and disposable isolated installations. No runtime dependency, analyzer scope, original test, baseline or application code is changed.

### Authoritative checks and installation

Use `bash tools/refactor_gate.sh --lint-only` locally and in CI. It runs exactly `ruff check --no-cache ophion ssh_manager tools tests main.py` and `mypy --no-incremental --cache-dir=/dev/null` with the existing `pyproject.toml` settings. Stage11 of the complete gate is mandatory. Both tools must complete successfully; missing tools return127, unexpected versions return2, execution/version-probe failures retain their status, and terminated subprocesses cannot become success. Both analyzers are attempted and the first failure is retained. Static-stage failure causes enclosing gate exit1 with complete diagnostics. No automatic installation occurs.

The approved versions are Ruff0.14.2 and mypy1.18.2; exact version output is checked before analysis (mypy compiled yes/no are supported). Development extras retain these primary pins. The separate `requirements-dev.lock` covers only the static toolchain, not pytest, coverage, application runtime or a complete development environment.

Create a disposable environment and expose only the analyzer executables, preserving system Python for GTK/GI:

```sh
static_root=$(mktemp -d /tmp/ophion-static.XXXXXX)
python3 -m venv "$static_root/venv"
PIP_CONFIG_FILE=/dev/null "$static_root/venv/bin/python" -m pip --isolated install \
  --index-url https://pypi.org/simple --require-hashes --only-binary=:all: -r requirements-dev.lock
"$static_root/venv/bin/python" -m pip check
mkdir "$static_root/bin"
ln -s "$static_root/venv/bin/ruff" "$static_root/bin/ruff"
ln -s "$static_root/venv/bin/mypy" "$static_root/bin/mypy"
PATH="$static_root/bin:$PATH" bash tools/refactor_gate.sh --lint-only
PATH="$static_root/bin:$PATH" bash tools/refactor_gate.sh --snapshots
```

Do not activate this venv over the GTK interpreter. Retain its path for subsequent commands; remove only an environment you created after preserving necessary evidence. Installation needs approved network access, or replace the index argument with `--no-index --find-links <verified-wheel-directory>` for offline installation. No package or bootstrap upgrade is implicit.

### Lock provenance and scope

Locked packages: Ruff0.14.2, mypy1.18.2, typing_extensions4.13.2, mypy_extensions1.1.0, pathspec0.12.1, and tomli2.2.1 only when `python_version < "3.11"`. The first three transitives preserve the previously validated installed versions; tomli uses the version already present in the existing AppImage build lock and satisfies mypy's conditional dependency. Optional mypy extras are not enabled.

Scope: ordinary CPython3.10–3.14, Linuxx86_64, compatible manylinux/glibc>=2.17 wheel tags. This is artifact coverage, not an expansion of Ophion's runtime policy or proof of every platform's execution. Windows, macOS, ARM, musl and free-threaded interpreters are outside this lock's tested/artifact scope; do not silently substitute packages or source builds.

Generation procedure: retrieve `https://pypi.org/pypi/<package>/<exact-version>/json` for the six versions; select the one Linuxx86_64 Ruff wheel, compiled mypy wheels for cp310–cp314 and four universal transitive wheels; download only their official `files.pythonhosted.org` URLs with TLS validation; verify size and SHA-256 against the published metadata; inspect each wheel's `METADATA`/`WHEEL` (`Requires-Python`, `Requires-Dist`, markers, name/version and tags); evaluate mypy's base dependency closure per interpreter; emit exact pins, the conditional tomli marker and only the ten verified hashes. Do not infer hashes from filenames or include unverified artifacts. Preserve provenance and repeat this review for any future version update; no new package manager is needed.

Actual installation/execution passed on Python3.13.5 (venv pip25.1.1) and the already cached official Python3.10.22 interpreter (venv pip23.0.1, network disabled). Both used isolated environments with user-site packages disabled. Python3.10 actually installed conditional tomli. Python3.11/3.12/3.14 metadata and offline binary resolution passed; runtime execution remains UNVERIFIED. The existing CI installs Ubuntu24.04's distribution Python (3.12 series); its actual remote patch version and CI execution remain UNVERIFIED. CI logs interpreter/GI provenance rather than substituting a new interpreter policy. Bootstrap tools are recorded, not upgraded or included as analyzer runtime dependencies.

Fresh online and offline installs on3.13 passed `pip check`, exact tool versions and configured analysis. A deliberately invalid hash in a temporary lock copy failed installation with exit1. Original lock unchanged. A separate local execution of the actual applied CI installation fragment downloaded from official PyPI and passed. No global/user installation occurred.

### CI, regression evidence and limits

The existing Ubuntu container, triggers, permissions, system packages, checkout and private-X suite are preserved. The workflow installs the hash-locked wheel toolchain in `$RUNNER_TEMP/ophion-static-quality`, verifies dependencies, adds only two analyzer symlinks through `GITHUB_PATH`, and runs the shared mandatory `--lint-only` entry point before the unchanged test command. There is no `continue-on-error` or permissive fallback. The suite can find the real analyzers without replacing system Python/GI.

`tests/test_refactor_gate.py` now provides17 additive tests with29 exit scenarios. The original13 Q tests remain; four additions cover exact-version mismatch/prefix rejection, version-probe errors, probe termination and supported noncompiled mypy output. Controlled stubs verify shell behavior; actual approved tools separately verify configured F821 and mypy return-value failures. Existing non-Q assertions are unchanged. The synthetic-HOME fixture preserves `site.getuserbase()` for the earlier user-installed case, but fresh-environment tests with `PYTHONNOUSERSITE=1` demonstrate no dependency on that fallback or developer-installed analyzers. No original GTK isolation fixture changed. This records the meaningful Q test edits and rationale without altering unrelated test contracts.

Evidence: `/home/farid/Documents/ophion-evidence/package-q-20261205/completion-20261206/`. Retained metadata, wheels, extraction/generation scripts, hashes, exact commands, exits, wheel compatibility, installation reports, negative cases, CI fragments and interpreter paths make the procedure reproducible. The first timed-out wheel download is retained; a bounded retry verified the unfinished downloads. The earlier synthetic-HOME full-suite failure and corrected partial gate remain historical evidence in the parent directory. Current final-gate results and limitations are recorded in development state and the completion report. Local YAML/structure and shell-fragment checks do not constitute remote CI execution; actionlint is unavailable. Historical Relay remains FAIL with owner disposition; no visual reference or policy changed.

## Explicit feature snapshot references — Step9 preparation (2026-12-07)

The owner approved the corrected Step9 layout and exact no-Favorites/tree-crop geometry, **not** a new
reference set. Historical Relay and `pre-refactor` references remain unchanged. The default command remains
`bash tools/refactor_gate.sh --snapshots`; historical failures are still reported.

The optional `--snapshot-reference=<full-40-character-commit>` gate argument delegates to
`tools/refactor_snapshots.py check --tag <commit>`. It does not approve that commit. Before export/render,
`tools/snapshot_reference.py` requires an owner approval recorded in the current committed HEAD at
`tests/refactor/snapshot-references.json` (version1; `references[commit]` must contain
`decision: "owner-approved"`, nonempty `provenance`, and `manifest_sha256`). The corresponding committed
`tests/refactor/snapshot-manifests/<commit>.json` must match that SHA-256 and contain version1,
`source_commit`, and `images`: exactly the existing118 PNG names, each with SHA-256, width and height.
No approval record or approved manifest has been added during preparation.

Branches, abbreviated hashes, unknown commits, absent/unapproved records, malformed or mismatched manifests,
incomplete/extra scenes, failed export/render, or regenerated reference bytes/dimensions differing from the
approved manifest fail closed. Working-tree approval files are not trusted. Git-recorded owner provenance
is an engineering governance boundary, not cryptographic authentication of the owner. The existing pixel
comparison,1% tolerance and exact dimensions are unchanged; the current render is never used as a fallback
reference. Package Q static checks are unchanged.

Strict image integrity also requires reproducible reference generation. The ten targeted file-browser/log
and reconnect scenes now have fixed synthetic paths/mtimes/log clocks and a fixture-local paused initial
phase of the **active, visible** Gtk.Spinner. Production animation is unchanged. Repeated capture tests
assert backend rows/sizes/permissions, log content/times, spinner state and byte equality. Six other scenes
still display variable fixture paths or clock text (Config Viewer, four MobaXterm review/result scenes,
and dark popovers). They remain below the old pixel tolerance but cannot satisfy strict image hashes;
further bounded fixture authorization is required before approving a feature manifest.

Bootstrap proposal, not executed: after final fixture/candidate review and explicit Git authorization,
create a provisional engineering source commit F from the hash-verified candidate. Record all pre-commit
checks and the known historical comparison outcome; do not call Step9 accepted. Export F and verify the
complete candidate manifest under the documented capture environment. With explicit owner approval, create
a separate approval-only commit containing F's approval record and manifest. Run the complete mandatory
gate with `--snapshots --snapshot-reference=F`; separately retain the default historical comparison.
On failure retain both commits/evidence, stop acceptance, and use ordinary reviewed corrective commits;
never amend/reset or silently replace references. Any changed reference source/image needs new approval.


### Six-fixture follow-up and strict integrity stop — 2026-12-07

The previously reported six path/clock residuals are corrected in tooling only. Three independent captures
and both full sets match those six exactly; the earlier ten remain byte-identical. Full-set reproducibility
is still BLOCKED:117/118 match, but `compact-session-light.png` differs in its inactive-tab header. The1%
comparator passes this small difference; strict image integrity correctly fails. Neither policy is changed.
No extra-scene fix or candidate approval occurred. Exact evidence is in development state and the external
`step9-final-candidate` report. Original and superseded comparisons remain preserved.

After a separately approved deterministic-source bootstrap, future work explicitly supplies the current
approved full40-character F through the existing `--snapshot-reference=<F>` option. Record that identity in
development state and resolve it against the committed approval record; do not introduce a mutable `latest`
alias or change the historical default. Ordinary source changes compare against the same approved F and do
not themselves require reference reapproval. Intentional reference/source-image evolution does. No F/A Git
operation or reference approval is authorized at this checkpoint.


### Session fixture readiness and final candidate — 2026-12-07

Controlled VTE output-before/after-focus ordering reproduced the two prior session PNGs exactly. Only
`compact-session-light` now selects its active tab before feeding the same prompts and waits boundedly for
both contents plus real inactive activity before capture. No application, comparator or reference policy
change. Five independent session captures and two complete118-image renders are byte-identical; strict
manifest passes. All images match the previous first candidate, so its73 historical failures remain.

Candidate is UNAPPROVED and ready for owner review. Source F, approval A, complete explicit-reference gate
and final Step9 acceptance remain future authorized steps. No current working-tree approval record exists.
Historical default/Relay disposition,1% threshold, dimensions and masks remain unchanged. The preceding
blocked records and failed probes are retained; this checkpoint supersedes only the identified fixture blocker.

## AAE artifact references and mandatory current-design selection — 2026-12-07

The owner authorized separating stored-reference integrity from regeneration repeatability.
Earlier regenerated-reference proposals and failures above remain historical evidence.
No reference image set is approved or activated by this implementation change.

The normal local/CI milestone invocation is `bash tools/refactor_gate.sh --snapshots`.
Its visual stage runs `python3 tools/refactor_snapshots.py check --approved`: the
committed approval registry must select an approved full source commit. Missing
approval fails closed. CI runs this same gate, including the private-X full suite,
security, API/architecture, compatibility, smoke and mandatory locked Ruff/mypy
checks. Checkout includes history for immutable source provenance. The Ubuntu24.04
system interpreter/GTK policy and isolated static-tool installation remain intact.
CI rendering compatibility must be established by an actual run; local Debian
results do not establish remote CI PASS.

Storage is a ZIP of exactly the118 existing root-level PNG scene filenames at
`tests/refactor/snapshot-artifacts/<full-source-commit>.zip`, committed in Git.
PNG compression already makes this a bounded artifact; no LFS, service or runtime
package is needed. Only owner-approved sets are committed as references. Detailed
candidate evidence remains external until approval.

The existing `tests/refactor/snapshot-references.json` version1 registry retains
`references[<source>]` with `decision: owner-approved`, recorded `provenance` and
`manifest_sha256`. It additionally selects `active_source` as a full40-hex commit.
The hash-bound `tests/refactor/snapshot-manifests/<source>.json` version2 contains
`source_commit`, `artifact: {path, sha256}` and the existing exact118 `images`
entries (`sha256`, `width`, `height`). Paths are canonical, not arbitrary input.
All registry, manifest and ZIP bytes are read from committed HEAD, never an
uncommitted working-file substitute. Missing source objects, approval, manifest,
ZIP, inventory entries, incorrect hashes/dimensions, duplicate names and symlink
entries fail before current rendering. There is no regeneration fallback.

Artifact verification establishes authenticity of the approved bytes. The current
controlled render is still subject to exact dimensions, the unchanged1% comparator
and unchanged masks. It is not required to reproduce the approved PNG byte hash.
This does not waive genuine visual differences or automatically approve candidates.

Explicit historical comparison remains available, with actual old failures retained:
`python3 tools/refactor_snapshots.py check --tag pre-refactor`, also the standalone
CLI default; or `bash tools/refactor_gate.sh --snapshot-reference=pre-refactor`.
Explicit approved identities remain available through `--tag <full-source-commit>`
and the gate's `--snapshot-reference=<full-source-commit>`. Version1 approved
source-regeneration manifests remain supported with their original strict checks.
Normal current-development validation must not substitute a historical invocation
for the approved active reference.

Diagnostic source reproduction uses
`python3 tools/refactor_snapshots.py regenerate --tag <full-source-commit> --output <new-directory>`.
It exports the exact source and compares the render to the authenticated artifact
with the same visual comparator; it does not authenticate the artifact by insisting
on regenerated byte identity. It cannot promote, rewrite or activate any reference.

Future approval procedure: freeze a complete candidate and technical manifest,
record its validated provisional source commit, obtain explicit owner approval of
that exact image set, then separately commit its ZIP, hash-bound manifest and
approval/active-selection record. Verify in a clean checkout and run the complete
mandatory gate. Ordinary development reuses that committed selection without
reapproving the baseline. Changed references require another explicit owner decision.
The old F candidate remains preserved but superseded for activation. No active
reference exists yet, so a successful nonvisual milestone is not a full-gate PASS.

CI explicitly installs the test-rendering font families (Inter, DejaVu, Noto and
Cantarell) through Ubuntu's existing system-package step and sets `C.UTF-8` /
`Asia/Tehran`, matching the candidate's family and clock choices. No host package
or application runtime dependency is added. Font and GTK/Pango/Cairo builds still
differ between Debian and Ubuntu; matching family names does not prove pixel
compatibility. The actual remote render remains UNVERIFIED until separately
executed, and any comparator failure remains mandatory rather than waived.


### AAE Mission02 approved artifact activation — 2026-12-07

Owner approval now selects full source `a57985e9963def1fbcc515562467ad2307c2aa4c`.
The committed registry records the exact scoped decision and approved hashes; its
version2 manifest and9,230,308-byte ZIP are copied unchanged from reviewed evidence.
Normal local/CI `bash tools/refactor_gate.sh --snapshots` uses this committed active
selection. Exact118 image integrity precedes the unchanged1% visual comparison.
No current-image promotion or regeneration-authenticity requirement is introduced.
Earlier absent-reference and historical failure records above remain historical.
Activation alone does not establish full-gate or remote CI success; actual results
and final Step9 disposition are recorded in development state and the Mission02 report.

### Recovery candidate preparation — 2026-12-12, not activated

The owner accepted34 application-review items at `3d26e2b4112e23c535c55ae3625959ffbca5186c`
and separately authorized candidate generation/full validation. Activation remains
unauthorized. Existing approved source `a57985e9963def1fbcc515562467ad2307c2aa4c`,
its ZIP/manifest/approval registry and comparator remain unchanged.

The candidate preserves the exact118-scene version2 artifact/manifest contract.
An additional64-scene supplement uses the same `ui_snapshots` capture architecture,
opt-in `run(..., recovery=True)` and synthetic public metadata with operation guards.
It covers16 management/configuration/operations states in Light/Dark and both densities.
It is separate evidence, not an expanded approved registry or alternate comparator.
Default CLI and all existing scenarios are retained. Any future CI approval-schema
extension for supplementary coverage needs an explicit governed decision.

Capture provenance binds exact accepted product bytes to a read-only archive and
hashed tooling overlay from `85f10f0`; current post-review product fixes are excluded.
`Gtk.Container.add` avoids invoking a dialog's domain Add method when restoring its
capture container. The Sidebar fixture triggers GTK's actual overlay fade through a
one-pixel adjustment and restores the exact original scroll in finally; the existing
mapped/full-opacity readiness predicate is unchanged. Initial missing-scene evidence
is retained. Successful scene generation does not dismiss GDK warnings or establish
that all pixel differences are intended.

External candidate review package, hashes, full inventory and comparison classification:
`/home/farid/Documents/ophion-evidence/ui-final-acceptance-20261212/`.
Do not activate this source-bound candidate as if it included later footer/popover/
recording-status corrections. Those need scoped reacceptance and an appropriate
subsequent candidate disposition. Full mandatory validation is not green.

### Engineering stabilization evidence — 2026-12-12

The historical benchmark remains seven alternating reference/current rounds,
five samples per Inventory operation, best-of-five startup, and the unchanged
conjunction of more than 10% and more than 5ms regression. Optional
`OPHION_BENCH_REPORT=/absolute/new-report.json` retains all round measurements,
medians and the same verdict from `tools/refactor_bench.py check`; it does not
replace the stored baseline, alter sampling or waive a failure. Use a new external
path for each run and avoid concurrent heavyweight validation. Controlled four-source
attribution and the final gate's raw rounds are in the external stabilization evidence.

Snapshot tooling now waits for actual native paint after restoring overlay-scrollbar
positions and preserves GtkPopover ownership when moving content to an offscreen
window. Success and exception paths restore anchors, visibility and action ownership.
Native critical diagnostics are not suppressed. The 118 legacy and 64 opt-in supplemental
scenarios, three-process byte-equality checks, comparator, masks and approved artifacts
remain unchanged. The historical tree-crop dimension assertion is retained pending
an explicit owner contract decision; current narrower content includes an Activity Rail
within the same total Sidebar allocation.

Do not use `regenerate --tag` as an unapproved-candidate generator: that command
reproduces an already approved source. A future candidate must render a verified
immutable archive of its exact corrected source through the existing renderer,
authenticate its draft manifest and ZIP, and remain explicitly unapproved until the
owner makes a separate activation decision. Engineering blockers and scoped owner
reacceptance precede a new consolidated candidate. The older 182-image package remains
bound to `3d26e2b` and is not relabeled as the stabilized implementation.

Evidence and the proposed, unexecuted candidate/integration procedure:
`/home/farid/Documents/ophion-evidence/engineering-stabilization-20261212/`.
