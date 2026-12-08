# Patch mutation checks (R6)

A string patch target that still *resolves* after a move (`tests/refactor/test_patch_targets.py`) may no
longer *intercept* the call: the test then passes without testing anything. For every patched target that
lies inside moved code, make the target raise for a moment (for example
`raise AssertionError("mutation")` as its first line), run the tests that patch it, and record here that at
least one of them fails; then restore it.

| Phase.step | Target | Mutation | Tests that patch it | Failed with the mutation | Restored |
|---|---|---|---|---|---|

## Phase −1 (safety net)

No code moved, so there is nothing to check yet. The baseline has 92 distinct string patch targets in
182 uses (`tests/refactor/test_patch_targets.patch_targets()`); one of them is patched with `create=True` and
intercepts nothing at the baseline (`found-bugs.md` #1).

## Phase 0

* 0.2 `ophion/gtkui/i18n.py` → `ophion/i18n.py`: no test patches a name of either module (grep of `tests/` for
  `gtkui.i18n` / `ophion.i18n` patch strings: none), so no mutation check applies. The shim re-exports the same
  objects (`tests/refactor/test_shims.py`).
* 0.3 `ophion/gtkui/validation.py` → `ophion/validation.py`: no test patches a name of either module (none in
  `tests/`; `tests/test_gtkui_components.py` imports from the old path, unchanged), so no mutation check applies.
  The shim re-exports the same objects (`tests/refactor/test_shims.py`).
* 0.3, first attempt (66d7600, reverted in c6c395b, R13): the byte-identical move broke
  `validate_display_name`, whose function-level `from ..inventory.store import validate_name` resolved beyond the
  top-level package from `ophion/validation.py` (2 failures in `tests/test_gtkui_inventory_store.py`). The retry
  changes that import line to `.inventory.store` (R2: import lines only) and adds
  `test_moved_modules_function_level_imports_resolve`. Mutation check: with the old line restored, that test fails.

## Phase 2

No patched target lies in moved code: phase 2 moved no symbol, it rewired how 12 threads start
(`ophion.tasks` / `ophion.gtkui.tasks`). `tests/refactor/test_task_sites.py` patches the slow call inside each
worker and the callbacks at class level; it passed on the unchanged code (three runs) and after every migration
commit, so it intercepts the real code in both versions.

## Phase 3

Every method that tests patch or replace and whose body moved to a `gtkui/terminal/` component (28,
`docs/refactor/terminal-inventory.md`, **Patched**). It stays on its class as a delegator, and moved code calls it
through the tab (`self._tab.<name>`), so a patch of the class, an instance or `ophion.gtk_terminal.<name>` still
intercepts. The mutation is `raise RuntimeError("mutation check")` as the first statement of the moved
implementation, and a test must fail (`tools`-style scripts, run on a `git archive` copy, never on the repo).

The test files that name the method ran first. Where those only stub the method, the check was rerun with the
tests that reach it indirectly: the split-pane tests for `_close_duplicate_pane`, and the whole suite with `-x`
for seven auth methods. Every check found a failing test; **none passes vacuously**.

`host_key_banner` (a property) stays on the class and was not moved.

| Method | Component | Tests run | Result |
|---|---|---|---|
| `set_stats_visible` | stats | 2 file(s) | a test fails: 1 failed, 3 passed in 0.40s |
| `_start_stats_updates` | stats | 1 file(s) | a test fails: 1 failed, 13 passed in 0.48s |
| `_stop_stats_updates` | stats | 1 file(s) | a test fails: 1 failed in 0.31s |
| `_fetch_stats_thread` | stats | 2 file(s) | a test fails: 1 failed, 1 passed in 0.28s |
| `_fetch_stats_via_paramiko` | stats | 2 file(s) | a test fails: 1 failed, 8 passed in 0.29s |
| `_stored_stats_password` | stats | 3 file(s) | a test fails: 1 failed, 18 passed in 0.58s |
| `_fetch_stats_via_ssh_command` | stats | 2 file(s) | a test fails: 1 failed, 6 passed in 1.11s |
| `_show_stats_once` | stats | 1 file(s) | a test fails: 1 failed, 4 passed in 0.29s |
| `_spawn` | spawn | 13 file(s) | a test fails: 1 failed, 1 passed in 0.62s |
| `_start_child` | spawn | 6 file(s) | a test fails: 1 failed, 1 passed in 0.42s |
| `_spawn_secondary` | spawn | 7 file(s) | a test fails: 1 failed, 3 passed, 1 warning in 0.99s |
| `_stop_paramiko_bridge` | spawn | 1 file(s) | a test fails: 1 failed in 0.33s |
| `_close_duplicate_pane` | spawn | 1 file(s) naming it (it only stubs it) + the 6 split-pane test files | a test fails: 2 failed, 54 passed (`test_gtkui_panes` … `test_close_pane_gives_space_back_and_keeps_contents`) |
| `paste_clipboard` | input | 4 file(s) | a test fails: 1 failed in 0.33s |
| `feed_input` | broadcast | 2 file(s) | a test fails: 1 failed, 1 passed in 0.38s |
| `_show_host_key_bar` | hostkeys | 1 file(s) | a test fails: 1 failed, 1 passed in 0.61s |
| `_begin_connect` | auth | 6 file(s) | a test fails: 1 failed, 13 passed in 0.66s |
| `confirm_host_key` | auth | 2 file(s) | a test fails: 1 failed, 8 passed in 0.48s |
| `set_tile_mode` | tiles | 7 file(s) | a test fails: 1 failed, 15 passed in 0.71s |
| `_sync_toolbar` | toolbar | 3 file(s) | a test fails: 1 failed, 13 passed in 0.52s |
| `_credential_components` | auth | whole suite (`-x`) | a test fails: tests/test_gtkui_workspace.py::SpawnPathTests::test_spawn_without_sshpass_runs_plain_ssh |
| `_parent_window` | auth | whole suite (`-x`) | a test fails: tests/refactor/test_auth_golden.py::SessionExitTests::test_exit_matrix |
| `_ask_password` | auth | whole suite (`-x`) | a test fails: tests/refactor/test_auth_golden.py::SessionExitTests::test_exit_matrix |
| `_preflight_then_start` | auth | whole suite (`-x`) | a test fails: tests/test_hostkey_unknown_password_hosts.py::PasswordSessionTests::test_a_changed_key_is_refused_without_a_trust_offer |
| `_password_for_attempt` | auth | whole suite (`-x`) | a test fails: tests/refactor/test_auth_golden.py::SessionExitTests::test_exit_matrix |
| `_on_authenticated` | auth | whole suite (`-x`) | a test fails: tests/test_auth_flow.py::TerminalAuthTests::test_no_password_in_logs |
| `_offer_save` | auth | whole suite (`-x`) | a test fails: tests/test_auth_flow.py::TerminalAuthTests::test_no_password_in_logs |

## Phase 4.1 (ControllerBase)

The controllers now reach the window through `ControllerBase`'s forwarders, which look the window's attribute up
at call time, so a test that patches `win._notify` & co. still intercepts. Check: each forwarder in turn was made
to return `None` without reaching the window (on a `git archive` copy), and the tests that name that window
attribute ran (with `-x`); at least one must fail.

`notify_info` and `notify_warning` have no test that patches or observes them through a controller. That is a
gap in the suite that existed before this phase, not a patch that passes vacuously (no patch target is
involved). Their forwarding is tested by the new `tests/test_controller_base.py`. Recorded as a follow-up.

| Forwarder → window attribute | Tests run | Result |
|---|---|---|
| `ControllerBase.notify` → `win._notify` | 12 file(s) naming win._notify | a test fails: tests/test_auth_flow.py::ResolutionTests::test_unavailable_credential_notifies_without_the_password |
| `ControllerBase.notify_error` → `win._notify_error` | the 1 file naming it, then the whole suite (without `test_controller_base.py`) | a test fails: tests/test_macro_ui.py::MacroWindowTests::test_dont_save_passwords_is_blocked_while_macros_exist |
| `ControllerBase.notify_info` → `win._notify_info` | whole suite without `test_controller_base.py` | no existing test fails (1882 passed): no test patches `win._notify_info` and none observes a controller's info toast; the forwarding is covered by `tests/test_controller_base.py` (it fails) |
| `ControllerBase.notify_warning` → `win._notify_warning` | whole suite without `test_controller_base.py` | no existing test fails (1882 passed): as for `notify_info`; covered by `tests/test_controller_base.py` |
| `ControllerBase.log_event` → `win._log_event` | 1 file(s) naming win._log_event | a test fails: tests/test_new_host_target.py::NewHostTargetTests::test_a_duplicate_alias_in_the_same_group_is_refused |
| `ControllerBase.save_ui_state` → `win._save_ui_state` | 7 file(s) naming win._save_ui_state | a test fails: tests/test_color_ids.py::StoreColorIdTests::test_deleting_a_host_drops_its_id_key_and_saves |
| `ControllerBase.settings` → `win._settings` | 17 file(s) naming win._settings | a test fails: tests/test_broadcast_ended.py::CloseTests::test_10_q_is_not_typed_into_the_peers |
| `ControllerBase.credential_store` → `win._credential_store` | 10 file(s) naming win._credential_store | a test fails: tests/refactor/test_task_sites.py::ExportTaskTests::test_error |
| `ControllerBase.secure_store` → `win._secure_store` | 7 file(s) naming win._secure_store | a test fails: tests/test_host_passwords.py::ControllerTests::test_password_store_problem |
| `ControllerBase.ui` → `win._ui` | 8 file(s) naming win._ui | a test fails: tests/test_accent_theme.py::StartupTests::test_a_saved_accent_is_applied_before_the_window_is_built |

## Phase 4.3 (relocation behind alias shims)

`tests/refactor/test_patch_targets.py` still resolves every patch string. `tests/refactor/test_alias_shims.py`
checks each shim: `import ophion.<old>` is the moved module object, and a patch through the old path changes
what the moved module reads.

Three samples, on a `git archive` copy of the last relocation (4.3.6r): the real object in the moved module was
replaced by one that raises. The tests that patch it through the **old** path still pass, which shows that the
patch replaces what the moved code uses; had it reached a different module object, the sabotaged original would
have run and raised.

| Patch target (old path) | The tests that patch it, with the real object sabotaged | Without a patch |
|---|---|---|
| `ophion.gtk_terminal.SavePasswordDialog` | 1 test(s): pass (1 passed in 0.58s) | no other test uses the real object (it is patched wherever a test reaches it) |
| `ophion.gtk_app.confirm` | 2 test(s): pass (2 passed in 0.67s) | a test that does not patch it fails: tests/test_dialog_sweep.py::DialogSweepTests::test_fixed_content_fits_the_standard_width_too |
| `ophion.gtk_app.StartupFlow` | 1 test(s): pass (1 passed in 0.92s) | no other test uses the real object (it is patched wherever a test reaches it) |
