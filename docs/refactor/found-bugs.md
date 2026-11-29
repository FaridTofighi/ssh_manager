# Bugs found during the refactor (R3: recorded, not fixed)

Each entry: file and line, what, how to reproduce. Nothing here is fixed by the refactor.

## Phase −1 (safety net)

1. **A test patch that intercepts nothing** — `tests/test_base_dir_regression.py:110`
   (`test_use_folder_switches_and_the_action_runs`) patches
   `ophion.gtkui.controllers.group_actions.prompt_text` with `create=True`, but that module has no
   `prompt_text`: the patch creates the attribute for the test and nothing calls it, so the
   `return_value="prod"` it sets is never used. Reproduce:
   `python3 -c "import ophion.gtkui.controllers.group_actions as m; print(hasattr(m, 'prompt_text'))"` →
   `False`. The test still passes because it does not depend on that answer.
   `tests/refactor/test_patch_targets.py` lists it in `CREATED`.

2. **An outer `SSHPASS` wins over the session's password** — `ophion/gtk_terminal.py`,
   `TerminalTab._spawn_command` (≈ L1769–1789). The environment starts from `terminal_env(os.environ)`,
   which removes `TERM`/tmux/screen variables but keeps an `SSHPASS` the app itself was started with; the
   session's password is then **appended** as a second `SSHPASS=…`. A child sees the first entry
   (`getenv`, which `sshpass -e` uses), so every password session would send the outer value. Reproduce:
   start Ophion with `SSHPASS=x` in its environment and connect to a host with a saved password;
   `tests/refactor/golden/spawn_credential_password.json` shows the two entries in this order
   (`SSHPASS=outer-sshpass-value`, then `SSHPASS=<SECRET>`), and
   `GLib.spawn_sync(None, ["/usr/bin/printenv", "SSHPASS"], ["SSHPASS=a", "SSHPASS=b"], …)` prints `a`
   first. (The local shell is not affected: `local_shell_env()` drops `SSHPASS`.)

## Phase 1 (contracts)

3. **A read-only single-file inventory still accepts host changes** — `ophion/config.py`,
   `ConfigManager.add_host` (≈ L750) and `delete_host` (≈ L806). `read_only` is True when `--base-dir` names a
   single OpenSSH config file ("it can be shown, not edited"), and the group mutators refuse, but `add_host`
   and `delete_host` do not check `read_only` and rewrite the file. In the app, the UI's own read-only check
   (`gtkui/controllers/guards.py` `requires_editable_inventory`) stops these actions first, so this is the manager
   accepting them, not a visible bug. Reproduce:
   `ConfigManager(Path("cfg")).add_host(parent, "cfg", HostEntry(alias="z", options={"hostname": "q"}))` on a
   file `cfg` containing `Host h1` returns `(True, "Added host 'z'.")` and the file gains `Host z`
   (`docs/refactor/backend-differences.md` #5).

4. **The store was not thread-safe** — `ophion/inventory/store.py`, `InventoryStore` (one connection with
   `check_same_thread=False`, `isolation_level=None`, no lock). Reproduced by `tests/test_store_threading.py`
   before step 1.3: within the first of 500 iterations a reader thread saw a writer's uncommitted transaction
   ("torn read: batch-0-0 has 1 of 5 hosts"), and two writer threads got `sqlite3.InterfaceError: bad parameter or
   other API misuse`. In the app the import commits (`commit_native`, MobaXterm `commit`) write in a worker
   thread while the main thread polls `data_version()` every 2 s and may read. **Fixed in step 1.3**, as the
   phase directs (the one bug the refactor fixes): see `phase-1-report.md`.

5. **The import worker refreshes the manager off the main thread** — `ophion/importers/native.py`
   `commit_native` (≈ L1005, L1008, L1019) calls `manager.refresh()` in the `ophion-import` worker thread, which
   replaces `manager.tree` while GTK code on the main thread may be reading it (the store lock of step 1.3 makes
   the database reads consistent, not `manager.tree`). Reproduce by inspection: `_run_worker(lambda:
   commit_native(job, manager, store, …))` in `gtkui/dialogs/native_import.py` (≈ L958); the MobaXterm
   `commit` (`ophion/importers/mobaxterm.py` ≈ L1122–1127) does the same from the `mobaxterm-import` worker. Not fixed (R3); a candidate for phase 2's background-task work.

## Phase 2 (background tasks)

6. **A key-generation error is never shown** — `ophion/gtkui/dialogs/ssh_keys.py`, `GenerateKeyDialog._generated`
   (≈ L185–187): on a `KeyError_` it sets `self.warning` to `"✖ <reason>"` and then calls `self._update()`, which
   rewrites the same label from the form's own checks (e.g. "⚠ No passphrase: …"), so the reason disappears at
   once; the dialog just stays open with the button enabled again. Reproduce: make `ssh_keys.make_private_key`
   raise `KeyError_("no such key type")` and click Generate — the label shows only the passphrase notice
   (`tests/refactor/test_task_sites.py`, `GenerateKeyTaskTests.test_error`). Not fixed (R3).
