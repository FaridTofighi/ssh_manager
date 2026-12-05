# Ophion — Phase 0 engineering audit

Date: 2026-12-03  
Repository: `/home/farid/Documents/ssh`  
Audited branch: `feature/environments`  
Audited HEAD: `33867cd7c8cab1d04f389e7a39712fb2b46cd1af`

This document preserves the Phase 0 report delivered in conversation. Findings and validation results describe that audit checkpoint; saving this report does not mean the checks were rerun. The user subsequently authorized saving the report. This file is the only repository modification made for that follow-up request. No feature implementation, recovery, workflow restoration, staging or commit is authorized by this document.

## A. Executive summary

The repository contains a substantial, partially validated Environment implementation. The safest continuation point is the existing branch and its two uncommitted edits, after resolving the filtering contract conflict.

No repository files were modified, restored, staged or committed during the read-only audit.

Two limitations prevent unconditional completion of the requested audit:

- The original Environment specification was not supplied and `docs/environments.md` is absent. Requirement-by-requirement acceptance against that specification remains **BLOCKED**.
- Current visual fidelity, complete security validation, performance, cross-version compatibility and release readiness have not been established by the focused checks performed.

| Priority | Finding | Evidence |
|---|---|---|
| High | The reported filtering regression is reproducible. | `tests/test_environments.py:228`: `filter_host(..., environment=key)` raises `TypeError`. |
| High | The interrupted search-reveal implementation has another runtime defect. | `ophion/gtkui/controllers/tree.py:634` calls `filter_host_resolved` without importing it; a synthetic invocation reproduced `NameError`. |
| High | The authoritative Environment specification is missing. | Source references `docs/environments.md`; no corresponding working-tree file or history appeared in the inspected Git paths. |
| High | Environment write plans lack a stale-value check. | `environment_writes.apply_changes()` resolves hosts by path but does not compare `Change.old` before writing. |
| Medium | A committed implementation conflicts with the documented controller boundary. | `SetEnvironmentDialog` constructs widgets inside `controllers/environment_actions.py`. |
| Medium | Settings-driven Environment updates do not report all write failures. | `environment_settings.apply()` reports read-only skips but not `WriteResult.failed` or `missing`. |
| Medium | Background callbacks need lifecycle validation. | `EnvironmentsPage._count_hosts()` and `match_hosts()` have no visible cancellation or generation guards at their task call sites. |
| Corrected handoff | The GitHub workflow is present and unchanged. | `.github/workflows/tests.yml` is tracked, readable and absent from the current diff. |

Focused validation produced **129 passed tests and one failed test**, across three separate runs. This is not a full-suite result.

## B. Repository status

| Item | Verified audit state |
|---|---|
| Branch | `feature/environments` |
| HEAD | `33867cd7c8cab1d04f389e7a39712fb2b46cd1af` |
| Staged changes | None |
| Unstaged modifications | `ophion/gtkui/controllers/tree.py`, `ophion/gtkui/controllers/tree_controller.py` |
| Diff size | 23 insertions, 9 deletions |
| Deleted tracked files | None |
| Untracked files reported by Git | None at the audit checkpoint, before this report was saved |
| Workflow | Present; unchanged |
| Diff whitespace check | Passed |

All six preliminary commits exist in the reported order:

| Commit | Verified subject/scope |
|---|---|
| `901f5d5` | Refactor Phase 5.4 report |
| `694bef9` | Environment model, registry and settings |
| `074b606` | Environment colours and host-page integration |
| `96bfdd5` | Settings → Environments |
| `bd74833` | Dropdown, bulk and folder actions |
| `33867cd` | Environment filter aliases and quoted values |

The workflow's inspected history identifies `9ff777d`, “optional CI workflow.” Its alleged deletion is not part of the current recovery task.

No applicable `AGENTS.md` or `CLAUDE.md` was found in the repository. `.agents/`, `.codex/` and `.claude/` yielded no instruction files in the inspected locations. No tracked `CONTRIBUTING.md` was found.

The initial instruction search extended into sibling directories and encountered permission-denied paths. Those unrelated repositories were not used as Ophion evidence.

## C. Architecture map

The authoritative overview is `docs/architecture.md`, corroborated by inspected implementation and passing architecture metrics.

| Subsystem | Responsibility and boundary |
|---|---|
| Entry points | `main.py`, `ophion.__main__`, `gtk_main.py` start the application. |
| Composition root | `gtkui/gtk_app.py`: `SSHManagerApplication`, `SSHManagerWindow`. |
| Controllers | Coordinate UI workflows, inventory operations, settings and sibling controllers through the window and `ControllerBase`. |
| Views/widgets/dialogs | Construct GTK interfaces; expose state and callbacks. |
| Terminal components | `gtkui/terminal/` owns extracted behaviour; tab/notebook classes retain compatibility delegators and state. |
| Inventory | `InventoryBackend` and `StoreBackedInventory` distinguish common operations from store-only capabilities. |
| Persistence | SQLite inventory plus separate settings, UI state, credential bindings and encrypted stores. |
| Security | `aead`, `keybox`, `secure_store`, `unlock`, migration and host-trust mechanisms. |
| Protocol services | SSH, transfer, tunnels, Multi-Run and RDP remain separate concerns. |
| Background work | GTK-free `TaskRunner`; GTK dispatcher delivers callbacks on the main loop. |
| Compatibility | Alias modules, legacy inventory backend, tuple-compatible results, legacy package and data readers. |

## D. Architectural invariants

- No module-level GTK imports outside `gtkui/`, subject to documented exceptions.
- No new module-level cycles; runtime cycles remain within approved baselines.
- Preserve alias-module identity and patch targets.
- Preserve public and compatibility interfaces.
- Keep terminal component state on its owner.
- Use inventory backend contracts and `has_store()` for store-only operations.
- Preserve class-size and private-window-access ratchets.
- Preserve existing backend differences rather than silently normalizing them.
- Keep widgets in their documented presentation layer.

The Environment implementation uses established extension points: GTK-free registry/planning modules, a window-owned controller, settings integration, shared theme infrastructure and backend-mediated writes.

**Conflict requiring a decision:** `ophion/gtkui/controllers/environment_actions.py` defines `SetEnvironmentDialog` and constructs GTK widgets. That conflicts with the documented controller boundary even though automated metrics pass. Relocation should be a separately approved, narrowly scoped correction.

## E. Python engineering assessment

`pyproject.toml` establishes Python ≥3.10, Ruff target `py310`, a 120-character line length, syntax/Pyflakes rules, and selective strict mypy coverage including Environment core modules. Packaging scripts, rather than `pyproject.toml`, are installation/build authority.

Strengths include immutable Environment values, explicit registry resolution, snapshot-based planning, backend protocols, named background tasks and compatibility-preserving adapters.

Limitations observed:

- UI/controller typing remains permissive in places; Environment writes use `Any`.
- Ruff/mypy are report-only in the refactor gate.
- The current edit introduces an undefined name that architecture/API checks do not detect.
- `EnvironmentCombo` uses literal `spacing=6`, despite the documented token-based spacing policy.
- Broad exception fallback remains in Environment CSS handling; this follows existing tolerant behaviour but limits diagnostic precision.

These findings do not justify repository-wide modernization.

## F. UI architecture map

`docs/ui-architecture.md` assigns the shell, sidebar, host page, workspace and status bar to views; controllers coordinate behaviour; terminal components preserve session ownership.

The window composes shared services and controllers. Controllers communicate through the window and `ControllerBase`. Pure helpers handle tree rows, filters, view models and menu specifications. Existing dialogs/widgets provide the presentation layer. Background work returns through the GTK dispatcher.

## G. Relay design system assessment

The Relay implementation is centralized in `ophion/gtkui/theme/`.

| Contract | Existing implementation |
|---|---|
| Palette and semantic roles | `theme/tokens.py`, stylesheet generation |
| Density | `theme/density.py`: Compact default, Comfortable reference |
| Runtime geometry | Live `Space`, `Size`, `Radius`, `Layout`, `FontScale` accessors |
| Accent | Derived accent roles; semantic statuses and broadcast retain their meanings |
| Environment styling | `environment_style()`, `EnvironmentCss`, registry-based CSS classes |
| Icon family | Existing symbolic SVG set plus approved Ophion application artwork |
| Accessibility floors | 11 px text, 24 px targets, 28 px tree rows, 220 px sidebar minimum |

Preserve neutral dark surfaces, green default accent, violet broadcast identity, focus rings, semantic status colours and density-specific geometry. `docs/ui-design-system.md` is the visual contract; reference artwork alone does not override later documented decisions.

## H. Reusable UI component inventory

| Component | Interface and existing use | States/accessibility |
|---|---|---|
| `BaseDialog` | `add_body`, `add_cancel`, `add_primary`; Environment edit/remove dialogs | Established response and sizing pattern |
| `SettingsPageLayout` | Settings page composition | Existing settings navigation |
| `FormSection` | Label/control composition; host and folder forms | Mnemonic association |
| `EnvironmentCombo` | `get_text`, `set_text`, `refresh`, `environment_value` | None/listed/unlisted/empty; accessible name and mnemonic focus |
| Environment badge helpers | `environment_style`, `environment_class` | Listed/custom/unlisted and theme-aware styling |
| `SessionTreeView` | `populate`, selection and expansion helpers | Selection, temporary search expansion, read-only indicators |
| Menu specifications | Context-menu descriptions and shared builders | Consistent actions and accelerators |
| Notification infrastructure | `ToastController`, message history | Existing severity semantics |

Sources: `gtkui/widgets/environment_combo.py`, `gtkui/dialogs/base.py`, `gtkui/dialogs/settings_layout.py`, `gtkui/widgets/forms.py`, `gtkui/theme/environment_css.py` and the UI architecture documentation. This inventory identifies reuse points; it does not certify every component state.

## I. UX and accessibility contract

Established documented contracts:

- Groups start collapsed on every launch; expansion is session-local, not persisted.
- Search temporarily opens matching ancestors; clearing search restores the user's expansion state.
- Selection restoration does not expand closed groups; explicit reveal actions may do so.
- Favorites defer selection and context-menu behaviour to the authoritative tree.
- Theme/default-colour updates should recolour in place.
- Environment controls retain unlisted values and unchanged aliases.
- Settings Cancel leaves registry and hosts unchanged.
- Active sessions must survive metadata and presentation changes.

Focused GTK tests verified settings Apply/Cancel, registry updates, dropdown behaviour, folder operations and related existing assertions. Keyboard traversal, screen-reader behaviour and session preservation across every remaining Environment operation are not certified by those tests.

## J. Visual and behavioural baseline

Visual evidence:

- Inspected `docs/ui-target/relay-reference.png`.
- Inspected `docs/ui-target/neutral-dark-mock.png`.
- Located the neutral-dark palette and tree-icon reference assets.
- Inspected snapshot tooling and comparison rules.
- Executed GTK tests under private Xvfb, at 1920×1200 and 96 dpi.

**No current application screenshot was captured or visually compared.** Inspected images are reference assets, not current renders. Both densities, narrow layouts, runtime theme transitions, keyboard traversal and screen-reader behaviour remain unverified for this feature.

`tools/ui_snapshots.py` uses synthetic sessions but creates a temporary sandbox at module initialization. A controlled capture run should include explicit temporary-artifact cleanup and verification that selected scenarios produced their expected images.

`tools/refactor_snapshots.py` compares renders from a reference revision and the working tree on the same machine; its byte-difference tolerance is 1%. Relay comparison tooling also checks region error and landmark offsets. These mechanisms were inspected, not executed during this audit.

## K. Security and privacy assessment

`docs/security.md` documents a wrapped data-key architecture. Inspection confirmed AES-GCM usage in `aead.py` and HKDF store subkeys in `keybox.py`.

Preserve existing cryptographic identifiers, including legacy `ssh-manager/...` derivation strings; authenticated encryption and KDF checks; recovery/migration verification before old data removal; credential bindings separate from secret contents; explicit trust decisions; and secret filtering in native exports.

The connector supports both configured `auto-add` and rejection policies. Therefore, “all connections always reject unknown keys” would be an inaccurate description of the current product. Environment work must not alter this policy.

| Input/state | Risk and existing protection |
|---|---|
| Imported names/aliases | Collision, control characters, misleading classification; registry validation exists. |
| Display markup | GTK markup injection; combo labels are escaped. |
| Environment metadata | Operationally sensitive but not an authorization boundary. |
| Imported definitions | Could change warning semantics; merge policy requires the missing specification. |
| Export metadata | Can disclose infrastructure classification even without passwords. |
| Protected flag | Must not be represented as access control. |

No production connections, package installation or external upload were performed. Full security regression tests were not executed; security certification remains **UNVERIFIED**.

## L. Data integrity and compatibility assessment

Contracts from `docs/inventory-store.md`, `docs/export-import.md` and inspected code:

- SQLite uses stable IDs, foreign keys, serialized access and transactions.
- Folder inventory remains a supported, behaviourally different backend.
- Environment assignments remain plain host metadata; registry definitions live in settings.
- Native exports already carry host metadata.
- Native import preserves unknown metadata/protocol values subject to validation.
- Native import and auxiliary preference persistence have separate boundaries.
- Atomic text replacement and durable encrypted writes are distinct mechanisms; not every settings write has encrypted-store durability guarantees.

Environment integrity concerns:

1. **Stale plans:** `Change.old` is retained but not checked during application. A host edited after the snapshot can receive an older planned decision.
2. **Path identity:** plans use `(parent, child, alias)` even for store hosts. Rename/delete/recreation between planning and application needs handling.
3. **Folder failure:** `host.metadata` is mutated before `manager.update_host()` reports success. Failure recovery needs testing.
4. **Partial outcomes:** settings-driven writes omit failure/missing reporting.
5. **Cross-store consistency:** settings can change before optional host rewrites succeed.
6. **Alias capacity:** rename inserts the previous name and truncates aliases to eight. Behaviour when already full needs specification confirmation.

These are source-supported risks; disk-failure and concurrent-edit scenarios were not exercised.

## M. Performance and lifecycle assessment

Existing infrastructure:

- `tools/bench_large_inventory.py`: approximately 4,000 hosts.
- `tools/refactor_startup.py`: 1,200-host startup scenario.
- `tools/refactor_bench.py`: seven alternating rounds against a reference revision.
- Regression threshold: more than 10% **and** more than 5 ms slower.
- Documented dialog budgets: 0.5 s for New Host and 1 s for Edit RDP, with the existing slow-machine adjustment.

No comparative benchmark was executed. Historical figures in `docs/refactor/final-report.md` are not current measurements. The registry uses an indexed lookup; its existing 5,000-resolution timing assertion passed in the focused run.

Remaining risks:

- Bulk Environment database writes run on the GTK thread.
- Folder updates may repeatedly write/refresh.
- Count/match callbacks can become stale or arrive after dialog closure.
- Screen-wide Environment CSS follows the last attached registry; simultaneous windows with divergent settings need validation.
- Grouping must not recreate terminals or lose selection/expansion identity.

Existing shutdown hooks cover inventory watchers, host-page timers, notifications and tunnels. Environment-specific lifecycle completeness remains unverified.

## N. Testing and quality-gate assessment

Environment: Python 3.13.5; installed GTK/Xvfb. No dependencies were installed.

### Executed validation

| Exact command | Result |
|---|---|
| `PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest -q -p no:cacheprovider tests/test_environments.py tests/test_environment_hosts.py tests/test_gtkui_tree.py` | Exit 1; **39 passed, 1 failed**, no skips |
| `PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 tools/run_gtk_tests.py -- python3 -m pytest -q -p no:cacheprovider tests/test_environments_page.py tests/test_environment_combo.py tests/test_environments_settings_ui.py` | Initial sandbox attempt: exit 1, X server failed; approved retry: exit 0, **37 passed**, no skips |
| `PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest -q -p no:cacheprovider tests/test_architecture_boundaries.py tests/test_gtkui_theme.py tests/test_tasks.py` | Exit 0; **53 passed**, no skips |
| `PYTHONDONTWRITEBYTECODE=1 python3 tools/api_surface.py --check tests/refactor/api_surface.json` | Exit 0; zero missing/changed entries |
| `PYTHONDONTWRITEBYTECODE=1 python3 tools/arch_metrics.py --check tests/refactor/metrics_baseline.json` | Exit 0; zero regressions |
| `ruff check --no-cache ophion/gtkui/controllers/tree.py ophion/gtkui/controllers/tree_controller.py` | Exit 1; F401 and F821 |
| `git diff --check` | Exit 0 |

The additional synthetic reproduction used this exact command and exited 1 with `NameError: name 'filter_host_resolved' is not defined`:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 - <<'PY'
from types import SimpleNamespace
from ophion.config import HostEntry
from ophion.gtkui.constants import RowKind
from ophion.gtkui.controllers.tree import search_reveal_keys_resolved
row = SimpleNamespace(kind=RowKind.HOST, search='', host=HostEntry('synthetic', metadata={'environment':'prod'}), shared=False)
try:
    search_reveal_keys_resolved([row], '', [('environment','prod')])
except Exception as error:
    print(type(error).__name__ + ': ' + str(error))
    raise SystemExit(1)
PY
```

The 53-test run emitted a dconf warning about a denied write to `/run/user/1000/dconf/user`. Tests passed, but that attempt demonstrates why GTK-adjacent validation should consistently use the isolated runner and memory-backed settings.

### Existing enforcement

- Architecture boundaries, cycles, class growth and private-window access.
- API/patch targets and alias compatibility.
- Security and persistence golden tests.
- Cross-version harness.
- Full private-display suite.
- Smoke tests, snapshots and comparative benchmarks.

### Gaps and unexecuted checks

- CI runs the suite, not the complete refactor gate.
- Ruff/mypy are report-only.
- Structural checks do not prove behavioural compatibility.
- The window filtering test checks `_environment_key()` but does not execute the failing filtered rebuild.
- `refactor_gate.sh` invokes `compileall`; it was not run directly under the read-only restriction.
- Snapshot selection based on the last commit is insufficient by itself for uncommitted UI work.
- Full suite, full gate, mypy, security suite, cross-version harness, benchmarks and packaging checks remain unexecuted.

## O. Environment implementation traceability matrix

The identifiers below are **audit identifiers**, not specification requirement IDs. The specification reference for every row is unavailable. Statuses describe observed implementation and tested contracts; they do not certify compliance with the missing specification.

| ID / stage | Status | Evidence | Missing work / validation |
|---|---|---|---|
| E1 — Model, registry, settings | IMPLEMENTED AND VERIFIED, limited to tested contracts | `environments.py`; defaults, empty-list semantics, normalization, aliases, persistence and subscribers tested | Original acceptance mapping; malformed/conflict edge cases |
| E2 — Colours/theme integration | IMPLEMENTED BUT UNVERIFIED as a complete stage | `environment_css.py`, `environment_style()`, controller integration; general theme tests pass | Custom colours, both themes/densities, multi-window rendering |
| E3 — Settings page | PARTIALLY IMPLEMENTED relative to governance requirements | Page and Apply/Cancel GTK tests pass | Failure reporting, stale plans, lifecycle and visual validation |
| E4 — Host/bulk/folder actions | PARTIALLY IMPLEMENTED relative to governance requirements | Combo/folder/backend tests pass | Layer conflict, failure recovery, large operations, precise folder semantics |
| E5 — Filtering | IMPLEMENTED INCORRECTLY in current working tree | Confirmed TypeError and NameError | Reconcile compatibility surfaces; exercise real filtered rebuild |
| E6 — Export | PARTIALLY IMPLEMENTED at existing metadata level | Native exporter carries host metadata | No Environment-definition export integration found; specification required |
| E7 — Import | PARTIALLY IMPLEMENTED at existing metadata level | Existing native metadata import | Definition merge/conflicts/safety semantics not found |
| E8 — Grouping core | NOT IMPLEMENTED in inspected feature paths | Current builder retains existing inventory grouping | Exact grouping rules and identity model required |
| E9 — Sidebar grouping UI | NOT IMPLEMENTED in inspected feature paths | Sidebar includes filter help; no Environment grouping control found | Approved layout, selection and expansion behaviour |
| E10 — Production safety | PARTIALLY IMPLEMENTED | Protected flag and six settings toggles exist | No corresponding Environment safety integration found in inspected session/terminal/Multi-Run paths |
| E11 — Documentation/final validation | PARTIALLY IMPLEMENTED | Tests and source comments exist | Feature specification/doc absent; final gates incomplete |

| Observed contract | Status and evidence |
|---|---|
| Default seeding versus deliberate empty list | IMPLEMENTED AND VERIFIED by model tests |
| Alias/name resolution | IMPLEMENTED AND VERIFIED in registry; filter integration fails |
| Rename keeps old name as alias | IMPLEMENTED AND VERIFIED for tested cases |
| Unlisted values remain selectable | IMPLEMENTED AND VERIFIED by combo tests |
| Unchanged aliases retained | IMPLEMENTED AND VERIFIED by combo tests |
| Read-only hosts skipped during writes | IMPLEMENTED AND VERIFIED in tested backend cases |
| Quoted values and quoted `AND` parsing | IMPLEMENTED AND VERIFIED by parser tests |
| Rollback and failure feedback | IMPLEMENTED BUT UNVERIFIED as a complete workflow |
| Every original specification requirement | BLOCKED pending the original specification |

## P. Interrupted Step 5 analysis

Committed `33867cd` added an optional Environment resolver to `filter_host()` and `search_reveal_keys()`.

The uncommitted changes restore older wrapper signatures, introduce `filter_host_resolved()` and `search_reveal_keys_resolved()`, and route tree-building/search reveal through those functions.

This is consistent with an attempt to satisfy the old API-signature baseline. It is an inference supported by the diff and wrapper docstrings, not proof of the previous developer's intent.

The interruption leaves two defects:

1. Committed tests still call the newer keyword on the old wrapper.
2. `tree.py` calls the new resolver without importing it.

The API baseline expects `search_reveal_keys(rows, query, terms, favorite=)`. There is a material conflict between that baseline contract and the committed feature's expanded interface.

**Safest recovery point:** preserve HEAD plus both current diffs. Treat `901f5d5` as a historical reference, not a reset target. No currently validated complete feature checkpoint has been established.

## Q. Proposed recovery plan

Before editing, obtain the specification and approve the filter API interpretation.

| Expected file | Reason |
|---|---|
| `ophion/gtkui/controllers/tree.py` | Complete resolver wiring while preserving required compatibility/patch behaviour |
| `ophion/gtkui/controllers/tree_controller.py` | Finalize the legacy/resolved interface contract |
| `tests/test_environments.py` | Test the approved resolver interface without losing legacy coverage |
| `tests/test_environments_settings_ui.py` | Add a real Environment-filter rebuild assertion |
| `tests/test_gtkui_tree.py` | Cover row filtering/reveal combinations where appropriate |

Validate aliases, canonical names, unlisted values, quotes, other filter keys, favorites, shared rows, search clearing and ancestor expansion. Do not alter API baselines or weaken tests to conceal the conflict. No workflow modification is indicated.

Write-integrity and controller-layer findings should be separately approved work rather than silently bundled into filtering recovery.

## R. Remaining implementation plan

Exact files and acceptance criteria for later stages depend on the missing specification.

| Stage | Existing extension points | Required safeguards |
|---|---|---|
| 6 Export | `exporters/native.py`, native format, export dialog/controller | Preserve version compatibility and secret audit; distinguish assignment text from registry definitions |
| 7 Import | `importers/native.py`, import wizard/controller | Explicit conflicts, no automatic trust escalation, rollback and auxiliary-save failure handling |
| 8 Grouping core | Pure tree-building logic and view models | Deterministic identities/order, no inventory mutation, measured traversal cost |
| 9 Sidebar | Sidebar/session-tree views and tree controller | Preserve selection, search, drag/drop, favorites and expansion; both densities/themes |
| 10 Safety | Session controller, terminal components, broadcast and Multi-Run | Approved warning scope, non-colour cues, cancellation, live metadata changes, session preservation |
| 11 Completion | Existing docs, gate, compatibility and packaging tools | Evidence ledger, visual comparisons, benchmark results, resumable checkpoint |

Each stage should receive its own scope approval and acceptance review.

## S. Persistent governance proposal

Existing architecture, security, persistence, UI and refactor contracts are useful. A large new hierarchy would duplicate them.

Minimum additions proposed:

1. Root `AGENTS.md`: concise entry point and approval rules.
2. `docs/environments.md`: supplied authoritative feature specification and requirement IDs.
3. `docs/development-state.md`: feature checkpoint, dirty files, decisions, tests, blockers and next action.

Extend existing contracts where necessary. Introduce separate ADR files only for significant approved decisions; no dedicated ADR structure was found in the inspected documentation. Nested instructions are not currently necessary.

Proposed `AGENTS.md` content follows. It is a proposal only; no instruction file has been created.

```markdown
# Ophion engineering instructions

Ophion is an existing Python GTK 3/VTE connection manager. Preserve its
architecture, Relay identity, supported workflows and compatibility.

Read the approved task specification, docs/architecture.md,
docs/ui-architecture.md, docs/ui-design-system.md and relevant security,
inventory and import/export contracts before changing code.
Use docs/development-state.md to resume interrupted work.
Resolve material conflicts with the owner; do not infer authorization.

Preserve GTK/core boundaries, InventoryBackend contracts, ControllerBase,
TaskRunner, terminal delegators, alias shims and architectural ratchets.
Construct widgets in views/dialogs/widgets. Follow pyproject.toml and
existing local conventions; avoid unrelated modernization.

Use Relay tokens and existing components. Preserve both themes/densities,
keyboard/focus behaviour, tree identity and active sessions.

Preserve encryption, host verification, secret filtering, stable IDs,
transaction boundaries and supported persistence formats. Use synthetic
data; never contact production systems or expose secrets during tests.

Inspect Git state first and preserve existing changes. Do not restore,
reset, stage, commit, push or replace baselines without authorization.

For each approved stage: inspect contracts, map requirements, assess
impact, establish a baseline, implement, test, review the complete diff,
update affected contracts and record a resumable checkpoint.

Run applicable tests and quality gates. Record exact commands, outcomes,
skips and limitations. Structural or mocked tests do not establish visual
or end-to-end correctness. Never weaken gates to make a change pass.

Architecture, API, persistence, security, design-system, dependency,
runtime, packaging and scope changes require explicit approval.

Done means approved requirements and applicable quality criteria are
verified, documentation is accurate, and remaining risks are explicit.
```

## T. Quality acceptance matrix

Ratings concern the current Environment continuation state, not certification of the entire application.

| Dimension | Status | Evidence / remaining action |
|---|---|---|
| Functional correctness | FAIL | Two reproduced filtering defects |
| Architectural integrity | FAIL | Structural checks pass; widget construction conflicts with documented controller boundary |
| Python code quality | FAIL | Ruff F821/F401 in interrupted edit |
| Maintainability | UNVERIFIED | Existing seams are useful; interface decision incomplete |
| Visual consistency | UNVERIFIED | References inspected; no current screenshot comparison |
| UX consistency | UNVERIFIED | Focused settings/assignment tests pass; filtered reveal broken |
| Accessibility | UNVERIFIED | Accessible combo name/mnemonic exist; full interaction validation absent |
| Security | UNVERIFIED | Contracts inspected; safety integration/security suite incomplete |
| Privacy | UNVERIFIED | No external disclosure during audit; export paths not comprehensively validated |
| Data integrity | UNVERIFIED | Backend happy paths pass; stale plans/failure recovery unresolved |
| Backward compatibility | FAIL | Current committed Environment test contract rejects its keyword argument |
| Performance | UNVERIFIED | Registry timing assertion passes; comparative benchmark absent |
| Resource management | UNVERIFIED | Existing cleanup infrastructure; feature lifetime checks incomplete |
| Concurrency/lifecycle | UNVERIFIED | Snapshot planning exists; stale callbacks/writes unresolved |
| Test quality | UNVERIFIED | Useful targeted tests; failing integration path absent from current window test |
| Dependency governance | UNVERIFIED | Hashed packaging locks exist; full dependency/provenance audit not performed |
| Observability | FAIL | Settings write failures/missing hosts lack corresponding feedback |
| Packaging/deployment | UNVERIFIED | Mechanisms inspected; no build/install/runtime validation |
| Documentation | BLOCKED | Original Environment specification absent |
| Recoverability | UNVERIFIED | Git recovery point identified; persistent feature checkpoint absent at audit time |

No dimension is marked NOT APPLICABLE.

## U. Risks and unresolved decisions

- The missing specification blocks authoritative acceptance mapping and exact later-stage plans.
- The old signature baseline and committed resolver keyword conflict; neither should be silently discarded.
- Stale write plans, path-based identity, partial failures and callback lifetime need explicit acceptance criteria and tests.
- A committed dialog/controller boundary conflict remains unresolved.
- Current rendered fidelity and full runtime/security/compatibility/performance checks remain unverified.
- Historical refactor results do not certify the current Environment branch.
- Existing unrelated defects recorded in `docs/refactor/found-bugs.md` remain outside recovery scope unless separately approved.

## V. Recommended approval checkpoints

1. Supply or identify the original Environment specification to finish traceability.
2. Approve the filtering API contract: exact legacy wrappers plus resolved feature functions, or an authorized additive signature change.
3. Approve focused Step 5 recovery limited to identified implementation/regression-test files.
4. Review committed write/lifecycle findings separately and decide stale-plan, failure-reporting and folder-backend behaviour.
5. Resolve the controller/dialog boundary conflict.
6. Approve minimal persistent governance files.
7. Approve each later feature stage against the supplied specification.
8. Approve baseline changes, packaging changes, commits and publication separately when applicable.

The workflow requires no restoration. The two existing edits remain intact. Phase 0 identified a safe continuation plan, with the missing specification and unexecuted acceptance checks explicitly limiting its conclusions. No recovery or implementation work has begun.
