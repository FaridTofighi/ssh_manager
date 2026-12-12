# Ophion architecture

This is the overview of how the code is layered, which rules tests enforce, and the seams to use when adding
something. The GTK window's own structure (views, controllers, layout, theme) is in `ui-architecture.md`. The
refactor that set this up is recorded in `docs/refactor/` (phase reports 0–4).

## Layers

```
            ┌──────────────────────────────────────────────────────────────────────┐
 entry      │ gtk_main.py (CLI → SSHManagerApplication), __main__.py, main.py      │
            └──────────────────────────────┬───────────────────────────────────────┘
            ┌──────────────────────────────▼───────────────────────────────────────┐
 GTK UI     │ ophion/gtkui/                                                        │
            │   gtk_app.py        SSHManagerApplication, SSHManagerWindow (root)   │
            │   gtk_terminal.py   TerminalTab, TerminalNotebook (+ delegators)     │
            │   terminal/         TabStats, TabSpawn, TabInput, TabBroadcast,      │
            │                     TabHostKeys, TabAuth, NotebookTiles, …           │
            │   controllers/      ControllerBase + one controller per concern      │
            │   views/ dialogs/ widgets/ theme/ rdp/ file_browser/                 │
            │   connector.py vte_bridge.py password_dialog.py tasks.py             │
            └──────────────────────────────┬───────────────────────────────────────┘
            ┌──────────────────────────────▼───────────────────────────────────────┐
 core       │ ophion/ (GTK-free)                                                   │
 (no GTK)   │   inventory/ (store, manager, backend Protocols), config.py          │
            │   tasks.py (TaskRunner), i18n.py, validation.py                      │
            │   auth_flow, credentials, settings, persistence, importers/,         │
            │   exporters/, tunnels/, transfer/, multirun/, rdp/ (except engines)  │
            │   keybox.py aead.py secure_store.py unlock.py (security, frozen)     │
            └──────────────────────────────────────────────────────────────────────┘
```

**The rule:** code outside `ophion/gtkui/` does not import `gi` or `ophion.gtkui` at module level.

* GUI code lives in `gtkui/`. The modules that used to sit at `ophion/` (`gtk_app`, `gtk_terminal`,
  `vte_bridge`, `connector`, `password_dialog`) moved there in phase 4.3.
* Their old paths are **alias shims** (`sys.modules[__name__] = <the module>`). `import ophion.gtk_app` and
  `patch("ophion.gtk_terminal.X")` therefore reach the very same module object, so packaging, tools and tests
  keep working unchanged.
* A shim contains only the alias. Never add code to one.

**Exceptions:**
* *Function-level* imports of GTK in core modules are allowed (lazy; nothing GTK loads until they run):
  * `gtk_main` starts the app;
  * `config_viewer` lazily re-exports `ConfigViewerDialog`;
  * `rdp/engines` probes the GTK RDP widget, and core `rdp/command.py` uses it, so it stays in `rdp/`;
  * `legacy_paths` uses `Gio` / `GLib`.
* Three small runtime import cycles remain and are accepted (see below).

## Rules enforced by tests

| Rule | Where |
|---|---|
| No module-level `gi` / `gtkui` import outside `gtkui/`, except modules listed in `tests/architecture_allowlist.txt` (empty after phase 4). A new violation fails, and so does a stale entry. | `tests/test_architecture_boundaries.py`, gate step 4 |
| Runtime import cycles stay within the baseline ones: `config_viewer ↔ dialogs.config_viewer`, `gtk_terminal ↔ local_terminal` and `theme.accent ↔ theme.tokens`. No module-level cycle at all. | same, and `tools/arch_metrics.py --check` |
| No class grows beyond its baseline size, except to exactly the size given in `tests/refactor/class_growth_allowlist.txt` (with a reason). A new class stays ≤ 600 lines. | same |
| Controllers' reads of each private window attribute (`win._notify` …) never exceed their baseline count (phase 4 brought the total from 361 to 70). | `tools/arch_metrics.py --check` |
| The public (and `_private`) API surface only grows (`tests/refactor/api_allowlist.txt` lists justified removals). | `tests/refactor/test_api_surface.py` |
| Every string patch target in the tests resolves. | `tests/refactor/test_patch_targets.py` |
| An alias shim's old path is the same module object a patch changes. | `tests/refactor/test_alias_shims.py` |
| Silent `except Exception: pass` (no log, no comment) may only become rarer. | `tests/test_swallowed_exceptions.py` |

`tools/refactor_gate.sh` runs all of these, the full suite on a private X server, the security invariants, the
cross-version persistence harness, smoke tests, UI snapshots and, at the end of a phase, the benchmarks.

## Seams

* **`InventoryBackend` / `StoreBackedInventory`** (`ophion/inventory/backend.py`): what the UI may use of the
  inventory manager. The app store (`StoreConfigManager`) and the folder inventory (`ConfigManager`) both satisfy
  `InventoryBackend`; only the store has the `StoreBackedInventory` extras (ids, transactions, backups). New code
  asks `has_store(manager)` instead of `getattr(manager, "store", None)`. The differences between the two
  backends are in `docs/refactor/backend-differences.md`, and `tests/test_inventory_backend_contract.py` runs one
  suite on both.
* **`TaskRunner`** (`ophion/tasks.py`, `ophion/gtkui/tasks.py`): background work.
  `run_task(fn, name=…, on_result=…, on_error=…)` starts a named daemon thread and delivers the outcome once, on
  the GTK main loop (`GLib.idle_add(lambda: (callback(), False)[1])`). An error without `on_error` is logged,
  never lost. Use it for any fire-and-deliver worker; long-running loops, process lifetimes and protocol
  engines keep their own threads.
* **`ControllerBase`** (`ophion/gtkui/controllers/base.py`, ports in `controllers/ports.py`): a controller's access
  to the window, as `self.notify(…)`, `self.notify_error(…)`, `self.log_event(…)`, `self.save_ui_state()`,
  `self.settings`, `self.credential_store`, `self.secure_store` and `self.ui`. Each forwarder looks the window's
  attribute up **when called**, so tests that patch `win._notify` keep working. The window satisfies the
  `AppContext` Protocol, and a small fake does too, so a new controller can be tested without a window
  (`tests/test_controller_base.py`).
* **Terminal components** (`ophion/gtkui/terminal/`): `TerminalTab` and `TerminalNotebook` keep their methods as
  one-line delegators, `return _<component>_of(self).<method>(…)`, and the code lives in a component class.
  * A component reaches its owner as `self._tab`, and `gtk_terminal`'s names as `self._g.<name>`, looked up at
    call time so patches still apply.
  * Components hold no state: it stays on the tab or notebook, where tests and other modules read it.
  * Each module's `…Host` Protocol lists what the component uses of its owner.

## How to add …

**A controller.**
1. Create `ophion/gtkui/controllers/<name>.py` with `class <Name>Controller(ControllerBase)`.
2. Take the window in `__init__` (`self.win = win`), and use the forwarders (`self.notify(…)`, `self.settings`)
   rather than `self.win._…`. Talk to sibling controllers through the window (`self.win.tree`, …).
3. Build widgets only in views and dialogs.
4. Create it in `SSHManagerWindow.__init__`, next to the others.
5. Test it with a fake window that satisfies `AppContext` (see `FakeWindow` in `tests/test_controller_base.py`).
   No display is needed unless it opens dialogs.

**Behaviour of a terminal tab or the notebook** (without making `TerminalTab` bigger).
1. Put the code in the matching component in `ophion/gtkui/terminal/` (or a new component).
2. A new component subclasses `Component` and gets an accessor in `gtk_terminal.py`:
   `_<name>_of = component_accessor(<Class>, sys.modules[__name__])`.
3. Only if callers or signal handlers need it on the tab, add a one-line delegator method to `TerminalTab`.
4. Keep state on the tab (`self._tab.<attribute>`). Call other tab methods through the tab, so they stay
   patchable.
5. The class-size ratchet stops `TerminalTab` from growing back.

**A background job.**
1. Call `run_task(work, name="sshm-…", on_result=…, on_error=…)` from `ophion.gtkui.tasks`.
2. `work` runs off the main thread and must not touch widgets. The callbacks run on the main thread.
3. For a cooperative stop, pass a `CancelToken` and check `token.is_set()` in `work`.

**Anything that touches the inventory.**
1. Accept an `InventoryBackend`, or a `StoreBackedInventory` when you need ids or transactions, and check
   `has_store(manager)` before using store-only members.
2. Add the operation to `tests/test_inventory_backend_contract.py` if both backends support it.

## UI allocation recovery boundary — 2026-12-12

The five presentation families and additive owned-scroll policy are documented in
[UI architecture](ui-architecture.md#presentation-families-and-scroll-ownership).
`dialogs.layout_policy`, `dialogs.management_layout`, `dialogs.import_layout` and
`shell_presentation` own GTK allocation/label behavior only. Existing composition
roots, controllers, authoritative services, models and task lifetimes remain intact.
No dependency, core GTK import, data format or persistence/security policy changed.

The recovery found a pre-existing `multirun_layout` / `multirun_output` runtime cycle
introduced by the prior corrective layout. Output metadata composition now belongs
to the output module; the old layout function and results reexport remain compatible.
The existing cycle-membership test caught this even though aggregate metric counts
passed. Run both architecture checks; neither count-only evidence nor GTK API
existence establishes full architectural or runtime-layout correctness.
