# Ophion — V0 UI/UX baseline and product characterization

Date: 2026-12-03. Branch `feature/environments`; HEAD `33867cd7c8cab1d04f389e7a39712fb2b46cd1af` plus the two preserved interrupted filtering edits.

**Current disposition: V0 BASELINE READY WITH LIMITATIONS; PACKAGE A ACCEPTED — SCOPED OWNER ACCEPTANCE (2026-12-05). Historical Relay comparison remains FAIL with documented owner disposition. See §21 for final technical evidence and §22 for specific accepted/deferred findings. Earlier sections preserve their original outcomes and are superseded only where later evidence or owner decisions explicitly apply.** Existing defects are recorded, not accepted as correct product behaviour. No application, existing test, gate, token or approved reference was modified during P/V0.

## 1. Scope, method and evidence location

This is a focused rendered-product characterization following Package P, not another architecture audit. Sources are the three preserved Phase0 reports, the complete archived owner contracts, existing GTK tests, actual PNG inspection, the existing Relay comparison tool and a native GDK diagnostic. No user research or representative-user usability testing was performed. UX conclusions below are expert heuristic observations plus the specified synthetic workflow tests.

Artifact root: **`/tmp/ophion-pva-20261203-MA2zSW`**. This directory is outside Git and contains copied Phase0 captures, new captures, comparison outputs, logs and `screenshot-manifest.json` (paths, dimensions, SHA-256, inspection status). It is temporary storage and may be removed by system cleanup; it is not an approved reference archive. No binary was added to the repository.

Isolation: existing `tools/run_gtk_tests.py` uses private Xvfb at1920×1200/96dpi, isolated GTK config/D-Bus, memory GSettings, disabled accessibility bridge and a no-op URI opener. `WindowSandbox` gives test windows temporary HOME/XDG/inventory, disables latency probes; terminal tests mock spawning. `ui_snapshots.py` creates its own temporary HOME/config/data and simulated terminals. `OPHION_REMOTE_STATS=off` was set. New snapshot TMPDIR/cache/state were directed under the artifact root. Fixtures contain synthetic sample inventories; no actual user profile or infrastructure connection was used. Accessibility-bridge isolation limits assistive-technology claims.

Characterization codes: PASS means the specifically stated assertion was observed; FAIL means a check or behaviour failed; UNVERIFIED means insufficient evidence; BLOCKED means a required next step awaits authorization/prerequisite. Product correctness and successful characterization of a defect are separate.

## 2. Authoritative Relay references

- [UI architecture](ui-architecture.md): actual composition, tree expansion/selection, host-panel/session behaviour, runtime density and brand treatment.
- [Relay design system](ui-design-system.md): semantic colours, tokens, typography, focus, density, component inventory and usage rules.
- [Architecture](architecture.md): view/controller/dialog and task/GTK boundaries.
- [Historical refactor baseline](refactor/baseline.md): gates, snapshot comparison, known deviations/flakes.
- Historical approved `docs/ui-target/relay-reference.png` and `neutral-dark-mock.png` remain untouched. The original Environment grouping mockup is unavailable.
- `tools/compare_to_reference.py`: historical Relay reference, ≤3% regional mean error and ≤2px landmarks, with its existing explicitly modelled removed-tabs adjustment.
- `tools/refactor_snapshots.py`: live `pre-refactor` render versus current,1% differing-byte threshold. This separate full comparison was not executed in V0; do not confuse it with the Relay comparison below.

New characterization screenshots do not become approved references automatically. No existing threshold or image was changed.

## 3. Reusable component inventory

Paths below begin at `ophion/gtkui/`. Detailed token tables remain in the design-system document rather than being duplicated here.

| Component / source symbol | Purpose and usage | Style, states and density | Accessibility / limitations |
|---|---|---|---|
| `views/sidebar.py::SidebarView` | Main search/filter/tree/bulk/footer composition | Relay sidebar/search tokens; normal/empty/filter-error/no-results; live density layout | Named Search hosts control; keyboard accelerators tested. Actual Environment filtering display still blocked by existing NameError. |
| `views/session_tree.py::SessionTreeView`, `RelayRowRenderer` | Inventory hierarchy, selection, row icons/status, temporary expansion | Theme palette, tree geometry/density, selected/hover/read-only/shared/status states | Named Hosts and groups; existing expansion/accessibility tests. Full hover/focus/scroll interaction at both minimum widths not yet inspected. |
| `views/header.py::HeaderView` | Workspace, application actions, health/help | Topbar sizes, semantic icon/neutral surfaces | Named icon controls and registered accelerators tested; historical logo differs intentionally from Relay source per UI architecture. |
| `views/host_page.py::HostPageView` | Selected/active host header, ready state, detail panel | Host/page/info tokens, listed/unknown environment style; density reparents existing widgets | Host details action named; screenshot selection/active-tab distinction visible. Actual details panel interaction remains unverified in this V0. |
| `widgets/environment_combo.py::EnvironmentCombo` | Host/template/bulk noneditable assignment; get/set aliases and Manage | Listed/None/unlisted/empty; markup dot and name; no free text | Named Environment, mnemonic focus method; T2 helper tests pass. Raw whitespace, empty sensitivity, live subscriptions remain known limitations; actual popup not yet captured. |
| `dialogs/base.py::BaseDialog`, `DialogSize` | Standard dialogs, default/cancel, focus and bounded sizes | Density-scaled standard sizes, validation, wrapping/clamp | Existing long-content sweep passes in new V0 batch; no claim that every keyboard workflow was tested. |
| `dialogs/settings_layout.py::SettingsPageLayout`, `SettingsPage` | Navigation and scrollable pages; Preferences/Host dialogs | Settings-sidebar and section semantics, selected page, density scaling | Existing page ordering verified; direct stock Preferences capture omits app-attached Environments page. |
| `widgets/forms.py::FormRow`, `FormSection`, `wrapped_label` | Consistent labels, control association, help and inline errors | Section/form-help/form-error/invalid classes and token spacing | Label/mnemonic and wrapping helpers; malformed Environment alias feedback incomplete. |
| `widgets/icon_button.py::IconButton`, `IconToggleButton`, `IconMenuButton`, `set_accessible_name` | Shared action controls used in header/sidebar/dialogs | Hover/focus/disabled/active styles, semantic tokens | Icon-only name/tooltip tests passed. A runtime name test does not certify screen-reader usability. |
| `widgets/accent_picker.py::AccentPicker`, `IconColorPicker` | Existing Appearance swatches/automatic colour choices | Semantic palette, active/custom/reset and density geometry | Appearance screenshot shows labelled context/selected swatch; actual keyboard colour selection unverified. Environment editor currently uses native colour control instead. |
| `widgets/chips.py::Chip`, `ChipFlow` | Existing static labels/count chips | `.chip`, `.accent`; theme styles | Reusable display only; ChipFlow wrapping is not automatically suitable for future nonwrapping Environment filters. |
| `widgets/empty_state.py::EmptyState`, `widgets/ready_state.py::ReadyState` | Inventory-empty/no-results and ready-to-connect feedback | Relay text/surface/hero geometry; both densities captured | Text/actions convey meaning beyond colour. Empty state has multiple entry points; no user-testing claim. |
| `widgets/toast.py::Toast`, `ToastOverlay`, `MessageHistoryButton` | Operation feedback/history and actions | Severity/text/icon styles | Native error-feedback tests pass; Environment failed/missing/save outcomes remain incomplete. |
| `widgets/pane_frame.py::PaneFrame`, terminal/session strip components | Active pane and session focus/chrome | Existing focus/neutral/broadcast geometry; token sizing | Real VTE commit tests pass for simulated sessions; Environment safety overlays are not implemented. |

## 4. Workflow inventory and established invariants

The app opens with groups collapsed; user expansion is session-only. Temporary search/filter reveal must not mutate those keys. Restoring a hidden selection must not forcibly expand it. A visible surviving selection should remain selected. Selecting a host in the tree does not switch the active terminal. Session and terminal widgets persist across runtime density/theme changes; user tab/tile operations restore terminal focus, while programmatic changes preserve focus in an external text entry. See UI architecture and existing `test_sidebar_collapsed.py`, `test_gtkui_density.py`, `test_gtkui_tile_focus.py`.

| Workflow | Evidence now available | Current characterization |
|---|---|---|
| Startup/main, empty/ready, inventory folders |16 reused images now all inspected; sidebar tests | PASS for inspected render states and tested startup/expansion. Not a fresh-install/package test. |
| Search and clearing | Existing actual-window `test_search_reveals_matches_and_clearing_restores` passes in V02 | PASS for that test's search/expansion contract; rendered search state and scroll/focus remain UNVERIFIED. |
| Filter-only reveal | Actual-window `WindowTests.test_filter_reveals_matches` fails in V02 | FAIL product behaviour; confirmed pre-A NameError with exact stack preserved. No fix during V0. |
| Selection/refresh | Existing collapsed-sidebar tests pass except filter reveal | PASS for hidden-selection/nonexpanding restore, collapse selection, status/refresh preservation; scroll beyond those assertions UNVERIFIED. |
| Host creation/edit/template | Environment combo tests in V01; stock General-page captures | PASS for tested metadata/template/unknown/unpacking behaviours; actual Tags & Notes/popup/save/cancel rendered workflow UNVERIFIED. |
| Actual Settings → Environments | Existing `AppDialogs.open_settings` Apply/Cancel/placement tests in V01 | PASS for tested app-attached normal paths on both backends; actual page rendering/focus/creation validation UNVERIFIED. Stock Settings image does not show this page. |
| Bulk/folder assignment | Existing combo tests cover guard, folder selection, read-only skips/menu | PASS for those tests; actual rendered bulk/folder dialog flow and partial failure recovery UNVERIFIED/known defective. |
| Existing native export/import | `test_native_ui.py` in V02 passes; existing options/passphrase/error/whole export and import workflows | PASS for tested synthetic flows, including cancel/after-commit warning; no Environment-definition transport claim. Native UI screenshots not captured here. |
| Existing MobaXterm import |10 new inspected wizard images, five steps ×light/dark | PASS render characterization including disabled controls/review/result. This is MobaXterm, not the native `.ophion` wizard or future Environment import. |
| Active sessions/tab/tile focus | Existing density/focus tests V01 + captures | PASS for asserted tab/terminal identity, cursor and actual VTE commit routing under simulation. Network/auth correctness not exercised. |
| Runtime theme/density | V01 runtime tests, four main-window combinations | PASS for tested identity/layout/cursor invariants. Broad scrollback-history equivalence, mapped-window resize and all protocol pages remain UNVERIFIED. |
| Long labels/width | V02 dialog sweep, normal and400-character wrapping labels in both densities | PASS for existing sweep assertions; translated/Unicode workflows and all keyboard navigation not covered by it. |

## 5. Visual coverage matrix

| Surface | Light/Compact | Dark/Compact | Light/Comfortable | Dark/Comfortable | Geometry and limits |
|---|---|---|---|---|---|
| Empty main | INSPECTED | INSPECTED | INSPECTED | INSPECTED |1280×800, copied Phase0 evidence |
| Hosts/selection/ready | INSPECTED | INSPECTED | INSPECTED | INSPECTED |1280×800; fresh Relay1852×934 comfortable light |
| Simulated sessions | INSPECTED | INSPECTED | INSPECTED | INSPECTED |1280×800; comfortable tab/status truncation observed |
| Stock Host General | UNVERIFIED | INSPECTED | UNVERIFIED | INSPECTED |765×552 compact,900×650 comfortable; not Environment page |
| Stock Settings Appearance | UNVERIFIED | INSPECTED | UNVERIFIED | INSPECTED |697×527 compact,820×620 comfortable; Environments not attached |
| Narrow/minimum sidebar | UNVERIFIED | INSPECTED | UNVERIFIED | UNVERIFIED |960×720; measured sidebar220px compact. Comfortable minimum300px known from tokens/tests, not yet rendered here |
| MobaXterm wizard five states | INSPECTED | INSPECTED | UNVERIFIED | UNVERIFIED |697×561; application-derived wizard content with synthetic fixture |
| Actual Environments/Host assignment/filter/search/focus | UNVERIFIED | UNVERIFIED | UNVERIFIED | UNVERIFIED |Temporary driver requested; mandatory targeted gap before A |

Wide rendered density tests use1920×1041 and assert layout; their internal diagnostic images are not acceptance screenshots inspected here. The explicit reference capture is1852×934. This report does not invent a new supported-size standard or treat a token value as measured minimum-width rendering.

## 6. Behaviour, UI states and UX assessment

| State/aspect | Status | Evidence/qualification |
|---|---|---|
| Normal/empty/selected/disabled | PASS (characterized subset) | Main/empty and wizard images; selection tests; disabled import destinations visible. |
| Loading | UNVERIFIED | No inspected actual Environment-count pending state. |
| Error/partial failure | FAIL for known Environment outcomes; PASS for native error tests | Earlier failure-reporting defects retained; native tests do not validate Environment save/rewrite paths. |
| Cancellation/recovery | PASS subset / UNVERIFIED broader | Settings normal Cancel and native wizard cancel tests; pending callback/destroyed-owner and partial Environment write recovery unverified. |
| Permission restrictions | PASS subset | Existing folder guard/read-only skip tests. No real filesystem privilege/infrastructure experiment. |
| Hover and visible keyboard focus | UNVERIFIED workflows | Static styles and accessible names not enough; actual target interactions need driver. |
| Information hierarchy | PASS characterization | Tree/navigation left, active-host/session work right; compact reserves more terminal space. This is an observation, not user preference research. |
| Discoverability/control | UNVERIFIED full acceptance | Existing actions/Manage visible in code and tests; actual Environments page and popup not inspected. Multiple empty-state entry points observed. |
| Cognitive load/efficiency | UNVERIFIED | Comfortable1280 window truncates session labels/status values; narrow220 sidebar ellipsizes names. Overflow/focus/tooltip recovery must be exercised before calling this acceptable or defective. |
| Consistency/predictability | FAIL known filter path | Ordinary search restores expansion in tests; filter-only path throws. Native wizard steps provide visible progress and Cancel/Back controls. |
| Feedback/prevention/recovery | UNVERIFIED feature-wide | Native mismatch/error tests pass; Environment alias/save/partial outcomes remain known defects. No broad redesign proposed. |

## 7. Accessibility findings

- PASS for executed assertions: icon-only controls have names/tooltips; search/tree/header/page controls named; accelerators registered; density styles enforce typography floor; simulated keyboard events reach the intended VTE in tab/tile flows; long-label sweep passes both densities.
- UNVERIFIED: actual Environment-page Tab/Shift-Tab order, mnemonic navigation, Escape/Enter handling, initial/return focus, visible focus at minimum widths, popup semantics, Unicode/Persian/translated layout and clipping.
- Existing session/Environment labels show text as well as colour in captured views. This does not validate future protected safety cues, which are unimplemented.
- Screen-reader interoperability and assistive-technology usability are UNVERIFIED: the isolated runner disables the accessibility bridge; no screen reader was used.
- No new contrast measurements were made in V0. Earlier derived-theme sample tests remain evidence for their exact assertions, not all text or disabled states.

## 8. Screenshot manifest and inspection status

Every screenshot used as acceptance evidence in this report was opened and inspected through the image viewer. **30 images inspected**, including comparison artifacts. Detailed dimensions/hashes are in `screenshot-manifest.json`. No generated file is silently promoted to an approved baseline.

| Artifact-relative path(s) | Count | Inspection / purpose |
|---|---:|---|
| `phase0-captures/compact/main-empty-{light,dark}.png` |2| INSPECTED; empty actions/Relay surfaces |
| `phase0-captures/compact/main-hosts-{light,dark}.png` |2| INSPECTED; hierarchy/selection/ready |
| `phase0-captures/compact/main-two-tabs-{light,dark}.png` |2| INSPECTED; fixture actually opens three tabs (one duplicate) despite scenario name |
| `phase0-captures/compact/dialog-{host,settings}.png` |2| INSPECTED; General/Appearance only |
| `phase0-captures/comfortable/main-empty-{light,dark}.png` |2| INSPECTED |
| `phase0-captures/comfortable/main-hosts-{light,dark}.png` |2| INSPECTED |
| `phase0-captures/comfortable/main-two-tabs-{light,dark}.png` |2| INSPECTED; tab/status clipping/truncation needs interaction check |
| `phase0-captures/comfortable/dialog-{host,settings}.png` |2| INSPECTED; General/Appearance only |
| `existing-scenarios/relay-match.png` |1| INSPECTED; historical reference comparison |
| `existing-scenarios/compact-narrow.png` |1| INSPECTED;220px sidebar,960×720 |
| `existing-scenarios/import-wizard-1-file-{light,dark}.png` |2| INSPECTED; MobaXterm file summary |
| `existing-scenarios/import-wizard-2-options-{light,dark}.png` |2| INSPECTED; options/disabled control/tree |
| `existing-scenarios/import-wizard-3-credentials-{light,dark}.png` |2| INSPECTED; synthetic credential mapping, no real secrets |
| `existing-scenarios/import-wizard-4-review-{light,dark}.png` |2| INSPECTED; copyable report region |
| `existing-scenarios/import-wizard-5-result-{light,dark}.png` |2| INSPECTED; progress/result/recovery affordance |
| `reference-comparison/relay-{diff,side-by-side}.png` |2| INSPECTED; comparative evidence, not product screens |

Incidental internal images in disposable test/snapshot runtimes are excluded from acceptance evidence; if retained they are UNVERIFIED. GDB fatal-critical diagnosis stopped before producing a new screenshot.

## 9. Visual comparison result

**FAIL:** `tools/compare_to_reference.py` returned1. Overall mean error2.45%; visibly different pixels3.93%. Regional failures: top-bar3.20%, sidebar-header3.55%, tree3.32% against≤3%. Landmark failures: logo30px, hero button4px, breadcrumb3px against≤2px. Exact report/JSON/diff/side-by-side are under `reference-comparison/`.

Inspected differences include the historical Relay green-square brand versus current Ophion spiral (current brand treatment explicitly documented in UI architecture), different tree icons/order, added header controls and historical removed content-tabs band. Existing comparison already adjusts the removed band; its other failures remain failures. Glyph-edge masked errors are lower but are not a substitute threshold. Font/render/environment effects are possible contributors, not a proven explanation of every failure.

This is a **pre-implementation** mismatch, not a regression caused by A (A has not started). It is not authorization to restore the old brand, redesign the app or replace references. A paired same-runtime pre/post-A characterization can assess the narrow filter change after authorization; full gate still requires its own explicit comparison. Future intentional-difference handling should list named scenarios/regions and owner-reviewed rationale while preserving original images and unrelated thresholds.

## 10. Runtime warnings and diagnostic limits

The new existing-scenario capture exited0 and emitted12 `Gdk-CRITICAL: gdk_window_move_resize_internal: assertion 'GDK_IS_WINDOW (window)' failed` messages. GDB with fatal criticals reproduced SIGTRAP on the main thread during GTK widget size allocation (`gtk_widget_size_allocate_with_baseline` in the backtrace). The native stack was preserved in `v0-gdk-backtrace.log`; the debugger command itself exited0, which is **not** an application-success claim.

The attempted Python backtrace failed because GDB has no `py-bt` command; that diagnostic exited1 (`v0-gdk-python.log`). No debug dependency was installed. The existing snapshot tool reparents contents of unmapped top-levels into OffscreenWindow, so a harness/lifecycle interaction is plausible. **The exact originating application widget and whether mapped normal operation also reproduces the assertion remain UNVERIFIED.** Do not label it harmless or fix it during V0.

The first V01 test command printed67 passes but the enclosing process returned143. An exact repeat printed67 passes and returned0. Cause of the first termination is unestablished; both logs remain. This is an execution limitation, not a hidden passing run.

## 11. Exact validation commands, versions and outcomes

Versions observed: Python3.13.5, Ruff0.14.2, mypy1.18.2. Ruff/mypy version discovery does not constitute running static checks in V0. No packages installed.

V01, executed twice:

```bash
PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
OPHION_REMOTE_STATS=off GSETTINGS_BACKEND=memory \
python3 tools/run_gtk_tests.py -- python3 -m pytest -q -p no:cacheprovider \
  tests/test_gtkui_density.py tests/test_gtkui_accessibility.py \
  tests/test_gtkui_tile_focus.py tests/test_environments_page.py \
  tests/test_environment_combo.py tests/test_environments_settings_ui.py
```

Logs `v0-tests.log` (67 passed/21.79s, enclosing exit143) and `v0-tests-repeat.log` (67 passed/21.74s, exit0). No failed/skipped tests reported; no claim of overall acceptance from first execution.

V02:

```bash
PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
OPHION_REMOTE_STATS=off GSETTINGS_BACKEND=memory \
python3 tools/run_gtk_tests.py -- python3 -m pytest -q -p no:cacheprovider \
  tests/test_sidebar_collapsed.py tests/test_native_ui.py tests/test_gtkui_tree.py \
  tests/test_smart_groups.py tests/test_dialog_sweep.py
```

`v0-interactions.log`: **52 passed,1 failed,0 skipped;16.95s; exit1**. Failure `tests/test_sidebar_collapsed.py::WindowTests::test_filter_reveals_matches`: `tree.on_filter_text_changed` → `rebuild` → `search_reveal_keys_resolved` → undefined `filter_host_resolved` at `tree.py:634`. This is the known in-scope A defect, characterized in the real window. All native UI and sweep tests in this command passed; not all Environment workflows were covered.

V03 captures (command output redirected to `v0-captures.log`):

```bash
PYTHONDONTWRITEBYTECODE=1 OPHION_REMOTE_STATS=off GSETTINGS_BACKEND=memory \
TMPDIR=/tmp/ophion-pva-20261203-MA2zSW/runtime \
XDG_CACHE_HOME=/tmp/ophion-pva-20261203-MA2zSW/cache \
XDG_STATE_HOME=/tmp/ophion-pva-20261203-MA2zSW/state \
python3 tools/run_gtk_tests.py -- python3 tools/ui_snapshots.py \
  /tmp/ophion-pva-20261203-MA2zSW/existing-scenarios \
  relay-match compact-narrow import-wizard-light import-wizard-dark
```

Exit0,12 screenshot files plus narrow-budget Markdown; all12 inspected. Scenario exceptions can be caught by this script, so image inventory/logs were also checked. No `scenario ... failed` reported. Narrow measured budget: sidebar220px; terminal727×564; chrome156px;13 tree rows fully visible.

V04 comparison:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 tools/compare_to_reference.py \
  /tmp/ophion-pva-20261203-MA2zSW/existing-scenarios/relay-match.png \
  --out /tmp/ophion-pva-20261203-MA2zSW/reference-comparison
```

Exit1; details in §9. Both generated comparison images inspected.

V05 diagnosis uses the same V03 environment and runner, replacing its child command with:

```bash
gdb -batch -ex 'set env G_DEBUG fatal-criticals' -ex run -ex 'bt 14' \
  --args python3 tools/ui_snapshots.py \
  /tmp/ophion-pva-20261203-MA2zSW/gdk-diagnostic relay-match
```

Exit0 debugger, trapped SIGTRAP as above. Repeated with `-ex py-bt` instead of `-ex 'bt 14'`: exit1, unavailable GDB command. No full gate executed because the required V0 prerequisite is not complete and implementation has not started.

## 12. Existing defects versus unverified risks

Confirmed: filter-only actual-window reveal NameError; historical reference comparison mismatch; GDK assertion under existing offscreen capture; prior settings/save/stale-write/alias/reporting defects from reconciliation. No defect fixed in V0.

Observed limitations, not yet classified as product defects: Comfortable1280 tab/status truncation; narrow host/search ellipsis; incomplete actual Environment pages/popup/keyboard capture; uncertain GDK mapped-window relevance; screen-reader/translation/Unicode validation; full scrollback/scroll-position equivalence; initial test process termination. Avoid turning these into an unrelated implementation backlog without approval.

## 13. Package A regression risks and required before/after evidence

- Exact old signatures/module attributes and string patch surfaces must remain. Tests may move registry-aware calls mechanically, not remove assertions.
- Registry-aware filter-only rebuild must reveal ancestors and preserve ordinary filters/favorites/shared rows; today's known failure is the before evidence.
- Ordinary search clearing/hidden-selection rules already have passing characterization and must remain. Test scroll and selection with enough rows to scroll; a static empty viewport is insufficient.
- Capture affected sidebar/error/no-results/focus with a simulated active session; verify tab/terminal identity, grid and scrollback while applying/clearing filters.
- Names/aliases/unknown/empty/quoted AND/invalid input, smart-group conjunction and read-only/shared cases need explicit coverage. Existing smart-group persistence tests are not filter-composition acceptance.
- No parser/sidebar redesign. Use paired same-runtime images and actual interactions; retain pre-existing historical comparison failures and full-gate results separately.

## 14. Validation needed for later packages

Later settings/integrity/lifecycle/CSS packages need failure injection, two-window actual rendering, async pending/Cancel/reversed-delivery, aliases at capacity, raw-value preservation and truthful recovery UX. Native definition import/export needs its own options/Review/Result screenshots and after-commit failures. Grouping/safety need the missing mockup or explicit owner alternative, all consumers/D&D/key collision checks, nonwrapping chips at both minimum widths, and all protocol session cues. None is implemented or authorized by this baseline.

## 15. P/V0/A checkpoint and quality acceptance

Package P complete: five approved governance/product files created, original full contract/spec bodies preserved with provenance/hash verification, full current approval archived separately, all prior reports and interrupted source edits preserved. All meaningful existing test modifications/new permanent regression tests: **none**. Root-cause resolutions for TypeError/NameError: **not yet performed**, because V0 precedes A.

| Quality dimension | Current P/V0/A acceptance | Evidence/remaining criterion |
|---|---|---|
| Functional correctness | BLOCKED | V0 prerequisite incomplete; known filter NameError reproduced. |
| Architectural integrity | UNVERIFIED for A | No implementation modified; existing separate dialog-boundary defect retained. |
| Python code quality | UNVERIFIED for A | Static tools versions checked, no A lint/type run; prior F401/F821 unresolved. |
| Maintainability | PASS for P only | Concise entry point, exact source archives, checkpoint and product/planned distinction. |
| Visual consistency | FAIL comparison / BLOCKED completion | Historical comparison fails; no replacement references. Missing workflow captures. |
| UX consistency | BLOCKED | Actual affected filter/focus validation pending; no user research claimed. |
| Accessibility | UNVERIFIED overall | Named-control/focus test subset passed, actual Environment workflow/AT incomplete. |
| Security | UNVERIFIED for A | Synthetic/no connections; no code change; full security gate not run. |
| Privacy | PASS for this execution scope | Existing synthetic fixtures and isolated profiles; no secrets/user profiles uploaded. |
| Data integrity | UNVERIFIED for feature | No implementation/data migration; prior confirmed defects remain out of A. |
| Backward compatibility | UNVERIFIED for A | No API changes; A signature/patch/golden checks pending. |
| Performance | UNVERIFIED | Existing layout responsiveness tests not a full benchmark; no optimization. |
| Resource management | UNVERIFIED | GDK sizing assertion characterized; owner-lifetime risks not resolved. |
| Concurrency/lifecycle | UNVERIFIED | Runtime identity/focus subset passed; stale/destroyed-owner handling incomplete. |
| Test quality | PASS for preservation only | No edits/skips/weakening; execution failures retained. New A regression tests pending. |
| Dependency governance | PASS for this execution scope | No installs/config/runtime dependency changes. |
| Observability | UNVERIFIED overall | Logs/exit anomalies retained; existing app reporting defects unchanged. |
| Packaging/release | NOT APPLICABLE to P/V0 changes | Documentation/isolated characterization only; no packaging/release claim. A full gate pending. |
| Documentation | PASS for P; V0 explicitly incomplete | Complete archives/approval, honest product guide, manifest and this report. |
| Recoverability | PASS for checkpoint preservation | Branch/HEAD, hashes, evidence root and next approval recorded; no false green checkpoint. |

API/architecture ratchet, Ruff/mypy and complete refactor-gate results for Package A remain **NOT RUN**, not passed. All previous Environment defects remain; no overall feature acceptance is claimed.

## 16. Remaining authorization and readiness boundary

Requested approval (pending): add only **`/tmp/ophion-pva-20261203-MA2zSW/characterize-environments.py`**, a temporary driver importing existing `WindowSandbox`, GTK event/pump and snapshot helpers, with no repository test/tool/code edits. It would exercise actual application controller entry points for Settings Environments and Host Tags & Notes, capture the four theme/density combinations, show focus/invalid/no-results/filter/sidebar states at normal/narrow/wide sizes including220/300px minima, and record session/selection/scroll identity before/after. Every profile is temporary, spawning/network methods remain disabled, and all screenshots/logs stay under this artifact root. No monkeypatch may hide the current filter failure.

This is the smallest proposed additional infrastructure; V0 §13 explicitly requires approval before adding it. Existing tests establish some behaviour but existing snapshot scenarios do not capture these actual flows. Approval was requested asynchronously; elapsed time is not approval. The driver has **not** been created or run.

Once approved: close the target evidence gaps, inspect every new image, update this report/checkpoint and issue V0 readiness. Proceed to the already authorized Package A only if remaining limitations permit meaningful filter/sidebar validation. Otherwise report exact blockers; do not widen scope, fix GDK/reference mismatches or invent a green baseline.

**V0 BASELINE BLOCKED**

## 17. Authorized mapped-window completion — 2026-12-04

This checkpoint supersedes the pending-authorization status in §16. The owner explicitly authorized the temporary workflow driver and durable evidence preservation, with implementation still forbidden during V0. The original checkpoint remains above as history. **All application/test/tool/reference files remained unchanged throughout V0.** Both interrupted source-file hashes still match the final reconciliation report.

### Evidence and reproducible execution

Durable artifact root, outside Git: **`/home/farid/Documents/ophion-evidence/2026-12-03-pva`**. `prior-evidence/` preserves the previous 41 evidence files; `prior-evidence-inventory.json` records verified copy hashes. It includes the original failed Relay comparison and GDK diagnostic logs. `before-*.md` preserves documentation before this continuation. The directory date identifies the original package, not the date of every run.

Authorized driver: `/tmp/ophion-pva-20261203-MA2zSW/characterize-environments.py`; durable copy `characterize-environments.py`. Earlier driver revisions and unsuccessful pilot outputs are preserved separately. Final captures use mapped GDK surfaces, with root-window capture for popups. WindowSandbox supplies a disposable SQLite inventory of100 synthetic hosts, isolated settings and fake terminal sessions; spawning is mocked. Real Gtk.Dialog.run event loops remain active, with timed actions on actual application dialogs/controllers. Search/filter changes go through real widget signals. No resolver patch bypasses the defect.

Exact command template, executed from `/home/farid/Documents/ssh`:

```bash
PYTHONDONTWRITEBYTECODE=1 OPHION_REMOTE_STATS=off GSETTINGS_BACKEND=memory \
python3 tools/run_gtk_tests.py -- python3 \
/tmp/ophion-pva-20261203-MA2zSW/characterize-environments.py \
--out /home/farid/Documents/ophion-evidence/2026-12-03-pva/OUTPUT \
--theme THEME --density DENSITY
```

| OUTPUT | THEME | DENSITY | Extra argument | Exit | Images |
|---|---|---|---|---|---|
| `pre-a-light-compact` | light | compact | none |0|15|
| `pre-a-dark-compact` | dark | compact | none |0|15|
| `pre-a-light-comfortable` | light | comfortable | none |0|15|
| `pre-a-dark-comfortable` | dark | comfortable | none |0|15|
| `pre-a-keyboard-light` | light | compact | `--supplement` |0|3|
| `pre-a-keyboard-dark` | dark | comfortable | `--supplement` |0|3|

Each OUTPUT has `results.json`, `screenshots.json` and an adjacent `OUTPUT.log`. **Exit0 indicates driver completion, not passing application behaviour**: four main runs recorded the application NameError. All66 final images were individually opened and inspected. `pre-a-inspected-screenshots.json` contains exact paths, dimensions, hashes and inspection status. Earlier `v0-*` exploratory captures are retained but excluded from final acceptance evidence; images not individually inspected remain UNVERIFIED. Pilot failure1 was the driver's obsolete VTE get_text call; a supplemental pilot failure1 was a driver logging argument collision. Both were corrected only in the temporary driver. Initial captures used client dimensions that clipped the mapped surface; final captures use actual surface dimensions.

Runtime: Python3.13.5, GTK3.24.49, existing private Xvfb1920×1200/96dpi, memory GSettings, NO_AT_BRIDGE=1. Requested client sizes1280×850,960×720,1680×980; actual mapped outer dimensions are in the manifest (GTK minimum requests/decorations can enlarge them). Sidebar minima measured **220 compact /300 comfortable**. Comfortable sessions initially retain the previous compact sidebar width283 after runtime density switching; minima captures explicitly set300. This is characterized, not claimed to enforce the comfortable minimum automatically.

### Updated coverage and behavioural assertions

| Workflow/state | Evidence | Result and limitation |
|---|---|---|
| Actual Settings Environments | four `settings-environments.png` | PASS characterization after manual page navigation; list, counts, Protected text, actions and Safety visible. Lower Safety items require page scrolling. |
| Direct Environments navigation / Manage | `direct-settings-navigation`, `manage-page` records | **FAIL**: navigation highlights Environments but stack remains Appearance. Choosing Appearance then Environments after mapping recovers. No application fix applied. |
| Create/edit Unicode Environment; Apply | `page-working-copy`, `registry-after-apply` | PASS: real Add/Edit dialogs create and rename `بازیابی Lab Edited`; registry changes only on Apply. Does not certify stale-write/alias-capacity/save-failure paths. |
| Duplicate validation | `environment-invalid.png`, `duplicate-validation` | PASS: duplicate Production gives inline error and insensitive Add; valid Unicode enables it. Textual error complements colour. |
| Empty Settings; Cancel | `settings-empty-cancel.png`, `cancel-preserves-registry` | PASS: empty working copy shows Add defaults; Cancel retains prior registry. |
| Host Tags & Notes; assignment | listed/unlisted images, `host-persisted-environment` | PASS: original alias prod shown as Production; selecting Staging persists Staging through edit controller. Empty getter returns empty; this run did not persist None. |
| Popup/unlisted recovery | `environment-popup.png`, supplemental `unlisted-popup-recovery.png` | PASS: names and dots; long unlisted value ellipsized when closed but full text and '(not in list)' readable in popup. No combo tooltip. Unicode content exercised; translated application locale not exercised. |
| Bulk assignment / folder operations | bulk/folder images, `bulk-persisted`, supplemental `folder-persisted` | PASS tested paths: two hosts set Production, folder Cancel writes0, folder Apply writes1 Development. Partial failures and permission-restricted mapped workflows remain UNVERIFIED; earlier backend/guard tests are separate evidence. |
| Host Cancel | supplemental `host-cancel-preserves` | PASS: selecting another Environment then Cancel preserves unlisted persisted text. |
| Ordinary search/no results | `search.png`, `no-results.png`, state records | PASS matching-host search and empty-state feedback; search that excludes selection loses selection on clearing (**FAIL preservation requirement**, pre-existing). |
| Environment filter | `environment.png`, four NameError traces | **FAIL**: filter chip changes, but rebuild fails in search_reveal_keys_resolved; stale rows remain visible. This is the precise Package A recovery target. |
| Incomplete filter feedback | `filter-error.png` | PASS: environment: produces explicit invalid-term text in Advanced filter; clear recovers. |
| Selection/expansion/scroll | before/after dictionaries | Selection and user expansion survive ordinary rebuild and matching search. Scroll shifts on plain rebuild: compact1235→1590; comfortable1886→2173. Matching search clears back to1590/2173. No-results clearing loses selected host and resets scroll near top. **No blanket preservation PASS.** |
| Keyboard/focus | supplemental results and keyboard-search-focus images | PASS subset: focus-search application action focuses entry; actual GDK key events type 's', Escape clears it, Tab moves to Advanced filter MenuButton with accessible name. Host Environment mnemonic reaches combo's internal toggle; Gtk child-focus traversal executes. Physical Ctrl+K accelerator dispatch, every dialog tab-order/Escape path and complete focus restoration remain UNVERIFIED. |
| Sessions/runtime resize/theme/density | state dictionaries, main/narrow/wide images | PASS subset: same simulated session/terminal identities and full fed-text SHA remain; filter/search do not change grid. Resizing/density intentionally change grid. Supplemental second-tab switching restores original current tab. No SSH process or remote session used. |

### Visual and UX inspection

All four matrices show the same component structure with Relay light/dark surfaces and density spacing. Named environments use readable text in addition to colour; protected list rows say Protected. Duplicate-name prevention and Apply/Cancel semantics provide clear feedback and user control. The actual Environments page is discoverable in Settings, but direct navigation inconsistency increases effort and violates expectations. Closed unlisted labels truncate in both densities; opening the popup recovers the full text. Minimum-width main windows retain search/filter controls; comfortable status text truncates severely. Wide mapped screenshots show workspace-title overlap after resizing and thin edge repaint artifacts; these are **observed unclassified rendering differences**, not proven regressions or proven environment-only faults. No threshold, mask, reference or historical logo was changed.

This is expert heuristic characterization, not representative-user usability testing. No blanket UX acceptance: direct navigation, stale filter rows and scroll/selection outcomes fail expectations; other workflows have measured successful subsets. Complete accessibility, translated-locale layouts, hover recovery across all controls, pending-count loading, partial-write errors, read-only mapped interactions, all import/export flows and new-host creation remain partial/unverified. Existing component inventory and earlier tests/captures remain applicable; no new component was introduced.

### GDK and accessibility diagnostic boundary

Mapped final runs produced **no `Gdk-CRITICAL` move_resize assertion**, while the preserved offscreen harness did. This establishes a reproduction difference only; the exact GTK/widget root cause remains UNVERIFIED. Programmatic popup opening emits `Gtk-WARNING: no trigger event for menu popup`; warnings remain in logs. The failed pilot's VTE assertion came from its unsupported getter and did not recur with get_text_range_format. No diagnostic was suppressed.

Search focus outlines are visible in inspected light/dark images. Environment combo reports accessible name Environment and role COMBO_BOX; Advanced filter reports its accessible name. These local ATK observations are not screen-reader interoperability. The accessibility bridge remains disabled: final-product acceptance still requires assistive-technology testing, complete keyboard/focus coverage and contrast validation beyond these captures.

### Preservation, comparison and readiness

Historical approved references, current characterization and owner-approved future baselines remain separate. The original Relay comparison is still **FAIL** at unchanged3% regional/2px landmark thresholds. Documented brand evolution is intentional; remaining mismatches are unclassified. No new capture has been promoted to an approved reference. Complete refactor snapshots remain mandatory for A.

The evidence is sufficient to detect whether A restores actual filter rebuild/reveal, preserves ordinary search and avoids new session/sidebar regressions. Known navigation, repaint, scroll/selection, accessibility and historical-comparison limitations are recorded; none prevents executing this narrowly scoped comparison. They are **not waived as Package A acceptance requirements**: mandatory failures still prevent unconditional A acceptance, and out-of-scope fixes require separate approval.

Pre-A source copies and SHA evidence are in the durable bundle. Next authorized action is only Package A's resolver wiring, approved feature-test migration and focused regressions, followed by all mandatory checks. No redesign or unrelated defect correction is authorized.

**V0 BASELINE READY WITH LIMITATIONS**

## 18. Package A validation supplement — stopped at mandatory gate conflict

The narrow resolver import and approved test migration were completed after the §17 readiness checkpoint. Seven post-A light/compact mapped images at `/home/farid/Documents/ophion-evidence/2026-12-03-pva/post-a-light-compact/` were individually inspected. Environment filtering now displays the two matching hosts with correct ancestor/count rows; no NameError occurs. Ordinary search/error/no-results controls remain visually consistent; simulated terminal identity, grid and scrollback are preserved through filtering. Existing scroll and excluded-selection limitations remain. The process result files are complete but its enclosing exit code was not recovered after the tool session expired.

The full refactor snapshot gate passed118 images at its unchanged1% threshold. Those automated baseline/current image sets are preserved but not individually inspected; this does not certify the new Environment workflow matrix. The historical Relay comparison remains failed and unchanged.

The full gate failed its documentation terminology check because the owner-required exact original specification contains wording prohibited by that existing guard. Exact test/source evidence, commands, recommendation and twenty-dimension matrix are in the [completion report](/home/farid/Documents/ophion-evidence/2026-12-03-pva/package-a-report.md). No source archive or test was weakened. Further post-A mapped combinations were not executed after this out-of-scope blocker was identified. Full UI/UX and Package A acceptance remain withheld; V0 characterization readiness is unchanged.

**V0 BASELINE READY WITH LIMITATIONS**


## 19. Package P/A reconciliation — complete mapped matrix, acceptance still blocked

Owner authorization: narrowly reconcile the immutable original specification with the existing terminology guard, finish mapped Package A validation, classify existing UX defects and update evidence. No further production changes, unrelated repairs, reference updates or commits are authorized. The exact original specification/master contract and all three Phase0 reports remain unchanged.

Current durable evidence: `/home/farid/Documents/ophion-evidence/2026-12-03-pva/reconciliation-20261204/`. The previous blocked report is preserved as `before-package-a-report.md`. The [updated execution report](/home/farid/Documents/ophion-evidence/2026-12-03-pva/package-a-report.md) contains exact commands, hashes, complete quality matrix, proposed file scopes and remaining owner decisions.

### Mapped execution and inspection

| Theme / density | Process exit | Inspected screenshots | Measured minimum sidebar | Additional interaction assertions |
|---|---|---|---|---|
| Light / Compact |0|9/9|220px|13 PASS|
| Dark / Compact |0|9/9|220px|13 PASS|
| Light / Comfortable |0|9/9|300px|13 PASS|
| Dark / Comfortable |0|9/9|300px|13 PASS|

Exact executed driver `characterize-environments-v1.py`, SHA-256 `bf03d5f2412f37220560098b5ec67cedf0a49ad120855c000f71acacc1d1df72`, is preserved beside the logs. Every run records argv, environment, driver hash and exit. All36 screenshots were individually inspected. `mapped-inspected-screenshots.json` is the inspection manifest; generated manifests remain unchanged. No screenshot is promoted to an approved reference.

Seven original scenarios retain the pre-A sequence: main session, ordinary search, Environment filter, no results, invalid filter, narrow minimum sidebar and wide session. Two supplements exercise quoted Unicode/spaced Environment names and smart-group/search composition. Normal/narrow/wide requested1280×850/960×720/1680×980; actual capture sizes are in manifests. Initial Comfortable pane remains283px before the explicit300px minimum scenario; automatic minimum enforcement on every runtime density change is not claimed.

Actual entry/controller interactions verify canonical/alias resolution, ordinary and combined search, smart groups, invalid/no-results feedback, visible surviving selection, temporary ancestor reveal and expansion restoration. Search focus remains owned through composition. Active-tab, tab and VTE object identities, terminal grid and bounded synthetic text hash are preserved during filtering in all four combinations. Text evidence covers120 fed lines plus marker through VTE rows0..10000; no real SSH process, alternate-screen, complete terminal-state or endurance claim. Resize/density changes legitimately change the grid. No application exceptions were recorded in the four completed runs.

### Before/after comparison and UX classification

28 original pairs compared under equivalent private-X conditions, without masks or a new threshold. Main/search/filter-error images are pixel-identical across all4 combinations; no-results identical except dark/compact0.0106% transient cursor difference. Environment screenshots differ3.09–4.04% because the prior broken rebuild left stale sample rows and A now displays the two matching hosts with correct ancestors/counts. Minimum/wide differences0.0527–0.1242% include transient scrollbar visibility; each was inspected, not silently approved using a new tolerance. Eight supplemental images have no equivalent pre-A capture; direct before/after comparison for those is UNVERIFIED. Exact paths/hashes/fractions and states: `mapped-image-comparisons.json` and `mapped-behaviour-comparisons.json`.

| Finding | Pre-A evidence | Post-A evidence | Contract / disposition |
|---|---|---|---|
| Scroll shift on unchanged rebuild | Compact1235→1590; Comfortable1886→2173; selected sample-050 survives | Exact same values in all4; matching search clears to shifted value | **FAIL, mandatory A blocker.** Owner A §3 and final reconciliation §6.2 require scroll preservation; master §18 includes scroll position. Existing defect, not worsened in this scenario. |
| Excluded-selection restoration | Ordinary no-results search clears selection; clear leaves empty selection/scroll10 compact or1 comfortable | Working Environment filter excludes sample-050; clear leaves empty selection/scroll0 | **BLOCKED contract reconciliation.** Hidden selection must not remain selected; architecture says never expand a user-closed group. Literal A preservation requirement is unmet. New working Environment filtering exposes the existing lack of remembered selection; it is not equivalent to the pre-A stale-row behaviour. Owner-approved restoration policy required. |
| Direct Settings / Manage | All4 show Appearance instead of requested Environments | All4 still show Appearance; manual page reselection works | **FAIL existing v3 §5 workflow**, not introduced/worsened by A; specific repair is outside current narrow scope. Stage3/4 acceptance, related to F verification/E1 attachment; not E3's folder-dialog relocation. |

Source mechanisms: `TreeController.rebuild` snapshots only current selection, `restore_selection` calls `select_path` which calls `set_cursor`/`scroll_to_cell`, and `SessionTreeView.populate` detaches/replaces the model. Direct navigation calls `show_page` after attaching an initially invisible Environment page to an already-shown PreferencesDialog. Exact locations, evidence, proposed minimal corrections/tests and file scopes are in execution report §8. No scrolling, selection, Settings, GTK lifecycle or visual fix was made.

Existing Comfortable workspace-label overlap after wide resize, edge repaint residue, status truncation and filter-chip ellipsis remain visible. These are not newly accepted design choices. Full accessibility, screen-reader interoperability, translated-locale testing and all-keyboard navigation remain UNVERIFIED; bridge disabled. This is expert heuristic review and synthetic interaction testing, not representative-user research.

### Gate and diagnostics

Archive-specific fail-closed exception independently passes13 tests, including8 new guard regressions. Original source-body hashes and368 protected source/tool/archive/report files unchanged. Exact pre-A test selection now68 passed; A selection55 passed; API/metrics/patch/shim/boundaries and configured Ruff/mypy pass independently.

Current full gate invocation ended before completion: enclosing command exit143, two failure markers in partial suite output, no final gate/pytest counts. Collection-order inference identifies two dialog-sweep candidates; a single diagnostic of those nodes passed2 tests, but does not recover the missing suite tracebacks or certify the gate. Sender/cause of termination and full-suite failures remain UNVERIFIED. No permanent test/tool change or repeated retry until green. The updated report preserves exact candidates and limitations.

Historical Relay comparison remains **FAIL**, thresholds unchanged. The prior118-image live refactor comparison **PASS** remains preserved historical evidence; the current interrupted gate did not reach snapshots. All36 mapped images were inspected separately. No mapped GDK move_resize assertion occurred; the original offscreen assertion/root cause remains UNVERIFIED, not explained by its absence here. Existing popup warnings retained.

**V0 BASELINE READY WITH LIMITATIONS. Package A remains BLOCKED** on mandatory scroll/selection acceptance and incomplete full-gate evidence. No all-criteria-green checkpoint. Request owner approval for a narrow preservation correction and selection policy, plus focused interrupted-gate investigation/completion. Direct Manage and historical visual/assistive-technology acceptance require explicit disposition; no implicit waiver or later-package implementation.

## 20. Final Package A UX recovery — 2026-12-05

This section supersedes the scroll/selection blockers in §19; it does not approve historical references or other Environment workflows. The owner explicitly authorized a correction only in `controllers/tree.py` and focused tests. The current comparison bundle is `/home/farid/Documents/ophion-evidence/2026-12-03-pva/ux-recovery-20261204/`. Prior reports, images and failures remain unchanged. `before-package-a-report.md` preserves the preceding blocked report.

### Method and final evidence selection

The final four runs are `accepted-light-compact`, `accepted-dark-compact`, `accepted-light-comfortable`, `accepted-dark-comfortable`. The directory prefix identifies selected acceptance **evidence**, not owner acceptance of the product or reference images. Each command has a separate JSON record containing argv, isolated runtime environment, source hashes, PID, start/end and exit. The exact temporary `characterize-environments-ux.py` and `run-recovery-check.py` are copied into the durable bundle. These runs use unchanged private-X infrastructure1920×1200/96dpi and synthetic100-host profiles; terminal spawn methods are mocked. The latency connector is explicitly injected with a synthetic offline error because Settings Apply can re-enable the sandbox's initially disabled probe. Earlier statements that WindowSandbox alone guarantees sockets remain disabled throughout Settings Apply were too broad; preceding runs remain diagnostic evidence, not proof of that guarantee. No real inventory or production session was used.

All48 final screenshots were directly inspected at full image level. `mapped-screenshot-inspections.json` records paths, dimensions, hashes and observations; original per-run manifests remain intact. Earlier exploratory captures are preserved, with inspection status distinguished in the aggregate artifact inventory. `mapped-behaviour-comparisons.json` records pre-A, post-filter-recovery and current states. New characterization screenshots are not approved references. Mapped driver event-pump timing is inherited from the approved characterization infrastructure; permanent new tests instead use bounded deterministic frame completion without sleep-based assertions.

| Theme / density | Process | Inspected images | Mapped assertions | Explicit minimum |
|---|---|---|---|---|
| Light / Compact | PASS, exit0 |12/12|27 PASS,0 FAIL|220px|
| Dark / Compact | PASS, exit0 |12/12|27 PASS,0 FAIL|220px|
| Light / Comfortable | PASS, exit0 |12/12|27 PASS,0 FAIL|300px|
| Dark / Comfortable | PASS, exit0 |12/12|27 PASS,0 FAIL|300px|

Each run covers normal1280×850, narrow960×720 and wide1680×980 requested geometry. Actual captures include GTK minimum sizing/decorations and are recorded in manifests. Scenarios: main session, ordinary search, Environment filter, no results, invalid filter popup, minimum sidebar, wide session, quoted Unicode filter, smart-group composition, filter-cleared restoration, newer selection and explicit scrolling. Existing actual Settings/host/bulk actions are traversed by the reused driver; their known defects are not bypassed or declared fixed.

### Behavioural acceptance and boundaries

| Requirement | Before recovery | Current evidence/status |
|---|---|---|
| Ordinary unchanged rebuild | Compact1235→1590; Comfortable1886→2173 | **PASS:**1235→1235 and1886→1886 in both themes, same selected identity. New test also covers no selection. |
| Exclusion and clear | Excluded host removed but selection/history lost; viewport returned near top | **PASS:** no actionable hidden selection; clearing all constraints restores sample-050 and original viewport. |
| Constraint composition | No retained identity across excluded results | **PASS:** ordinary search + Environment terms and existing smart-group query; clearing only one constraint keeps exclusion. No parser or smart-group navigation redesign. |
| User intent | Restoration could move viewport | **PASS:** explicit newer selection/deselection supersedes history; new selected identity survives a later exclusion; explicit400px scroll retained. |
| Expansion and obsolete identity | Existing visible-only selection semantics | **PASS:** no automatic expansion of closed ancestors; deleted/renamed/moved old path identities not restored. Existing `(parent, child, alias)` semantics retained, no persistent identity scheme added. |
| Pending layout/lifecycle | GTK could override synchronous scroll correction | **PASS:** one replaceable after-allocation target; one cancellable frame capture only if user scrolling arrives before layout. Rapid rebuild, new navigation, destruction and failure-unwinding tests pass. |
| Session and terminal | Baseline simulated active VTE | **PASS scoped:** session/tab/terminal identities,109×40 compact or104×27 comfortable grid unchanged by filters; bounded synthetic text hash unchanged. Regression asserts marker and last line are present, so equality is not vacuous. Actual resize changes geometry as expected. No real SSH/endurance claim. |
| Keyboard/focus | Existing search focus and Escape interaction | **PASS scoped:** search focus retained; real mapped Escape dispatch supersedes retained identity. Visible field focus and error text inspected. Full keyboard/assistive-technology acceptance remains UNVERIFIED. |
| Both inventory backends | Backend-specific inventory mechanics | **PASS scoped:** actual store and legacy rebuild tests; the correction only reads existing tree identity and changes transient view state. |

A selected row being valid and visible under expansion does not require it to be inside the viewport. The correction deliberately preserves the logical viewport instead of scrolling to a selected row. In Comfortable `filter-cleared` and `new-selection`, the selected host can be below the captured viewport; recorded current selection and unchanged adjustment establish the intended result. Explicit navigation still reveals and scrolls to its target.

All constraints are the existing ordinary search plus parsed filter terms. A saved smart group supplies the existing filter field, not a new independent state machine. Invalid parser input retains the existing error/unfiltered behaviour. History is controller-local, never serialized and never read by Connect/Edit/Delete/Bulk/Run Command targeting. Explicit deselection from Escape or blank-space click invalidates history even when the visible selection is already empty.

### Visual, UX and accessibility findings

The corrected result/clear workflow preserves existing information hierarchy, error feedback and user control; no new control, CSS or design token is introduced. This is expert review and synthetic interaction validation, not representative-user usability testing. Filtering no longer loses the user's place or resurrects an explicitly superseded selection.

No new visual style regression was identified in the inspected affected workflows. Existing Comfortable wide workspace-label overlap, resize edge repaint residue, truncated status text, long filter-chip ellipsis and Comfortable initial283px sidebar remain visible. The explicit minimum captures use300px; automatic minimum enforcement during every density transition is not certified. These limitations are **not PASS**. The accessibility bridge remains disabled; screen-reader interoperability, translated-locale validation and complete keyboard acceptance remain UNVERIFIED for final-product acceptance.

No GDK critical occurred in the four final mapped logs. Each retains the existing programmatic-popup warning (`no trigger event for menu popup`). Absence of the offscreen GDK assertion in mapped operation does not establish its root cause; no GTK lifecycle or permanent screenshot infrastructure was changed.

### Historical reference and separate defect ownership

`historical-relay-owner-review/` contains the unchanged historical reference, corresponding preserved V0 rendering, original difference/side-by-side, regional/landmark measurements, hashes and a concise disposition table. Existing3% region/2px landmark thresholds remain unchanged. Top bar3.20%, sidebar header3.55%, tree3.32%; logo30px, hero button4px and breadcrumb3px remain failing measurements. Branding and removed tab-band evolution have documented history; remaining typography/icon/order/geometry differences are unclassified. No new reference, mask or threshold is authorized. The historical visual disposition remains an owner decision independent of the live refactor comparison.

**UX-N1 — Environment Navigation Recovery:** direct Settings/Manage still selects Appearance until manual page reselection. This remains an unmet v3 §4/§5 requirement, outside A's current correction. Proposed initial scope: `controllers/environment_settings.py`, `tests/test_environments_settings_ui.py`, R4/state/evidence. Make the attached page visible before selecting it at its existing ownership boundary. Require mapped direct-open/Manage tests, Apply/Cancel, combo selection, parent-dialog focus and both themes/densities. Any additional controller/dialog file requires approval. No implementation authorized here.

**Separate long-path dialog defect:** focused diagnostics show the unchanged Known Hosts status label is unwrapped/unellipsized; a long evidence-root temporary path makes the dialog840px versus its760px standard. Same preceding24-test selection fails2 width tests with the long runtime path and passes24 with normal short temporary paths. Evidence: `dialog-context.log`, `dialog-path.log`, `dialog-context-short-runtime.log`. No dialog/fixture/assertion/gate change was made. Runtime scratch now uses a short isolated `/tmp` path while evidence is durably copied. A proposed separate correction would require approval for `dialogs/known_hosts.py` and a targeted long-path width regression; it is not folded into A.

The controlled full gate is recorded separately by the durable supervisor. Its final outcome and exact remaining acceptance boundary are in the latest development-state checkpoint and external Package A report. No overall Environment or product acceptance follows from this characterization.

## 21. Final after-paint correction characterization — 2026-12-05

This checkpoint supersedes §20 for the final implementation while preserving its measurements. An allocation-only correction passed an initial complete gate but subsequently failed the targeted excluded-selection scroll check by60px (1295 instead of1235). Bounded diagnostics did not establish the exact natural GTK trigger. A deterministic adjustment between allocation and paint reproduces the failure against the saved earlier implementation. The correction now consumes one replaceable target after paint; new navigation, rebuild and owner destruction cancel it. No baseline, dialog, parser, theme, permanent runner or gate was changed.

Evidence directory: `/home/farid/Documents/ophion-evidence/2026-12-03-pva/ux-recovery-20261204`. Latest exact runs are `paint-light-compact`, `paint-dark-compact`, `paint-light-comfortable`, `paint-dark-comfortable`; each has12 screenshots, `results.json`, `screenshots.json`, an external command record/log and the preserved exact driver. All48 screenshots were individually inspected at full-image size. `current-mapped-screenshot-inspections.json` records their hashes and observations; `current-mapped-behaviour-comparisons.json` records pre-A, predicate-recovered and current state. Characterization only, never automatically approved references.

| Combination | Process exit | Interaction assertions | Inspected images | Sidebar minimum | Unchanged rebuild scroll | Same-size filtering grid |
|---|---:|---|---:|---:|---|---|
| Light / Compact | 0 |28 PASS,0 FAIL |12 |220px |1235→1235 |109×40 unchanged |
| Dark / Compact | 0 |28 PASS,0 FAIL |12 |220px |1235→1235 |109×40 unchanged |
| Light / Comfortable | 0 |28 PASS,0 FAIL |12 |300px |1886→1886 |104×27 unchanged |
| Dark / Comfortable | 0 |28 PASS,0 FAIL |12 |300px |1886→1886 |104×27 unchanged |

The requested normal/narrow/wide client geometries remain1280×850,960×720,1680×980. Actual captured decorated dimensions are recorded in manifests (compact1290×903/970×773/1690×1033; comfortable1290×935/970×805/1690×1065). The comfortable initial sidebar remains283px before explicitly selecting300px; this existing limitation is not a claimed minimum-width PASS at startup.

Inspected scenarios in every combination: main active session; ordinary search; Environment aliases; no-results; invalid filter/popover; minimum sidebar; wide window; quoted Unicode/spaced filter; smart-group/search composition; clearing an excluded selection; newer explicit selection; explicit scrolling. State assertions additionally cover canonical names, closed ancestors, no hidden action target, partial constraint clearing, repeated filters, focus/Escape behaviour, and settled callback ownership. All112 scoped assertions PASS. Search focus is retained; hidden history never supplies action targets. Normal clearing restores the original host and viewport; explicit selection/deselection supersedes history; user scrolling preserves400px. Expansion-visible selection may remain outside the retained viewport by the approved non-navigation policy.

Active session and terminal object identities stay equal.120 synthetic lines plus a marker remain present and have the same bounded text digest; same-size filter operations preserve grid size. This is simulated VTE evidence, not real SSH/endurance or unbounded scrollback acceptance. Actual window resizing intentionally changes the grid. Source and tests remain frozen during the final complete-gate run.

Descriptive comparison uses the unchanged existing difference function:28 pre-A pairs,36 post-predicate-recovery pairs and48 earlier-UX-correction pairs, all with matching geometry. No new tolerance or mask was applied. All four main-session images are byte-equivalent at the comparison level. Intended filtering and restored scroll positions explain the changed tree regions relative to earlier states. Against the earlier UX revision, filter-error, minimum-width, wide, quoted and smart-composed images are identical by that comparison; the remaining Environment differences (up to0.885% differing bytes) show the existing transient update-toast at different animation positions, confirmed by direct inspection. Minor search/no-results differences are dynamic toast/cursor timing. These are descriptive observations, not a substitute for the mandatory live refactor comparison. Full details: `current-mapped-image-comparisons-complete.json` and `complete-image-comparison.log`.

No mapped GDK critical/assertion was emitted in these four runs. Each retains one GTK warning, “no trigger event for menu popup”, from programmatic context-menu invocation. No warning suppression. Absence of mapped assertions does not establish the offscreen GDK root cause. Screen-reader/AT bridge, full keyboard coverage and translated-locale acceptance remain UNVERIFIED. Visible selected-row, focus/error indicators and relevant keyboard behaviour were inspected/tested; no representative-user research was performed.

Known visual defects remain: comfortable wide workspace-label overlap, left-edge resize repaint residue, narrow status/caption clipping, long chip ellipsis and comfortable initial sidebar width. Direct Manage navigation remains UX-N1, not implemented here. The current driver explicitly supplies an offline latency connector after Settings Apply; earlier runs did not prove this boundary stayed disabled. No real profiles or production sessions were used.

Historical Relay disposition remains BLOCKED pending owner review. The review package at `historical-relay-owner-review/` preserves the exact reference/current images, original difference visualization, regional/landmark failures and proposed dispositions. No thresholds, masks or references changed. This remains separate from current product characterization and the live snapshot gate. The final full-gate result and twenty-dimension acceptance matrix are recorded in the final external report and development checkpoint when complete; this subsection alone does not grant Package A acceptance.

Final complete gate for this exact correction: exit0,2005 passed1 skipped,118 live snapshot pairs PASS, security93 PASS, cross-version and smoke PASS. Exact command: `bash tools/refactor_gate.sh --snapshots`; UTC2026-12-05T05:59:15 to06:10:54. Full logs at `full-gate-final-steps/`, final process record `full-gate-final-command.json`. Historical Relay disposition remains BLOCKED. Full accessibility, phase-end performance and packaged-release acceptance are not inferred. The previously interrupted and superseded gate evidence remains preserved.

## 22. Owner disposition and scoped Package A acceptance — 2026-12-05

The owner reviewed the portable bundle and independently verified archive integrity and byte identity of the equivalent pre-A/current images. **PACKAGE A ACCEPTED — SCOPED OWNER ACCEPTANCE.** This resolves the pending Package A visual-disposition decision; it does not transform the historical numerical comparison into a pass or establish full product acceptance. Existing §21 technical results remain unchanged and were not rerun for this record.

The historical Relay comparison remains **FAIL with documented owner disposition**. Preserve 3% regional/2px landmark thresholds, original reference, masks, comparator, original decision register and every before/after capture. Top-bar3.20%, sidebar-header3.55%, tree3.32%, logo30px, hero4px and breadcrumb3px results remain recorded. No blanket waiver, reference promotion or environment-cause assumption. The equivalent light/comfortable1852×934 images share SHA-256 `de871e418a9a7aed520f898b224bc8731f0fbf9ea6a2d683c644f7f8bca9d359`; no visual A change is established in that specific scene only.

### Specific owner decisions (separate from original evidence)

| Decision | Owner disposition and exact boundary |
|---|---|
| D1 — ACCEPT | Accept Ophion branding evolution, transparent logo treatment and existing sidebar toggle. Do not restore historical Relay branding or its logo tile. |
| D2 — DEFER FOR BOUNDED DIAGNOSIS | Retain the top bar. Typography, contrast, status treatment, icon sizing and control spacing remain unresolved for a focused active-design-system review. They are not approved intentional changes or proven rendering-environment artifacts. |
| D3 — DEFER FOR BOUNDED DIAGNOSIS | Retain the sidebar header. Investigate historical caption weight and primary-button elevation against active typography/elevation contracts. No isolated button-specific shadows or hardcoded styling. D7 does not waive this item. |
| D4 — ACCEPT | Accept documented Phase 9/9b server/nested-group icons, neutral theme-aware colours and host status overlays. Connection and read-only states must remain accessible and distinguishable. Ordering and typography are not approved by this decision. |
| D5 — DEFER FOR BOUNDED DIAGNOSIS | Retain inventory ordering. Establish authoritative sorting, custom-order and backend contracts before any change; preserve supported user-controlled ordering. Do not reorder to reproduce a mockup. |
| D6 — ACCEPT | Accept documented Phase 6 content-tab removal, ready-state relocation and current Host Details access; preserve the terminal-oriented layout. Details, Activity, active sessions, navigation and accessibility retain separate behavioural acceptance requirements. |
| D7 — ACCEPT SPECIFIC GEOMETRY | Accept the current 204px hero-button width versus historical 196px and corresponding 4px horizontal landmark residual in this scene: the button remains centred and prominent. Primary-button elevation remains D3. |
| D8 — DEFER FOR BOUNDED DIAGNOSIS | Retain the breadcrumb. Its unresolved 3px vertical text-position difference requires typography/component-alignment review, not arbitrary pixel offsets or negative margins. |
| D9 — ACCEPT | Accept documented Favorites affordance and current host-header star placement. Accessibility, focus, tooltip and interaction requirements remain. |
| D10 — ACCEPT SPECIFIC SHORTCUT | Accept documented Ctrl+K notation for the Linux GTK application; do not restore Command-K. Unclassified glyph/font residuals remain subject to the active design-system contract. |
| D11 — ACCEPT BOUNDED RESIDUALS | Accept minor residuals within existing numeric thresholds in the reviewed scene only. No blanket typography, contrast, elevation or accessibility approval throughout the application. |

### Deferred bounded investigations

Evidence below refers to the unchanged original `ophion-package-a-relay-owner-review/DECISIONS.md` and `historical/relay-report.md` under the durable UX recovery directory. Ownership labels are proposals, not authorized packages or new product requirements. All four remain unresolved and need explicit disposition before final product acceptance.

| Item / proposed ownership (not authorized) | Preserved evidence and classification | Applicable contract / bounded investigation | Required acceptance evidence |
|---|---|---|---|
| D2 / proposed visual review VR-D2 | Original register D2; top-bar mean 3.20% against 3%; divider/bottom-border offsets 1px. Predates A; residuals beyond D1 remain UNCLASSIFIED, not a proven environment artifact. | `docs/ui-design-system.md`: palette, Density/type scale, semantic status and component styles; `docs/ui-architecture.md`: theme/density ownership. Inspect actual token/font/style resolution for top-bar typography, contrast, status, icons and spacing only; separate accepted branding. | Equivalent rendered scene plus component measurements, contrast results and computed token/font evidence in both themes/densities; explicit classification and owner disposition. Any correction needs separate scope approval. |
| D3 / proposed visual review VR-D3 | Original register D3; sidebar header 3.55% against 3%; Add host landmark 1px, caption 2px. Predates A; caption/elevation cause UNCLASSIFIED. | `docs/ui-design-system.md`: Density/type scale and Elevation (`sm_shadow` primary buttons); existing reusable styles and UI ownership. Trace caption weight and shared primary-button elevation, without assuming the historical logo-tile rule overrides accepted D1. No isolated shadows or hardcoded style. | Actual shared-style/token provenance, caption/elevation comparison across themes/densities and representative primary buttons, focus/disabled readability evidence; owner disposition. D7 resolves geometry only. |
| D5 / proposed ordering review VR-D5 | Original register D5; historical Web cluster before Data services and zookeeper before kafka; current reverse. Included in tree 3.32% against 3%, no isolated ordering metric. Predates A; approved sorting relationship UNRESOLVED. | `docs/architecture.md`, `docs/refactor/backend-contract.md`, `docs/refactor/backend-differences.md`, existing tree/order APIs, tests and history. Determine authoritative default/custom ordering separately for both backends and supported user ordering. No new sorting rule is inferred from the picture. | Written traceability to actual ordering contracts, synthetic both-backend/default/custom-order examples and relevant existing tests, preserved user-order behaviour; owner decision before changing order or references. |
| D8 / proposed alignment review VR-D8 | Original register D8; breadcrumb 3px vertical offset against 2px; page-bar mean 1.61% passes its separate 3% regional threshold. Predates A; cause UNCLASSIFIED. | `docs/ui-design-system.md`: Density/type scale, page geometry and fonts; `docs/ui-architecture.md`: view/density responsibilities. Trace font metrics, baseline and component alignment using equivalent runtime evidence. No negative margins or arbitrary offsets. | Rendered baseline/landmark measurements and token/font provenance across themes/densities/scaling, clipping/readability checks and explicit owner disposition. A regional pass does not erase the landmark failure. |

### Retained limitations and governance boundary

All §21 and earlier unresolved UX, accessibility, lifecycle, data-integrity and performance findings remain. In particular UX-N1 direct Manage navigation is still an unmet original requirement; comfortable wide workspace overlap, resize residue, status/chip truncation, comfortable initial sidebar width, long-path dialog geometry, offscreen GDK cause, full keyboard/AT and translated-locale acceptance are not PASS. D4/D6/D9/D10 acceptance retains their stated behavioural/accessibility obligations. No full UI/UX, Environment feature, release or accessibility acceptance follows from this checkpoint.

Proposed future direction only: immutable historical references; the living Ophion design system as active component/interaction contract; explicitly owner-approved current product references; regression against those references; traceable design evolution. Reuse existing documentation/snapshot tools. No parallel design system, revised threshold/mask or new approved product reference has been created. The design-system document's old historical-comparator pass statement remains a documentation discrepancy to reconcile in a separately approved review, not evidence that this known failure passed.

Separate dated acceptance record and Git proposal: `/home/farid/Documents/ophion-evidence/2026-12-03-pva/ux-recovery-20261204/owner-acceptance-20261205/`. The original portable ZIP, original decision register and earlier reports remain unchanged, including their original pending/blocked outcomes. This section records the later owner decision without editing that evidence. No new capture, implementation, test modification or gate rerun occurred. Next action is owner review of proposed commits; no staging or commit yet.

## 23. Master UI architecture recovery — 2026-12-12

### Provenance and evidence boundary

Source `feature/environments` was clean at
`06993f68453ae500ff59ba8bb555d2967a3ba0be`, tree
`a6d16fdf178fe6f140f472670aedbe59994029c6`. Recovery was isolated before edits on
`refactor/ui-architecture-recovery`; the source branch remains the comparison
checkpoint. The historical `ssh.tgz` SHA256 was verified as
`4040a8699eb170606a013612ee9b93f59d0e654aba8a39cadd0db5b8b4cf53f4`.
Current source, not archive line numbers, governs this reconciliation.

Prior corrections are preserved: native TreeView grid-lines API (`250e92a`), safe
binary configuration viewing (`3fcfe3d`), Run Command split layout (`91d283e`),
Credentials full-width list (`02fd120`), Quick Connect selected-card architecture
(`de8dd85`) and PyGObject TreeViewColumn factory correction (`06993f6`). Historical
owner runtime tracebacks establish those prior failures, not current visual failure.

No mission-specific mapped GTK authorization was supplied. **Actual geometry,
visual/interactive acceptance, translated-label fit and assistive-technology
acceptance: UNVERIFIED.** No GTK initialization/widgets, mapped checks, app launch,
screenshots, reference generation or full gate. Pure test ports and installed GTK
API metadata establish source/state contracts only. Fixed sizes and native scrolling
are not classified as defects without an established contract failure.

The five family policies and scroll ownership are defined in
[UI architecture](ui-architecture.md#presentation-families-and-scroll-ownership).
The following register classifies the source finding before this recovery's fix;
“corrected” means implementation plus nonvisual evidence, not visual acceptance.
All source paths below are relative to `ophion/gtkui/`, unless explicitly `tests/`.
Symbol references remain useful after line movement.

### Mandatory reconciliation register

Evidence abbreviations: **L** `test_layout_policy.py`; **M**
`test_management_recovery.py`; **C** `test_configuration_recovery.py`; **S**
`test_shell_recovery.py`; **E** existing focused identity/security/lifecycle/API
regressions. Test files are under `tests/`. Source inspection alone is explicitly
identified. Every row retains the runtime limitation above.

| ID | Current source / affected consumers | Classification | Established cause, resolution and evidence | Remaining limitation |
|---|---|---|---|---|
| UI-001 | `dialogs/base.py::_fit_to_screen,_scroll_body`; management, Settings, import | CONFIRMED SOURCE DEFECT | Generic overflow could wrap already-owned content and fixed chrome. Add before-map `use_owned_scrolling`; retain automatic fallback for simple forms. L/M/C. | Opt-in cannot make excessive fixed chrome fit; native allocations unverified. |
| UI-002 | `widgets/management.py::DetailsInspector`; Known Hosts, Keys, Tunnels, deployment | INTENTIONAL DESIGN | SettingsSection ancestry reuses explicit non-secret fields; consumers already bound or scroll metadata. Retain API/class; Credentials already removed permanent inspector. Source + E. | Dense card padding remains a structural risk, not proven clipping. |
| UI-003 | `widgets/action_groups.py::wrap_action,action_row`; shared ActionBar consumers | CONFIRMED SOURCE DEFECT | WORD_CHAR split ordinary action words; nested image-button labels escaped policy. Traverse native label children, use WORD. Keep FlowBox grouping/order/callbacks. L. | Long single-word translations and footer fit unverified. |
| UI-004 | `widgets/credential_picker.py::_density`; Quick Connect | CONFIRMED SOURCE DEFECT | Icon-only estimates ignored actual text font requests. Use native renderer heights plus row separation, existing density floor and safe min/max update order. M + credential E. | Runtime row visibility/font rendering unverified. |
| UI-005 | `dialogs/multirun_layout.py::compose_workspace,build_options` | STRUCTURAL RISK | Corrective vertical split, horizontal output split and bounded options already exist. Both shrink=False protect essential minima; 0.48 is initial preference only. Retain layout; E tests split/output state. | Combined minima with expanded options/large fonts need mapped evidence. Separate import cycle corrected under UI-035. |
| UI-006 | `dialogs/ssh_keys_layout.py::KeyPresentation` | CONFIRMED SOURCE DEFECT | Token-derived viewport limits were cached at construction. Bind same five-row units to style changes; opt into owned scrolling. M + metadata E. | Two contextual rows' cumulative chrome remains unverified. |
| UI-007 | `dialogs/tunnels_layout.py::manager_actions,TunnelPresentation` | CONFIRMED SOURCE DEFECT | Same stale density bounds/outer-scroll mismatch. Reuse viewport binding and owned policy; all operations/filters retained. M + tunnel E. | Narrow runtime/table geometry unverified. |
| UI-008 | `tests/test_management_gtk_contract.py` | UNVERIFIED | AST/typelib tests validate API existence, not mapped allocations or Python override constructors. Existing exact override regression preserves prior factory fix. No test weakening. | Geometry, startup and interaction cannot be inferred from these passes. |
| UI-009 | `dialogs/base.py::fit_wrapping_labels`, `dialogs/layout_policy.py::fit_labels` | CONFIRMED SOURCE DEFECT | One dialog-wide budget ignored narrower local allocations. Use mapped label allocation when available, nominal premap budget otherwise, preserve caller caps. L. | Native height-for-width convergence requires runtime evidence. |
| UI-010 | `dialogs/base.py::_check_height_after_map,_scroll_body`; simple fallback and owned surfaces | CONFIRMED SOURCE DEFECT | Post-map fallback called show_all on retained children; could reveal intentionally hidden controls and unset focus. Owned surfaces skip reparenting; form fallback shows only new wrappers, retains packing/focus and guards duplicate wrapping. L/M/C. | Simple-form reparenting remains intentional; real focus/scroll behavior unverified. |
| UI-011 | `dialogs/layout_policy.py::fit_labels,watch_layout` | CONFIRMED SOURCE DEFECT | Automatic text caps only tightened. Track authored versus applied caps; coalesce resize/style/local-width changes and cancel pending work on destroy. L. | Mapped font/density transitions unverified. |
| UI-012 | `theme/settings.py::geometry,stylesheet` | INTENTIONAL DESIGN | Existing density geometry and fixed border/icon/focus dimensions serve different purposes. No indiscriminate literal conversion or CSS/token change. Source inspection. | Rendered theme/font combinations unverified. |
| UI-013 | `dialogs/preferences_layout.py::PreferencesLayout,mount_footer` | CONFIRMED SOURCE DEFECT | Navigation width is intentional; Settings response area mounted inside shell could enter generic body scrolling. BaseDialog consumers opt into owned pages before footer mounting. C. | Navigation's 220/248px tokens retained; narrow translations unverified. |
| UI-014 | `widgets/settings_forms.py::SettingsField._orient` | INTENTIONAL DESIGN | Sixteen-character wide label budget reverses below the existing 560px threshold. Height-for-width/minimum requests already permit narrowing. Preserve. C transition/idempotence tests. | Locale/font rendering unverified. |
| UI-015 | `dialogs/settings_layout.py::SettingsPage`; Settings and Host shells | CONFIRMED SOURCE DEFECT | Settings had page scrolling plus possible outer shell wrapping. Shared footer opt-in fixes ownership. Host's existing clamp-only override was ALREADY RESOLVED and retained. C. | No page/draft/validation behavior changed; mapped acceptance pending. |
| UI-016 | `dialogs/native_export_content.py::protection_fields`; SecretEntry | INTENTIONAL DESIGN | Entry hexpands; vertical-box fill supplies width. False vertical packing does not prohibit horizontal expansion. Conditional visibility/protection defaults retained. Source + export E. | Long labels and field geometry unverified. |
| UI-017 | `dialogs/native_import.py`, `dialogs/import_layout.py` | CONFIRMED SOURCE DEFECT | Homogeneous Stack included hidden page requests; form pages lacked owned scrolling. Nonhomogeneous stack and precomposed form viewports preserve existing table/report owners and footer. C + import E. | No serialized/export/import formats changed; actual step geometry unverified. |
| UI-018 | `dialogs/known_hosts_presentation.py` filter strip | INTENTIONAL DESIGN | Automatic horizontal scroller, native radio controls, full accessible labels/tooltips already present. No proof of inaccessible offscreen filters. Preserve. Source inspection. | Discoverability and keyboard scroll reveal unverified. |
| UI-019 | Same presenter, `detail_scroll,sync_selection` | INTENTIONAL DESIGN | Preserve deliberate 90–180px bounded inspector and full fingerprint access. No speculative density enlargement. Source + metadata E. | Actual inspector fit unverified. |
| UI-020 | `dialogs/ssh_deploy_content.py::DeployPresentation` | CONFIRMED SOURCE DEFECT | Expanding results section stopped surplus at non-expanding FormSection grid. Expand grid and result viewport; retain configuration scroller and distinct remote/local outcomes. Opt out of extra generic wrapper. M + deployment E. | Runtime results/operation ownership exercised only through synthetic checks. |
| UI-021 | `widgets/host_picker.py::HostPicker` | STRUCTURAL RISK | Fixed360 request is popover content, not form button; no evidence establishes bad placement. Keep width. Separate Enter-routing defect fixed under UI-031. Source + C. | Narrow-screen/font-scaled popover reachability unverified. |
| UI-022 | `views/header.py::HeaderView` | INTENTIONAL DESIGN | Branding ties to established Sidebar width; workspace labels are bounded. Constant product wordmark is not arbitrary user text. Preserve shell and collapse behavior. Source inspection. | Narrow/full-status action fit unverified. |
| UI-023 | `views/sidebar.py`; Activity Rail/content minimum | INTENTIONAL DESIGN | Preserve approved combined minimum and Sidebar geometry, search/expansion/DnD. No unjustified enlargement. Source inspection. | Workspace fit at small work areas unverified. |
| UI-024 | `views/sidebar.py`; filter popover | STRUCTURAL RISK | Existing fixed request and unbounded saved-filter rows can pressure work area. No mapped evidence to choose replacement bounds. Record, no speculative edit. | Large saved sets, long errors/translations need owner inspection. |
| UI-025 | `views/workspace.py::SessionTab._fit_label_width,SessionStrip` | CONFIRMED SOURCE DEFECT | Font-derived tab budget was computed only once. Label-owned style update recomputes existing token budget with no-op setters. Keep chevrons/current-tab reveal/all-sessions menu and external scrolling. S + tab E. | Active-tab reveal after resize remains runtime-unverified. |
| UI-026 | `views/statusbar.py::SessionStatusBar.set_status` | CONFIRMED SOURCE DEFECT | Ellipsized status lacked complete-value access. Add identical plain tooltip, preserving authoritative dot/text state. S. | Keyboard/assistive tooltip discovery unverified. |
| UI-027 | `file_browser/pane_layout.py::_navigation,apply_density,_location` | INTENTIONAL DESIGN | Token-sized icon groups occupy separate bands; breadcrumb scroller and flexible search/path already exist. Preserve accepted layout and transfer lifecycle. Source inspection. | Very narrow pane/action minimum remains structural risk. |
| UI-028 | Same module `_location,_footer` | INTENTIONAL DESIGN | max_width_chars=1 bounds natural request; fill still allocates available width. Technical paths may wrap WORD_CHAR. No evidence of one-character actual allocation. Preserve. | Actual wrapping/font behavior unverified. |
| UI-029 | `rdp/toolbar.py::RdpToolbar` | CONFIRMED SOURCE DEFECT | Unbounded status text competed with twelve controls. Bound text minimum, ellipsize and expose exact tooltip. Retain every action and capability gate. S. | Fixed control group's extreme narrow-width behavior remains structural risk. |
| UI-030 | Density/pane-header/accessibility/layout/snapshot tests | UNVERIFIED | Existing mapped and visual tests cover selected historical scenes, not acceptance of all recent corrective layouts. Preserve tests/CI/reference governance. No authorization to run them here. | No new geometry, Light/Dark/System, two-density, scaling or resolution acceptance evidence. |

### Additional findings

| ID | Source / classification | Resolution and evidence | Remaining limitation |
|---|---|---|---|
| UI-031 | `widgets/host_picker.py::_configure_list` — CONFIRMED SOURCE DEFECT | SearchableList enabled default response and HostPicker lacked Enter commit. Disable default activation locally; route Enter to existing stable-ID `_choose`. C verifies no parent Save and no substitution on absent selection. | Actual keyboard interaction pending. |
| UI-032 | `views/macro_management.py`, `widgets/macro_launcher.py` — CONFIRMED SOURCE DEFECT | Raw names went to markup tooltip-column. Reuse shared plain-text tooltip adapter, preserving literal Unicode/markup-like names and keyboard lookup. M. No engine/recording changes. | Native hover/keyboard display pending. |
| UI-033 | `dialogs/mobaxterm_import.py` — CONFIRMED SOURCE DEFECT | Same hidden-page/scroll ownership mismatch as UI-017. Reuse import stack helper; wrap File/Result only, preserve existing table/report viewports. C + synthetic commit tests. | Actual wizard geometry pending. |
| UI-034 | Both importers' group/credential viewports — CONFIRMED SOURCE DEFECT | Horizontal NEVER with unbounded complete names/combos propagated content minima without a scroll route. Four viewport policies now AUTO/AUTO; full values/models retained. Source + C/E. | No guarantee of simultaneous full-column visibility. |
| UI-035 | `dialogs/multirun_layout.py` ↔ `multirun_output.py` — CONFIRMED SOURCE DEFECT | Pre-existing forbidden runtime import cycle reproduced by architecture test. Move output identity composition beside ResultIdentity; retain layout compatibility function/signature and results reexport. Existing cycle-membership and patch-target tests now pass. | Count-only metrics did not detect this earlier; keep membership test. No execution change. |
| UI-036 | Credential Import/public-key viewer generic fallback — STRUCTURAL RISK | Explicit inner viewport plus possible automatic body scroll remains in these secondary dialogs. Source-reviewed; no proved clipping, no speculative rewrite. | Small work areas/large fonts need mapped evidence. |
| UI-037 | `dialogs/multirun_targets.py::TargetChooserDialog` — STRUCTURAL RISK | Existing320px tree minimum plus header/actions and generic fallback may compete. Preserve hierarchy, IDs, selection/search and target eligibility. | Do not guess new minima without allocation evidence. |
| UI-038 | `views/workspace.py::SessionToolbar` recording label — STRUCTURAL RISK | Long actual recording text can compete with icons. No demonstrated failure; controls/engine unchanged. | Long-label runtime fit pending. |
| UI-039 | `SessionStrip.scroll_to`, message-history/notification listeners — STRUCTURAL RISK | One-shot scroll uses parent guard but source not individually retained; message-history listener shares window lifetime, some delayed removals unretained. No reproduced stale callback. No lifecycle expansion. | Dedicated lifecycle investigation if failures emerge; not claimed fixed. |

### Application coverage and preserved boundaries

| Surface | Source review / implementation status | Preservation and limitations |
|---|---|---|
| Application Shell / Navigation | Reviewed; tab/status refinements only | Activity Rail, Sidebar minimum, search/expansion, Keys/Settings, New Session/Quick Connect/Local Terminal entry points retained; no redundant Add Host/overflow restored. |
| Settings / Environment Settings | Stable footer/page ownership corrected | Categories, staged values, registry/protection, validation, Reset/Cancel/Save unchanged. |
| Add/Edit Host | Existing corrected shell retained; HostPicker Enter corrected | Protocol pages, credentials, destination, tags/environment, transfers/RDP/security and draft values unchanged. |
| Quick Connect | Corrective picker/card/clear/source switching retained; text-aware viewport bounds | CredentialSelection remains authoritative; no first-row selection, secret access, substitution or automatic connection. Factory regression retained. |
| Credentials | Full-width corrective list retained; owned-scroll opt-in | Add/Edit/Delete/Import/Export/SSH Keys and provider information unchanged; no permanent inspector restored. |
| Known Hosts | Owned-scroll opt-in; intentional filters/inspector retained | All seven columns, full fingerprint, multi-selection, copy/delete/verify/import/export/backup and trust semantics unchanged. |
| SSH Keys / Tunnels | Live density bounds and owned scrolling | All key actions/metadata and forwarding start/stop/edit/delete/copy/browser/Stop All remain; no crypto/runtime ownership changes. |
| Run Command | Corrective split layout retained; dependency cycle removed | Shell/variables/saved/history/options/run/cancel, results/filter/group/diff/search/stdout/stderr/export/retry/failed sessions preserved. |
| Install SSH Key | Result expansion chain corrected | Identity/targets/options and remote versus Inventory outcomes remain distinct; retry/report/Apply/Close and engine unchanged. |
| Move Host / Destination / Target selection | Existing hierarchy/identity retained | Destination and execution target semantics remain distinct. Search expansion, staging, read-only restrictions, Store/Folder persistence unchanged. |
| Export / Native and MobaXterm Import | Export preserved; import scroll ownership corrected | Scope/defaults/privacy/protection/schema/Environment metadata, reconciliation, credential mapping and checked commits unchanged. |
| Macros | Plain metadata tooltips corrected | Native models/IDs, launcher, recording/execution, keyboard shortcuts and target policy untouched. |
| Terminal / Broadcast / FTP/SFTP | Reviewed; full status/tab metadata improved | No VTE, process, scrollback, grid, split focus, clipboard/Broadcast routing, queue or transfer lifecycle changes. |
| RDP | Bounded status label with complete-value access | Fullscreen, toolbar reveal/pin, keyboard grab, scaling, capability gates and session lifecycle unchanged. |

Related editors, confirmations, context menus, popovers and notifications retain
native response/action wiring. Plain credential/key/forwarding forms keep generic
form scrolling. Theme loading retains one provider and semantic Relay tokens;
File Transfer listener teardown and terminal target ownership remain unchanged.
No runtime dependency, core GTK import, registry, serializer, backend, security
policy or persistence-format change. Existing Environment v3 requirements remain:
this work preserves Environment filtering/protection/export and stable Inventory
identity; broader Environment steps10–11 are not reopened.

### Validation and acceptance record

Integrated nonvisual suite: **678 PASS, 0 FAIL, 0 skipped** (9.17s before delivery
commits), including75 new pure tests in four additive files. Existing meaningful
assertions are unchanged. Covers allocation policy, selection/search/card state,
source switching, temporary credentials, import/export privacy and scope, Store and
Folder destination/move identity, deployment/retry/Inventory outcomes, tunnel models,
Macro metadata, command output/split state, architecture membership, alias shims,
patch targets and frozen security invariants. No real owner data or connections.

Mandatory locked Ruff0.14.2 and mypy1.18.2/eight configured modules: PASS.
API surface:0 missing/changed; architecture metrics/class growth/private access:0
regressions. Python3.10 syntax/in-memory compilation and Git whitespace: PASS.
Exact final-commit rerun results and source hashes are kept externally in
`/home/farid/Documents/ophion-evidence/ui-recovery-20261212/final-checks.json`.

Actual earlier integration failure:1 failed /677 passed, forbidden pre-existing
Run Command cycle (UI-035). It was corrected without baseline/allowlist edits;
44 focused architecture/output/shim/patch tests and the integrated suite then passed.
Foundation extraction initially exposed a compatibility attribute and helper/base
cycle; both corrected before its checkpoint. Missing optional GIR XML discovery
used installed typelib/override source instead; mandatory tooling was available.
No unresolved mandatory nonvisual failure remains. Unexecuted GUI tests are not
reported as skipped or passed. The full gate, mapped geometry, snapshots, remote CI,
real operations and owner acceptance remain UNVERIFIED/not run as authorized.

Intentional pending reference deltas: shared form wrapping/visibility and word-boundary
actions; management scroll ownership/density bounds; Quick Connect picker viewport;
Settings/import footer/page allocation; deployment result expansion; session tab/RDP
status sizing; HostPicker Enter and literal Macro/status tooltips. Approved artifact
source `a57985e9963def1fbcc515562467ad2307c2aa4c`, masks, thresholds, comparator,
approval records and CI are unchanged. No replacement references activated. Future
consolidated owner review must include these changes and the remaining risks.

Dedicated shared recovery branch: refactor/ui-architecture-recovery.
Implementation and tests are integrated into the same recovery branch.
Merge into the existing development branch: DEFERRED TO OWNER APPROVAL.

Implementation completion is not visual, product-release or merge acceptance.


## 24. Owner acceptance of UI architecture recovery — 2026-12-12

Reviewed branch: `refactor/ui-architecture-recovery`. Reviewed commit:
`3d26e2b4112e23c535c55ae3625959ffbca5186c`; tree:
`986ce7a7016a1c174ac1364c026479a359b81b6c`. Verified repository matched these identities
with a clean working tree at final-validation mission start. Owner feedback:
**“No issues found.”** All34 owner checklist items below are **PASS — OWNER REVIEW**.

| # | Owner-reviewed item | Evidence |
|---|---|---|
| 1 | Run Command on Hosts | PASS — owner report |
| 2 | Credentials | PASS — owner report |
| 3 | Quick Connect | PASS — owner report |
| 4 | SSH Keys | PASS — owner report |
| 5 | Install SSH Key on Hosts | PASS — owner report |
| 6 | Known Hosts | PASS — owner report |
| 7 | Tunnels | PASS — owner report |
| 8 | Settings | PASS — owner report |
| 9 | Add/Edit Host | PASS — owner report |
| 10 | Destination Picker | PASS — owner report |
| 11 | Move Host | PASS — owner report |
| 12 | Export | PASS — owner report |
| 13 | Native Import | PASS — owner report |
| 14 | MobaXterm Import | PASS — owner report |
| 15 | SSH Terminal | PASS — owner report |
| 16 | Split Sessions | PASS — owner report |
| 17 | Broadcast | PASS — owner report |
| 18 | Macro Launcher | PASS — owner report |
| 19 | Macro Management | PASS — owner report |
| 20 | FTP/SFTP | PASS — owner report |
| 21 | RDP | PASS — owner report |
| 22 | Main Header | PASS — owner report |
| 23 | Activity Rail | PASS — owner report |
| 24 | Inventory Sidebar | PASS — owner report |
| 25 | Workspace Header | PASS — owner report |
| 26 | Session Tabs | PASS — owner report |
| 27 | Status Bar | PASS — owner report |
| 28 | Dark / Compact | PASS — owner report |
| 29 | Dark / Comfortable | PASS — owner report |
| 30 | Light / Compact | PASS — owner report |
| 31 | Light / Comfortable | PASS — owner report |
| 32 | Resize and Maximize | PASS — owner report |
| 33 | Font Scaling | PASS — owner report |
| 34 | Keyboard Focus | PASS — owner report |

This is scoped visual and interactive acceptance of the exact reviewed implementation,
not complete assistive-technology certification, acceptance of untested work areas or
locales, structural-risk proof, remote CI success or product-release readiness. §23
and earlier failures/risks remain historical evidence; none is silently reclassified.
Previous exact-final-revision engineering evidence:694 focused nonvisual tests PASS,
locked Ruff/mypy8, API/architecture/shims/patch/security, syntax and whitespace PASS.

The new mission authorizes complete applicable engineering validation and targeted
mapped checks for UI-005/021/024/036–039 and narrow Keys/Transfer/RDP. Outcomes are
recorded independently in development state and the final evidence package. Only
confirmed in-scope defects may be corrected; a material visual correction does not
inherit this acceptance. Synthetic profiles only. Candidate generation is authorized,
but the118-image approved source `a57985e9963def1fbcc515562467ad2307c2aa4c` remains
active until a separate exact artifact/manifest approval. No activation, push or merge
is authorized. Final integration and reference maintenance remain pending.

### Final-validation evidence after owner review (2026-12-12)

Owner acceptance above remains bound to `3d26e2b`; it is not retroactively revoked
or transferred. Broader synthetic constraints exposed failures outside that review.
Local provisional correction `fbb16be` retains the registered GTK response area's
**direct content branch**, rather than moving its wrapper into a form scroller;
Quick Connect uses the same ownership rule. Saved filters now have a bounded native
viewport with their actions outside it. Recording status uses ellipsis with complete
plain-text tooltip and yields space to toolbar actions. These changes affect Quick
Connect, tall form/Target Chooser footers, saved-filter popovers and recording status:
**focused owner reacceptance pending**. No engine, secret resolution or persistence
change. Shared HFW action negotiation is retained; experiments did not justify
changing it or disabling splitter minimums.

Mapped tests use private Xvfb1920x1200/96dpi, actual GTK widgets, synthetic metadata,
Compact/Comfortable and application font10/14. Dialog work-area height is explicitly
mocked to768 (existing85% ceiling652), with requested and actual allocations logged.
This is not physical1366x768/1200x800 window-manager or assistive-technology acceptance.

| Risk | Evidence status | Result and remaining limitation |
| --- | --- | --- |
| UI-005 Run Command split | FAIL | Eight mapped real-output cases exceed652px; expanded heights662–1013. Collapsed/expanded options and real result visibility are exercised. No speculative layout fix adopted. |
| UI-021 Host Picker | PASS, scoped | Four font/density cases: long names, scrolling and Enter preserve selected ID. Other monitor/locale combinations unverified. |
| UI-024 saved-filter popover | PASS after correction | Forty filters previously exceeded actual1200px display; bounded viewport now541–739px, native End/focus reaches final row, actions remain accessible. |
| UI-036 secondary dialogs | PASS, scoped | Four cases each for Credential Import/public-key viewer; response access, exact synthetic contents and scrolling. Other secondary dialogs remain unverified. |
| UI-037 Target Chooser | PASS after correction | Four cases; persistent response outside scroller and stable selection across search. Additional four tall BaseDialog cases pass. |
| UI-038 recording toolbar | PASS after correction | Four640px cases; complete status tooltip and action access. Real recording execution not exercised. |
| UI-039 callbacks | PASS, scoped / UNVERIFIED remainder | Four queued layout/SessionStrip teardown cases, RDP timer teardown; broader notification-history listeners remain unverified. |
| SSH Keys narrow layout | FAIL | Comfortable font10/14 heights706/799 exceed652; two Compact cases pass. |
| File Transfer narrow pane | PASS, scoped | Four480px disconnected synthetic-pane cases, metadata/filter/viewport and teardown; active transfer/fullscreen behavior not covered here. |
| RDP narrow toolbar | PASS, scoped | Four640px synthetic cases; controls, status and hide-timer teardown; no remote session. |
| Quick Connect footer | PASS after correction | Four cases each inspect saved-list, selected card and manual states; Connect/Cancel persist and no connection is submitted. |

Integrated geometry: **46 PASS,10 FAIL,0 skipped**. Initial fixture problems
(import name, Xvfb input focus, premapped invisible Stack child) and failed layout
experiments remain in external history; only corrected actual mapped-state evidence
is summarized above. No meaningful assertion, threshold or mask was relaxed.

The mandatory gate is **FAIL**, separately from owner acceptance. Full-suite,
security-stage, historical benchmark and visual-reference comparison failures remain
recorded in development state and the external final report. Do not infer release,
push or merge readiness from scoped geometry passes or the owner checklist.

## 25. Engineering stabilization — 2026-12-12

The owner-authorized stabilization preserves the 34-item acceptance of `3d26e2b`;
it does not transfer that acceptance to subsequent visual corrections. Original
failed runs in §24 and the older 182-image candidate remain historical evidence.
The corrected technical checkpoint is `132bf46`; final gate outcomes are recorded
in development state and the external stabilization report.

Focused evidence corrects the original ten Run/Keys height failures and the
pre-existing Forward width failure without changing frozen assertions:

| Surface / condition | Original allocation | Corrected focused allocation | Evidence boundary |
|---|---:|---:|---|
| Run, Compact/UI10 expanded | 662px high | 650/652px | Both requested-size cases, real populated mapped results |
| Run, Compact/UI14 expanded | 811px high | 650/652px | Same652px ceiling; editor/output minimum and action reachability retained |
| Run, Comfortable/UI10 expanded | 988px high | 650/652px | Native action overflow and options scrolling |
| Run, Comfortable/UI14 expanded | 1013px high | 650/652px | At least two native font lines; useful host table width |
| SSH Keys, Comfortable/UI10 and UI14 | 706/799px high | 650px | Five table rows, bounded full metadata and keyboard-reachable actions |
| Forward editor,560px width contract | 625px wide | 560px | Three native choices in maximum two columns; original sweep tolerance retained |

Private Xvfb is 1920×1200 at 96dpi; the tests simulate a 768px work-area height
with the existing 85% ceiling. Compact scales the requested UI10/14 fonts under
existing density policy. These results do not prove every physical window-manager,
compositor, locale, RTL or assistive-technology condition.

An earlier 70-pass batch lacked a sufficient table-width assertion. Rendered review
found a 55px Compact result table: a hidden Gtk.Stack allocation had consumed the
initial split fraction. The final mapped guard, useful-width assertion and fault
control correct this; that earlier pass is not relabeled as complete evidence.
The exact frozen tests, final source hashes, 14 focused follow-up cases, 77 related
regressions and source-bound inspection are indexed in `geometry/handoff.md` under
the external stabilization directory.

The first integrated gate at `08266cd` also exposed a long storage-path case missed by
short temporary fixtures: the SSH Keys status wrapped to three lines and produced
686px height. The `0bae94a` follow-up keeps one ellipsized line with complete plain-text
tooltip/accessibility metadata and the full inspector path. Twelve long-TMPDIR
cases pass without changing the 652px ceiling. Native scrolling reveals the whole
last inspector field despite bottom padding; its exact containment assertion remains.
The original wrapped-status and oversized-field fault controls still fail as intended.

### Scoped owner reacceptance still required

1. Run Command: editor/options layout, populated host/output split, both splitters,
   stdout/stderr/search, horizontally overflowing actions, cancellation and resize.
2. SSH Keys: compact shell, five-row list, full inspector access and all contextual
   key actions at both densities and supported font sizes.
3. Forward editor: all three kinds, retained draft/validation and width behavior.
4. Quick Connect: persistent Connect/Cancel in saved-list, selected and manual modes
   after the post-review footer correction.
5. Generic tall-dialog scrolling: persistent registered response actions.
6. Host Target Chooser: selection viewport and persistent response actions.
7. Saved-filter popover: long list scrolling and keyboard access to its final row.
8. Macro recording toolbar: long recording status and accessible controls.

Items 4–8 were introduced after the reviewed checkpoint in fbb16be. None is newly
accepted by engineering tests alone. The semantic disabled-token correction is
pixel-identical in both palettes; no new color palette is introduced.

### Snapshot evidence remains governed

The 97 historical failed comparisons now have individual classifications; the
original 21 PASS / 97 FAIL results and hashes remain. Classification is not approval:
51 documented structural changes, 12 changed Sidebar scroll states, 21 reduced
Host/Settings field coverage, 2 empty Comfortable file-list captures, 6 file-browser
fixture risks, 1 narrow-header risk and 4 tree-crop contract deviations remain
distinguished. The existing tree-crop dimension assertion is unchanged pending
the owner's explicit decision; no threshold, mask or artifact was relaxed.

Native capture fixes synchronize overlay fade/scroll restoration with an actual
paint and preserve hidden/active popover ownership across offscreen reparenting.
The exact volatile 22-scene test passes three-process byte equality in focused
validation. Native fatal-critical regressions cover the identified GDK cause;
complete integrated diagnostics and remaining failures must be read separately.
No replacement candidate is generated or activated while engineering blockers
remain. The existing 118 scenarios and additive 64 scenarios are preserved.

Evidence root: `/home/farid/Documents/ophion-evidence/engineering-stabilization-20261212/`.

## 26. Targeted closure evidence — 2026-12-13

Technical revision `7ed6558` completes an uninterrupted 3,530-test suite, including all 74 preserved
geometry cases and both three-process snapshot fixture checks. This engineering
result does not transfer the owner's 34-item acceptance from `3d26e2b` or accept the
eight post-review scopes in §25. No additional interaction redesign was introduced.

The owner explicitly authorized the historical tree-crop contract migration. Total
Sidebar 284/408, one-pixel paned handle, rail 37/57, row pitch 30/41, top gap 6/20,
two later-root gaps 3/7 and eight-pixel overlay clearance independently derive
246×470/350×657 crops for the 15-row fixture. Native allocation, all eight Host
states, complete topology and both themes must match those inputs. Deliberately
wrong widths/extents, missing rows and truncated images fail. Exact three-process
bytes remain required. The existing approved artifact's old dimensions are unchanged.

A local snapshot draw handler fixes only the synthetic connecting badge's phase;
actual animation remains enabled and mapped paint/timer ownership is checked.
A delayed-render control reproduces the same bytes; removing the pin fails.
The full 118-image gate capture records zero GDK criticals, while comparison with
the immutable approved reference still reports 21 PASS / 97 FAIL, including six dimension
differences. Those comparisons are not automatically accepted or newly classified
as intentional. All 118 legacy and 64 supplemental scenarios remain. The older
182-image candidate remains historical and unapproved; no final candidate was
regenerated while native-cause and performance blockers remain.

Exact gate, crop, native-diagnostic and performance evidence:
`/home/farid/Documents/ophion-evidence/targeted-closure-20261213/`.


## Focused Sidebar resize correction — 2026-12-13

The owner reported a hard-to-grab boundary and unstable drag widths. Native
XTest evidence confirms a 1px input target and competing deferred maximum writes;
a separate event trace confirms compressed motion delayed across handle crossings.
The correction supplies 9 logical pixels of native input with a 1px visible/layout
edge, stable Relay hover/drag feedback, synchronous constraint transitions and
uncompressed handle motion. Existing Sidebar organization, minimum tokens,
search/selection/expansion and terminal identity are preserved.

Automated mapped interaction is engineering evidence, not owner acceptance.
**Pending:** physical slow/fast drag, reversal and precise release; visual hover/
active affordance; Header alignment and collapse/restore on the owner's desktop.
Review this Sidebar interaction only; the earlier 34-item acceptance and eight
post-review scopes retain their existing revision boundaries. No image/reference
artifact was generated or activated by this mission.
