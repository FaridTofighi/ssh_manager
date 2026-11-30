# Test edits (R4)

Allowed edits of existing tests: (a) deleting tests of code deleted in step 0.1 (the legacy Textual UI),
(b) mechanical import-path / patch-target updates when a symbol moved and no shim can keep the old path,
(c) new tests. Every (a) and (b) edit is listed here with its justification and commit.

## Phase −1 (safety net)

No existing test was edited, removed, skipped or loosened. Only new tests were added, all under
`tests/refactor/` (see `baseline.md`).

## Phase 0 (cleanup and layer boundaries)

| Commit | Edit | Kind | Justification |
|---|---|---|---|
| `refactor(0.1)` | deleted `tests/test_ui_helpers.py` (4 tests: `parse_extra_options` / `format_extra_options` of `ophion/ui.py`) | R4 (a) | The tests exercised only the legacy Textual UI, deleted in the same commit. `baseline_counts.json` `removed_legacy_tests` 0 → 4. |

Follow-up (not done in 0.1): `ophion/launcher.py` (`ConnectionLauncher`) was used only by the deleted
`ophion/main.py`; it stays because it is still exported from `ophion/__init__.py` (`_EXPORTS`), so removing it
would shrink the API surface. `docs/rename-audit.md` still mentions the Textual UI: it is a historical audit and
is left as written.

| Commit | Edit | Kind | Justification |
|---|---|---|---|
| `refactor(0.2)` | `tests/rename_allowlist.txt` row 19: `ophion/gtkui/i18n.py` → `ophion/i18n.py` (same literal `ssh-manager`, same reason) | R4 (b) | `DOMAIN = "ssh-manager"` moved with `git mv`; the shim imports it instead of repeating the literal, so the row must name the file that holds it. `tests/test_rename_guard.py` itself is unchanged. |

## Phase 1 (contracts)

| Commit | Edit | Kind | Justification |
|---|---|---|---|
| `refactor(1.2a.1)` | `tests/test_architecture_boundaries.py`: the class-size ratchet (d) also reads `tests/refactor/class_growth_allowlist.txt` (a class may exceed its baseline size only to exactly its allowlisted size); four new non-vacuity cases | owner's decision | Step 1.2 must add fields to `UiState` and code to `ColorController`, which the ratchet forbade (1.2a failed the gate on it and was reverted, R13). The owner chose a justified per-class allowlist over loosening the rule; every other class keeps the strict ratchet, and an exceeded, oversized or stale entry fails. The same rule is in `tools/arch_metrics.py --check` (gate step 4). |

## Phase 3 (terminal split)

| Commit | Edit | Kind | Justification |
|---|---|---|---|
| `refactor(3.7j.0)` | `tests/test_local_terminal.py::test_the_local_tab_has_everything_the_workspace_calls` also reads the `Notebook*` classes of `ophion/gtkui/terminal/` (one loop added; the assertions are unchanged) | R4 (b), the owner's decision | The test scans the notebook's *source* in `gtk_terminal.py` for `tab.<name>` and checks that a local tab has each name. Phase 3 moved notebook code (verbatim) into `gtkui/terminal/`, out of the test's sight. Before Phase 3 it checked 45 names; after 3.7i only 36, so 3.6a–3.7i had weakened it without failing. 3.7j made it fail (`25 not greater than 30`) and was reverted (R13). With the moved code read as well, it checks exactly the same 45 names as before Phase 3 (none missing, none extra). |

## Phase 4 (controllers and relocation)

| Commit | Edit | Kind | Justification |
|---|---|---|---|
| `refactor(4.3.5)` | `tests/test_local_terminal.py::test_the_local_tab_has_everything_the_workspace_calls` reads `ophion/gtkui/gtk_terminal.py` instead of `ophion/gtk_terminal.py` | R4 (b) | The module moved (4.3.5). Its old path is an alias shim, which keeps every import and patch working, but a shim cannot keep the *file's text* at the old path, and this test scans the file's text. The path is the only change. |
| `refactor(4.3.6r)` | `tests/rename_allowlist.txt`: the row for `ssh-manager-window` names `ophion/gtkui/gtk_app.py` (was `ophion/gtk_app.py`) | R4 (b) | The module moved (4.3.6; that commit failed the gate on this and was reverted, R13). The CSS widget name is the same literal with the same reason; only the file it lives in changed. `tests/test_rename_guard.py` itself is unchanged. |
