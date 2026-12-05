# Ophion — Final Phase 0 reconciliation and recovery authorization plan

Date: 2026-12-03  
Repository: `/home/farid/Documents/ssh`  
Branch: `feature/environments`  
HEAD: `33867cd7c8cab1d04f389e7a39712fb2b46cd1af`  
Disposition: **READY WITH EXPLICIT CONDITIONS — for narrowly scoped Step 5 recovery only.**

This is the final specification reconciliation, not another general engineering audit. It supplements and preserves [the initial audit](phase-0-engineering-audit-2026-12-03.md) and [the focused review](phase-0-audit-review-2026-12-03.md). The owner's earlier instruction to save reports authorizes this report artifact only. No source, test, governance, CI, quality-gate or approved-baseline change is authorized or made by this report. No files have been staged or committed.

## 1. What I found versus the original prompt

- **The complete specification is now available.** Source: the owner's message titled **“Ophion — Environments (defined in Settings) · Group by Environment · Production safety · Export/Import — Implementation Prompt (v3)”**. It explicitly replaces v1 and v2. All numbered sections **§§0–14**, the eleven implementation stages in **§12**, acceptance checklist in **§13**, and final-report requirements in **§14** are present. The earlier reports' missing-specification blocker is superseded by this receipt; their historical contents remain unchanged.
- The introduction points to §14 for implementation order; the actual order is in §12. This report uses §12. The specification's **1901 passed / 1 skipped** is its historical source-baseline statement, not a newly executed result.
- The referenced `ophion-environment-grouping-mockup.png` has not been located in the repository inspected during Phase 0. Its absence prevents reference-mockup acceptance of later grouping/safety UI; it does not prevent filtering recovery.
- Existing commits cover substantial portions of stages 1–5. Stages 1–4 are **not fully accepted**: confirmed integrity defects and specification gaps remain despite passing happy-path tests. Stages 6 and 7 have legacy host-metadata transport, but the new definition-export/import feature is absent in the inspected native paths.
- The dirty edits restore old filter signatures and introduce resolver functions. They leave one missing import and committed feature tests calling the now-incompatible keyword interface. Both failures were reproduced in the earlier audits.
- The specification requires rename preservation and at most eight aliases. The current rename truncates existing aliases. The live editor also bypasses parts of the settings-loader validation. These belong in a separate validation/preservation package.
- The specification explicitly says **one registry per window** (§3.3), while the owner's later preference is synchronized application-wide definitions if consistent with Settings ownership. Preserve window-owned registries and propose synchronization through existing application/settings ownership; do not silently introduce a singleton.
- `EnvironmentCombo` uses `Gtk.ComboBox` with a text/colour renderer, rather than literal `Gtk.ComboBoxText`. It already provides `environment_value` / `set_environment` aliases and prevents free-text entry. Preserving this working widget is preferable unless literal widget-type compliance is required. Other behaviour differences—whitespace stripping, empty-registry sensitivity, and incomplete live refresh—need correction or a recorded decision.
- The workflow alleged to have been deleted, `.github/workflows/tests.yml`, is present and unchanged. No restoration is required.
- Existing screenshots are partial baseline evidence, not Environment workflow acceptance. Full-gate, cross-version, performance and release acceptance remain outstanding.

## 2. Evidence and repository checkpoint

### 2.1 State verified for this reconciliation

`git status --short`, branch/HEAD inspection, source reads and the two-file diff confirm the existing checkpoint:

```text
 M ophion/gtkui/controllers/tree.py
 M ophion/gtkui/controllers/tree_controller.py
?? docs/phase-0-audit-review-2026-12-03.md
?? docs/phase-0-engineering-audit-2026-12-03.md
```

Saving this document adds only `docs/phase-0-final-reconciliation-2026-12-03.md`. The two source edits remain the recovery starting point. Do not reset to a commit or reconstruct the feature.

Relevant verified history remains `901f5d5` → `694bef9` → `074b606` → `96bfdd5` → `bd74833` → `33867cd`: refactor baseline, model/settings, theme, Settings page, host/bulk/folder actions, filtering respectively. A commit's presence is not acceptance evidence.

Preservation fingerprints taken before saving this report:

| File | SHA-256 |
|---|---|
| `ophion/gtkui/controllers/tree.py` | `1f1486649c6774e1f6c63078e49df9650f24fa450310980705c6f390fa1c4861` |
| `ophion/gtkui/controllers/tree_controller.py` | `037816c81cf1cd0b92cdb653be8bf54bc9246baed4d1e801f638ec5671b0fb18` |
| `docs/phase-0-engineering-audit-2026-12-03.md` | `1c48d3a790ebb82db6c4a400c03e098cecd8409039d7599ae30dedb033d361b7` |
| `docs/phase-0-audit-review-2026-12-03.md` | `36889c738f871c6a3d1a63298c3fb8a4c0e2a470b4edcc2687302255d58e2d7a` |

### 2.2 Reused execution evidence

These are **previous Phase 0 executions**, recorded in the two preserved reports. They were not rerun merely to save this reconciliation. They cannot be summed into a unique full-suite count because scopes overlap.

| ID | Exact command / evidence | Outcome and limitation |
|---|---|---|
| T1 | `PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest -q -p no:cacheprovider tests/test_environments.py tests/test_environment_hosts.py tests/test_gtkui_tree.py` | Exit 1; 39 passed, 1 failed, no skips. `FilterTests.test_names_and_aliases` raises the keyword `TypeError`. Review repeat with `GSETTINGS_BACKEND=memory` confirmed it. |
| T2 | `PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 tools/run_gtk_tests.py -- python3 -m pytest -q -p no:cacheprovider tests/test_environments_page.py tests/test_environment_combo.py tests/test_environments_settings_ui.py` | Successful retry: exit 0, 37 passed, no skips. Initial attempt failed to start X under the earlier sandbox; it was not a product-test pass. |
| T3 | `PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest -q -p no:cacheprovider tests/test_architecture_boundaries.py tests/test_gtkui_theme.py tests/test_tasks.py` | Exit 0; 53 passed, no skips. A denied dconf-write warning limits environmental cleanliness; future GTK checks use private X and memory settings. |
| C1 | `PYTHONDONTWRITEBYTECODE=1 python3 tools/api_surface.py --check tests/refactor/api_surface.json` | Exit 0, zero missing/changed entries. Static API agreement did not detect the runtime failures. |
| C2 | `PYTHONDONTWRITEBYTECODE=1 python3 tools/arch_metrics.py --check tests/refactor/metrics_baseline.json` | Exit 0, zero regressions. Passing metrics does not prove every prose architectural rule. |
| S1 | `ruff check --no-cache ophion ssh_manager tools tests main.py` | Ruff 0.14.2; exit 1, F401/F821 in interrupted `tree.py`. Committed HEAD's file checked through stdin passed. |
| S2 | `PYTHONDONTWRITEBYTECODE=1 mypy --no-incremental --cache-dir=/dev/null` | Mypy 1.18.2; exit 0, eight configured files. No repository-wide typing claim. |
| R1 | Synthetic `search_reveal_keys_resolved` call; exact executable snippet is in initial audit §N | Exit 1; `NameError: name 'filter_host_resolved' is not defined`. |
| R2 | Isolated synthetic write/settings/alias/CSS probes, review §6 | Stale writes, replacement identity, failure leakage/reporting, swallowed settings failure, alias loss and CSS namespace collision demonstrated. The reports preserve outcomes; they do not preserve every probe's complete executable body. Permanent regressions must be added after approval. |
| V1 | Existing `tools/ui_snapshots.py` through private-X runner, review §7 | Two runs exited 0; 16 PNGs, seven inspected. GDK assertions, no approved-reference comparison, incomplete workflows. |

No full refactor gate, phase-end gate, full security suite, complete cross-version harness, benchmark comparison or packaging certification is claimed. Current reconciliation uses source inspection and prior evidence; it introduces no new runtime test result.

### 2.3 Traceability notation

The following IDs are **specification references**, not invented replacement requirements. Bullet descriptions distinguish clauses within their original section.

Implementation labels: **V** = IMPLEMENTED AND VERIFIED for the stated narrow assertion; **U** = IMPLEMENTED BUT UNVERIFIED; **P** = PARTIALLY IMPLEMENTED; **X** = IMPLEMENTED INCORRECTLY; **N** = NOT IMPLEMENTED; **B** = BLOCKED; **Q** = REQUIRES CLARIFICATION. Validation evidence is separate; a passing subset does not certify an entire row's acceptance criteria.

Paths in tables are repository-relative. `ui/` below abbreviates `ophion/gtkui/`; `core` means `ophion/environments.py`. Test filenames refer to `tests/` unless prefixed otherwise. References to future coverage identify required tests, not existing passing tests.

## 3. Complete specification traceability matrix

### 3.1 Hard constraints, reuse and owner requirements

| Specification | Expected behaviour | Current implementation / evidence | Status; validation; missing work and acceptance |
|---|---|---|---|
| §0.1; §13 security | Freeze secret handling, four crypto files, identifiers, legacy conversion | Existing security architecture; `tests/refactor/test_security_invariants.py`, `test_persistence_golden.py`; earlier baseline diff inspection | U. No audited feature changes to frozen crypto identified; full security/golden checks not run. Accept only byte-identical protected artifacts and unchanged identifiers/secret behaviour. |
| §0.2; §13 stored value | Keep `metadata["environment"]`, both backends, no schema column; use `InventoryBackend` / `has_store` | `environment_hosts.py`, `environment_writes.apply_changes`, `inventory/backend.py`; `test_environment_hosts.py` store/folder tests | P; happy-path T1 passes, R2 failures. Accept backend parity where contracted, stable identity, metadata preservation, no schema change and truthful backend-specific outcomes. |
| §0.3 | Core GTK-free; UI in gtkui; old module paths remain alias shims | Core model/plans separated; `tests/test_architecture_boundaries.py`, `tests/refactor/test_alias_shims.py` | U overall; T3 boundaries pass, full alias/security gates pending. Future export/import logic stays core; no implementation in shims. |
| §0.4 class ratchets | Existing class limits/exact allowlist; new classes ≤600; approved growth only | `tools/arch_metrics.py`, `metrics_baseline.json`, `class_growth_allowlist.txt` | V for earlier C2 snapshot; future changes unverified. Report every proposed allowlist edit; Step 5 should require none. Existing entries are not retroactive owner approval. |
| §0.4 controllers/API | No added private-window reads; ControllerBase dependencies; preserve API/patch targets | `ControllerBase`, `EnvironmentController`; `api_surface.json`; C1/C2 | P. Exact signatures pass C1, feature call fails T1. Preserve imported `tree.filter_host`, old wrappers, shims and patch targets; runtime checks required. |
| §0.5 | TaskRunner, main-loop apply, no worker manager refresh/tree replacement | `tasks.py`, `ui/tasks.py`; counts/match use `run_task`; found scan/rewrite synchronous | P; T3 validates task subset, not all workflows. Move required computations through existing runner, guard stale/lifetime delivery; never move mutable manager refresh to worker. |
| §0.6 | Existing tests never weakened; mechanical changes recorded; old persistence goldens byte-identical | `docs/refactor/test-edits.md`, golden tests | U for overall feature. Recovery test-call migration must retain assertions and be documented. Full golden checks required; no baseline regeneration. |
| §0.7 | No new hostmodel call sites/imports | Earlier baseline inspection; architecture tests | U overall. Continue source/test enforcement; do not use HostFacts to implement Environment. |
| §0.8 | Width-bounded labels, SMALL nonresizable dialogs, sweep/a11y registration | Environment dialogs use BaseDialog/wrapped_label; `tests/dialog_sweep.py` registrations exist | P; T2 smoke passes, full width/sweep/a11y acceptance pending. Long Unicode/translated labels must fit. |
| §0.9 | All new user-facing strings use i18n | Most UI strings use `_`/`ngettext`; `core.name_error()` returns English text directly to editor | P; source-confirmed gap. Localized validation feedback required without changing core/UI boundaries. |
| §0.10 | Known timing/order flakes: one rerun, then real failure | `docs/refactor/baseline.md` | U for full gate. Preserve named failure evidence and both attempts; no new skips. |
| §1 | Reuse existing extension points, report prompt/source differences | Existing native export/import, tree, theme, settings and terminal paths in both audits | Inspection complete for relevant paths; differences recorded in §1 of this report. No parallel subsystem authorized. |
| §2.1–5 | Settings definitions, dropdowns, grouping/chips, protected cues, definition transport | Existing stages 1–5 partial; §3.2–3.8 below | P overall. Each owner requirement is expanded below; primary UI presence alone is insufficient. |

### 3.2 Model, registry and persistence

| Specification | Expected behaviour | Current symbols / tests | Status; validation; missing work and acceptance |
|---|---|---|---|
| §3 model shapes | Frozen Environment, validated nested settings, observer registry | `core.Environment`, `EnvironmentSettings`, `EnvironmentRegistry`; `test_environments.py` | P. Models exist and tested subset passes T1; live edit validation is weaker than loader. Accept common rules across load/edit/import without speculative abstraction. |
| §3.1 stored name | Plain string in existing metadata; no environment IDs | `environment_hosts.value_of`, backend metadata writes | P; name storage exists. Stable *host* identity for write plans does not change stored Environment semantics. No schema change. |
| §3.1 names/limits | Trimmed names 1–32, no controls, ≤24, NFC/casefold uniqueness across aliases | `fold`, `name_error`, `parse_environment`, `clean_list`; editor `error`/`environment` | P; core tests in T1; live editor misses alias validation. ZWNJ is explicitly allowed by `_has_control`; reconcile “no controls” with Persian support before changing that policy. Accept consistent validation and actionable rejection. |
| §3.1 colours/badges | Six-digit colour or automatic; uppercase badge ≤4 | `normalize_color`, `badge_text`, parser; `test_environments.py` | P. Alpha input normalized to six digits (also required by import §10.2); uppercase after slicing can exceed four for expanding Unicode. Boundary test required; no silent removal of existing alias data. |
| §3.1 aliases | Deduplicated NFC/casefold, ≤8, ≤32 characters, cross-environment uniqueness | Parser validates many cases; editor `environment()` only raw case-sensitive dedup; `clean_list` drops conflicting aliases | P. Loader tests do not establish live validation. Reject invalid edits explicitly; distinguish corrupted-file recovery from user-edit preservation. |
| §3.1 resolve/performance | Trim/name-or-alias lookup; unknown/empty None; prebuilt index; 5000 lookups in few ms | Registry `_rebuild`, `resolve`; model tests | P: behaviour subset tested T1; runtime performance unmeasured. Preserve O(1) lookup per value and benchmark rather than inventing a stricter threshold. |
| §3.1 seeding | Missing key defaults; empty list retained; legacy alias meaning unchanged | `DEFAULT_ENVIRONMENTS`, `from_settings`; defaults mirror legacy theme aliases | V for tested model cases T1. Verify legacy alias parity in regression coverage; do not import GTK theme code into core merely to “derive” constants at runtime. |
| §3.1 unlisted | Preserve text as-is, neutral, never protected | Registry resolves None; combo `set_text`, snapshot `value_of`, host metadata builder strip whitespace | P; basic unknown tests T1/T2 pass, exact raw text preservation not satisfied by stripping paths. Preserve raw payload separately from comparison normalization. |
| §3.1 rename alias | Old name automatically retained; no loaded/unloaded/read-only host orphaned | `core.rename`; page `apply_edit`; existing rename tests | X; R2 alias-capacity probe loses previous alias. At capacity reject rename unless capacity is made available explicitly; keep protection/resolution. |
| §3.1 rename rewrite | Optional writable-host canonical rewrite; worker computation, store transaction, main-loop apply | Page `apply_edit` calls `rewrite` synchronously; `environment_writes.apply_changes` | P; T1/T2 happy paths, R2 integrity failures. Acceptance requires worker plan + stable identity/stale checks + accurate results and backend failure recovery. |
| §3.1 delete | Confirm count; default leave unlisted; optional destination | `EnvironmentRemoveDialog`, `apply_remove`, `core.remove`; page tests | P; T2 happy paths. Failure/partial outcome and stale count/host selection acceptance pending; leave raw host metadata intact by default. |
| §3.1 semantic colour/badge | Independent of tree accent/inheritance; automatic position palette; explicit/derived badge | `PALETTE`, registry `color_of`, `badge_text`; theme helpers | P; core/theme subset T1/T3. Custom badge/name display and Unicode length need completion. |
| §3.1 styles; §8 | Theme-derived AA styles | `ui/theme/tokens.py::environment_style`; theme tests | V for tested colour samples in T3, not all rendered contexts. See §3.5. |
| §3.2 | AppSettings field, validated loading and save entry | `settings.py` loading and `environments.write_into(payload)` | P. Serialization exists; save exceptions swallowed. Model serialization tests are not disk-failure acceptance. |
| §3.3 ownership | Window-owned registry, no global registry, controller ports | `ui/controllers/environments.py::EnvironmentController`; app/window settings sharing | P. Existing ownership fits v3, but cross-window definitions/CSS synchronization incomplete; explicit ownership reconciliation in §5. |
| §3.3 notifications | All changes refresh rows/chips/counts/combos/session chrome without duplicated resolve | Registry `set`/`subscribe`; controller CSS subscription; combo refresh after Manage | P. Observer exists; live consumer coverage incomplete, grouping/safety absent. Test edits/reset/import/host changes with open dialogs and sessions. |
| §3.4 defaults/goldens | Omit defaults/safety defaults; explicit empty list written; old builds ignore additions | `EnvironmentSettings.write_into`, settings tests; persistence golden/cross-version infrastructure | P overall; V for narrow serialization tests T1. Run full byte-identical goldens and old/new settings harness before acceptance. |

### 3.3 Settings and assignment workflows

| Specification | Expected behaviour | Current symbols / tests | Status; validation; missing work and acceptance |
|---|---|---|---|
| §4 module/page placement | Separate page after Appearance, thin PreferencesValues hook | `EnvironmentsPage`, `environment_settings.attach_page`, `PreferencesValues`; placement tests | V for T2 placement/integration cases. Existing controller attachment differs from literal instantiation wording; retains thin composition and should be preserved unless owner requires otherwise. |
| §4 list/counts | Dot, name, badge, protected marker, counts; worker scan and pending dash | Page `_row`, `_count_hosts`, `_counted`, `_refresh` | P; T2 counts pass. Initial count worker; subsequent recount synchronous. Measure and review required computation/lifecycle boundaries. |
| §4 CRUD/reorder | Add/Edit/Remove, move, double-click, named buttons | Page actions/list; `test_environments_page.py` | P; normal interactions tested T2; a11y/keyboard/full validation not accepted. |
| §4 editor | SMALL nonresizable, live inline errors, colour picker/automatic, badge/protected/aliases help | `EnvironmentEditDialog`; name validation and native colour button | P; T2 simple validation. Alias/capacity validation, i18n, badge limit and rendered picker consistency remain. Preserve existing picker unless comparison establishes a required change. |
| §4 found-in-hosts | Distinct unknown counts; select add/alias; only confirm changes; worker scan | `FoundInHostsDialog`, `add_found`, page `add_found_in_hosts` | P; selection tests exist, scan is synchronous. Reject destructive alias truncation/collisions; add worker/lifetime tests. |
| §4 reset/empty | Confirm reset; Add defaults; preserve deliberate empty list | Page `reset`, empty state; model/page tests | P; T1/T2 normal paths. Verify cancel, sessions/live consumers, alias/protection consequences and failure feedback. |
| §4 Safety | Toggles and defaults from §9 | `SAFETY_LABELS`, model six fields; page toggle test | V for model/control subset T1/T2; operational effects mostly not implemented. Macro setting remains existing MacroSettings, not a new seventh independent toggle. |
| §4 Apply/Cancel | Working copy; Apply save and live update; Cancel discards; hide features when registry empty | Page `values`/`host_changes`; `AppDialogs.apply_preferences`; settings UI tests | P; T2 cancel/happy Apply pass. Save outcome, partial writes, late callbacks, empty consumers require correction. |
| §5 dropdown | None then registry order, dots/names; no free text; unknown last selected | `EnvironmentCombo._fill`; combo tests | P; T2 normal order/unknown cases pass. Literal ComboBoxText deviation needs recorded acceptance, not automatic replacement. |
| §5 Manage | Flat button opens Environments; refresh preserving selection | Combo `_on_manage`/`refresh`; Settings layout/controller; test_manage | P; T2 helper behaviour. Test real nested workflow, external registry edits, focus return and destroyed owners. |
| §5 empty registry | Insensitive combo, hint and Manage | Combo `_fill` uses `not empty or bool(_unlisted)` | X against literal empty-insensitive rule when unknown stored text exists. Preserve value while disabling assignment; confirm desired ability to clear unknown values before implementing exception. |
| §5 getter/setter/canonical | Expose specified methods; canonical new choice; no automatic rewrite on load | Aliases `environment_value=get_text`, `set_environment=set_text`; original-alias preservation tests | P; T2 alias case passes; `set_text(...).strip()` loses raw whitespace. Preserve untouched raw text; canonicalize explicit choices/opt-in normalization. |
| §5 templates/bulk/performance | Reuse helper in template flows and bulk; build once; performance test green | HostDialog `_fill_from_template`, metadata builder, BulkTagDialog; combo template test | P. No distinct template editor established in inspected UI; verify actual template workflows. `test_host_dialog_perf.py` not executed in Phase 0. |
| §6 bulk contract | Environment check+combo, old ask unpacking preserved | BulkTagDialog/result helper; `test_bulk_dialog_result_still_unpacks` | P; T2 unpacking passes; failure/result UX and backend integrity remain. |
| §6 folder action | Include-subfolders/count/confirm, guard, skip read-only/shared, backend transaction | `environment_actions.folder_hosts`, `write`, `SetEnvironmentDialog`; menu and guard tests | P; T2 guard/happy paths; R2 write defects. Top-level child inclusion merits backend-specific test, not an assumed demonstrated bug. Dialog placement violates prose boundary. |
| §6 Match | Opt-in preview checkboxes, no writes until Apply, aliases/case/spaces canonicalized, worker | `environment_hosts.canonical`, page `match_hosts`/`_matched`; MatchDialog tests | P; T1/T2 normal paths. Stale plans/late callbacks and raw-value preservation incomplete. “Unlisted but resolves” is terminology ambiguity: treat as noncanonical but resolvable, not truly unknown. |
| §6 details/host page | Registry display name/colour; neutral unknown; fallbacks preserved | `details_presenter.py`, controllers/views host_page, environment_class | P. Registry CSS wired; raw/uppercased text remains in display paths and custom badge usage is incomplete. Verify approved representation before altering layout. |
| §6 filter | Resolve query and stored aliases; quotes; existing filters unchanged; help updated | `tree_controller.parse_filter`, filter wrappers/resolver; `tree.py` reveal helpers; sidebar help | X; T1 TypeError and R1 NameError. Acceptance and exact scope in §6 of this report. |
| §6 smart groups | String queries unchanged; chips transient | `smart_groups.py`, existing query pipeline | U for preserved existing representation; chip composition N. Test search/filter/smart-group conjunction after grouping work. |

### 3.4 Grouping, sidebar and tree identity

| Specification | Expected behaviour | Current source / existing relevant tests | Status; missing work and acceptance |
|---|---|---|---|
| §7.1 folders | Existing folder output plus precomputed env fields | `tree_controller.TreeRow`, `build_tree_rows`; `test_gtkui_tree.py` | N for specified Environment row additions; old tree subset T1 passes. Add exact folders characterization and data fields without renderer resolution. |
| §7.1 environment tree | Registry order, None, unknown nodes/Other >5, prune/count, empty dim only unfiltered | Proposed `controllers/env_grouping.py`; existing tree builder | N. Pure tests for ordering, counts, pruning, unknown threshold, empty/filter/search states required before UI. |
| §7.1 RowKind/handlers | New ENVIRONMENT kind; no folder mutation actions | `constants.RowKind`, context_menus, drag_drop, colors, favorites, session_tree, keyboard/tooltips/reveal | N. Audit every consumer and test safe actions; environment menu only Expand/Collapse/Edit. |
| §7.1 row keys | Namespace repeated folders, retain underlying colour/favorite identity, state per mode | `SessionTreeView` key/find/remap methods; tree key helpers | N. Collision tests with same folder in multiple environments mandatory; no persisted identity migration invented. |
| §7.1 selection | Mode switch preserves selected host and scroll; expands path | Tree/view selection and expansion infrastructure | N for new mode. Test selection, hidden target, scroll, search clearing, active sessions. |
| §7.2 toggle/state | Folders/Environment below search; hidden empty; nondefault group_by/env_filter only | SidebarView, UiState; existing state golden | N. Coercion/old-file/default byte identity and exact UiState allowlist update need approval. |
| §7.2 chip content | Ordered live counts ignoring chip itself, respecting search/smart group; None conditional | Proposed small widget/core chip helpers; SidebarView | N. Pure count/filter composition tests and live update tests required. |
| §7.2 chip interaction | Single/multi selection, toggle active to All, AND semantics, stale names removed, reset | Sidebar filter extension points | N. Test Ctrl/Shift, active clear, persisted stale values, keyboard Space/Enter and semantic names. |
| §7.2 chip layout | Never wrap; scroll/overflow at minimum width; both densities | Existing Relay tokens/components | N. Inspect actual narrow rendering, overflow discoverability and focus visibility in both themes/densities. |
| §7.2 performance | 5000-host environment rebuild ≤ approximately 1.5× folders; no refactor benchmark regression | `tests/large_inventory.py`, `tools/bench_large_inventory.py`, `tools/refactor_bench.py` | N for feature measurement. Record comparable workloads and event-loop responsiveness; no arbitrary capacity promise. |
| §7.2 D&D | Host→env assigns with >10 confirm/skip notice; folder target moves preserving env; folder→env refused | `controllers/drag_drop.py`, assignment helpers | N. Depends on safe writes. Test both modes, cancellation, read-only/shared and not-allowed cursor; main-thread apply. |
| §7.3 row badges | Dot before, badge after name; hidden none/unknown; ellipsis; density; precomputed | `views/session_tree.py::RelayRowRenderer._paint_badge` | N. No resolver in paint path; both themes/densities and narrow text acceptance required. |

### 3.5 Theme and safety

| Specification | Expected behaviour | Current source / tests | Status; validation; missing work and acceptance |
|---|---|---|---|
| §8 styles | EnvStyle dot/bg/fg/strip; text≥4.5, dot/strip≥3 both themes | `theme/tokens.py::environment_style`; `test_gtkui_theme.py` colour samples | V for tested derived samples T3. Function takes colour rather than literal Environment object; acceptable local boundary if registry supplies automatic colour. Actual surfaces/fallbacks still need rendered checks. |
| §8 fallback/provider | Keep legacy neutral helpers; one rebuilt provider, no leaks | `environment_css.environment_class`, `css_for`, `EnvironmentCss`, `SHARED` | P. R2 position-class collision demonstrated; leak/visible multi-window results unverified. Preserve one provider while fixing definition/scoping consistency. |
| §9 classification | Protected only by resolved flag; unknown never protected | `EnvironmentRegistry.is_protected`/resolve; model tests | V for core tested subset, operational integration N. No label-based access-control claim. |
| §9 toggle defaults | Tabs/header/strip/broadcast/multirun on; connect off; macro follows existing setting | Model/page six fields; MacroSettings existing | P overall; settings subset T1/T2. Every operational branch and disabled setting must be tested. |
| §9.1 chrome | SessionLabelInfo environment; tab badge/bar; header; 3–4px noninteractive overlay; no grid resize; SSH/SFTP/FTP/RDP | `tab_labels.py`, `terminal/labels.py`, `session_page.py`, `widgets/pane_frame.py`; geometry/pane characterization tests | N. Preserve no-env geometry, pointer selection, terminal grid and SIGWINCH behaviour; badge text not colour alone. |
| §9.2 broadcast | Pure guard on enable/include, capped names, Cancel default, destructive accept, decline off | `terminal/broadcast.py`; broadcast characterization/ended tests | N. Existing patch targets must intercept; add R6 mutation check where touched, no duplicated logic/state. |
| §9.2 macro | Existing multi-session confirmation setting; protected list in message | MacroSettings and terminal macro target paths | N. Test single/multiple targets, ended tabs, protected list cap, confirmation disabled and cancellation. |
| §9.3 Run Command | Separate pure protected_targets; preserve needs_confirmation/threshold; protected always asks if enabled; target badges | `multirun/safety.py`, `dialogs/multirun_confirm.py`, `multirun_targets.py`, `controllers/multirun.py` | N. Preserve existing tests unchanged; confirm below normal count threshold and no command on decline. |
| §9.4 connect | Optional off-by-default confirmation; per-host Don't ask again | `session_controller.py`, `host_actions.py` extension points | N/Q. Define stable suppression identity, persistence/lifetime and reset behaviour before implementing; do not alter authentication. |
| §9.5 live update | Definition or assignment changes refresh open session chrome, no polling/session loss | Registry subscriptions exist; session consumers missing | N. Fake-tab tests plus real rendered sessions; preserve terminal state/scrollback/selection and shutdown safety. |

### 3.6 Export and file reading

| Specification | Expected behaviour | Current source / existing tests | Status; missing work and acceptance |
|---|---|---|---|
| §10 version/security | FORMAT/VERSION1 unchanged; additive definitions; old readers keep host text | `native_format.py`; persistence/cross-version infrastructure | U for unchanged legacy contract; new transport N. Never edit crypto or native-format identifiers. |
| §10.1 optional argument | `build_export(..., environments=None)` exact old document when None; option defaults true | `exporters/native.py::build_export`, ExportOptions; `test_native_export.py` | N. Preserve signatures additively as expressly specified; byte-identical old golden required. |
| §10.1 shape/order | Top environments after credentials; ordered entry keys/name colour badge protected aliases; option bool | Native document builder, Environment.to_dict | N. Canonical serialization/order tests required. Reconcile general exporter colour helper with six-digit environment rule without changing other colour exports. |
| §10.1 scope | All definitions for all; referenced resolved subset for groups/hosts; registry order; raw unlisted retained | Native scope builder; registry.resolve | N. Scope tests include aliases, unused definitions, unknown text, empty scope and determinism. |
| §10.1 option off | Omit definitions and strip host environment, report removed count | ExportOptions/report/metadata cleaning | N/Q for off + environments=None precedence; otherwise explicit requirement. No change to unrelated notes or secret audit. |
| §10.1 settings boundary | Definitions only; no safety preferences | Existing metadata/options/export settings exclusions | N for new payload; whitelist definition shape. Test no toggles, credentials or internal registry state included. |
| §10.1 integrity/encryption | Existing hash covers new list; encrypted round trip | `native_format.py` hashing/wrapper; native tests | U for existing mechanism, N for new tests. Mutated list must fail integrity; unchanged verifies. |
| §10.1 report | Environment/unlisted counts and specified lines; names/counts only | ExportReport/render_export_report | N. Test zero/nonzero/pluralization and absence of host-field/secret values. |
| §10.1 dialog/controller | Default-on checkbox, empty insensitive tooltip, values/controller registry pass | `dialogs/native_export.py`, `controllers/native_transfer.py` | N. Thin hooks/helper, width/a11y and encrypted/plain workflow tests required. |
| §10.1 legacy/OpenSSH | No new folder native export; OpenSSH environment still app-only | Native controller `_store`, `inventory/openssh.py::_APP_ONLY` | U; preserve existing limitations. Verify no regression; don't add format support. |
| §10.2 data model/read | Frozen FileEnvironment, list on NativeDocument; old absent silent empty | `importers/native.py::read_native`, NativeDocument; native import tests | N. Backward-compatible construction/callers and old `.sshm` coverage required. |
| §10.2 validation/issues | Shared core validator, text/length/count/alias/boolean/colour constraints; warning invalid entries position/name only | Existing `_clean_text`, Issue/Code; core validator | N. Add INVALID_ENVIRONMENT; malformed/duplicates/limits tests. Resolve live/core validator gaps before reuse; no host values in messages. |
| §10.2 host text | Continue cleaned verbatim metadata.environment | Existing native host metadata handling | U for legacy path; new feature must preserve unmatched text and existing cleaning/security boundaries. |

### 3.7 Import planning, commit and UI

| Specification | Expected behaviour | Current source / tests | Status; missing work and acceptance |
|---|---|---|---|
| §10.3 pure plan | EnvPlan add/update/keep/conflicts/map; pure deterministic reconciliation | Proposed core/native_environments helper; existing plan_native/apply_mapping | N. Input/output contracts must support host values without hidden dependency. |
| §10.3 match | File/local name and alias match, NFC/casefold; two file entries can map to one local | Registry/core comparisons | N/Q for a file entry bridging two distinct locals. Require explicit conflict policy, no arbitrary first match or local merge. |
| §10.3 policies | ADD_MISSING local wins default; UPDATE colours/badge/protection/alias union; SKIP no definitions | NativeImportOptions currently lacks Environment fields | N. Every policy/empty local/multiple match case required; alias union overflow must not truncate silently. |
| §10.3 limit/conflicts | Case-only clash is match; add what fits to24 and warn TOO_MANY | Existing native issue infrastructure | N. Stable ordering and deterministic partial-add reporting; no mutation during planning. |
| §10.3 safety | Never remove existing protection on import; new protected flag retained/reviewed | Registry supports flag; no merge path | N. Test false→true, true remains true, local wins, malformed flags and alias matches. |
| §10.3 host map | Canonical final local name where resolved, unmatched raw text/count retained | Native host planning/commit metadata | N. Host-values source and NFC mapping specified explicitly in implementation proposal; no guessing raw values from definitions alone. |
| §10.3 disabled | Force SKIP, drop imported metadata env; overwrite retains current existing env read at commit | `host_entry`, `commit_native`, current wholesale metadata replacement | N. Fresh persisted read in transaction; preserve unrelated metadata according to existing contract; don't alter notes semantics. |
| §10.4 options/job | Default options and optional local_environments preserve current calls; job fields | NativeImportOptions/NativeJob/plan_native/apply_mapping | N. Defaults and API/patch/serialization compatibility tests. |
| §10.4 file/options UI | Summary N; checkbox conditional on definitions or host values; policy disabled when unchecked | NativeImportDialog File/Options steps | N. Helper module with thin calls, keyboard/width/a11y checks. |
| §10.4 Review/report | Added/kept/updated/skipped table, protected state; unknown count and Settings pointer; copyable safe report | Native review and render_native_report | N. Review must describe actual plan and resulting persisted outcome, not stale worker state. |
| §10.4 transaction | Hosts/groups/bindings stay one DB transaction; env settings not enlisted; report carries changes | `commit_native` existing transaction; native commit tests | N for new feature, existing contract preserved. Failed/cancelled import must not alter registry/settings. |
| §10.4 after commit | Main-thread merge/save/notify once; exact partial-save warning; toast added count | `NativeTransferController.apply_after_commit` currently colours/smart groups | N; depends on detectable save result. DB success cannot be relabelled total failure; retry/recovery explicit, no fictional cross-store rollback. |
| §10.4 issues/policies | INFO unknown count, not blocking; skip/copy/overwrite semantics follow written host | Native Issue/report/conflict policy paths | N. Test each policy, skipped hosts, disabled imports and re-import Skip idempotence. |

### 3.8 Required tests, documentation, delivery

| Specification | Required acceptance | Existing evidence / remaining work | Status |
|---|---|---|---|
| §10.5 export tests | Legacy bytes, key order, normalisation, scopes/off, unknowns, integrity, encryption, determinism, secret audit | Existing `test_native_export.py`, fixture/golden infrastructure; new Environment cases absent | N for new cases; legacy suite not rerun here. |
| §10.5 read tests | Valid/invalid, limits, duplicates, strings/aliases, absent, .sshm, newer refusal | Existing `test_native_import.py`; new definition cases absent | N. |
| §10.5 plan tests | Every policy, Unicode/Persian/NFC/aliases, local wins, monotonic protection, limits/map/unknown/off | Proposed pure planner tests | N. |
| §10.5 commit/UI | After-commit thread, save failure, cancel/fail no change, overwrite disabled preserves env, copy/skip/empty local | Existing `test_native_commit.py`, `test_native_ui.py`; new cases required | N. |
| §10.5 A→B/idempotence | Custom definition attributes + known/unknown hosts into defaults; repeat Skip no change | Existing native fixture can extend | N. Synthetic profiles only; plaintext and encrypted. |
| §10.5 cross-version | Old imports new list ignoring it but keeping text; new imports old | `tools/crossversion_data.py`, `refactor_crossversion.sh`; custom settings support exists, new definition export absent | P infrastructure, N new scenarios. Retain frozen old build and identifiers. |
| §10.5 goldens | All old files identical; new goldens only | `tests/refactor/golden`, golden harness | U existing contract; N new golden cases. Never blanket-regenerate with update flag. |
| §10.6 | Product guide, export/import schema/options/rules/version wording, design-system token note | `docs/export-import.md`, `docs/ui-design-system.md` exist; `docs/environments.md` absent | N for feature documentation; approved future edits only. Original spec stored separately from product guide. |
| §11 unit | Model, grouping/chips/state/safety/contrast/backend/migration coverage | T1/T3 cover subsets; new grouping/safety/import tests absent | P. Every clause's required negative/compatibility tests must run. |
| §11 GTK | Real workflows, both themes/densities, narrow chips/D&D, session geometry, confirmations, dialog sweep | T2 and V1 partial; additional workflow tests/captures required | P. A no-display skip is not UI acceptance. |
| §11 snapshot policy | Before/after and explicit intentional differences; no hidden reference replacement | `refactor_snapshots.py` live pre-refactor comparison; no approved delta mechanism identified | B for intentional-delta governance, not for generating isolated captures. Owner decision required before accepting changed UI. |
| §11 full gate | Full gate each stage, phase-end once, before/after counts/benchmarks/ratchets | C1/C2/T1–T3 subsets only | U. No full-gate pass claimed; historical1901/1 not current count. |
| §12 sequence/commits | Eleven ordered steps, previous green before next; logical checkpoints | Current interruption and earlier-stage defects break assumed green sequence | Q. Authorize bounded Step5 repair first, then prerequisite recovery before stage6. Commits remain separately unauthorized. |
| §13 checklist | All twelve checklist outcomes must pass | Covered by matrices above and acceptance table below | FAIL overall; cannot declare feature complete. |
| §14 final implementation report | Differences; changed files/allowlist/test edits; compatibility; transport tables/example; test/bench/gate evidence; screenshots; limits | This is a reconciliation report, not implementation completion report | U for eventual delivery. No new implementation results invented. |

### 3.9 Owner acceptance checklist disposition (§13)

| §13 item | Current result | Reason |
|---|---|---|
| 1 Settings/definitions/seed/empty/goldens | FAIL | Live validation/persistence gaps; goldens unexecuted. |
| 2 Dropdowns/templates/bulk/unknown/Manage | FAIL | Partial control coverage; unknown whitespace/live/empty semantics unresolved. |
| 3 Metadata name/no schema/both backends | FAIL | Existing storage mechanism retained, but backend write integrity fails. |
| 4 Rename/delete preservation | FAIL | Alias-capacity loss; partial-write recovery incomplete. |
| 5 Export | FAIL | Definition transport absent. |
| 6 Import | FAIL | Definition planning/commit/wizard absent. |
| 7 Old/new compatibility | UNVERIFIED | New scenarios not implemented/executed. |
| 8 Grouping/chips/D&D/filter | FAIL | Grouping absent; filtering runtime failures. |
| 9 Safety/live/toggles | FAIL | Controls exist; operational safeguards absent. |
| 10 Contrast/densities | UNVERIFIED | Derived sample tests pass; full affected rendering not accepted. |
| 11 Ratchets/surfaces/dialog sweep | UNVERIFIED | Earlier metrics/API pass; full suite/sweep pending; prose boundary violation remains. |
| 12 Crypto/secrets/full gate | UNVERIFIED | Frozen-code inspection supports preservation; full security/phase-end not run. |

“UNVERIFIED” is deliberately not converted to pass/fail evidence. Items marked FAIL have known missing or incorrect mandatory behaviour, not necessarily a failed executed checklist test.

## 4. Final implementation status of the eleven original stages

| §12 stage | Status | Recovery/acceptance boundary |
|---|---|---|
| 1 Model/registry/settings | PARTIALLY IMPLEMENTED | Loader/observer/defaults exist; live validation, alias preservation and detectable persistence outstanding. |
| 2 Theme/display | PARTIALLY IMPLEMENTED | Derived samples tested; custom display/live consumers and multi-window consistency outstanding. |
| 3 Settings page | PARTIALLY IMPLEMENTED | Happy paths tested; worker/lifecycle, validation and save/partial-result handling incomplete. |
| 4 Host/template/bulk/folder/match | PARTIALLY IMPLEMENTED | Existing control and backend coverage; confirmed write defects and semantic gaps. |
| 5 Filtering | IMPLEMENTED INCORRECTLY | Complete interrupted wrapper/resolver integration and regression coverage. |
| 6 Export | NOT IMPLEMENTED for specified Environment-definition feature | Existing host metadata export is reused, not counted as completed stage6. |
| 7 Import | NOT IMPLEMENTED for specified Environment-definition feature | Existing native importer reused; new plan/merge/UI/after-save handling absent. |
| 8 Pure grouping | NOT IMPLEMENTED | New layer and row-kind/key semantics absent. |
| 9 Sidebar UI/grouping | NOT IMPLEMENTED | Toggle/chips/state/badges/D&D feature absent. Existing filter help does not complete it. |
| 10 Production safety | PARTIALLY IMPLEMENTED | Core classification/settings only; session and operation integration absent. |
| 11 Docs/final validation | PARTIALLY IMPLEMENTED | Audits/partial captures exist; product guide, complete gate and final acceptance absent. |

## 5. Engineering decisions and remaining material conflicts

### 5.1 Recommended filtering contract: Approach A

Preserve exactly:

```python
filter_host(host, terms, favorite=None)
search_reveal_keys(rows, query, terms, favorite=None)
```

Use explicit `filter_host_resolved(..., environment=None)` and `search_reveal_keys_resolved(..., environment=None)` for registry-aware callers, with **one implementation of each operation**. Old wrappers delegate. Preserve annotations/defaults as captured by the API baseline and preserve `tree.filter_host` as an intentional module attribute/re-export.

V3 §6 specifies filter behaviour, not a required `environment=` keyword on the legacy helper. §0.4 explicitly preserves compatibility. Therefore A implements §6 without changing the frozen legacy signature. Approach B preserves ordinary old calls but changes introspection/API records and potentially replacement-callable assumptions; there is no specification need to accept that extra risk.

The committed feature test must be mechanically split/routed: environment-aware assertions call the resolver; legacy assertions still call the wrapper. Keep every behavioural assertion and document the call-target change under `docs/refactor/test-edits.md`. Do not alter API baselines. Prior searches found no direct string patch for these particular helpers; all existing string targets still require resolution checks, and preserving imported attributes remains mandatory regardless.

### 5.2 Bounded decisions

| Subject | Recommended decision | Authority / unresolved part |
|---|---|---|
| Stable host identity | Store plans carry stable host ID plus expected prior value/inventory context; validate persisted row inside existing transaction | Owner preference + integrity contract. Folder identity uses conservative existing backend checks; no fake stable ID/schema. Internal plan compatibility reviewed separately. |
| Stale changes | Reject/report conflicts, missing hosts and changed inventory; merge only intended metadata against authoritative current state | Owner preference. Do not use stale manager tree as store authority or overwrite unrelated metadata. |
| Folder failed writes | Detached proposed host plus reliable restoration/reload of authoritative manager state before later writes | R2 demonstrates detached value alone insufficient: ConfigManager mutates its tree. Shared manager correction needs its own bounded approval. |
| Settings outcome | Add a narrowly scoped detectable save path preserving old caller contracts; only proceed with dependent changes after known save success | AppSettings.save currently swallows OSError. Exact additive API and failure semantics require approval before editing shared persistence. |
| Cross-store results | Settings rename can succeed while optional rewrite partially fails; retain alias resolution and report exact outcomes. Native import DB success stays committed if settings save fails; warn and support explicit retry | §10.4 forbids inventing all-or-nothing DB+JSON transaction. Owner must approve memory/retry state after failure; do not announce total success. |
| Alias capacity | Reject an edit needing a ninth distinct alias; never truncate existing aliases. User may make capacity explicitly available | ≤8 and rename preservation jointly require an explicit outcome. Import union overflow still needs chosen keep/reject/conflict treatment. |
| Normalization | Keep raw unknown/untouched stored payload; NFC/casefold only for comparisons. Explicit choice/normalization/import mapping writes canonical name | §§3.1,5,10.3. Clarify save of unchanged alias versus “written value canonical”; recommendation preserves unchanged alias as existing tests require. |
| Widget differences | Retain noneditable Gtk.ComboBox implementation and existing getter/setter compatibility; fix behaviour, not widget for its own sake | Literal ComboBoxText/accent-picker wording should be recorded as accepted implementation deviation if owner agrees. |
| Registry/CSS | Keep per-window registries; synchronize accepted definitions through existing application-owned Settings and refresh all windows; one provider sees coherent definitions | Reconciles §3.3 and later owner preference. Confirm synchronization scope and close-last-window behaviour; no new singleton/global registry. |
| Controller/dialog | Move widget construction to a small dialogs module; leave compatibility import/re-export in original module | Existing architecture; separate from filtering. Review size/patch targets. |
| Worker/lifecycle | Existing TaskRunner/dispatcher; generation and owner-lifetime checks; cancel cooperatively and reject queued late delivery | No new threading framework. Required computations move to worker; write-thread redesign depends on measurement. |
| Import ambiguous matching | Detect a file entry matching two distinct locals; require explicit non-destructive resolution | §10.3 covers two file entries→one local, not inverse. Do not arbitrarily merge local definitions. |
| Import host map | Pass host values explicitly to a small pure helper or derive mapping during host planning against final registry | Suggested `plan_environments(file_envs, local_envs, policy)` lacks host input; must not pretend it can enumerate unknown raw host values. Preserve public defaults. |
| Export None/off | Keep legacy document for no-argument/default callers; decide explicit `environments=None` plus option false precedence | §10.1 “None byte-identical” and “option off strips metadata” intersect. Recommend explicit false opt-out removes host Environment; document approved exception to default legacy case. |
| Colour normalization | Environment-specific adapter/shared core normalization outputs six-digit colour, preserve general exporter helper semantics | General native colour helper supports more formats; no broad colour-format change. |
| Connect suppression | Define stable host identity, persistence/lifetime and reset policy | §9 says Don't ask again but not where/how long. Defer until safety package. |
| Snapshot deltas | Approve a narrow named intentional-change mechanism before accepting feature visual differences | Current comparison against pre-refactor at1% is not a general waiver; preserve old references. |

No decision here authorizes architecture/persistence/UI change by itself. Owner preferences establish direction; the final implementation boundary still requires explicit scope approval.

## 6. Exact Step 5 recovery scope and validation

### 6.1 Existing failures and proposed edits

1. **TypeError:** `tests/test_environments.py::FilterTests.test_names_and_aliases` calls `filter_host(..., environment=key)`; current wrapper rejects it. Route only registry-dependent feature assertions to the resolver after approving A. Preserve separate legacy assertions and add direct signature/attribute regression coverage where existing contract tests do not already cover it.
2. **NameError:** `ui/controllers/tree.py::search_reveal_keys_resolved` calls `filter_host_resolved` without importing it. Add the missing resolver import while retaining `tree.filter_host` intentionally; do not remove the compatibility attribute merely to satisfy F401.
3. Confirm `TreeController.rebuild`, `TreeCallbacks.environment`, `_host_rows` and reveal helpers all use the same registry resolution and preserve ordinary search/favorite semantics. Add real filtered-rebuild coverage; the existing settings test exercises only the resolver helper.
4. Preserve quoted-value parser and help behaviour unless a focused regression test proves an in-scope defect. No broad parser rewrite.

| Expected file | Authorized scope to request |
|---|---|
| `ophion/gtkui/controllers/tree.py` | Finish missing resolver wiring, retain compatibility attribute/wrapper, minimal call sites. |
| `ophion/gtkui/controllers/tree_controller.py` | Finalize one authoritative predicate implementation and exact legacy wrapper. |
| `tests/test_environments.py` | Mechanical registry-call migration; preserve legacy assertions; aliases/quotes/unknown cases. |
| `tests/test_gtkui_tree.py` | Focused filter/reveal composition and ordinary-filter regressions, as needed. |
| `tests/test_environments_settings_ui.py` | Actual filtered tree rebuild and clearing/restoration through window registry. |
| `docs/refactor/test-edits.md` | Record each mechanical existing-test edit and rationale; no weakened assertion. |

No expected changes to API/metrics baselines, allowlists, crypto, stores, settings APIs, dialogs, CSS, grouping, CI, dependency definitions or visual references. If necessary scope differs, report the evidence before expanding it. `docs/development-state.md` creation belongs to a separately approved governance package, not an implicit addition to A.

### 6.2 Acceptance criteria

- Both reproduced failures eliminated through the approved call paths; old signatures/defaults/module attributes retained.
- Canonical/alias queries match canonical/alias hosts; unknown values match only their appropriate legacy text semantics; empty assignments do not become accidental matches.
- Quoted names, embedded `AND`, invalid/incomplete input, other filter keys and favorites retain documented behaviour.
- Search, filters and smart-group queries compose correctly; shared/read-only display remains intact.
- Ancestors reveal matching hosts; clearing restores user expansion; selection, scroll and active terminal sessions remain intact.
- Full configured Ruff and existing eight-file mypy scope pass; API, patch targets, shims, boundaries and size/private-access ratchets pass unchanged.
- Targeted tests and the full refactor gate pass. Static passing metrics alone are insufficient. Name unrelated blockers without silently fixing them or waiving the gate.
- Critical diff review confirms only the above scope, records test edits and preserves prior work. No commit until specifically authorized.

### 6.3 Proposed exact commands — not executed by this reconciliation

Run from repository root after approval. Inspect task/gate scripts and use an isolated synthetic runtime (private X, temporary HOME/XDG paths managed by the harness, memory GSettings, remote stats off). Mandatory UI acceptance cannot be satisfied by no-display skips.

```bash
PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
GSETTINGS_BACKEND=memory OPHION_REMOTE_STATS=off \
python3 tools/run_gtk_tests.py -- python3 -m pytest -q -p no:cacheprovider \
  tests/test_environments.py tests/test_gtkui_tree.py \
  tests/test_environments_settings_ui.py \
  tests/refactor/test_api_surface.py tests/refactor/test_patch_targets.py \
  tests/refactor/test_alias_shims.py tests/test_architecture_boundaries.py

PYTHONDONTWRITEBYTECODE=1 python3 tools/api_surface.py \
  --check tests/refactor/api_surface.json
PYTHONDONTWRITEBYTECODE=1 python3 tools/arch_metrics.py \
  --check tests/refactor/metrics_baseline.json
ruff check --no-cache ophion ssh_manager tools tests main.py
mypy --no-incremental --cache-dir=/dev/null
git diff --check

bash tools/refactor_gate.sh --snapshots
# At completion of all approved feature stages:
bash tools/refactor_gate.sh --phase-end
```

`--snapshots` is explicit because the current gate's auto-detection examines the last commit, not all pending UI changes. The full gate performs compileall and other generated-output work; these commands require implementation/validation authorization and are not read-only audit executions. Existing known flakes follow §0.10; two failures of the same known test are treated as real. If intentional existing UI differences block snapshots, obtain a narrow reviewed decision; do not silently skip snapshot validation.

## 7. Focused risk register and prerequisite classification

Detailed probe conditions and impacts are preserved in the review report §6. This table reconciles them to v3 and defines whether each blocks Step5 or dependent work. **P1** means confirmed required recovery, **P2** dependent-stage investigation/correction, **P3** optional unrelated work excluded here.

| Finding / exact evidence | Classification and reproduction condition | Impact and recommended response/tests | Priority / timing |
|---|---|---|---|
| `environment_writes.apply_changes` ignores `Change.old` | Confirmed defect: plan with different expected value still writes | Lost newer classification; validate authoritative current value within store transaction. Test intervening Environment/unrelated metadata edits and conflict counts. No credential/auth bypass claimed. | P1; before assignment acceptance and stage7/9; separate from A. |
| `environment_hosts.HostValue/Change` path key; `_hosts_by_key` | Confirmed defect: delete/recreate same path with new store ID, old plan edits replacement | Wrong logical host; stable ID/inventory context plus existing backend semantics. Test move/rename/recreate/workspace switch; no schema change. | P1; B. |
| `environment_writes.py:75`; `config.py::update_host` | Confirmed defect: first file write fails, second succeeds, first mutation leaks to disk | Persisted data contradicts reported outcome; isolate mutation and restore/reload failed manager state. Test first/middle/last failure, same/different files and retry. Shared API compatibility requires separate review. | P1; B before more bulk work. |
| `environment_settings.apply` only notices read-only skips | Confirmed defect: injected failed/missing result produces no notices | Misleading Apply outcome/classification confidence. Report conflicts/missing/failed/skipped/success accurately; test mixed results, no false success. | P1; B/C. |
| `settings.py::AppSettings.save`; `AppDialogs.apply_preferences` | Confirmed swallowed OSError, then dependent work/success toast | Settings/registry/host state divergence after restart; detectable save outcome and explicit partial recovery. Test failure before dependent writes, DB success then settings fail, retry/restart. No cross-store transaction framework. | P1; C before import. |
| `environments.py::rename` aliases[:8] | Confirmed defect: rename with eight existing aliases drops one | Host becomes unknown; protected classification can disappear. Reject capacity conflict, preserve all aliases; tests eight/seven/case-only/rename-back/protected values. | P1; D before rename/import acceptance. |
| `EnvironmentEditDialog.error/environment`; core badge logic | Source-confirmed validation gap; Unicode expansion and alias collision/capacity cases need runtime regressions | Invalid runtime definitions can differ after reload. Shared validation, inline feedback and translation; preserve malformed-file recovery separately. | P1/P2; D; not filtering. |
| `controllers/environment_actions.py::SetEnvironmentDialog` | Confirmed prose architectural violation, not demonstrated runtime regression | Controller builds widgets; narrow relocation/re-export preserving imports/patches and identical interactions. Tests boundaries/API/dialog width. | P2; E3 before folder extension. |
| Main-thread writes in `apply_changes`; repeated folder refresh | Confirmed execution path, unmeasured performance risk | Potential freezes; benchmark first, measure slow storage/event-loop stalls; preserve GTK thread ownership and store transaction semantics. | P2; F before large-scale acceptance; no automatic async redesign. |
| `EnvironmentsPage.match_hosts/_matched` | Unverified stale-callback risk: change definitions before earlier result returns | Stale proposals may reach user; generation/context check plus authoritative write validation. Test reversed completions/repeat operation. `_counted` recounts, so stale count overwrite is not proved. | P2; E1 before more async UI. |
| Page task callbacks; `AppDialogs` destroys dialog before apply | Unverified destroyed-owner/cancellation risk: close/Cancel then deliver callback | Late dialog/widget updates; guard lifetime and queued delivery, retain cancel handle when useful. Test late success/error, shutdown, close/reopen; Cancel writes nothing. | P2; E1. |
| `environment_css.environment_class` and `EnvironmentCss.attach` | Demonstrated CSS class collision; visible multi-window error unverified | Same positional class/different registry rules may mislead indicators. Synchronize definitions or scope coherently; two-window render/reorder/theme/close tests. No data write loss proved. | P2; E2 before safety cues accepted. |
| Missing grouping/safety/mockup/visual acceptance | Known missing functionality and evidence, not a regression of old functionality | Finish original scope in order; no safety/access-control overclaim. Actual rendered/keyboard/terminal evidence required. | P2 stages8–11. |

These failures affect metadata and future warning reliability. They do not establish a new authentication bypass, cryptographic vulnerability or credential disclosure. No intrusive security testing is proposed.

## 8. Persistent governance proposal — contents only

No proposed governance file is created by this report. The original v3 text remains the owner-supplied message until a separately approved provenance-preserving save.

### 8.1 Proposed root AGENTS.md

```markdown
# Ophion engineering instructions

Ophion is an existing Python GTK3/VTE desktop product. Preserve its
architecture, Relay identity, established interactions, security and data.
Implement only the owner-approved stage; commits and releases require authorization.

## Authority and traceability
Read applicable nested instructions, docs/architecture.md,
docs/ui-architecture.md and the affected authoritative contracts first.
The owner's current decisions and docs/engineering/master-contract.md govern
authority. Feature intent is recorded in its original versioned specification;
docs/environments.md describes implemented behaviour, not replacement requirements.
Map each change and acceptance test to an approved clause. Record material
conflicts; do not infer missing requirements from existing code or tests.

## Preserve contracts
Follow repository Python versions, typing, errors, logging and dependencies.
Keep core GTK-free; preserve controllers/views/dialogs and backend boundaries,
ControllerBase/TaskRunner ports, terminal delegation, alias shims, public and
patchable surfaces, class/private-access ratchets and persistence goldens.
No unrelated modernization, unjustified debt, broad Any/ignores or new
static-analysis regressions. Do not weaken tests or regenerate old baselines.

Use existing Relay tokens/widgets and preserve both themes/densities.
Preserve navigation, search, selection, focus, keyboard behaviour and sessions.
Every changed user workflow needs explicit UX acceptance: information
architecture, visual hierarchy, cognitive load, discoverability, consistency,
error prevention, feedback/recovery, keyboard/focus, accessibility and existing
user expectations. Visual matching alone is insufficient.
Inspect actual rendered before/after states; distinguish screenshots, source
inferences and interaction evidence. Never claim rendering not performed.

Preserve crypto/credential/host-verification contracts and secure defaults.
Use synthetic data; no secrets in output, fixtures, captures or logs; no real
infrastructure connections, telemetry or uploads without authorization.
Use established inventory interfaces, stable identity where available and
authoritative stale-state checks. Preserve unrelated metadata, both backend
contracts, failure recovery and truthful partial/persistence outcomes.

Respect GTK thread ownership and existing task/dispatcher mechanisms.
Guard stale callbacks and destroyed owners; preserve sessions and scrollback.
Measure with existing benchmarks before optimization. No new concurrency,
transaction, packaging or migration framework without explicit approval.

## Workflow and evidence
Inspect status/diff and preserve all existing work. Define scope, requirements,
impact and baseline; implement locally; run targeted checks and full required
gate; inspect the complete diff, behaviour and visuals; record evidence.
After approved static-gate activation, configured Ruff and mypy checks are
mandatory. Missing mandatory tooling is a failure, not a pass or silent skip.
Record exact commands, versions, exits/counts/skips, limits and regressions.
Use PASS/FAIL/UNVERIFIED/BLOCKED/justified NOT APPLICABLE for quality acceptance.
Unverified mandatory criteria prevent unconditional completion.

Maintain docs/development-state.md at meaningful approved checkpoints:
specification/stage, commits and pending edits, decisions, tests/gates,
limitations/risks, unresolved approvals and safest next action.
Keep temporary task state separate from permanent contracts.

## Approval boundaries
Stop at the approved stage. Obtain explicit approval before architecture/API,
persistence/migration, security, design system/global token/interaction,
major dependency/runtime, packaging/release, baseline or scope changes.
Do not stash/reset/restore/discard others' work, stage/commit/push or perform
destructive actions without the required authorization. Never weaken a gate
to hide a failure. A report or proposed plan does not authorize implementation.
```

### 8.2 Minimum supporting documents

| Proposed document | Responsibility and provenance | Avoided duplication |
|---|---|---|
| `docs/engineering/master-contract.md` | Preserve the owner's complete Master Engineering Handoff, with source message/title and receipt context; append explicit dated amendments/precedence, never silently rewrite original instructions | AGENTS links here rather than copying all75 sections. Existing architecture/security/refactor docs remain detailed contracts. |
| `docs/development-state.md` | Short current checkpoint: exact spec/version, completed/current/remaining stage, modified files, commits, approved decisions, command evidence, last green point, risks and next action | Links immutable reports and gate artifacts; does not duplicate every audit. No false “last green” after a failing run. |
| `docs/environments.md` | User/developer guide required by §10.6: concepts, Settings, stored values, aliases, delete, safety, filters, transport and implemented limits | Clearly separates implemented behaviour from planned scope; no substitution for original specification. |
| `docs/specifications/environments-v3.md` | Additional minimal archive: verbatim supplied v3, title/version/source, supersedes v1/v2, referenced mockup status | Necessary because product guide and original implementation mandate have different purposes. Links approved deviations; does not silently edit v3. |
| Existing docs updated in place | `docs/export-import.md`, `docs/ui-design-system.md`, `docs/refactor/test-edits.md`, existing decision/refactor records as applicable | No new parallel security/performance/testing/design manuals or ADR directory merely for process. |

The two earlier audit reports and this report remain historical evidence. New nested AGENTS files are not justified yet; add one only when a subsystem has genuinely distinct instructions not already referenced.

## 9. Exact incremental quality-enforcement proposal

The owner supports mandatory configured Ruff/mypy **after Step5**. Current configured Ruff has two new interrupted-edit findings; current configured mypy passed eight modules. This evidence does not justify a debt-baseline framework or repository-wide cleanup.

| Expected file | Proposed change, separately reviewable |
|---|---|
| `tools/refactor_gate.sh` | Replace `report 11 "ruff + mypy" lint` with `gate 11 "ruff + mypy" lint`. In `lint()`, absent Ruff/mypy sets failure and prints a clear required-tool error. Update report-only comments; preserve steps1–10, thresholds and all test calls. |
| `pyproject.toml` | Keep Ruff E9/F, exclusions and per-file ignores unchanged; keep mypy eight files/strict overrides unchanged. Update inaccurate report-only commentary and development-tool declarations to match approved reproducible tooling. No runtime dependencies changed. |
| Proposed development-only lock, e.g. `requirements-dev.lock` | Pin verified Ruff0.14.2 and mypy1.18.2 plus actually resolved transitive dependencies/hashes; include other tools only as required by chosen reproducible development setup. Generate/verify in isolated authorized environment; do not invent hashes or pretend top-level pins alone lock transitives. |
| `.github/workflows/tests.yml` | Retain existing private-X suite. Add isolated pinned static-tool setup and separate mandatory Ruff/mypy commands; no report-only success or continue-on-error. Runtime/system packaging stays as established. |
| Existing engineering instructions | Document exact commands/versions and distinction between CI test/static checks and complete gate. No claim that adding lint makes CI equivalent to cross-version/snapshot/benchmark gates. |

Regression test the gate change itself with passing tools, deliberate findings, and missing executables in an isolated harness: each mandatory failure must return nonzero. No new unexplained ignore, reduced scope or historical finding suppression. Failures from an approved future tool upgrade require explicit debt-versus-regression assessment; pin versions first for reproducibility.

The current gate's snapshot auto-selection only considers the last commit. Continue requesting `--snapshots` explicitly for pending UI changes. A separately reviewed change to detection may be considered if necessary; it is not an excuse to omit checks or alter thresholds.

## 10. Finite dependency-aware recovery roadmap

All packages below are proposals. **A is the only immediate implementation authorization recommended.** Earlier-stage repairs are prerequisites to accepting those stages and starting stage6, not permission to bundle them into filtering.

Mandatory common checks after an approved package: relevant focused tests; configured Ruff/mypy commands even before their gate becomes mandatory; unchanged API/patch/shim/architecture checks; full `tools/refactor_gate.sh` (explicit snapshots for affected UI); accurate diff/acceptance evidence. Persistence/security/backend/visual/benchmark checks add to, not replace, this set. Final stage11 requires `--phase-end`.

| Package / dependency | Scope and expected files | Acceptance/tests beyond common checks | Risks, rollback and approval |
|---|---|---|---|
| **A — Step5 filtering recovery.** Spec received; approve A interpretation/scope | Exactly §6 file list and minimal resolver wiring/tests/test-edit record | TypeError/NameError regressions, real rebuild, quotes/aliases/ordinary filters, clearing/selection; no baseline changes | Preserve dirty edits; review incremental diff. Reversible code change, no data migration. Explicit A approval; no commit implied. |
| **B — Confirmed assignment integrity.** After A; coordinate outcome interface with C | `environment_hosts.py`, `ui/controllers/environment_writes.py`, `environment_settings.py`; narrowly `config.py` if needed; backend/Environment tests | Stable store ID/current persisted value inside transaction, unrelated metadata preserved, conflicts/missing/skips/failures; folder failure leakage regression; both backends | Shared ConfigManager behaviour change separately bounded. No schema/framework. Rollback code cannot undo assignments; synthetic failure tests before user-data use. |
| **C — Settings persistence/reporting.** After A; agrees B outcomes; before stage7 | `settings.py`, `ui/controllers/app_dialogs.py`, `environment_settings.py`, `environments.py` controller; settings failure tests | Detect failure, no false success/dependent writes, optional rewrite partial outcome, retry/restart; legacy callers/goldens unchanged | Approve narrow additive save contract and memory/on-disk recovery policy. No broad exception/return change to all callers. |
| **D — Alias and validation preservation.** After A; before settings acceptance/stage7 | `ophion/environments.py`, `ui/dialogs/environments_page.py`, combo/raw-value paths only where necessary; model/editor/combo tests | No lost aliases; limits/NFC/Persian/collisions/uppercase length; validation localized; unchanged raw metadata vs explicit canonical choice | Approve capacity and UI semantic decisions. No silent list repair of valid user edits; no auto-rewrite migration. |
| **E1 — Lifecycle/required worker computations.** After B/C outcome contracts; before stage7 asynchronous wizard reuse | `ui/dialogs/environments_page.py`, controller attachment/destroy handling, existing task call sites/tests | Stale generations/reversed completion, Cancel/destroy/queued error, snapshot identity; found scan and specified planning via TaskRunner | No new framework. Owner-local state/cancel handles; GTK apply remains main thread; rollback preserves backend checks. |
| **E2 — Registry/CSS/live consumers.** After ownership decision and C | `ui/controllers/environments.py`, existing app/settings composition, `theme/environment_css.py`, combo/details/host display consumers/tests | Two-window edits/reorder/theme/close, once-per-change refresh, colours/protection coherent; no provider leak or session reset | Approve per-window registry synchronization model. Avoid new singleton; account for shared Settings and listener cleanup. |
| **E3 — Dialog boundary.** Independent after A; before further folder UI changes | `ui/controllers/environment_actions.py`, proposed `ui/dialogs/set_environment.py`; compatibility/dialog tests | Same imports/patch surfaces preserved by re-export, same behaviour, width/a11y/ratchets | Separate narrow relocation approval; no unrelated filter or controller redesign. |
| **Q — Mandatory static checks.** After A static checks green | Files in §9 only | Pinned versions; findings/missing tools fail; old rules/strict scope/ratchets unchanged; CI suite retained | Owner supports direction; approve exact tool-lock/CI edits separately. No runtime dependency or packaging change. |
| **F — Measure and accept existing Environment workflows.** Initial measurements after A; final acceptance after B–E | Existing benchmark/snapshot infrastructure, proposed missing scenarios, focused GUI tests | Existing budgets, 5000 resolver workload, bulk event-loop measurement; two themes/densities/sizes; actual user interactions/keyboard; investigate GDK warnings | No automatic async write redesign or reference replacement. Approve scenario additions and intentional visual delta policy. No real connections. |
| **G6 — Original export stage.** A–F prerequisite acceptance and full gate green | `exporters/native.py`, export options/report, new helper if size needs; `dialogs/native_export.py`, `controllers/native_transfer.py`, native tests/docs | §10.1/10.5 exact legacy bytes, scopes/off, list shape/order, reports, hash/encryption/privacy; dialog/snapshot | Approve None/off interpretation. No VERSION/schema/crypto change. Consumers retain backwards-compatible defaults. |
| **G7 — Original import stage.** G6 green; B/C/D/E ready; merge ambiguities decided | `importers/native.py`, proposed pure `native_environments.py`, small wizard helper, controller after-commit helper, tests/crossversion/docs | §10.2–10.5 all policies, disabled overwrite current env, monotonic protection, limits, malformed input, partial save warning, cancel/fail no registry change, A→B/Skip idempotence | Cross-store failure explicit; no DB rollback after success fabricated. Approve ambiguous matches/alias overflow/host-map contract. |
| **G8 — Original pure grouping.** G7 green | proposed `controllers/env_grouping.py`, tree row/constants/key consumers, pure tree tests | §7.1 folders characterization, shape/counts/pruning/unknown/empty/filter, key collisions and selection identity | Keep favourite/colour keys distinct from display namespace. No UI redesign or hidden persistent identity migration. |
| **G9 — Original sidebar UI.** G8 green; B/F accepted; mockup/deltas available | Sidebar small widgets, UiState, session_tree/drag_drop/context menus/handlers; tests/snapshots | §7.2–7.3 nondefault goldens, narrow accessible chips, conjunction/counts, mode state, D&D/guards, badges, ≤~1.5×5000 rebuild | Exact UiState growth entry requires approval. Preserve old mode/session/scroll and explicit reset; no arbitrary baseline refresh. |
| **G10 — Original safety.** G9 green; E2 coherent; suppression decision | Session labels/header/overlay, pure env_guard, broadcast/multirun/macro hooks; connect only as approved; tests | §9 all toggles/protection/no-colour-only, capped safe confirmation, decline side effects, patch mutation checks, no grid change, all protocols and live update | Safety semantics security-adjacent; approval of unresolved suppression details. No auth/host-verification changes. |
| **G11 — Original docs/final validation.** G10 green | Product/export/design docs, snapshots/dialog sweep/bench cases and development checkpoint | Full §13 matrix, full suite counts/skips, unchanged old goldens, crossversion/security, all new screenshots inspected, benchmarks/ratchets, `--phase-end` | No feature-complete claim with mandatory unknowns. Any intentional baseline exception explicit and reviewable. Release/push/commit remain separately authorized. |

Governance document creation is a separate small package after approval of §8 contents; it can accompany an agreed checkpoint but must not be silently mixed into A. There is **no P3 cleanup package**: unrelated historic debt remains in its existing records unless it blocks an approved requirement.

Safe order: approve A → validate A → independently approve/repair B, C, D and E → activate Q → complete F and earlier-stage acceptance → G6 → G7 → G8 → G9 → G10 → G11. Parallel read-only planning is possible; implementation stage ordering and green-gate boundaries remain explicit.

## 11. Visual and behavioural acceptance plan

### 11.1 Existing evidence and limits

The 16 files still exist under `/tmp/ophion-phase0-visual-_9ebda21/{compact,comfortable}/`. Each density has `main-empty-light`, `main-empty-dark`, `main-hosts-light`, `main-hosts-dark`, `main-two-tabs-light`, `main-two-tabs-dark`, `dialog-host`, `dialog-settings` PNGs. This is temporary artifact storage, not an approved baseline.

Seven previously inspected: compact main-hosts light/dark, main-two-tabs-dark, dialog-settings; comfortable main-hosts light/dark and dialog-host. **No new visual inspection is claimed for this save.** Main frames are1280×800; stock dialog scenarios are dark. Synthetic inventories/simulated terminals avoid infrastructure access. No approved-reference pixel comparison or keyboard workflow test was completed. GDK window assertions occurred despite exit0 and must be investigated before treating captures as clean validation.

Stock Settings capture constructs PreferencesDialog without attaching the Environment page; stock Host dialog opens General. Neither proves the actual Environment workflow. Existing sample badges do not prove custom protected-session chrome.

### 11.2 Minimum additional scenarios

| Workflow | Reuse | Required additional evidence |
|---|---|---|
| Main/sidebar/details | main-hosts, relay-light/dark/compact equivalents and existing detail scenarios | Custom/alias/unlisted/none; search and filter-only rebuild, quoted names, empty/error, clear restores selection/expansion/scroll. |
| Settings Environments | Existing layout + actual application attach path | Defaults/empty/custom, add/edit/reorder, alias capacity/collision, rename/delete/found/match, pending/error, Apply/Cancel/failure and keyboard focus. |
| Host/template dialog | dialog-host harness | Open Tags & Notes; create/edit/template, None/listed/unlisted/alias, empty registry, popup order, Manage return/live update and raw value preservation. |
| Bulk/folder/context menu | Existing BulkTag/SetEnvironment tests and menu fixtures | Mixed values, subfolders counts, no selection, confirmation/cancel, read-only/shared skips, conflict/failure feedback, keyboard/focus return. |
| Active sessions | main-two-tabs plus session/detail scenarios | Runtime definition/assignment/theme/density changes preserve tab identity/grid/scrollback; multi-window CSS edits/close. Later all supported protocol chrome. |
| Export/import when implemented | Existing native UI harness | Checkbox options, file summary, policies, Review/table, unknown/limit/cancel/partial-save Result, copyable safe report and focus. |
| Grouping/chips when implemented | Existing session_tree/sidebar fixtures | Narrow/wide, no wrap, scrolling/overflow, multi-select/reset, same folder in multiple environments, mode scroll/selection, D&D refusal/assignment/confirmation. |
| Safety when implemented | Existing terminal/broadcast/multirun characterization | Protected/unprotected/unknown, all toggles, text plus colour, Cancel default, >5 list cap, macro rule, no grid/pointer regression, live updates. |

Cover both themes × both densities. Use representative existing sizes1280×800,960×720 and1920×1041 where applicable, plus the actual minimum sidebar width. These are validation scenarios, not newly invented supported-size requirements.

For each new/changed workflow, record UX acceptance explicitly: information architecture and hierarchy; cognitive load/discoverability; consistency with existing product expectations; prevention/feedback/recovery; keyboard navigation/mnemonics; initial/return focus and visible focus; accessible names/roles and non-colour meaning. Screenshot similarity alone cannot pass this review.

### 11.3 Execution boundary

Existing baseline command, to run only in an isolated temporary profile with output outside the repository:

```bash
PYTHONDONTWRITEBYTECODE=1 GSETTINGS_BACKEND=memory \
OPHION_REMOTE_STATS=off SSHM_DENSITY=compact \
python3 tools/run_gtk_tests.py -- \
python3 tools/ui_snapshots.py /tmp/ophion-baseline/compact \
  main-empty-light main-empty-dark main-hosts-light main-hosts-dark \
  main-two-tabs-light main-two-tabs-dark dialog-host dialog-settings
```

Repeat with `SSHM_DENSITY=comfortable` and separate output. Redirect TMPDIR/XDG_CACHE_HOME/XDG_STATE_HOME into a disposable runtime; snapshot harness profile isolation must be retained. Prerequisites observed in earlier audit: Python/GI/GTK/VTE, Xvfb, D-Bus. Check availability without installing. New Environment workflow scenarios do not yet exist in this command and need approved harness additions; do not claim this command exercises them.

The current comparison tool uses a live pre-refactor snapshot baseline and1% tolerance; new/missing images and intended changes need a specifically reviewed handling mechanism. No existing approved image may be replaced just to get a pass. Report every comparison failure with inspected images and expected/unexpected classification.

## 12. Updated twenty-dimension quality acceptance matrix

Status assesses the current Environment feature, not the quality of this report. There is no blanket PASS for a dimension whose mandatory work remains.

| Dimension | Status | Evidence, limit and remaining action |
|---|---|---|
| 1 Functional correctness | FAIL | T1/R1 filtering failures; original stages6–10 incomplete. A then ordered feature acceptance. |
| 2 Architectural integrity | FAIL | Controller-owned dialog violates prose boundary; C1/C2/T3 pass narrower checks. E3 separately, preserve ratchets. |
| 3 Python code quality | FAIL | S1 F401/F821; S2 eight-module pass. A and Q, no scope expansion/ignores. |
| 4 Maintainability | UNVERIFIED | One implementation proposed; lifecycle/validation/shared-save contracts need bounded review and tests. |
| 5 Visual consistency | UNVERIFIED | V1 partial actual renders; no approved comparisons/custom-workflow acceptance. F and staged UI captures. |
| 6 UX consistency | FAIL | Filter reveal crash and misleading write/save outcomes; mandatory workflow review outstanding. |
| 7 Accessibility | UNVERIFIED | Named controls/wrapped labels inspected; actual keyboard/focus/assistive and narrow-state acceptance incomplete. |
| 8 Security | UNVERIFIED | No crypto change identified; protected integration absent/full security gates unexecuted. Do not treat metadata as access control. |
| 9 Privacy | UNVERIFIED | Synthetic audit data used; new export/report paths not implemented/validated. Secret audit required. |
| 10 Data integrity | FAIL | R2 stale/replacement writes, failure leakage, alias loss, undetected settings failure. B/C/D. |
| 11 Backward compatibility | FAIL | Committed registry keyword call fails; old wrappers agree with baseline. A resolves interpretation; full formats/crossversion remain. |
| 12 Performance | UNVERIFIED | Synchronous scans/writes source-confirmed, timings absent. F and specified5000 workload/refactor benchmark. |
| 13 Resource management | UNVERIFIED | Late callback/provider ownership not fully tested. E1/E2 cleanup and shutdown acceptance. |
| 14 Concurrency/lifecycle | FAIL | Stale plans demonstrated; callbacks unverified risk. Authoritative conflict checks plus lifecycle tests. |
| 15 Test quality | UNVERIFIED | Useful existing tests missed demonstrated failures; new permanent regressions and complete suite required. |
| 16 Dependency governance | UNVERIFIED | No dependency modification; dev-tool reproducibility proposal not enacted. Q review without runtime changes. |
| 17 Observability | FAIL | Failed/missing writes and settings-save errors underreported. C/B truthful outcomes and privacy-preserving diagnostics. |
| 18 Packaging/deployment | UNVERIFIED | No packaged validation executed; no packaging change proposed. Final supported-runtime check. |
| 19 Documentation | UNVERIFIED | Full spec received and traceability complete here; product guide/provenance archives/implemented contracts pending approval. |
| 20 Recoverability | UNVERIFIED | Existing edits/reports preserved and recovery point recorded; no validated green feature checkpoint or approved persistent state mechanism yet. |

No NOT APPLICABLE entry is used: all twenty dimensions affect this product feature or its acceptance.

## 13. Explicit blockers, owner decisions and recommendation

### Immediate authorization needed

1. **Approve package A only**, using exact legacy signatures plus explicit resolver functions and unchanged API baselines. Approval includes the listed mechanical test-call changes and their test-edits record; it does not include other repairs or commits.
2. Accept bounded Step5 recovery before completing earlier-stage corrections. This repairs the interruption; it does not certify stages1–4 or waive full-gate requirements before stage6.

### Decisions before dependent packages

3. Approve B's stable-identity/stale-check/outcome contract and any narrow ConfigManager restoration change; approve C's detectable settings-save interface and partial cross-store recovery behaviour.
4. Approve rejection at alias capacity and determine import alias-union overflow/multiple-local-match policy. Resolve untouched alias/raw-whitespace, empty-registry and literal widget-type deviations explicitly.
5. Approve synchronized per-window registries through existing app Settings ownership and the minimum CSS/live-consumer correction. No global registry/singleton is proposed.
6. Approve E1/E3 bounded lifecycle and dialog-boundary scope separately from A.
7. Approve exact Q tool-lock/gate/CI changes after A, and creation of the governance/provenance documents in §8. No unapproved strict-scope expansion or tool installation.
8. Supply or identify the reference mockup before grouping/safety visual acceptance; approve the narrowly scoped intentional-snapshot-difference process and new scenarios. Do not replace approved baselines automatically.
9. Before export/import: decide None/off precedence, ambiguous file/local matches and explicit host-map data input; preserve VERSION1, old goldens, monotonic protection and after-commit warning semantics.
10. Before optional connect confirmation: decide suppression identity, persistence/lifetime and reset behaviour. Approve any exact-size allowlist changes as concrete per-stage proposals. Commit/push/release authorization remains separate.

**Recommendation: READY WITH EXPLICIT CONDITIONS.**

The original specification has been fully received, the source-level reconciliation is complete, two Step5 failures are reproduced in preserved evidence, Approach A fits both §6 behaviour and §0.4 preservation, and a finite scope with acceptance commands is defined. This is sufficient to request controlled authorization for **package A**.

It is not evidence that the complete Environment feature is ready, that earlier stages are fully correct, that every gate is green, or that implementation is already authorized. Confirmed data-integrity defects require separate mandatory recovery before dependent stages; outstanding visual/lifecycle/performance evidence must remain explicit. No implementation begins from this report or from a general request to continue Phase0.

The final Phase0 deliverable is this saved reconciliation report. Stop here and await explicit implementation approval.
