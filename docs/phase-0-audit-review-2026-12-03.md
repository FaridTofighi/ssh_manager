# Ophion — Phase 0 audit review update

Date: 2026-12-03  
Repository: `/home/farid/Documents/ssh`  
Audited branch: `feature/environments`  
Audited HEAD: `33867cd7c8cab1d04f389e7a39712fb2b46cd1af`  
Previous report: [Phase 0 engineering audit](phase-0-engineering-audit-2026-12-03.md)

This document preserves the updated audit delivered in conversation. Its findings and validation results describe that audit checkpoint; saving this document does not mean checks were rerun. The user subsequently authorized saving this report separately. The original report and interrupted source edits remain unchanged. This document does not authorize implementation, recovery, staging or commits.

The focused investigation confirms that Step 5 is incomplete and identifies additional data-integrity defects that should be handled separately.

**The original Environment specification is still missing.** The audit-review request announced it but contained neither its text nor a file path, and it had not appeared in the repository. Complete specification-level traceability and a final specification-informed API recommendation therefore remain blocked.

The independent investigation available within that limitation was completed. No repository files were changed during that investigation. Sixteen current screenshots were captured in isolated temporary locations; seven were inspected.

## 1. Updated executive summary

| Finding | Updated classification |
|---|---|
| Filtering `TypeError` | Reproduced again |
| Search-reveal `NameError` | Reproduced again |
| Stale Environment plans overwrite a different current value | Demonstrated defect |
| A plan can update a replacement host with a different stable ID | Demonstrated defect |
| A failed folder update can be persisted by the next successful update | Demonstrated data-integrity defect |
| Settings-driven failed/missing writes produce no warning | Demonstrated reporting defect |
| Settings persistence failure is swallowed | Demonstrated existing persistence behaviour; Environment workflow inherits the problem |
| Renaming at alias capacity drops an existing alias | Demonstrated defect against the source's preservation claim |
| Environment CSS classes collide across registries | Demonstrated class collision; visible multi-window consequences remain unverified |
| Stale callbacks and dialog destruction | Source-supported lifecycle risk; no reproduced crash |
| Main-thread bulk-write latency | Confirmed synchronous execution; performance impact unmeasured |

The captured screenshots establish a partial rendered baseline, not full visual acceptance.

## 2. Requirement traceability: blocked portion and available evidence

A complete matrix needs the actual specification's clauses, expected behaviour and acceptance criteria. Substituting implementation comments or commit messages would incorrectly make the implementation its own specification.

Until the specification arrives, this is an **evidence index**, not a replacement requirement matrix.

| Contract source | Observed intended behaviour | Implementation/test evidence | Status and missing acceptance |
|---|---|---|---|
| `environments.py` module contract | Assignments remain text; definitions live in settings; unknown values remain unlisted | `EnvironmentSettings`, `EnvironmentRegistry`; `test_environments.py` | Tested subset passes; specification limits and conflict rules unresolved |
| `EnvironmentSettings.write_into()` | Default settings omitted; explicit empty list retained | Model persistence tests | Implemented and tested |
| `rename()` docstring | Previous name becomes an alias so hosts remain resolved | `rename()`, editing tests | Incomplete: capacity probe drops an existing alias |
| `environment_combo.py` contract | None/listed/unlisted choices; unchanged aliases preserved | `EnvironmentCombo`; existing combo tests | Earlier GTK tests pass; exact whitespace-preservation semantics need specification review |
| Settings integration | Apply updates registry/settings and optional host assignments; Cancel preserves them | `AppDialogs`, `environment_settings`; existing settings tests | Happy paths tested; persistence and partial-failure problems confirmed |
| Environment writes | Store transaction; folder writes; read-only skips | `apply_changes()`; backend tests | Happy paths tested; stale-plan, identity and folder-failure defects demonstrated |
| Commit `33867cd` | Filter names and aliases through registry; support quoted values | `parse_filter()`, filter tests | Parser subset passes; current resolver integration fails |
| Architecture API baseline | Preserve recorded legacy signatures | `tests/refactor/api_surface.json`, `tools/api_surface.py` | Current wrappers satisfy baseline but conflict with committed Environment test calls |
| Native format contract | Carry host metadata through export/import | Existing native exporter/importer | Assignment support exists; definition transport and merging unverified |
| UI architecture | Preserve temporary expansion, authoritative selection and sessions | Tree/view architecture and existing tests | No complete Environment interaction acceptance |
| Safety settings | Protected classification plus six toggles | Model/settings UI | Controls exist; operational safety integration incomplete |

For each original requirement, the eventual matrix must contain:

`specification clause → expected behaviour → implementation symbols → tests → status → executed evidence → missing work/conflicts → acceptance criteria`.

**Exact specification references and the complete requirement inventory remain BLOCKED.**

## 3. Status of all 11 stages

These are implementation observations, not acceptance against the missing specification.

| Stage | Updated status | Evidence/remaining work |
|---|---|---|
| 1. Model and registry | PARTIALLY IMPLEMENTED | Core tests pass; alias-capacity preservation defect confirmed |
| 2. Colours/theme | PARTIALLY IMPLEMENTED | Styling exists; registry class collision demonstrated |
| 3. Settings page | PARTIALLY IMPLEMENTED | Earlier Apply/Cancel tests pass; persistence/reporting and lifecycle issues remain |
| 4. Host/bulk/folder actions | PARTIALLY IMPLEMENTED | Existing controls and happy-path tests; write-integrity defects confirmed |
| 5. Filtering | IMPLEMENTED INCORRECTLY | Reproduced `TypeError` and `NameError` |
| 6. Export | PARTIALLY IMPLEMENTED | Existing assignment metadata transport; definition export not established |
| 7. Import | PARTIALLY IMPLEMENTED | Existing assignment metadata import; definition conflict handling not established |
| 8. Grouping core | NOT IMPLEMENTED in inspected feature paths | Existing inventory grouping remains |
| 9. Sidebar/grouping | NOT IMPLEMENTED in inspected feature paths | Filter help exists; Environment grouping interface not found |
| 10. Production safety | PARTIALLY IMPLEMENTED | Model/toggles exist; dependent operational behaviour remains incomplete |
| 11. Documentation/validation | PARTIALLY IMPLEMENTED | Audit exists; original specification absent; full acceptance incomplete |

## 4. Filtering API recommendation

**Provisional recommendation: approach A**, preserving exact legacy wrappers and introducing explicit environment-aware functions. This best fits the existing architectural contract, provided the original specification does not explicitly require the additive public signature.

| Consideration | A — Legacy wrappers plus resolved functions | B — Additive committed signature |
|---|---|---|
| Existing callers | Preserves old call signature | Old ordinary calls generally remain valid |
| Signature introspection | Preserves exact baseline | Changes recorded signature |
| Committed Environment tests | Feature calls must target approved resolved API | Existing keyword calls remain valid |
| API baseline | No signature exception needed | Explicit approved contract change required |
| Implementation complexity | Small delegating wrappers; one implementation body | Fewer public function names |
| Patch behaviour | Must deliberately preserve imported symbols and expected interception | Extra arguments may break replacement callables |
| Regression exposure | Wiring/import mistakes, already demonstrated | Baseline exceptions and undocumented downstream assumptions |
| Governance fit | Stronger fit with preservation default | Appropriate only with explicit justification and approval |

Qualifications:

- The repository search found calls to `filter_host`, but no direct patch expression targeting these two helper names in the inspected Python tests. Wrapper comments claiming “the signature tests patch” are not sufficient proof of a patching requirement.
- The baseline records `tree.filter_host` as an imported module attribute. Removing that import merely to satisfy Ruff could remove a compatibility surface.
- Preserve that symbol intentionally if required, for example through an explicit re-export. Do not follow Ruff's deletion suggestion blindly.
- Approach B is not inherently incompatible with ordinary old calls. Its conflict is with the project's exact signature baseline and possible replacement/introspection contracts.

Evidence: `tools/api_surface.py:199`, `tests/refactor/api_surface.json:3315`, `ophion/gtkui/controllers/tree_controller.py:73`.

## 5. Detailed Step 5 recovery plan

This remains a proposal.

1. Obtain the original specification and approve A or B.
2. Preserve both existing edits and identify required module-level compatibility symbols.
3. Complete resolver imports and routing.
4. Retain legacy behaviour without a registry.
5. Test environment-aware calls through the approved interface.
6. Exercise an actual filtered tree rebuild, including ancestor reveal.
7. Run compatibility, architecture, static-analysis and interaction checks.
8. Review the complete diff before any checkpoint.

| Expected file | Proposed purpose |
|---|---|
| `ophion/gtkui/controllers/tree.py` | Resolve missing import and preserve module compatibility |
| `ophion/gtkui/controllers/tree_controller.py` | Finalize wrapper/resolver contract |
| `tests/test_environments.py` | Cover approved API plus legacy behaviour |
| `tests/test_environments_settings_ui.py` | Exercise real filtered rebuild, not only `_environment_key()` |
| `tests/test_gtkui_tree.py` | Cover combined filtering and row-building cases |

Required regression cases:

- The exact failing `environment=` invocation, adapted only after contract approval.
- The exact filter-only reveal path causing `NameError`.
- Canonical names, aliases, unknown values and absent assignments.
- Quoted spaces and quoted `AND`.
- Non-Environment filters and favorites.
- Search plus filter, empty results and invalid input.
- Temporary ancestor expansion and restoration after clearing.
- Shared/read-only rows.
- Existing module attributes and legacy signatures.

Do not bundle persistence, lifecycle, dialog relocation or CSS changes into this recovery.

## 6. Engineering risk register

### R1 — Stale write plans

**Confirmed defect; P1 before further assignment/import work.**

`ophion/gtkui/controllers/environment_writes.py:43`, `apply_changes()`, ignores `Change.old`. A synthetic plan whose old value was deliberately incorrect still wrote `Staging` and returned `written=1`.

- **User/data impact:** a later decision can be overwritten by an earlier plan.
- **Security impact:** classification may change, affecting future warnings; this is not an authentication bypass.
- **Compatibility:** remediation must preserve both inventory backends.
- **Recommendation:** validate expected identity and current value at application time; report conflicts explicitly. For the store, validation must use current persisted state within the write transaction, not merely a possibly stale tree.
- **Tests:** concurrent Environment edit, unrelated metadata edit, no-op, missing host, conflict reporting.

### R2 — Path-based host identity

**Confirmed defect; P1 before deferred writes and import integration.**

Plans contain path keys, while application resolves whichever host currently occupies that path. Evidence: `ophion/environment_hosts.py`, `HostValue`, `Change`, `snapshot()`; `environment_writes.py:30`, `_hosts_by_key()`.

The store probe created a plan, deleted the host, recreated the same alias with a different ID, and applied the plan. The replacement host received the assignment:

```text
REPLACEMENT_ID_DIFFERS True WRITTEN 1 REPLACEMENT_ENV Staging
```

- **User/data impact:** an operation targets a different logical host.
- **Security impact:** wrong classification can affect warnings.
- **Compatibility:** legacy folders lack store IDs.
- **Recommendation:** carry stable store identity in the internal plan; define a conservative identity/conflict check for folders. No persistence schema change is implied.
- **Tests:** rename/move, deletion/recreation, workspace switch, same path in another inventory.
- **Approval:** changing the internal plan contract and conflict behaviour needs explicit review.

### R3 — Mutation before persistence

**Confirmed data-integrity defect; P1 before additional bulk-write functionality.**

`environment_writes.py:75` changes the live host before calling the folder manager. `ophion/config.py:773`, `ConfigManager.update_host()`, replaces the in-memory entry before attempting the file write.

The injected-failure probe produced:

```text
WriteResult(written=1, skipped_read_only=0, failed=1, missing=0)
persisted: first host = Development; second host = Staging
```

The first failed write's mutation was subsequently persisted by the second successful write.

- **User/data impact:** reported failure does not describe persisted results.
- **Security impact:** classification may change despite failure reporting.
- **Compatibility:** folder operations cannot be assumed transactionally equivalent to SQLite.
- **Recommendation:** use detached proposed values and ensure failure restores/reloads authoritative folder state before subsequent writes. A detached object alone is insufficient because the manager replaces its live entry.
- **Tests:** first/middle/last write failure; multiple hosts in one file; separate files; retry and refresh.
- **Boundary:** approve any shared manager correction separately; it may affect more than Environment operations.

### R4 — Partial failure reporting

**Confirmed reporting defect; P1 alongside write recovery.**

`environment_settings.py:25`, `apply()`, reports read-only skips but not failed/missing assignments. An injected `WriteResult(failed=1, missing=1)` produced zero notifications.

- **User impact:** Apply gives insufficient information about incomplete work.
- **Data impact:** unresolved assignments can be overlooked.
- **Security impact:** misleading confidence in classification changes.
- **Compatibility:** preserve established notification conventions.
- **Recommendation:** distinguish success, partial success, conflict, missing and failure; do not claim transactional rollback for folder batches.
- **Tests:** every result combination and absence of misleading success messages.

### R5 — Cross-store consistency

**Confirmed failure-detection defect; recovery semantics require clarification. P1/P2 before definition import.**

`ophion/settings.py:456`, `AppSettings.save()`, silently catches `OSError`. The probe confirmed a failed save returns `None`, indistinguishable from success.

`ophion/gtkui/controllers/app_dialogs.py:145`, `AppDialogs.apply_preferences()`, then applies registry/host changes and announces “Settings saved.”

- **User/data impact:** memory, settings file and host assignments can diverge.
- **Security impact:** intended protection settings may disappear after restart.
- **Compatibility:** changing `AppSettings.save()` globally affects existing callers.
- **Recommendation:** define a detectable persistence outcome for this workflow and an explicit order/recovery policy. Do not introduce a cross-store transaction framework.
- **Tests:** settings-write failure, host-write failure after settings success, restart, retry and deletion/reassignment.
- **Clarification:** whether definition changes should remain after optional host rewrites fail.

### R6 — Alias capacity and truncation

**Demonstrated preservation defect; P1 before rename acceptance or import merging.**

`ophion/environments.py:219`, `rename()`, prepends the old name and truncates to eight aliases. With eight existing aliases, renaming preserved the old name but caused the eighth alias to stop resolving.

- **User/data impact:** existing assignments can become unlisted.
- **Security impact:** an affected protected alias no longer resolves as protected.
- **Compatibility:** silently increasing the limit is not authorized.
- **Recommendation:** require an explicit capacity decision—validation, user-selected replacement or another specification-approved rule.
- **Tests:** seven/eight aliases, rename-back, case-only rename, aliases used by hosts and protected environments.

### R7 — Controller/dialog boundary

**Confirmed documented contract violation; P2 before extending the folder dialog.**

`SetEnvironmentDialog` lives in `ophion/gtkui/controllers/environment_actions.py:44`, despite architecture assigning widget construction to dialogs/views.

- **User/data/security impact:** no direct runtime harm demonstrated.
- **Compatibility impact:** moving the class can break imports or patch targets.
- **Recommendation:** narrowly relocate presentation code while preserving required re-exports.
- **Tests:** existing folder-dialog behaviour, import identity, patch-target and API checks.
- **Timing:** separate from Step 5; no need to block pure filtering repair.

### R8 — GTK main-thread bulk writes

**Confirmed synchronous execution; unverified performance risk. P2 before large-scale operations.**

`apply_changes()` runs writes on the main thread. Folder updates refresh after successful operations. Evidence: `environment_writes.py:43`, `config.py:773`, `inventory/manager.py:174`.

- **User impact:** possible freezes during large batches or slow storage.
- **Data impact:** cancellation/retry behaviour becomes important.
- **Security impact:** no direct exploit demonstrated.
- **Compatibility:** moving work to a thread without respecting manager/tree ownership would create new risks.
- **Recommendation:** measure existing workloads first, then use established task/backend boundaries if necessary.
- **Tests:** existing large-inventory sizes, slow-write injection, event-loop responsiveness and shutdown.
- **Timing:** measurement required before claiming performance acceptance; optimization is conditional.

### R9 — Stale background results

**Source-supported risk; P2 before more asynchronous settings work.**

`ophion/gtkui/dialogs/environments_page.py:585`, `match_hosts()`, captures a registry/snapshot and later presents its result without a generation check.

- **Reproduction condition:** start matching, change definitions, then deliver the earlier result.
- **User/data impact:** obsolete suggestions may become write plans.
- **Security impact:** potentially obsolete classification.
- **Recommendation:** owner-local generation/state validation; avoid changing TaskRunner's global semantics.
- **Tests:** reversed completion order, repeated clicks, edits during computation.

Refinement of the earlier audit: `_counted()` calls `_refresh()`, which recomputes counts when counts are available. Therefore, “old count results necessarily overwrite current counts” is not established. The matching workflow is the stronger stale-result concern.

### R10 — Dialog lifetime and cancellation

**Source-supported risk; no reproduced crash. P2 before settings completion.**

The page does not retain task handles or visibly invalidate callbacks on destruction. `AppDialogs` destroys the dialog before applying accepted values. Evidence: `environments_page.py:428`, `environments_page.py:585`, `app_dialogs.py:67`, `ophion/tasks.py:98`.

- **Reproduction condition:** close/Cancel while count or match work is pending, then deliver callbacks.
- **User impact:** possible interaction with destroyed widgets or a late modal dialog.
- **Data impact:** Cancel must never apply assignments.
- **Security impact:** no direct credential exposure identified.
- **Recommendation:** owner lifetime flag/generation checks and cooperative cancellation where useful. Cancellation alone does not suppress already queued delivery.
- **Tests:** Cancel, close, window destruction, reopen, late success/error and repeat operation.

### R11 — Multi-window CSS

**Demonstrated namespace collision; visible consequences remain unverified. P2 before safety indicators.**

`ophion/gtkui/theme/environment_css.py:28`, `environment_class()`, assigns position-based classes such as `env-i0`. `EnvironmentCss` installs one screen-wide provider and follows the last attached registry.

Two different custom registries both produced `env-i0` with different CSS rules.

- **User impact:** one window may display another window's colours.
- **Data impact:** none demonstrated.
- **Security impact:** misleading visual safety cues once safety integration exists.
- **Compatibility:** colour scoping must preserve existing theme/density behaviour.
- **Recommendation:** first decide whether definitions are application-global and synchronized or window-scoped. Then choose the smallest matching CSS scope.
- **Tests:** two windows, reorder, edit, close the last-attached window, theme switch and default/custom colours.
- **Approval:** definition ownership/synchronization is a product decision.

## 7. Visual and behavioural baseline

### Captured evidence

Artifacts were saved under `/tmp/ophion-phase0-visual-_9ebda21`. This is temporary storage and may be removed by system cleanup; the artifacts are not approved baselines.

There are eight scenarios per density:

```text
main-empty-light
main-empty-dark
main-hosts-light
main-hosts-dark
main-two-tabs-light
main-two-tabs-dark
dialog-host
dialog-settings
```

Both `compact/` and `comfortable/` contain PNG outputs. Execution used the existing private-X runner, synthetic inventories and simulated terminals. Temporary runtime directories were automatically removed; screenshot artifacts remained in `/tmp` at completion.

Inspected images:

- `compact/main-hosts-light.png`
- `compact/main-hosts-dark.png`
- `compact/main-two-tabs-dark.png`
- `compact/dialog-settings.png`
- `comfortable/main-hosts-dark.png`
- `comfortable/main-hosts-light.png`
- `comfortable/dialog-host.png`

Observed: both densities render distinct chrome geometry; light/dark surfaces, selection and Environment badges appear; the simulated terminal renders with session tabs.

Limitations:

- No approved-reference pixel comparison was completed.
- Main-window captures are 1280×800; narrow and large-window coverage remains.
- Dialog scenarios are dark-theme scenarios.
- GDK window assertions were emitted despite successful exits and image creation.
- Seven of sixteen images were visually inspected.
- Keyboard/focus behaviour was not exercised.
- The stock Settings snapshot constructs `PreferencesDialog` directly and does not attach the Environment page.
- The host-dialog snapshot opens General, not the Environment control's page.

The visual gap is reduced, not closed.

### Remaining capture matrix

| Surface/workflow | Reusable infrastructure | Missing coverage |
|---|---|---|
| Main/sidebar/host page | `main-*`, `relay-match`, `relay-dark`, `relay-compact` | Selection, narrow/large sizes, runtime transitions |
| Active terminals | `main-two-tabs-*`, `compact-session-*`, `comfortable-session-dark` | Assignment/theme/grouping changes preserving sessions and scrollback |
| Host details/activity | `compact-host-details`, `compact-host-activity` | Both themes/densities |
| Environment settings | Settings layout and real application attach path | Defaults, empty, custom, protected, invalid, rename/delete and pending operations |
| Host creation/edit | `dialog-host` helper | Create versus edit; Environment page; listed/alias/unlisted/empty dropdown |
| Bulk assignment | Existing bulk dialog/tests | Disabled, enabled, mixed values, errors, read-only skips |
| Context menus | Conditional `context-menu-host` scenario | Actual registration, folder Environment action, disabled/shared states |
| Search/filter | Existing tree helpers/tests | Alias results, quoted names, errors, empty results and expansion restoration |
| Keyboard/focus | Existing accessibility tests and real GTK fixtures | Tab/Shift-Tab, mnemonics, Escape, Enter, focus return and visible focus |

Use both themes × both densities at 1280×800, 960×720 and the existing 1920×1041 density workload where applicable. Do not create an arbitrary new geometry standard.

A reusable capture command:

```bash
PYTHONDONTWRITEBYTECODE=1 \
OPHION_REMOTE_STATS=off \
SSHM_DENSITY=compact \
python3 tools/run_gtk_tests.py -- \
python3 tools/ui_snapshots.py /tmp/ophion-baseline/compact \
main-empty-light main-empty-dark \
main-hosts-light main-hosts-dark \
main-two-tabs-light main-two-tabs-dark dialog-host dialog-settings
```

Run inside a disposable temporary runtime environment with `TMPDIR`, `XDG_CACHE_HOME` and `XDG_STATE_HOME` redirected, as done in the audit. Repeat with `comfortable`.

Prerequisites available during the audit: Python, GTK/GI/VTE, Xvfb and D-Bus. No installation was required. Adding missing scenarios requires separate approval.

## 8. Quality-gate enforcement proposal

Fresh results from the review:

| Check | Result |
|---|---|
| Full configured Ruff scan, version 0.14.2 | Exit 1; exactly two findings: F401 and F821 in interrupted `tree.py` |
| Ruff on committed HEAD's `tree.py` through stdin | Exit 0; pass |
| Mypy 1.18.2, current configured scope | Exit 0; pass: eight source files |
| Focused Environment/tree tests | Exit 1; 39 passed, one failed; no skips |
| Synthetic reveal invocation | Exit 1; `NameError` reproduced |
| Synthetic write/settings/alias/CSS probes | Exit 0; demonstrated outcomes recorded in section 6 |
| Synthetic stable-identity probe | Exit 0; replacement host changed despite different ID |
| Snapshot runs | Exit 0 each; eight PNGs each; GDK diagnostics present |

Commands:

```bash
ruff check --no-cache ophion ssh_manager tools tests main.py
git show HEAD:ophion/gtkui/controllers/tree.py |
  ruff check --no-cache --stdin-filename ophion/gtkui/controllers/tree.py -
PYTHONDONTWRITEBYTECODE=1 mypy --no-incremental --cache-dir=/dev/null
PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
GSETTINGS_BACKEND=memory python3 -m pytest -q -p no:cacheprovider \
tests/test_environments.py tests/test_environment_hosts.py tests/test_gtkui_tree.py
```

One initial repeat of the focused tests misspelled the plugin-autoload environment variable. It produced the same result and was rerun with the correct variable; only the corrected run should be used as the controlled result.

Minimal enforcement sequence:

1. Resolve the two new static defects under the approved Step 5 scope.
2. Pin/document development tool versions independently of runtime packaging.
3. Make the existing configured Ruff scope blocking. Current evidence does not justify a new debt-baseline framework.
4. Make the existing eight-module mypy scope blocking; do not expand strict typing repository-wide.
5. Keep historical per-file ignores visible and prohibit unexplained additions.
6. Fail explicitly when required tools are unavailable.
7. Add these checks to CI without replacing its tests.
8. Retain full refactor-gate requirements for checkpoints; add reproducible periodic/manual full-gate execution.
9. Select visual validation from the complete proposed diff, including uncommitted UI changes.

CI's suite includes architecture tests, but does not run every separate refactor-gate operation. Cross-version shell harnesses, smoke orchestration, snapshot comparisons, benchmark comparisons and static-tool enforcement remain distinct.

Historical debt should remain listed, not hidden through new skips, blanket ignores or reduced scope. No CI, configuration, gate or test files were modified.

## 9. Refined AGENTS.md proposal

Proposed text only; no instruction file was created:

```markdown
# Ophion engineering instructions

Ophion is an established Python GTK 3/VTE application. Preserve its
architecture, Relay identity, workflows and compatibility.

Read the approved feature specification and relevant existing contracts:
docs/architecture.md, docs/ui-architecture.md, docs/ui-design-system.md,
docs/security.md, docs/inventory-store.md and docs/export-import.md.
Consult the approved master engineering contract and current development
checkpoint. Resolve material conflicts with the owner.

Trace each change to a requirement and acceptance criterion. Distinguish
documented requirements, verified behaviour, assumptions and open decisions.

Preserve core/GTK boundaries, backend protocols, ControllerBase, TaskRunner,
terminal delegators, alias shims and architectural ratchets. Follow
pyproject.toml and local Python conventions. Introduce no unjustified
technical debt or new static-analysis regressions.

Use Relay tokens and established components. Preserve both themes and
densities, UX, keyboard/focus behaviour, accessibility and active sessions.
Validate affected visual states and real interactions; never replace
approved baselines merely to pass checks.

Preserve encryption, host verification, privacy, stable identity,
persistence compatibility and recovery semantics. Use synthetic data.
Never expose secrets or contact production infrastructure during testing.

Assess performance, concurrency, cancellation and resource lifetime.
Use existing benchmarks and background mechanisms; do not invent budgets
or redesign subsystems without approval.

Inspect Git state first and preserve existing work. Keep changes scoped.
Architecture, API, persistence, security, design-system, dependency,
runtime, packaging, baseline and scope changes require explicit approval.
Do not restore, discard, stage, commit or push without authorization.

For each approved stage: discover, trace requirements, assess impact,
baseline, implement, test, review the full diff, validate and document.
Record exact checks, failures, skips, limitations and remaining risks.

Maintain a recoverable checkpoint with specification references, commits,
dirty files, decisions, test evidence, blockers and the next action.
Completion requires evidence for applicable quality criteria; unverified
mandatory criteria prevent unconditional completion claims.
```

## 10. Minimum persistent documentation

Propose only:

- `AGENTS.md`: concise navigation and execution rules.
- `docs/environments.md`: actual original specification, preserved with stable references.
- `docs/development-state.md`: short current checkpoint.
- `docs/engineering/master-contract.md`: one authoritative copy of the supplied master contract, with provenance/date and an amendment record.

The master contract should remain available verbatim in one place rather than repeatedly summarized into competing policy documents. `AGENTS.md` links to it. Existing architecture, security and UI documents continue to define project-specific contracts.

The saved audit remains evidence, not a substitute for the feature specification or a current-state ledger. No proposed governance files were created.

## 11. Prioritized recovery roadmap

| Priority/task | Scope and rationale | Dependencies/files | Acceptance and checks | Approval |
|---|---|---|---|---|
| P0: Specification | Finish authoritative traceability | Original specification | Every clause mapped; conflicts explicit | Supply specification |
| P0: API decision | Resolve A/B without weakening baseline | Tree helpers, API records | Approved call/patch/signature contracts | Explicit decision |
| P1: Step 5 | Fix only two reproduced filtering failures and associated coverage | Two dirty source files; three test files listed above | Targeted tests, full Ruff, existing mypy, API/patch/architecture checks, filtered UI workflow | Focused implementation approval |
| P1: Assignment integrity | Stale values, replacement identity, folder failure leakage | `environment_hosts.py`, `environment_writes.py`; possibly `config.py`; backend tests | Failure injection, identity/conflict cases, both backends, persistence/compatibility gates | Separate scope approval |
| P1: Save/report outcomes | Prevent misleading Apply success | `settings.py`, `app_dialogs.py`, `environment_settings.py` | Save failure, partial results, restart/retry; existing settings tests | Approve outcome contract |
| P1: Alias capacity | Prevent silent loss of resolution | `environments.py`, edit dialog and tests | Capacity boundaries and host resolution preserved | Approve policy |
| P2: Lifecycle | Validate stale/late results and cancellation | `environments_page.py`, controller wiring, GTK tests | Controlled completion ordering; close/reopen/Cancel | Separate scope approval |
| P2: CSS ownership | Prevent cross-window indicator interference | Registry/controller/CSS paths | Two-window render/theme/close tests | Approve ownership model |
| P2: Dialog boundary | Restore documented layering | Controller/dialog module and compatibility tests | Same behaviour/import surfaces; architectural checks | Narrow relocation approval |
| P2: Performance | Measure before changing execution | Existing benchmarks and write paths | Existing budgets, event-loop responsiveness, no session loss | Measurement within safe bounds; implementation separately |
| P2: Visual coverage | Complete missing feature states | Snapshot tool and GTK tests | Both themes/densities, relevant sizes, focus and workflows | Approval to add scenarios |
| P2: Gate enforcement | Prevent new static defects | Gate, CI and development tool definitions | Existing debt visible; reproducible checks block regressions | Explicit quality-gate approval |
| P2: Stages 6–10 | Continue only against approved clauses | Existing export/import/tree/session extension points | Stage-specific acceptance plus relevant gates | Per-stage approval |
| P3: Unrelated debt | Preserve separation from feature recovery | Existing refactor debt register | Investigate only when authorized or blocking | Separate request |

Safest order: specification/API decisions → isolated Step 5 repair → assignment/save/alias integrity → dependent lifecycle/CSS/performance validation → export/import/grouping/safety stages → full acceptance.

Pure filtering recovery need not wait for unrelated performance optimization or dialog relocation.

## 12. Updated quality acceptance matrix

These are feature-level ratings. Successful individual checks do not imply complete acceptance.

| Dimension | Status | Evidence / next action |
|---|---|---|
| Functional correctness | FAIL | Two reproduced filter failures |
| Architectural integrity | FAIL | Dialog/controller violation; preserve existing ratchets |
| Python code quality | FAIL | Two Ruff findings; configured mypy passes |
| Maintainability | UNVERIFIED | API decision and lifecycle contracts pending |
| Visual consistency | UNVERIFIED | Current captures inspected; comparisons and feature states incomplete |
| UX consistency | FAIL | Filter-only reveal fails |
| Accessibility | UNVERIFIED | Keyboard/focus and assistive behaviour not exercised |
| Security | UNVERIFIED | Safety semantics incomplete; no full security validation |
| Privacy | UNVERIFIED | Audit uses synthetic data; feature export/privacy acceptance incomplete |
| Data integrity | FAIL | Stale/replacement writes and folder failure leakage demonstrated |
| Backward compatibility | FAIL | Current committed keyword-call contract fails |
| Performance | UNVERIFIED | Synchronous bulk work; no workload measurement |
| Resource management | UNVERIFIED | Dialog/registry lifetime checks outstanding |
| Concurrency/lifecycle | FAIL | Stale plans demonstrably apply; callback risks remain unverified |
| Test quality | UNVERIFIED | Existing tests useful; new failure cases absent from permanent suite |
| Dependency governance | UNVERIFIED | No dependency changes; reproducible dev-tool enforcement proposed |
| Observability | FAIL | Failed/missing writes and settings-save errors insufficiently reported |
| Packaging/deployment | UNVERIFIED | No packaging execution this turn |
| Documentation | BLOCKED | Authoritative specification still absent |
| Recoverability | UNVERIFIED | Working tree preserved; current checkpoint mechanism awaits approval |

## 13. Decisions requiring approval

1. Provide the original Environment specification text or local path.
2. Choose the filtering API contract after specification reconciliation.
3. Approve the narrowly scoped Step 5 repair.
4. Define stale-plan/conflict and folder partial-failure behaviour.
5. Define settings-save failure and optional host-rewrite recovery semantics.
6. Choose alias-capacity behaviour without silent truncation.
7. Decide whether Environment definitions are synchronized application-wide or window-scoped.
8. Approve separate lifecycle, dialog-boundary and static-enforcement changes.
9. Approve missing visual scenarios and persistent governance documents.
10. Approve each remaining implementation stage independently.

The original saved report remains unchanged at `docs/phase-0-engineering-audit-2026-12-03.md`. The updated specification audit cannot be declared complete until the specification is available. No recovery or implementation work has begun.
