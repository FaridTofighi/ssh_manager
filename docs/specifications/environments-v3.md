<!-- Provenance: owner-supplied message, 2026-12-03T12:25:07.794Z; task 01a23ba6-60e8-79b2-ae8d-b8e22a4cf31d. -->
<!-- SHA-256 of the exact original message body between markers: 1599a2886e00439b6f4c2443201ba861487f8d4936bd7956cb8d39c6954e7739 -->
<!-- BEGIN ORIGINAL SOURCE -->
# Ophion — Environments (defined in Settings) · Group by Environment · Production safety · Export/Import — Implementation Prompt (v3)

This **replaces** `ophion-environment-grouping-prompt.md` (v1) and `-v2.md`. It is written against the source **after** the architecture refactor (`refactor-phase-5-done`, suite 1901 passed / 1 skipped). Package: `ophion/` (GTK 3 + VTE, PyGObject, tests in `tests/`, `pytest`/`unittest` style). Read `docs/architecture.md` first: its rules are enforced by tests.

Reference mockup: `ophion-environment-grouping-mockup.png` (A = today, B = proposed sidebar, C = safety cues). Follow it visually, using the project's theme tokens.

**How to work:** do the steps of §14 in order, one logical commit each. Every commit must pass `tools/refactor_gate.sh` (full gate; `--quick` only while trying things locally; `--phase-end` at the end for snapshots and benchmarks). Do not start a step before the previous one is green. Do not refactor unrelated code. If a gate step fails, name the failing test, fix the cause; never weaken, skip or delete an existing test (see §0.6).

---

## 0. Hard constraints

1. **No plaintext secrets, no secret-handling changes.** Environments are not secrets. Do not touch `aead.py`, `keybox.py`, `secure_store.py`, `unlock.py` (tests assert they are byte-identical). Never rename keybox/crypto/format identifiers: `FORMAT = "ssh-manager-keybox"`, HKDF info `ssh-manager/{name}/v1`, keyring service `ssh-manager`, export formats `ssh-manager-export` / `ssh-manager-export-encrypted` (`tests/refactor/test_persistence_golden.py` freezes them). Do not touch legacy-vault conversion code.
2. **Two inventory backends** — `StoreConfigManager` (SQLite, `ophion/inventory/store.py`, host `metadata_json`) and legacy `ConfigManager` (OpenSSH files, `# meta key=value`). Both already carry `host.metadata["environment"]`. **Keep using that key. No new column, no schema change.** Use the shared `InventoryBackend` surface (`ophion/inventory/backend.py`); for store-only code use `has_store(manager)` (new code must not add `getattr(manager, "store", None)`). See `docs/refactor/backend-contract.md` / `backend-differences.md`.
3. **Layering (enforced):** code outside `ophion/gtkui/` must not import `gi` / `ophion.gtkui` at module level. The environment model, export and import logic are **core**; dialogs/widgets are `gtkui`. Old module paths `ophion/gtk_app.py`, `gtk_terminal.py`, `connector.py`, `vte_bridge.py`, `password_dialog.py` are **alias shims** — never add code to them; edit `ophion/gtkui/<module>.py`.
4. **Ratchets (gate step 4, `tools/arch_metrics.py --check`):**
   - **No class may grow beyond its baseline size** (`tests/refactor/metrics_baseline.json`), except to *exactly* the size in `tests/refactor/class_growth_allowlist.txt` (one justified line per class). A new class must stay ≤ 600 lines. Big existing classes you will be tempted to edit: `HostDialog` (798), `PreferencesDialog` (595), `NativeImportDialog` (895), `NativeExportDialog` (105), `NativeTransferController` (206), `SidebarView` (514), `SessionTreeView` (434), `TreeController` (567), `HostPageController` (500), `AppSettings` (199), `TerminalNotebook` (1187). **Put new logic in new modules/classes; leave only thin call sites in the big ones.** If a class must still grow, add/update an allowlist entry with the exact new size and a reason, and list every entry you touched in the final report for the owner's approval. `UiState` already has an exact-size entry (120): changing it requires updating that number.
   - Controllers' reads of private window attributes (`win._…`) never increase: **new controllers subclass `ControllerBase`** (`gtkui/controllers/base.py`: `notify`, `notify_error`, `notify_info`, `notify_warning`, `log_event`, `save_ui_state`, properties `settings`, `credential_store`, `secure_store`, `ui`) and take their dependencies through it.
   - The public/private API surface only grows (`tests/refactor/test_api_surface.py`); every string patch target in tests must still resolve; no existing function may be moved or renamed.
5. **Background work** uses `TaskRunner` (`ophion/tasks.py`; GUI side `gtkui/tasks.py::run_task`, callbacks on the main loop). No bare `threading.Thread` + `idle_add`. **Never call `manager.refresh()` or replace `manager.tree` off the main thread** (known bug #5 in `docs/refactor/found-bugs.md`): compute in the worker, apply the result on the main thread.
6. **Tests:** existing tests are never weakened. Allowed: new tests; mechanical updates listed in `docs/refactor/test-edits.md` style (record each in that file with a justification). **Persistence goldens must stay byte-identical** (`tests/refactor/golden/persist_settings*.json`, `persist_ui_state.json`, `persist_ophion_reexport.json`, `persist_smart_groups.json`, `persist_inventory_db.json`): see the "write only when not default" rule in §3.4, §7.2 and §10.5.
7. **Do not use `ophion/hostmodel.py` (`HostFacts`, …).** A test asserts that no module of `ophion/` imports it ("no existing call site changed"). Read `metadata["environment"]` directly (through the new registry).
8. **Dialogs:** wrapping `Gtk.Label`s need `width_chars`/`max_width_chars`; non-resizable dialogs must not size from long unwrapped text. Register new dialogs in `tests/dialog_sweep.py` / `tests/test_dialog_width.py`. Heed `tests/test_gtkui_accessibility.py` (accessible names).
9. All new UI strings go through `ophion.i18n` (`_`, `ngettext`).
10. Gate flakiness: four timing/order-dependent tests are known (`docs/refactor/baseline.md`). If the gate fails on one of them, re-run once; if the same test fails twice, treat it as real.

---

## 1. What already exists (verified in the current source — reuse, don't duplicate)

- **Environment today is free text** in `HostEntry.metadata["environment"]`; edited as `self.environment_entry` in `gtkui/dialogs/host_dialog.py` (≈ lines 313, 680, 756 `_fill_from_template` via `widget.set_text`, 868 metadata builder; page `_page_tags` "Tags & Notes"). Host **templates** can carry an environment (`templates.py`). OpenSSH export treats it as app-only (`inventory/openssh.py::_APP_ONLY`).
- **Display:** `gtkui/controllers/details_presenter.py`, `gtkui/controllers/host_page.py` + `gtkui/views/host_page.py` (`environment_kind()` → CSS class `env-<kind>`), `gtkui/theme/tokens.py` (`ENV_BADGES`, `_ENV_ALIASES`, `environment_kind`, `environment_badge_style`; four fixed kinds).
- **Filter:** `gtkui/controllers/tree_controller.py::filter_host` handles `environment:<value>` by exact lower-case equality; help text in `gtkui/views/sidebar.py` (~line 46); smart groups are string queries (`ophion/smart_groups.py`).
- **Tree:** `TreeRow` / `build_tree_rows` / `search_reveal_keys` in `tree_controller.py` (Inventory = `{parent: {child path: GroupConfig}}`; PARENT → CHILD → HOST); `gtkui/constants.py::RowKind`; `gtkui/views/session_tree.py` (`SessionTreeView.populate`, `RelayRowRenderer._paint_badge`, `_row_key`, expand state by `(kind, parent, child, alias)`); `controllers/drag_drop.py`, `context_menus.py`, `colors.py` (ids first, path fallback), `favorites.py`.
- **Sidebar:** `gtkui/views/sidebar.py::SidebarView` (search row, `_build_filter_popover`, smart-group section, filter chip).
- **Settings:** `ophion/settings.py::AppSettings` (field-by-field validated load; `MacroSettings` is the pattern for a nested dataclass with `from_dict`/`to_dict`; `save()` writes JSON atomically); `gtkui/dialogs/preferences.py::PreferencesDialog` (pages via `self.layout.new_page(id, title, description)` + `FormSection`; `PreferencesValues`; Apply). UI-only state: `gtkui/controllers/ui_state.py::UiState` (`from_dict`/`to_dict`, defensive coercion, optional keys written only when non-empty).
- **Broadcast / multi-run:** `gtkui/terminal/broadcast.py` (`NotebookBroadcast.set_broadcast_mode`, `toggle_broadcast`, `_update_broadcast_ui`, `_on_broadcast_include_toggled`, `macro_targets`; `TabBroadcast`), `gtkui/gtk_terminal.py::broadcast_target_tabs`, `MacroSettings.confirm_multi_session`, `multirun/safety.py` (`needs_confirmation`, `CONFIRM_ABOVE`), `gtkui/dialogs/multirun_confirm.py`, `multirun_targets.py`, `controllers/multirun.py`.
- **Session chrome:** `gtkui/tab_labels.py` (`SessionLabelInfo`), `gtkui/terminal/labels.py`, `gtkui/session_page.py`, `gtkui/widgets/pane_frame.py`.
- **Export / import (`.ophion`)** — read these carefully, §10 depends on them:
  - Format: `ophion/native_format.py` (`FORMAT = "ssh-manager-export"`, `VERSION = 1`, canonical JSON, `integrity.sha256` over **every top-level key except `exported_at` and `integrity`**, optional AES-256-GCM wrapper).
  - Export: `ophion/exporters/native.py::build_export(store, scope, group_id, host_ids, options: ExportOptions, group_colors, host_colors, credential_for, smart_groups, app_version, now)` → `(document, report)`; `ExportOptions(colors, notes, credential_refs, smart_groups)`; the document has top-level `groups`, `credentials`, `smart_groups`, `options`, `counts`; host `metadata` already carries `environment` (the secret audit keeps it; `notes=False` removes only `notes` and `tags`); `ExportReport` / `render_export_report`.
  - Import: `ophion/importers/native.py` — `read_native` (unknown top-level keys are ignored, newer `version` refused, each field length-checked, `_clean_text`), `NativeDocument`, `FileHost`, `NativeImportOptions(…, import_notes, import_smart_groups)`, `plan_native`, `apply_mapping` (conflict policy skip/copy/overwrite; `host_entry(..., notes=…)`), `NativeJob`, `commit_native` (one store transaction; colours and smart groups are **returned** and saved by the caller *after* the commit), `merge_smart_groups` (existing wins, by case-folded name), `NativeImportReport`, `render_native_report`, `Code` / `Issue` (messages contain names only, never field values).
  - UI: `gtkui/dialogs/native_export.py::NativeExportDialog` (check boxes Colours / Notes and tags / Credential references / Smart groups, optional passphrase), `gtkui/dialogs/native_import.py::NativeImportDialog` (7-step wizard: File → Options → Groups → Credentials → Conflicts → Review → Result), `gtkui/controllers/native_transfer.py::NativeTransferController` (`export()`, `import_file()`, `apply_after_commit(report)` saves colours via `win.colors.apply_imported`, merges smart groups). Docs: `docs/export-import.md`. Tests: `tests/test_native_export.py`, `test_native_import.py`, `test_native_commit.py`, `test_native_ui.py`, `tests/native_fixture.py`, `tests/refactor/test_persistence_golden.py` (plain + encrypted import → re-export golden), `tools/refactor_crossversion.sh` (old build ↔ new data).
  - Other importers (MobaXterm, OpenSSH) never carry an environment; they need no change except that imported hosts show up as "No environment".

**Put a short "what I found / what differs from this prompt" list at the top of your final report.** If the code contradicts this prompt, stop that step, say so, and take the least invasive option.

---

## 2. Requirements (from the owner)

1. **Environments are defined once, in Settings** (new "Environments" page): create, edit, reorder, delete.
2. **In the host dialog (create and edit), Environment is a drop-down** of the defined environments (+ "None"). No free text.
3. Hosts can be grouped by Environment in the sidebar (toggle), with quick filter chips and per-environment colours.
4. "Production-like" (protected) environments get visible safety cues and confirmations.
5. **Export and import must carry environments:** an `.ophion` export includes the **environment definitions** and each host's environment; import restores them and handles conflicts with the importing computer's own list (§10).

---

## 3. The environment model and registry (core)

New GTK-free module **`ophion/environments.py`**:

```python
@dataclass(frozen=True)
class Environment:
    name: str                       # display name AND the value stored in host.metadata["environment"]
    color: str = ""                 # "#RRGGBB" or "" (automatic)
    badge: str = ""                 # ≤ 4 chars, upper-cased; "" = derived from the name
    protected: bool = False         # production-like: safety cues and confirmations
    aliases: Tuple[str, ...] = ()   # other spellings that resolve here ("prod", "prd", "live")

@dataclass
class EnvironmentSettings:          # nested in AppSettings, like MacroSettings
    items: List[Environment]
    # safety toggles (§9), each with a default
    from_dict(data) / to_dict()     # validating, never raising; bad entries dropped with LOGGER.warning

class EnvironmentRegistry:          # observer owned by the app: current settings + resolve() + subscribe(cb)
```

### 3.1 Rules (unit-test every one)

- **The stored host value is the environment `name`** (plain string). Older versions, OpenSSH `# meta` lines, exports, shared inventories and the `environment:` filter keep working unchanged. Do **not** store ids.
- **Validation:** names trimmed, 1–32 chars, no control characters, unique case-insensitively (also against every alias of the others); ≤ 24 environments; colour `#RRGGBB` else `""`; badge ≤ 4; aliases deduplicated, ≤ 8 each, each ≤ 32. Persian/unicode names must work (use NFC + casefold for comparisons).
- **`resolve(value) -> Optional[Environment]`:** case-insensitive, whitespace-trimmed match on `name` then `aliases`; `None` for empty/unknown. Build the lookup dict once per change (5,000 hosts must resolve in a few ms).
- **Seeding:** if the settings file has no `environments` key → in-memory defaults `Production` (protected, aliases `prod, prd, live`, red), `Staging` (aliases `stage, stg, uat, preprod`, amber), `Development` (aliases `dev, develop, test, qa, local`, green); derive the alias lists from `_ENV_ALIASES` in `gtkui/theme/tokens.py` so existing data keeps its meaning. An explicitly empty list is respected (never re-seeded).
- **Unlisted value:** a stored value that resolves to nothing (old free text, imported, or environment deleted). Never rewritten or lost; shown neutral (grey, not protected) with its text as-is.
- **Rename** keeps the old name as an **alias automatically** (nothing is orphaned, including read-only/shared inventories and inventories not loaded). Optional "Also update hosts now" rewrites `metadata["environment"]` of the writable hosts of the open inventory via the backend (one transaction on the store; computed through `run_task`, applied on the main thread).
- **Delete:** confirm with the number of hosts using it and a drop-down "Move those hosts to: (leave unlisted) / <others>"; default = leave unlisted.
- **Colours** are semantic, fixed per environment, independent of tree colours/accent/colour inheritance. Empty colour → deterministic palette by position. `badge_text()` = explicit badge or first ≤4 letters upper-case.
- **Derived styles** (badge bg/fg, dot, strip) computed in the theme layer (§8) with WCAG AA; reuse the project's existing contrast helper.

### 3.2 `AppSettings`

Add `environments: EnvironmentSettings` to `ophion/settings.py` with validated load and a `save()` entry.

### 3.3 Registry and change notification

One `EnvironmentRegistry` owned by the window (pass it through controllers' constructors / `AppContext`-style ports; no module globals). `subscribe(callback)`; Settings Apply, rename/delete, "found in hosts", import-merge and reset all update it, which refreshes tree rows, chips and counts, open dialogs' combos and open sessions' chrome. No duplicated resolve logic anywhere else.

### 3.4 Persistence goldens must not change

`AppSettings.save()` writes `environments` (and the safety toggles) **only when they differ from the seeded defaults** (same idea as the colour-id maps: "a file without them round-trips byte for byte"). So `persist_settings.json` and `persist_settings_defaults.json` stay identical; add new tests for the non-default case and for an explicitly empty list (`"environments": []` is written). An older build reading a newer `settings.json` ignores the key (cross-version harness must stay green).

---

## 4. Settings → "Environments" page

New module **`gtkui/dialogs/environments_page.py`** (own class; `PreferencesDialog` only instantiates it, adds one `PreferencesValues.environments: Optional[EnvironmentSettings] = None` field and one `new_page` call — keep its size growth minimal, §0.4). Page id `"environments"`, placed after Appearance.

- List: colour dot, name, badge preview, "Protected" marker, host count in the open inventory (computed with `run_task`, "—" while counting).
- Buttons: **Add…, Edit…, Remove…, Move up / Move down**; double-click edits; accessible names on icon buttons (`set_accessible_name`).
- Add/Edit dialog (`DialogSize.SMALL`, non-resizable): Name (live validation, inline error), Colour (reuse `widgets/accent_picker.py` style picker + "Automatic"), Badge, **"Protected — production-like (extra confirmations and warnings)"** with one-line help, Aliases (comma-separated; help: "Other spellings in existing hosts that map here").
- **"Add environments found in hosts…"**: distinct unlisted values of the open inventory with counts; tick to add each as a new environment or map it as an alias of an existing one; nothing changes until confirmed; scan via `run_task`.
- **"Reset to defaults"** (confirm). Empty state with "Add defaults".
- A **"Safety"** section with the toggles of §9.
- Apply semantics: collected in the page, returned by `values()`, saved with the other settings, applied live (§3.3). Cancel discards. Empty registry → environment features hide elsewhere (§5, §7).

---

## 5. Host dialog — Environment drop-down

In `HostDialog` replace `environment_entry` with a `Gtk.ComboBoxText`, built by a helper in a **new module** (e.g. `gtkui/widgets/environment_combo.py`) so `HostDialog` does not grow (§0.4):

- Entries: "None" (empty) first, then registry order, each with its colour dot and always the name as text.
- If the host's stored value is unlisted → extra last entry `"<value> (not in list)"`, selected, so editing never silently changes/drops it.
- A flat **"Manage environments…"** button opens Settings on the Environments page (add `select_page(id)` to `SettingsPageLayout` if missing; pass a callback from the app controller); on return refresh the combo and keep the selection.
- Empty registry: combo insensitive, hint "No environments defined" + the Manage button.
- Expose `environment_value()` / `set_environment(value)`; update `_fill_from_template` (templates' `environment` selects the matching entry via `resolve`, else the unlisted entry) and the metadata builder. The written value is the **canonical `name`**; old text is never auto-rewritten on load.
- Keep `tests/test_host_dialog_perf.py` green (build the combo once; no per-keystroke work).
- Same helper wherever a host's environment is chosen: template editor, `bulk_tag.py` (§6).

---

## 6. Bulk, normalisation, display, filters

- **`gtkui/dialogs/bulk_tag.py::BulkTagDialog`** ("Tag or Color Hosts", `SMALL`, non-resizable): add "Set _environment" (check + the combo). Keep the current `ask()` contract working for existing callers/tests (return a small dataclass that still unpacks as before, or add a new method); update callers/tests mechanically only if unavoidable and record it.
- Folder context menu **"Set environment for all hosts in this folder…"** (checkbox "include subfolders", count, confirm), in `context_menus.py`/`group_actions.py` via a new small helper module. Writes go through the backend (`update_host`; on the store use `transaction()` — see `has_store`), results applied on the main thread. Skip read-only/shared hosts with a notice. Honour `requires_editable_inventory` (`controllers/guards.py`) — note found-bug #3: a read-only single-file folder inventory accepts host writes at manager level, so the UI guard is the only protection; always call it.
- **"Match environments to the list…"** (opt-in): hosts whose value is unlisted but resolves case/space-insensitively or by alias → offer canonical names; preview table with checkboxes; nothing written until Apply; via `run_task`.
- **Details panel / host page:** switch `details_presenter.py` and `host_page.py`/`views/host_page.py` from `environment_kind()` to the registry (name, colour; unlisted → neutral). Keep `environment_kind`/`ENV_BADGES` as the neutral fallback so existing tests pass.
- **Filter:** `filter_host` resolves both sides through the registry: `environment:prod` and `environment:Production` both match a host stored as `Production`/`prod`. Names with spaces: support `environment:"Disaster Recovery"` (check `parse_filter`; extend without changing existing behaviour). Update the help text in `sidebar.py`.
- Smart groups stay string queries; chips (§7) are transient filters, not smart groups.

---

## 7. Sidebar: Group by + chips

### 7.1 Pure grouping layer (build and test first, no display)

New module `gtkui/controllers/env_grouping.py` (pure functions over the data `build_tree_rows` already receives; no GTK).

- **Folders mode** = today's output unchanged + per-host environment data on `TreeRow` (`env_name`, `env_color`, `env_badge`).
- **Environment mode:** top level = registry environments in order, then **"No environment"**, then unlisted values (one node each; if > 5 distinct → one "Other" node). Under each node: the existing folder hierarchy restricted to that environment's hosts; empty folders pruned; folder counts count only those hosts. Empty environments shown dimmed only when no filter/search is active.
- Add **`RowKind.ENVIRONMENT`** so no handler treats an environment node as a folder. Audit every consumer: `context_menus.py` (offer only Expand/Collapse and "Edit environment…" → Settings page; no rename/delete/new-host/colour/favourite), `drag_drop.py`, `colors.py`, `favorites.py`, `session_tree.py` (`_row_key`, `_find_path`, expand state, `remap_keys`), keyboard handlers, tooltips, `search_reveal_keys`.
- **Key collisions:** the same folder (e.g. `billing`) can appear under several environments but expand/selection keys are `(kind, parent, child, alias)`. Namespace the keys of rows under an environment node for expand state and path lookup, while tree colours and favourites keep the folder's own key (one colour everywhere). Expand state is stored **per mode**. Tests for the collision.
- Selection and scroll position survive a mode switch (re-select by host key, expand to it).

### 7.2 UI

- Segmented control **`Folders | Environment`** under the search row, implemented in a new widget module with a thin hook in `SidebarView`; hidden when the registry is empty. Persist `group_by` and the chip selection `env_filter` in `UiState`, **written only when not the default** (`"folders"` / empty) so `persist_ui_state.json` stays identical; unknown values coerce to defaults; update the exact-size allowlist entry of `UiState` if its size changes.
- **Chips** `All | <env> N …` (one per registry environment that has hosts, registry order, colour dot, live counts ignoring the chip itself but respecting search/smart group). **Chips never wrap** (an early mock wrapped the Prod chip): horizontal scroll or an overflow popover when narrow; verify at minimum sidebar width and in both densities. Click = one; Ctrl/Shift-click = multi; clicking the active chip → All; "No environment" chip only if such hosts exist; AND with search/terms/smart groups; focusable (Space/Enter) with accessible names ("Production, 362 hosts, filter"); stale names dropped on load; a visible reset when active.
- **Performance:** 5,000 hosts (`tests/large_inventory.py`, `tools/bench_large_inventory.py`): Environment-mode rebuild ≤ ~1.5× Folders mode. Keep incrementality where it exists. `tools/refactor_bench.py` metrics must not regress.
- **Drag & drop** (Environment mode): dropping hosts on an environment node sets their environment (confirm when > 10; skip read-only/shared with a notice; apply through the backend on the main thread); dropping on a folder inside an environment moves as today (environment kept); dropping a folder on an environment node is refused (not-allowed cursor). Folders mode unchanged.

### 7.3 Row badge in Folders mode

Small environment badge after the host name and a colour dot before it, via `RelayRowRenderer._paint_badge` using the new `TreeRow` fields (do not recompute in the renderer). Hidden for no/unlisted environment; ellipsize the name before the badge; respect density modes.

---

## 8. Theme

`gtkui/theme/tokens.py`: add `environment_style(env, dark) -> EnvStyle(dot, badge_bg, badge_fg, strip)` derived from the environment colour (or its automatic colour) with text ≥ 4.5:1 and dot/strip ≥ 3:1 against the surface in **both** themes (check the light theme explicitly). Keep `ENV_BADGES`/`environment_kind` as the neutral fallback. CSS classes/provider: follow how accent colours are applied (`theme/accent.py`, `stylesheet.py`); rebuild one provider on change, never leak providers. Tests in `tests/test_gtkui_theme.py` over a spread of colours (red, yellow, very dark, very light, grey).

---

## 9. Production safety (driven by `protected`, never by a name)

Protected = `resolve(value)` returns an environment with `protected=True`. Unlisted values are never protected.

| setting (in `EnvironmentSettings`, "Safety" section) | default |
|---|---|
| Mark session tabs of protected environments (coloured bar + badge) | on |
| Show an environment chip in the session header (all listed environments; protected in strong style) | on |
| Coloured strip on top of protected terminals | on |
| Confirm before **broadcasting** to sessions that include protected hosts | on |
| Confirm before **Run Command** (multi-run) when targets include protected hosts | on |
| Confirm before **macros** run on several sessions including protected hosts | follows `MacroSettings.confirm_multi_session`; message gains the protected list |
| Confirm before **connecting** to protected hosts (with "Don't ask again for this host") | off |

Implementation:
1. **Chrome:** extend `SessionLabelInfo` (frozen/hashable) with `environment: str = ""`; tab marker via `tab_labels.py`/`terminal/labels.py`; header chip in `session_page.py`/`widgets/pane_frame.py`. The strip is a 3–4 px non-interactive widget in the pane overlay: it must not take pointer events, overlap the VTE selection, or change the terminal grid size (no SIGWINCH). The badge text is always shown (not colour alone). Works for SSH, SFTP/FTP, RDP session pages. Characterization tests for tile geometry/pane header (`tests/refactor/test_tile_geometry_golden.py`, `test_gtkui_pane_header_*`) must stay green when no environment is set.
2. **Broadcast guard:** the decision logic is a **pure function** in a new module (`gtkui/terminal/env_guard.py` or core): given target tabs → protected ones → dialog data (cap the name list at 5 + "and K more"). Call it from `NotebookBroadcast.set_broadcast_mode(True)` and `_on_broadcast_include_toggled` with a few lines only (moved-code rules in `docs/refactor/phase-3-report.md`: components read state via `self._tab`, patches must still intercept; add a mutation check per R6 for any patched target you touch). Dialog: "Broadcast includes protected environments — You are about to send input to N sessions, M of them in Production (…). Continue?", `Cancel` (default) and destructive `Broadcast anyway`; wrapped labels (§0.8). Declining leaves broadcast off. `tests/test_broadcast_ended.py` and `refactor/test_broadcast_characterization.py` stay green. Extend the existing multi-session macro confirmation text.
3. **Run Command:** keep `needs_confirmation()` and its tests as is; add a separate pure `protected_targets(hosts, registry)`; `multirun_confirm.py` (+ caller in `controllers/multirun.py`) always asks when protected hosts are targets (if enabled), listing them, independent of `CONFIRM_ABOVE`; show badges in `multirun_targets.py`.
4. **Connect confirmation** (optional): in `session_controller.py`/`host_actions.py`.
5. **Live updates:** environment edits in Settings or a host's environment change update open sessions' marker/chip/strip immediately via the registry subscription (no polling). Test with fake tabs.

---

## 10. Export and import (`.ophion`)

Goal: an export carries the **environment definitions** and every host's environment; importing restores both and reconciles with the importing computer's own list. Format `ssh-manager-export` **stays at `VERSION = 1`**: the change is additive (older versions ignore unknown top-level keys, still import the hosts, and keep the environment text as an unlisted value). Bumping the version would make old builds refuse the file — don't.

### 10.1 Export (`ophion/exporters/native.py`)

- `build_export(..., environments: Optional[Sequence[Environment]] = None)` (new keyword, default `None` = today's behaviour). `ExportOptions` gains `environments: bool = True`.
- When `environments is not None`, the document gets a top-level **`"environments"`** list (right after `"credentials"`) and `options` gains `"environments": <bool>`. When `None`, the document must be **byte-identical to today's** (so `persist_ophion_reexport.json` and `tests/test_native_export.py` stay unchanged).
- Entry shape (stable key order): `{"name", "color", "badge", "protected", "aliases"}`; colour through the existing `normalize_color` (upper-case `#RRGGBB`, `""` for none/invalid, counted in the report like other colours); order = the registry order (so import keeps the order).
- **Which environments:** scope `"all"` → every defined environment; scope `"groups"`/`"hosts"` → only the environments referenced (via `resolve`) by the exported hosts, in registry order. Unlisted host values are exported verbatim (hosts keep `metadata.environment`); they are not added to the list.
- **Option off (`ExportOptions.environments=False`):** omit the top-level list **and** drop `metadata["environment"]` from the exported hosts (like Notes and tags); record the count in the report. Default on.
- **Not exported:** the safety toggles (they are application settings). The docs' "never exported: application settings" line stays true except for the environment *definitions*; say so explicitly.
- Integrity needs no change: the hash already covers every top-level key except `exported_at`/`integrity`. Add a test that the hash changes when `environments` is edited and verifies when untouched.
- `ExportReport` gains `environments: int` and `hosts_unlisted_environment: int`; `render_export_report` prints "Environments: N" and, when > 0, "Hosts whose environment is not in the list: N (their text is exported as it is)". Names/counts only.
- Encrypted exports carry it inside the encrypted document — nothing to do; add a round-trip test.
- **Dialog (`NativeExportDialog`, thin edits or a helper):** new check box **"_Environments (names, colours and protection)"**, default on, insensitive with a tooltip when the registry is empty; `values()`/`ExportOptions` carry it; `NativeTransferController.export()` passes `win`'s registry items. Keep the dialog's width within the standard size (dialog sweep).
- Legacy folder inventories cannot make `.ophion` exports at all (existing limitation, `_store()` message); no change. OpenSSH config export keeps treating `environment` as app-only.

### 10.2 Reading a file (`ophion/importers/native.py::read_native`)

- `NativeDocument` gets `environments: List[FileEnvironment]` (new frozen dataclass: name, color, badge, protected, aliases). Parse `value.get("environments")` with the **same validation as `EnvironmentSettings.from_dict`** (reuse its validator; `_clean_text`, `MAX_STRING`, name ≤ 32, ≤ 24 entries, ≤ 8 aliases, `#RRGGBB(AA)` colours normalised, booleans only, duplicates by case-folded name dropped). Invalid entries are left out with a WARNING `Issue` (new `Code.INVALID_ENVIRONMENT`, message names the entry's position/name only). Older files without the key → empty list, no issue.
- Keep reading host `metadata.environment` exactly as today (verbatim, cleaned).

### 10.3 Planning and reconciling (pure, testable)

New pure function (in `ophion/environments.py` or `importers/native_environments.py`):

`plan_environments(file_envs, local_envs, policy) -> EnvPlan(add, update, keep, conflicts, host_value_map)`

- Matching: a file environment matches a **local** one if its name equals the local name/alias, or any of its aliases equals the local name/alias (case-fold, NFC).
- **Policies** (a wizard choice, default `ADD_MISSING`): `ADD_MISSING` (add the ones with no match; matched ones keep the local definition: **local wins**), `UPDATE_EXISTING` (also overwrite colour/badge/protected/aliases-union of matched ones), `SKIP` (import none).
- **Conflicts:** a new name that clashes with an existing alias/name only case-insensitively is *matched*, not added; two file entries mapping to one local environment merge; if adding would exceed 24, add what fits and report `TOO_MANY` (warning).
- **Safety rule:** importing a file never *removes* protection from an existing environment, even with `UPDATE_EXISTING` (`protected` only goes false → true from a file). A *new* environment brings its own `protected` flag; the Review step shows it.
- **`host_value_map`:** for each host value in the file (case-folded) → the **canonical local name** it will resolve to after the merge (via name/alias match against the final list). Hosts are written with the canonical name when mapped; unmatched values (not in the file's list and not local) stay **verbatim** (unlisted) and are counted.
- With `import_environments = False`: policy forced to `SKIP`, **and** `metadata["environment"]` is dropped from imported hosts (like `import_notes=False` drops notes/tags in `host_entry`). On conflict policy **Update the existing host** with this option off, **keep the existing host's current `environment`** instead of erasing it (today `update_host` replaces metadata wholesale — read the existing value first, in the commit path, not in the worker; do not change the existing notes behaviour, only mention it in the report if you find it surprising).

### 10.4 Options, wizard and commit

- `NativeImportOptions` gains `import_environments: bool = True` and `environment_policy: EnvironmentPolicy = EnvironmentPolicy.ADD_MISSING`; `plan_native`/`apply_mapping` gain an optional `local_environments: Sequence[Environment] = ()` (default keeps every existing call and test working). `NativeJob` gains `environments_to_add`, `environments_to_update`, `environment_hosts_mapped`, `environment_hosts_unlisted`.
- **Wizard (`NativeImportDialog`, put the widgets in a new helper module/class, thin hooks only):**
  - File step summary: "Environments: N in the file" when present.
  - Options step ("What to import"): check **"Import _environments"** (default on, hidden when the file has none and no host has an environment) + combo "If an environment already exists here": **Keep mine (default) / Also update colour, badge and protection** (disabled when the check is off).
  - **Review step:** a compact table/list: *will be added* (name, colour, protected), *already exist* (kept / updated), *skipped (limit)*; and "N hosts use an environment that is not in any list; kept as text" with a pointer to Settings → "Add environments found in hosts…". The copyable report (`render_native_report`) gains the same lines (counts and names, never host field values).
- **`commit_native`:** unchanged transaction semantics (hosts, groups, bindings in one transaction; nothing environment-related can make the DB commit fail). Environments live in `settings.json`, not the store, so they are applied **after the commit** exactly like colours and smart groups: `NativeImportReport` carries `environments_to_add` / `environments_to_update`; `NativeTransferController.apply_after_commit(report)` (thin call to a helper) merges into the registry **on the main thread**, saves `AppSettings`, notifies subscribers (tree, chips, combos refresh once), and on a save failure appends the warning "The hosts were imported, but their environments could not be saved." The import result toast mentions "N environments added" when > 0. A cancelled/failed import changes **no** environment.
- Importing hosts whose environment is unlisted must not block or warn loudly (INFO issue `ENVIRONMENT_UNLISTED` with counts).
- Conflict policies (skip/copy/overwrite) behave as today; environment handling follows the host that is written.

### 10.5 Tests for export/import (required)

- Export: no `environments` argument → document **byte-identical** to the current golden; with environments → key present, order, colour normalisation, scope `"groups"`/`"hosts"` subsets, option off drops list and host values, unlisted values kept verbatim, integrity (changes when edited, verifies when untouched), plain + encrypted round trip, determinism (two exports differ only in `exported_at`), the secret audit unchanged (an environment named "password" is a name, not a secret key: only metadata *keys* are audited, make sure the new top-level list is not touched by `SECRET_KEY`).
- Read: valid/invalid entries, too many, duplicates, bad colours, over-long strings, non-string aliases, missing key (old files), `.sshm` files, newer version still refused.
- Plan: every policy; name-vs-alias matches; case/NFC/Persian names; local wins; protection never removed; 24 limit; `host_value_map` canonicalisation; unlisted counted; option off.
- Commit/UI: after-commit merge on the main thread; settings save failure path; cancelled/failed import leaves registry untouched; overwrite policy with the option off keeps the existing environment; copy/skip policies; registry empty on this computer + file with environments → added; both backends are not relevant for import (store only) but run the host-level checks on the store.
- Wizard smoke (`tests/test_native_ui.py` style): options visible/hidden, review lists, dialog width (sweep).
- **Round trip A → B:** export from an inventory with a custom environment (colour, badge, protected, alias) and hosts using it (and one unlisted host), import into a fresh profile with the default registry: the custom environment is added, hosts resolve to it, the unlisted one stays text; import the same file again with *Skip*: nothing changes (idempotent).
- **Cross-version:** extend `tools/crossversion_data.py` / `tools/refactor_crossversion.sh` so a file with `environments` is imported by the `pre-refactor` build (it must ignore the key and keep host `environment` text) and a file from the old build imports cleanly into the new one.
- Persistence goldens: all existing goldens unchanged; add new goldens for the new export/import behaviour (`OPHION_UPDATE_GOLDENS=1` only for **new** files; never regenerate existing ones).

### 10.6 Docs

Update `docs/export-import.md`: the export check box, the format example with `"environments"`, the key's schema, the "which environments are exported" rule, "Not exported" wording, import options and the Review step, the conflict/safety rules, version compatibility (older versions ignore the list and keep the host text). Add `docs/environments.md` (concepts, Settings page, stored value, aliases/rename/delete, safety settings, filters, export/import) and a short note in `docs/ui-design-system.md` for the new tokens.

---

## 11. Other tests (required, besides §10.5)

Unit (no display): `Environment`/`EnvironmentSettings` validation/uniqueness/limits/colour rules/seeding/round-trip/malformed input; `resolve()`; rename-keeps-alias; delete + move; "found in hosts"; "Match to list"; `filter_host` `environment:` (names, aliases, quoted); `env_grouping` (Folders mode golden = today's output; Environment tree shape, counts, pruning, No-environment/Unlisted, ordering, key collision, selection kept); chips logic; `UiState` defaults/coercion/round-trip/older files; safety guards; derived-colour contrast (both themes); backend parity on `StoreConfigManager` and legacy `ConfigManager` for set/bulk-set/rename-rewrite (`tests/test_inventory_backend_contract.py` style); settings migration (file without `environments` loads defaults; existing `prod`/`staging` hosts resolve).

GTK smoke (`tests/gtk_window_fixture.py`; skip cleanly without a display): host dialog combo (order, unlisted entry, None, Manage), Settings page flows (add/edit/reorder/delete/rename/found-in-hosts/Apply vs Cancel, width), tree mode toggle + chips at narrow width + drag host → environment node + no folder actions on environment nodes, session chrome (appears/disappears live, terminal size unchanged), broadcast and Run Command confirmations. Register new dialogs in `dialog_sweep.py`; update `tools/ui_snapshots.py` fixtures and regenerate snapshots (dark and light) — the snapshot gate compares with `pre-refactor` at 1 % tolerance, so intentional UI changes may need the snapshot tool's own mechanism; follow `docs/refactor/baseline.md` §deviations 4 and report any image that exceeds tolerance with the reason.

Run the **full gate** (`tools/refactor_gate.sh`, and `--phase-end` once at the end): report suite counts before (1901 passed, 1 skipped) and after, the benchmarks table, and the ratchet results.

---

## 12. Order of work (each step ends with a green gate)

1. `ophion/environments.py` (model, validation, resolve, seeding, registry/observer) + `AppSettings.environments` with "write only when not default" + tests (goldens unchanged).
2. Theme `environment_style()` + contrast tests; details panel / host page read the registry (fallbacks kept).
3. Settings → Environments page (new module) + `PreferencesValues` hook + rename/delete/found-in-hosts/reset + tests.
4. Host dialog combo (new helper module), templates, `bulk_tag`, folder action, "Match to list" + tests (both backends).
5. `environment:` filter with registry + quoting + help text.
6. **Export** (§10.1) + report + dialog check box + tests + docs part.
7. **Import** (§10.2–10.4): read, plan (pure), options/wizard/review, after-commit apply + tests + round trip + cross-version.
8. Pure `env_grouping` + `RowKind.ENVIRONMENT` + key namespacing + tests.
9. Sidebar UI: segmented control, chips, `UiState` fields (non-default only), Folders-mode badges, drag & drop + tests.
10. Production safety: chrome, broadcast guard, Run Command + macro confirmations, optional connect confirmation, live updates + tests.
11. Docs (`environments.md`, `export-import.md`, `ui-design-system.md`), `ui_snapshots`, dialog sweep, performance on `large_inventory`, `--phase-end` gate, final report.

---

## 13. Acceptance checklist (report pass/fail for each)

- [ ] Environments are defined in Settings → Environments (add/edit/reorder/delete, colour, badge, protected, aliases); seeded once; empty list respected; goldens unchanged.
- [ ] Host dialog, templates and bulk dialog use a drop-down of defined environments; no free text; unlisted values preserved and shown "(not in list)"; "Manage environments…" works.
- [ ] Stored value = `metadata["environment"]` = the environment name; no schema change; both backends and OpenSSH export behave as before.
- [ ] Rename never orphans hosts (alias kept); delete leaves hosts intact unless moved.
- [ ] **Export contains the environment definitions** (all, or the referenced ones for partial exports) **and every host's environment**; option to leave them out; report lines; encrypted and plain; file without environments is byte-identical to today's.
- [ ] **Import restores definitions and host environments**, with options (import yes/no; keep mine vs update), a Review summary, local-wins and never-remove-protection rules, canonical names on matched hosts, unlisted kept as text, applied after the DB commit, settings-save failure handled, cancelled/failed import changes nothing; re-import with Skip is idempotent.
- [ ] Older builds import the new file (ignore the list, keep host text); the new build imports old files.
- [ ] Sidebar Folders mode unchanged (+badges); Environment mode correct (counts, pruning, No environment/Unlisted, no folder actions on environment nodes, key collisions handled, per-mode expand state); chips never wrap and are accessible; D&D host → environment; folder drop refused; `environment:` filter with names/aliases/quotes.
- [ ] Protected cues (tab marker, header chip, strip) + broadcast / Run Command / macro confirmations; live updates; every toggle in Settings with the stated defaults.
- [ ] Contrast meets AA in light and dark; densities respected.
- [ ] All ratchets green (no unapproved class growth; any allowlist entry listed with exact size and reason); no new `getattr(manager, "store", None)`; no `win._…` read increase; API surface only grows; patch targets resolve; hostmodel not imported; dialog sweep passes.
- [ ] No keybox/crypto/format names changed; no plaintext secrets; full gate green incl. `--phase-end`.

## 14. Final report format

1. What you found vs this prompt (differences, decisions).
2. Files added / changed; every class-growth allowlist entry touched (exact size + reason) for the owner's approval; every test edit (R4-style, with justification).
3. Data compatibility: older settings/ui_state files, older builds reading new settings/exports, the "write only when not default" cases.
4. Export/import behaviour table: what is exported per scope and option; what happens on import for each policy; an example document.
5. Test counts before/after; skipped tests and why; gate results (all steps), benchmarks table.
6. Screenshots (dark + light): Settings page, host dialog drop-down, export dialog, import options + Review, Folders mode, Environment mode, chips narrow/wide, protected session chrome, broadcast and Run Command confirmations.
7. Known limitations and anything left for the owner.
<!-- END ORIGINAL SOURCE -->

## Archive provenance and subsequent decisions (not part of the original source)

Version: v3, supplied directly by the owner; replaces v1/v2. All sections 0–14 and all eleven stages are retained. The original introduction’s §14 work-order cross-reference is intentionally not corrected: actual stages appear in §12.

The referenced `ophion-environment-grouping-mockup.png` is currently unavailable. This blocks later mockup-based grouping/safety acceptance, not Package A.

Approved subsequent interpretation: Approach A keeps exact legacy filter signatures and separate environment-aware resolvers with one implementation. Mechanical Environment-aware test-call migration is approved, with assertions preserved and edits recorded. See [the complete owner authorization](../engineering/master-contract.md#archive-provenance-and-subsequent-decisions-not-part-of-the-original-source) and [final reconciliation](../phase-0-final-reconciliation-2026-12-03.md). Other suggested deviations remain proposals unless explicitly approved; do not rewrite this source to incorporate them.
