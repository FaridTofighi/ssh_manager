# Test edits (R4)

## 2026-12-18 — Native OpenSSH first-use decisions

Direct and routed Connect tests now exercise the actual pending askpass
request and the native dialog response handler. Headless widget ports supply
the explicit decision. The assertions check the key on disk, the server that
received authentication, forwarding, and a reply from the destination shell.
Rejection, stale dialogs and expired decisions must prevent further access.
The former terminal-typing interaction remains documented at checkpoint
`960dd78`.

Store transport fixtures that deliberately omit a reviewed client now seed the
exact disposable public keys and require the Known Hosts bytes to stay
unchanged. Separate real-client tests cover first use and persistence for the
same route modes. The unsupported Manual configuration case checks refusal
before launch. The direct backend preference test now expects identity-only
preparation and checks that the original backend selection still holds.

## 2026-12-18 — Manual ProxyJump terminal dispatch

The unlinked-backend preference regression now distinguishes explicit Manual
ProxyJump, direct SSH and general ProxyCommand. Manual requires native OpenSSH
and deferred secret resolution under either preference. The direct and
ProxyCommand cases continue to exercise their original preference contract.
Real loopback transport tests compare the normal Connect action against
ordinary OpenSSH and check the server-side forwarding and authentication.

Two existing Quick Connect credential tests supplied a tab without its host.
Both failed on the starting revision before reaching their password assertions.
Their tab fixtures now carry a synthetic unbound host through the real
route-origin check. The stale-password and explicit-retry assertions are retained.

## 2026-12-17 — Independent search and browsing history

The existing explicit-scroll regression in `test_environments_settings_ui.py`
now applies its original scroll event and 400-pixel assertion through the
hierarchical smart filter. A separate regression scrolls flat search results
and verifies that clearing restores the independent pre-search browsing
anchor. The earlier expectation that search scrolling replaced the browsing
anchor conflicts with the owner-approved Clear Search behavior. Original
saved-filter persistence and geometry thresholds are unchanged.

The Favorites keyboard-scroll test now presents its window and waits for real
tree focus before emitting its native move-cursor action. On both the starting
revision and the candidate, a preceding Sidebar resize test could leave the X
pointer over another location. The tree then had logical focus in an inactive
window and GTK declined the action. The original end-row and positive-scroll
assertions remain intact in both densities.

## 2026-12-17 — Routed terminal trust

The spawn matrix retains its committed historical fixture. For the two explicit
proxy cases it checks the complete native SSH arguments and environment after
the approved removal of password automation, with the existing PTY and spawn
flags. Direct sessions retain their original comparisons. The spawn fixture
and missing-sshpass case wait for the effective-config worker to deliver
the launch before inspecting it. The new route suites use disposable keys,
loopback forwarding and real OpenSSH and VTE processes.

## 2026-12-12 — Credentials layout recovery

Additive `test_credential_presentation_state.py` contains 23 nonvisual cases covering
stable-ID selection/action dispatch, stale and read-only eligibility, metadata-only
search/provider summaries, no-result behavior, full-width composition, existing SSH
Keys insertion, GTK API metadata and compact-shell idempotence/density updates. A
synthetic encrypted export/import roundtrip checks existing shared-only export
behavior. No GTK initialization/widgets, owner data, GUI validation or network.
Together with unchanged credential-store, metadata and shared GTK-contract tests:
61 pass, zero failures/skips. No existing tests, assertions, baselines, CI requirements
or reference artifacts change. The mixed GUI export test module is not collected,
because its display-check decorator initializes GTK even when only pure nodes are
selected. Focused pure coverage uses the authoritative export service directly.

## 2026-12-11 — Run Command structural layout correction

Additive `test_multirun_layout_state.py` supplies 35 nonvisual cases: actual engine
state counts, empty/results transitions, expansion/restore preserving buffers and
selection, stream empty hints, density sizing, one-time splitter initialization,
plain full metadata and source packing invariants. GTK API checks read GIRepository
metadata without importing/initializing GTK or constructing widgets. Existing test
modules remain unchanged. Combined focused selection:108 pass, zero failures/skips.
An initial new receiver fixture covered only PyGObject `connect` and therefore had
no native methods to check; it was replaced with the actual expand-button receiver.
No assertion or existing coverage was weakened. UI/snapshot/full-gate testing stays
deferred under the owner's explicit corrective-mission exemption.

## 2026-12-11 — SSH config viewer binary-file safety follow-up

Additive `test_config_viewer_safety.py` supplies 19 nonvisual cases for strict UTF-8
and NUL rejection, lossless Unicode, missing/unreadable files, pre-write validation,
Store database exclusion, single-file/Folder routing, noneditable read failures and
failed imports retaining drafts. Temporary synthetic files and exact-method AST
harnesses with plain ports only; no GTK initialization/widgets or owner files.
Together with four unchanged existing config-viewer tests: 23 pass, no failures or
skips. No existing assertions, CI selectors, reference artifacts or ratchets change.

## 2026-12-11 — Inventory Destination Picker

No existing assertions, skips, fixtures, CI selectors, baselines, architecture
allowances or approved artifacts change. Additive pure tests cover destination
hierarchy/search, stable identity, staged naming and backend revalidation; plain
controller doubles cover retained drafts, cancellation, template/Quick Connect
invocation, safe retries and failed-write publication across synthetic backends.
No GTK objects, application initialization, remote infrastructure or owner inventory
are used by these new tests.

Existing `GroupPickerTests` in `test_child_group_chooser.py` assert the superseded
combo/list cutoff and first-item auto-selection. They remain intact and unexecuted
under the owner's explicit exemption. Future owner-accepted UI maintenance should
cover the hierarchical model, explicit selection, independent search expansion,
staged rows and persistent actions, preserving unrelated behavior and thresholds.
This checkpoint does not claim those old presentation assertions or the full gate
pass. Destination/Add Host references await consolidated owner approval.

## 2026-12-11 — Universal Session Launcher and credential-aware Quick Connect

No existing test/assertion/skip, fixture, CI selector, API baseline, architecture
allowance or visual artifact changes. Three additive pure modules cover form-source
isolation (20), request/lifecycle/protocol/identity/Broadcast publication (32), and
authoritative credential/Split/Reconnect resolution (33). Fake ports and temporary
synthetic stores only; no GTK initialization/widgets, GUI execution or network.
Integrated selection:131 passed, zero failures/skips. A reserved pytest parameter
name caused initial collection failure and was renamed; no assertion changed.
RDP auth preparation was extracted to satisfy the unchanged class-growth ratchet.
Existing UI assertions remain for CI; header and Quick Connect reference changes
await consolidated owner review under the mission-specific testing exemption.

## 2026-12-08 — Macro Management Activity Rail

No existing test, assertion, skip, fixture, gate, API baseline, architecture allowance
or visual artifact changes. Three additive modules supply64 pure cases:
`test_macro_list.py` (13), `test_macro_management_coordinator.py` (15) and
`test_macro_recording_lifecycle.py` (36). They cover metadata-only projections,
explicit operation routing, retained view/catalog state, lifecycle cleanup,
original connection identity, failed-save/retry/discard behavior, encrypted temporary
store roundtrips and protected shutdown using fake ports rather than application
widgets. The integrated selection also runs existing macro, Inventory and source
contracts:158 passed, zero failures/skips. No GUI-driven tests execute under the
owner exemption. Existing UI/reference assertions remain for normal CI; rail/list/
recording-status differences await consolidated owner-approved reference maintenance.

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

## Environment Step 5 recovery (Package A, pending commit; owner-authorized)

| Change | Edit | Kind | Justification |
|---|---|---|---|
| Package A | `tests/test_environments.py::FilterTests.test_names_and_aliases`: import `filter_host_resolved` and route only the five Environment-aware call sites (including the nested alias/name subtest) to it | Approved mechanical API routing | Approach A retains the exact legacy wrapper. All host/query cases and expected assertions are unchanged; the two registry-free assertions still call `filter_host`. No baseline changed. |
| Package A | New `FilterRecoveryTests`, `EnvironmentRevealRecoveryTests`, `EnvironmentFilterRebuildTests` in the three approved test files | Additive regression coverage | Legacy signatures/re-export/delegation; aliases/quotes/AND/invalid values/ordinary keys/favorites; shared/read-only rows; actual two-backend rebuild, ancestor reveal, expansion restoration, matching selection, smart-group/search composition and simulated session identity. Existing assertions untouched. |

The incomplete quoted `R AND D` expression exercises the existing invalid-term error; this does not promise that every unmatched quote is rejected by the legacy parser. Mapped scrolling/excluded-selection limitations are recorded in `docs/ui-ux-baseline.md` rather than concealed by weakened assertions. No existing tests removed, skipped or relaxed.

## Package P/A historical-source reconciliation (pending commit; explicitly owner-authorized)

| Change | Edit | Kind | Justification |
|---|---|---|---|
| P/A reconciliation | Existing terminology guard's `scan` and `test_docs`; exact source path and complete diff preserved in the durable execution report | Explicit owner-approved contract reconciliation, 2026-12-04 | Scan all existing production/UI/documentation paths unchanged. Permit only one historical source line at the exact approved specification path after validating source-body SHA-256, exact provenance, occurrence/context/count and container SHA-256. Malformed/changed archives fail closed. Original archives remain unchanged; no directory or unconditional file exclusion. |
| P/A reconciliation | Eight new `HistoricalArchiveGuardTests` methods in the same guard module | Additive negative and positive regression coverage | Exact archive allowed; altered source/provenance/container/markers/count rejected; identical content at another path rejected; production/UI/tools and ordinary documentation still reject the prohibited term case-insensitively with original line reporting. Existing assertions and GUI checks retained. |

## Package A final UX recovery (pending commit; explicitly owner-authorized)

| Change | Edit | Kind | Justification |
|---|---|---|---|
| Final UX recovery | Add `TreeViewPreservationTests` (21 methods) to `tests/test_environments_settings_ui.py` | R4 (c), additive behavioural regression coverage | Owner-approved temporary-selection policy and scroll correction: ordinary rebuild with/without selection; excluded identity stays non-actionable and returns only after all constraints clear; explicit selection/deselection/scroll wins; repeated and combined constraints; no-results; deleted/renamed/moved identities; closed ancestors; clamping; rapid rebuilds; one-frame scroll race and cancellation; failure unwinding; keyboard focus; simulated terminal/grid/bounded text preservation; legacy-backend parity. Existing methods/assertions are unchanged. |

New mapped tests use the existing WindowSandbox and deterministic frame processing with a bounded failure timeout, not sleep-based assertions. The user-scroll-before-allocation regression first failed (1590 instead of400); the failure and the correction's subsequent results remain in the external evidence bundle. Event devices are supplied explicitly. The tests do not imply screen-reader, real SSH, long-running resource or packaged-release acceptance. No existing test/fixture/gate/baseline/allowlist was changed for this recovery; earlier source-archive guard reconciliation remains frozen.

The final three methods cover late allocation/draw adjustment, explicit navigation after allocation and destruction with a pending paint callback. A later targeted run exposed a60px viewport shift after an earlier full-gate pass; both results are preserved. The deterministic late-layout regression fails against the preserved earlier implementation and passes with one-shot after-paint restoration. Cleanup checks whether GTK has already disconnected a tracked handler; warnings are not suppressed. These additions supersede the earlier allocation-only restoration evidence, not the original assertions.

## Package B1 — Store Environment plan integrity (2026-12-07, pending review)

| Test edit | Classification | Justification and preserved assertions |
|---|---|---|
| `tests/test_environment_hosts.py::WriteTests._check`, Store fixture branch only | R4 mechanical fixture adaptation | Capture guarded Store plans while the original entries exist, including the subsequently deleted `gone` host. Unguarded path-based `Change` values can no longer claim Store provenance. Preserve all existing result assertions, including `(2, 1, 1, 0)` for written/read-only/missing/failed, and the metadata assertions. The Folder fixture and its assertions remain unchanged. |
| New `StoreIntegrityTests` in the same file (24 methods) | R4 additive coverage | UUID/provenance, exact raw preconditions, current metadata merge, rollback/commit/publication distinctions, independent-process transaction interleaving, immutable plans, and unchanged Folder behavior characterization. Persisted rows are checked through an independent connection. The Folder stale-write characterization records an unresolved defect, not acceptable final behavior. |
| New `StoreEnvironmentPlanUiTests` in `tests/test_environments_settings_ui.py` (5 methods) | R4 additive coverage | Original guard retention across Settings accumulation, Cancel, committed-write publication warnings, changes during bulk confirmation, read-only feedback and simulated terminal preservation. Existing Settings/tree/session assertions remain intact. |

The new core fixture initially used the wrong `count_hosts` invocation, then reused an entry detached by refresh when creating a *new* plan. Those fixture defects were corrected; their failed runs are retained externally. Neither correction relaxes production provenance checks. The independent process uses `busy_timeout=0` at the actual read/check/write boundary and must return before the owner releases its transaction; no arbitrary sleep or deadlocking wait is used.

Evidence: `/home/farid/Documents/ophion-evidence/package-b-20261206/b1-store-20261207/`. The 211-test focused selection and full snapshot gate passed (2051 passed, 1 skipped). A separately reproduced combined bulk-tags/Environment integration gap remains BLOCKED pending approval of the narrow `HostActions` call-site change. Passing tests do not waive that uncovered workflow. No existing assertion, API baseline, architecture allowance or gate was weakened.

## B1 combined bulk integration — 2026-12-07 (blocked)

Added seven `CombinedEnvironmentBulkTests` methods in `tests/test_environments_settings_ui.py`; no prior test or assertion was changed. The real `HostActions.bulk_tag_selected` and actual `BulkTagDialog.ask` run with a deterministic modal response hook. Authoritative rows, tag preservation, immutable original guards after refresh, Cancel, stale changes after tags, modal-time changes, deleted/replaced UUIDs, manager-local Environment reopen blocking and unchanged Folder list identity are asserted.

First execution: six passed, one failed. The failing modal-time intervention is a real pre-existing tag-writer data-loss path: `StoreConfigManager.update_host` writes cached metadata before the Environment guard. The new assertion remains intact; it is not skipped, weakened or replaced with a later intervention. The separate post-tag intervention passes and demonstrates why testing only that timing would miss the defect. Exact trace and proposed additional scope are preserved in the external B1 completion evidence. No existing whole-host persistence API or tag-save call was changed without authorization.


## Feature continuation — 2026-12-07

- `CombinedEnvironmentBulkTests.run_bulk`: move the deterministic after-tag intervention from `manager.update_host` to the new narrow `environment_actions.persist_tags` boundary. Store tags now use authoritative row updates rather than whole-host replacement; persisted-state and partial-outcome assertions remain unchanged.
- Folder selection assertion now requires the same original selected HostEntry objects in the list-compatible captured selection, rather than exact builtin-list identity. This carries conservative Folder guards across the modal and advances them only after this operation's successful tag refresh; no public constructor changes.
- `StoreIntegrityTests.test_folder_capture_rejects_observed_stale_behavior`: replace the earlier characterization expecting the known stale-write bug with rejection and preservation of Staging. Verify the same snapshot key/display values; private guarded values now carry Folder continuity. Historical reproduction is retained externally.
- Add modal concurrent-tags/notes/options preservation and Folder detached-write, failure/recovery, revision/identity and batch regressions. Existing meaningful success, cancellation, rejection and persistence assertions remain intact.

- Remove the obsolete `HostActions` class-growth allowance: extracting authoritative tag persistence reduces the class to459 lines, below its464-line baseline. This tightens the existing ratchet; no baseline or size limit is increased.


## Environment Step7 — 2026-12-07

No existing behavioral assertion removed or weakened. New `tests/test_native_environment_import.py` covers definitions, policies, raw overwrite-off state, independent commit/publication outcomes, settings failure, actual wizard callbacks, cancellation and round trips. New `persist_environment_roundtrip.json` was generated only for that new test; existing goldens remain byte-identical. `tools/crossversion_data.py` now adds Environment data, checks recognized definitions against the actual file, imports plain/encrypted exports into fresh stores, and asserts preserved host text on both builds. Its equality normalization omits the new definition field only after those explicit assertions, because old readers intentionally ignore it; all old comparisons remain.

Class-size governance: Code's exact30-line entry adds the three v3 import issue codes; AppSettings' obsolete202-line entry is removed after its serializer extraction. No baseline regeneration, API exception or broad allowance. The wizard's existing commit patch target has additive interception coverage after worker/publication separation.

Additive Unicode badge coverage verifies import validation and explicit/derived display remain at most four characters after case expansion. No existing assertion changed. This closes a shared-validator defect exposed by the Step7 import review.

## Environment Step8 — 2026-12-07

Additive `tests/test_env_grouping.py` covers pure hierarchy/count/order/pruning, unknown/alias/shared values, immutable input, real versus scoped identities, remapping, actual GTK expansion/lookup/selection and virtual-node action restrictions. Existing assertions and fourteen-column model tests are unchanged. RowKind exact20 allowance adds the specified enum value; obsolete TreeController573 allowance removed because the class is below baseline. No API baseline or visual reference changes.


## Environment Step9 — 2026-12-07

Additive `tests/test_environment_sidebar.py` covers chip composition/counts, default-omitting persistence, mode/selection/expansion restoration, empty/changed registries, lifecycle cleanup, actual Settings navigation, keyboard Space/Enter and horizontal focus visibility, and guarded drag/drop on Store and Folder backends. Existing tests/assertions are unchanged. New mapped keyboard checks deliver GDK events through GtkWindow (GTK's focused-button activation boundary); no arbitrary sleep asserts success.

Exact additive class entries: UiState122 replaces120 for two serializer hooks; SidebarView518 replaces its514 baseline via a four-line integration allowance; SettingsPageLayout98 replaces96 for showing the late-added page and navigation row before selection. Renderer, drag/drop and tree logic remain below their baselines through narrow helpers preserving old methods/patch targets. No API baseline, visual reference or test threshold changes.


## Step9 bounded layout recovery — 2026-12-07 (R4)

- `tests/test_favorites_ui.py::SmokeTests.test_themes_rtl_and_keyboard`: owner-authorized mechanical replacement of four fixed Tab presses with bounded traversal until the tree. All original header/list/tree relative-order assertions remain; additionally assert every mode/chip focus stop precedes Favorites, reverse traversal returns to search in reverse order, and no trap occurs. Existing activation, RTL and accessibility assertions remain.
- `tests/test_environment_sidebar.py`: additive density/target/label-height/hidden-spacing checks on Store and Folder; additive mapped mode Space/Enter activation with persisted UI mode, visible-host and focus assertions. New test's initial wrong attribute name corrected from `group_mode` to established `group_by`; no production behavior changed to fit it. Existing chip keyboard tests/assertions remain intact.
- `tests/test_gtkui_density.py` and the no-Favorites `GOLDEN`/binding test are unchanged. Compact minimum remains28. The geometry test still fails with visible controls; proposed adaptation requires owner approval. Empty-registry original-golden verification exists only as an external probe, not a replacement or skip of the failing test.
- No snapshot fixture/reference/tag/comparator/threshold/mask change. No additional class-growth allowance or baseline edit in recovery; existing Step9 entries remain byte-identical to the preserved starting implementation.

## Step9 owner geometry disposition and reference preparation — 2026-12-07

- `tests/test_favorites_ui.py::SectionVisibilityTests.test_absent_without_favorites_and_the_layout_is_unchanged`:
  owner-authorized exact adaptation. Preserve the existing `GOLDEN` byte-for-byte; explicitly empty the
  Environment registry for that historical case. Exercise both densities again with a populated registry,
  changing only expected stack/tree to Compact `(0,120,283,648)` and Comfortable `(0,205,283,528)`.
  Keep all header/search/footer, hidden/unmapped and removal-without-allocation-change assertions. No skips,
  broad tolerance or weakened density/keyboard requirement. Four registry/density subcases in the same test.
- Add `tests/test_snapshot_reference.py` for immutable identity, committed approval/manifest provenance,
  exact118-scene membership, reference bytes/dimensions, existing comparator failures, no fallback, and
  actual gate dispatch/failure propagation using the existing synthetic shell harness. Package Q tests
  and static enforcement are unchanged.
- Add `tests/test_snapshot_fixtures.py`: three independent renderer processes, all ten targeted scenes;
  real widget/backend state assertions and exact image hashes. Preserve local775/664 permissions,
  filenames/sizes, remote rows, messages and active/visible reconnect spinner. No production fixture hooks.


## Step9 six additional deterministic fixtures — 2026-12-07

- Extend existing `tests/test_snapshot_fixtures.py` regression; preserve every previous file-browser,
  log and active-spinner assertion. Three independent processes now inspect22 images including all
  wizard steps, rather than treating image filenames as multi-image scenario selectors.
- Assert Config Viewer full synthetic display path, real private-sandbox file and exact text-buffer content.
  Assert actual Review and Result states, fixed clock, successful Store import/counts, full generated report,
  review/result correspondence, private real report file and0600 permission, and visible Open Report.
- Assert the actual unread warning message/epoch and full workspace-path tooltip. Add exact1285x606 popover
  dimension assertion after visual review caught an initially shortened fixture path changing sheet width.
  Use a stable sufficiently descriptive synthetic path; no layout override or production change.
- Existing equality checks now cover all22 captures across three processes. Final combined selection174 PASS.
  This does not claim full-set reproducibility: the two complete sets exposed additional unauthorized
  `compact-session-light.png` activity/header volatility; strict118-image integrity remains FAIL.
- No reference-governance, Package Q, density, geometry or prior behavioral assertions weakened or skipped.


## Step9 bounded session-fixture recovery — 2026-12-07

- Add `test_session_output_readiness_in_five_independent_processes` to the already authorized fixture file.
  Its subprocess adapter observes two actual session/VTE identities, prompt text before/after rendering,
  active/inactive and actual activity states, existing controls/opacity, active180x49 grid,1920x1041 image
  dimensions and five exact PNG byte comparisons. No permanent production test hooks.
- Exercise missing-readiness timeout and both GLib-source removals, plus already-ready fast path. Readiness
  follows real VTE text and inactive-tab activity, not an arbitrary timer or forced flag.
- Correct only a newly added assertion after failure: the inactive Close control is allocated with opacity0,
  not hidden. Both controls visible, opacities1/0 are now asserted. Original failed source/log retained.
- Existing16-fixture test and every previous assertion unchanged. Final fixture tests2 PASS; separate173
  existing focused checks PASS, including37 reference-governance and17 Package Q tests. No skip or weakened
  assertion. Full mandatory gate remains deferred to approved immutable-reference bootstrap.


## Step9 owner-directed Sidebar visual recovery — 2026-12-07

- `tests/test_environment_sidebar.py`: rename the compressed-controls test to separated-controls; replace only the obsolete zero-gap and mode-container≤chip-height assertions with token-based separation and framed-segment containment. The latest owner direction expressly rejects the zero-gap layout. Preserve all target-size, text-height, focusability, hidden-registry tree-spacing and horizontal/nonwrapping policy assertions. No density or Favorites geometry golden changed.
- Add mapped focus-clearance coverage, inherited for Store and Folder: light/dark × Compact/Comfortable × minimum/400/480px; every chip's actual focused border/outline fits the viewport; full tooltip and filter selection remain. Require sufficient search/selector separation. Use bounded frame-clock completion and clean up its temporary signal/tick/deadline.
- Preserve initial failures externally. Fix the new test's missing top-level activation with `present()` before asserting real keyboard focus. No product behavior was altered to accommodate that test. The long-chip regression exposed actual label sizing based on GTK's rounded maximum digit/character metric; corrected in the widget.
- Final focused selection206 passed,2 failed: the unchanged binding28-row requirement (actual25) and previous no-Favorites geometry. No skips/waivers, golden replacement or reference changes. Owner disposition remains required; this is not a green complete gate.


## Owner-approved recovered Sidebar contracts — 2026-12-07

- `tests/test_gtkui_density.py`: change only `RealLayoutTests.test_compact_gives_the_terminal_the_window`'s complete-row minimum28→25 for its existing populated-controls1920x1041 fixture. Owner explicitly accepts70px more control area (tree846→776px) for spacing/targets/focus. All other density assertions, including host height28–30px, Comfortable geometry, terminal shares and Sidebar widths, remain unchanged. No global28→25 replacement.
- `tests/test_favorites_ui.py`: exact Compact empty GOLDEN search(12,40,259,32)→(12,52,259,32), stack(0,72,283,696)→(0,84,283,684), tree(0,78,283,690)→(0,90,283,678). Comfortable empty values unchanged. Previously approved populated stack=tree Compact(0,120,283,648)/Comfortable(0,205,283,528) are replaced by separately measured stack/tree: Compact(0,178,283,590)/(0,190,283,578); Comfortable(0,283,283,450)/(0,299,283,434). Search follows the empty-registry values. These exact owner-approved differences account for the intentional tree-top margin; no tolerance/skip introduced.
- Header/footer values, both densities/registry states, hidden/unmapped Favorites, removal without allocation change, ordering/activation/accessibility assertions are preserved. Original values above and original reports/screenshots remain historical evidence.
- `tests/test_environment_sidebar.py`: retain all existing target/focus/text assertions and add minimum30px Compact/38px Comfortable button targets, enforcing the recovered design rather than only the lower generic target floor.
- No production, snapshot-fixture, comparator, threshold, mask, reference-selection or gate change. Actual validation and reproducibility outcomes are recorded externally and in the next continuity checkpoint; an approved design is not an automatically approved reference image set.


Validation outcome:264 focused tests PASS,0 skips, including all approved density/geometry expectations; mandatory static/API/metrics/boundary/patch/alias checks PASS. No further assertion adaptation was needed. The two full candidate renders exposed separate strict-hash and tree-icon coverage blockers, retained externally; no threshold, mask, fixture or scene assertion was changed in response. Full candidate visual review stopped as expressly required on new nondeterminism.

## AAE mandatory active-reference selection — 2026-12-07

`tests/test_snapshot_reference.py::test_enclosing_gate_forwards_reference_and_failure`
now passes `--snapshot-reference=pre-refactor` explicitly for its historical case.
The same exact forwarded arguments and failure assertions remain. The owner
approved normal milestone/CI selection of the committed active image artifact;
new tests separately prove the default fails without approval. The standalone
snapshot CLI's historical-default regression is unchanged. No comparator, scene,
threshold, mask or existing geometry assertion is relaxed.

## AAE snapshot coverage and scrollbar phase — 2026-12-07

Owner-authorized fixture recovery changes `tools/ui_snapshots.py` only for the two
identified tiled Comfortable overlay-scrollbar captures and complete tree-icon
coverage. The scrollbar now reaches its actual fully visible fade-in state before
capture, with a bounded failure; production animation and visible thumb remain.
The Comfortable icon-fixture window grows1000→1094px and the crop derives from the
last expanded row, not the last row that happened to fit. This restores connecting
and shared rows/overlays and fails explicitly on insufficient viewport. New candidate
sizes are407×653 Comfortable and283×476 Compact, pending image-reference approval.
`tests/test_snapshot_fixtures.py` adds three-process checks, actual control/content
assertions, expanded-row coverage and timeout/cleanup negatives. Earlier17 fixture
corrections and their assertions remain. No production geometry, scene inventory,
comparison mathematics, masks, historical images or density contracts change.

## AAE terminal input routing — 2026-12-07

Four existing tests receive mechanical adaptations to the authorized input policy:
`tests/test_terminal_mouse.py` marks the spawned synthetic terminal connected and
asserts retrieved PRIMARY text reaches the selected split pane; it restores ended
state before checking Reconnect. `tests/test_shortcuts_ui.py` similarly uses a live
fixture and real PRIMARY text, awaits GTK delivery and checks `paste_text` after
rebinding. `tests/refactor/test_terminal_components_characterization.py` retains
active/explicit-pane assertions with supported VTE paste/control APIs; the old
`inject_terminal_control(create=True)` mock hid an API absent from VTE0.80.1, so
Interrupt now asserts `feed_child(b'\x03')`. `tests/test_gtkui_pane_clicks.py` expects
the routed middle-click Paste to be consumed, preventing a second native paste;
activation/focus/right-click/menu assertions remain. Nineteen additive mapped PTY
regressions cover the new routing, isolation and asynchronous cancellation contract.

AAE R7 connection-order adaptation: `tests/refactor/test_connect_order.py` now
asserts the exact five additive connections at their precise construction phases
(two window destroy cleanup hooks, two VTE paste-action hooks, one standalone
session-status invalidation hook). After those exact assertions it compares every
original connection in its original order against the unchanged `connect_order`
golden. Missing, duplicated or reordered old connections still fail. This is an
explicit behavioral extension for lifecycle cleanup and safe Paste, not a golden
regeneration or a generic signal exclusion. The first integrated gate's original
characterization failure is retained externally.

## Native Settings redesign — owner-authorized AAE mission, 2026-12-07

The complete Settings redesign intentionally adds dirty-draft confirmation and keeps a failed pre-commit save open. Mechanical modal harness adaptations in `tests/test_accent_ui.py`, `tests/test_tree_colors_ui.py` and `tests/test_environments_settings_ui.py` explicitly answer the new `preferences_lifecycle.confirm_discard` prompt when the original scenario intends Cancel/discard. `tests/test_environment_management.py` also returns Cancel on the next modal entry after the original failed Save; persistence, host-row, preview and notification assertions remain intact. New state tests separately exercise both discard and keep-editing responses, retry, partial publication and actual mapped dialogs. This is not a waiver of a failed write or automatic discard behavior.

The `AppDialogs` extraction shrinks the class below its original280-line baseline. Remove its now-obsolete286-line growth allowance; no baseline or allowance increases. Delegated Preferences builders retain all original methods, signatures, import patch targets and explicitly typed owned control attributes. New reusable Settings components do not alter the Host dialog's shared layout contract. Historical snapshots remain immutable; intentional Settings visual changes require separate candidate approval.

Integration retained the existing dialog-width, radius-scale and11px typography assertions unchanged. Settings now declares its1040px size through `DialogSize.SETTINGS`, keeping the original420/560/760px classes and shared density/monitor clamping. Scoped radii use existing density tokens; category text uses1em rather than0.9em, which violated the font floor at10pt Compact. The initial full-suite four failures and their focused corrections remain in external evidence. The new no-results regression also asserts that filtering cannot widen navigation. No snapshot expectation, density floor, mask, comparator, API baseline or architecture threshold was changed.

Final mapped resize/search inspection found an adaptive field retaining its38px wide-row allocation after narrowing while its stacked children required65px. A controlled probe retained27px child overflow across paint frames, search, keyboard focus and elapsed time; explicitly requesting a resize corrected it. The production component now declares height-for-width and selects orientation during measurement. The unchanged probe then records65px narrow allocations and zero child overflow before any diagnostic resize. The additive Audit regression checks actual field-child bounds after wide/narrow/search transitions, rather than relying on card padding to conceal overflow. Earlier screenshots and failed diagnostics remain external; no original assertion was weakened.

The final integrated suite exposed a latent tree restoration failure: GTK can validate additional rows after the first paint, after the old restoration had clamped and discarded its requested position. A controlled real-row CPU-cost probe reproduces1625px instead of1235px without changing the original assertion or inserting sleeps. The narrow correction retains the requested anchor and rearms restoration on extent changes; user navigation, selection, rebuild and destruction invalidate or replace it. Five additive regressions cover delayed validation, user override, keyboard/expansion, navigation before pending restoration completes, rebuild and cleanup. Original selection/scroll tolerances remain unchanged; no Sidebar geometry or renderer change. The separate pane-click X11Window initialization failure remains causally unverified: diagnostic successes are not a correction, and its original test remains intact.

## 2026-12-08 — Macro launcher milestone: RDP fixture-owned writer cleanup

The full integrated gate exposed `tests/test_rdp_session.py::SessionTabTests::test_tls_or_heuristic_never_offers_save`
failing in `TemporaryDirectory.cleanup`, with `OSError: [Errno 39] Directory not empty`.
Its behavior/security assertions had completed successfully. A controlled diagnostic
paused the real child-registry waiter immediately before saving its removed entry,
then released it at `rmtree`'s final `rmdir`: the waiter recreated `children.json`
and reproduced the exact failure without sleeps, retries or assertion changes.

The fixture now retains all processes passed through its own runtime's `track`,
destroys tabs in the original cleanup order, then stops any remaining process and
joins each waiter/output reader with bounded failure assertions before removing the
temporary directory. Merely waiting for the child PID or filtering `running`
processes is insufficient because registry removal follows child exit on a waiter.
One additive Event-synchronized regression verifies that the directory still exists
when joining an already-exited child, its final registry write completes, and no
writer remains before removal. All 15 original test methods are AST-identical;
the file's 16 tests pass. No RDP production implementation, security policy,
timeout assertion, skip policy, threshold or exception-ignore flag changes.

Evidence: `/home/farid/Documents/ophion-evidence/environment-delivery-20261208/macro-launcher/rdp-heuristic-diagnostic/`.
This test-owned resource correction does not close the broader production
child-process/lifecycle debt. Earlier failed gate and diagnostic evidence is retained.

## 2026-12-08 — Active-session close protection

The owner authorizes confirmation before live-session close and nonvisual delivery.
Legacy tests intending a confirmed close now answer the new shared confirmation
at the individual call boundary, never in a global fixture. All original assertions
and existing specialized busy-job Cancel tests remain intact.

- `tests/test_macro_launcher.py`: Confirm deliberate source close before checking launcher invalidation and delayed-activation rejection; add unittest.mock import.
- `tests/test_macro_ui.py`: Confirm class-local shell cleanup, playback target close and recording target close; preserve player cleanup and recording offer-save assertions.
- `tests/test_macro_broadcast.py`: Confirm class-local shell cleanup and intended playback target close; preserve frozen targets and playback cancellation assertions.
- `tests/test_broadcast_input_policy.py`: Confirm closed source/target and zoomed-grid rebuild operations; preserve async stale request zero-input and isolation assertions.
- `tests/test_broadcast_ended.py`: Confirm only class-local cleanup of remaining live shells. Ended-session explicit and keyboard close paths remain unpatched.
- `tests/test_local_terminal.py`: Confirm idle-shell close and shell cleanup/reaping; preserve local specialized confirm not-called assertion and busy-job Cancel response unchanged.
- `tests/test_gtkui_workspace.py`: Confirm close-to-right and close-others navigation operations; preserve exact remaining tab identities.
- `tests/test_gtkui_tile_focus.py`: Confirm intended live tab removals during layout/focus tests; preserve target identity, actual input and focus assertions.
- `tests/test_gtkui_pane_clicks.py`: Confirm inter-case live tile cleanup only; preserve pane click activation assertions.
- `tests/test_gtkui_window_flows.py`: Confirm deliberate duplicate-session close and connecting status-dock close; preserve labels, current identity and dock ownership assertions.
- `tests/test_statusbar_height.py`: Confirm notebook cleanup. Setting session_active false does not clear the synthetic CONNECTING state; preserve original geometry/state setup.
- `tests/test_ssh_keys_use.py`: Confirm class-local cleanup of synthetic localhost SSH key sessions; passphrase and login assertions unchanged.
- `tests/test_host_key_banner.py`: Confirm class-local cleanup of synthetic localhost host-key attempts; specialized key trust/refusal assertions unchanged.
- `tests/test_hostkey_unknown_password_hosts.py`: Confirm class-local cleanup of synthetic localhost password/key sessions; trust, cancellation and credential assertions unchanged.
- `tests/refactor/test_broadcast_characterization.py`: Confirm intended close-current action while retaining wrapped SessionPage.confirm_close call count and immutable golden assertions.

`test_macro_ui.py` also restores its application-wide detailed macro accelerators
after the collision test. Its Ctrl+Shift+C macro survived window destruction in
the shared Gtk.Application and intercepted the subsequent clipboard test, opening
a master-password dialog. The same two-test sequence stalls before cleanup and
passes after it; original behavior assertions are unchanged.

New close, shutdown and spawn regressions cover Cancel, native keyboard/buttons,
all-or-nothing confirmation, lifetime changes, reentrancy, resource cleanup and
late asynchronous completion. The now-obsolete SSHManagerWindow 728-line allowance
is removed after shutdown extraction shrinks the class below its original baseline.
No assertion, API baseline, ratchet limit, security format or visual control is weakened.

Detailed AST preservation and failed-attempt evidence: `/home/farid/Documents/ophion-evidence/environment-delivery-20261208/close-protection/`.

The mixed RDP embed/resize/screenshot test is mechanically split through a shared
context manager: all original statements and assertions, in order, remain in the
original screenshot test. A new nonvisual test exercises the same embedding,
resize, focus and disconnect assertions without the three PNG statements. CI
retains both tests. The mission-only external runner excludes actual UI capture
and pixel-validation cases under the owner's explicit exemption; repository gate
and skip policies are unchanged. Synthetic artifact/comparator unit tests remain
included because they test integrity and comparison logic, not application visuals.

`tests/refactor/test_terminal_components_characterization.py` now creates a real
secondary VTE pane with spawning stubbed before delivering its child-exited event.
The old fixture passed the primary terminal into a secondary-only handler. All
original log, deferred cleanup and exactly-once assertions remain unchanged; the
new production identity guard correctly rejects unrelated/stale pane events.


## 2026-12-08 — Workspace overflow removal

The owner explicitly removes the visible Workspace overflow. The existing
accessibility test replaces its visible More-actions name expectation with absence
from both header widget trees, plus a detached/hidden/non-focusable check for the
API-preserved lazy accessor. All other accessibility assertions remain unchanged.
One additive window-flow regression verifies identical Host/child-Folder/parent-
Folder menu specifications after Sidebar collapse/restore, native popup-menu signal
routing, and retained Connect, Details and Activity action dispatch. No screenshots,
visual assertions, comparator changes or reference updates are introduced.


## 2026-12-08 — Host configuration redesign

`tests/test_rdp_dialog.py::HostDialogTests` (the existing validation navigation
case) changes only the expected page for a forbidden RDP extra argument from
`rdp` to `rdp_connection`, where that field is actually located. This implements
the owner's explicit invalid-field navigation requirement. Validation rejection,
secret redaction and all remaining assertions are retained. The GUI case is not
executed under this mission's explicit exemption; it remains part of normal CI.
New non-GUI tests cover detached metadata/identity, backend writes and failures,
notes format validation, form orchestration and truthful credential partial outcomes.
No comparator, baseline, allowlist, threshold or CI test selection is changed.


## 2026-12-08 — Inventory Activity Rail

No existing functional/visual assertions, test skips, fixtures, snapshots or CI
selection are changed. Additive nonvisual tests cover pure Favorites/Tags projection,
identity/count deduplication, virtual-group action safety, session-local view history
and scoped Folder rename keys. The obsolete class-growth allowances for
`RowKind` (20) and `SidebarView` (518) are removed because focused extraction brings
both within their original baselines; no size baseline or permission is increased.

Old embedded-Favorites presence/height goldens and old horizontal selector/header
geometry intentionally describe the superseded UI. They remain intact, unexecuted
under this mission's exemption. A future owner-accepted replacement should assert
permanent rail navigation, one contextual tree, independent history, unchanged
content readability/focus clearance and contextual chips. Do not weaken unrelated
density, terminal-space, renderer or reference-integrity contracts.


## 2026-12-08 — File Transfer Workspace redesign

No existing tests, assertions, skips, fixtures, CI selectors, architecture allowances
or visual artifacts are changed. Two additive GTK-free modules provide 46 cases for
truthful security/availability presentation, job states/actions, existing conflict
choices and delayed Properties result cancellation. The focused integration run
also retains existing in-memory transfer, filesystem helper, settings/parser/log,
API/architecture/alias/patch-target and stylesheet-source checks. No GUI-driven or
network-backed tests run under the explicit owner exemption.

Intentional UI changes require future consolidated reference maintenance for file
panes, tools, table/header surfaces, security wording and transfer/properties/conflict
presentation. Existing screenshot and interaction assertions remain for normal CI;
no current visual/full-gate acceptance is implied by the nonvisual checkpoint.


## 2026-12-11 — Eight management and operations tools

Seven additive nonvisual modules provide 275 cases: management metadata (22),
key/tunnel metadata (22), deployment (40), Host moves (56), export scope (47),
export submission (28), and command/target presentation and lifecycle (60).
Fixtures use synthetic metadata and temporary inventories or plain service doubles.
AST harnesses execute exact orchestration methods without constructing GTK objects.
The disjoint integrated existing selection adds 126 credential/trust/key/tunnel,
command report/history, export/destination, stylesheet-source and compatibility cases.
All 401 pass with zero failures/skips. No existing test/assertion, fixture, skip,
ratchet, baseline, patch target, CI selector or reference artifact is changed.

GUI-bearing modules and network-backed engine/deployment tests were deliberately
not collected under the explicit owner exemption. This is not a skipped-test pass:
interactive, rendered, visual and real-operation behavior remains owner-deferred.
Intentional scene changes cover all eight managers/workspaces and related editors,
confirmation/configuration/report surfaces. Existing UI/reference assertions remain
for normal CI and future consolidated owner-approved maintenance. No complete-gate,
snapshot, visual or remote-CI acceptance is implied.


## 2026-12-11 — Management GTK API correction

Add six metadata-only contract cases for the shared management helper's GTK method
calls. GIRepository reads the GTK3 typelib without importing GTK, creating widgets
or initializing a display. Parent/interface traversal avoids confusing inherited
methods with missing APIs. The new check fails for the owner's reported
`set_enable_grid_lines` error and passes with GTK3 `set_grid_lines`. Existing
assertions and GUI tests remain unchanged. This check is not UI acceptance.


## 2026-12-12 — Quick Connect credential picker correction

Add `test_credential_picker_state.py`: metadata-only selection/search/clear/rename/
removal/compatibility transitions, duplicate names and invalid IDs, synthetic large
collections, exact source-isolated dialog/picker callbacks, submission eligibility,
closed-owner and idle cleanup, native GTK3 typelib methods and scoped-style contracts.
No GTK widgets/init or owner credentials. Existing assertions, fixtures, exclusions,
GUI tests, API/architecture baselines and CI are unchanged. The integrated focused
selection reports 143 passes and zero failures/skips; visual/interactive acceptance
is explicitly owner-deferred. Mandatory checks include one transient mypy exit139,
retained in external evidence, followed by the identical successful invocation.


## 2026-12-12 — Quick Connect PyGObject constructor regression

Add one nonvisual regression to `test_credential_picker_state.py`. It source-loads
the installed TreeViewColumn Python override constructor and uses plain ports to
reproduce keyword-to-renderer-attribute dispatch. The old cell_area keyword fails
with the owner's exact missing-renderer TypeError; `new_with_area` passes and
preserves vertical renderer bindings. No widgets or GTK initialization. Existing
assertions remain unchanged; 144 integrated focused tests pass. Typelib method
existence alone does not validate PyGObject's overridden constructor signatures.

## UI architecture recovery — 2026-12-12

Four additive pure suites; no existing tests/assertions, architecture allowances,
CI requirements, security invariants or visual references changed:

- `test_layout_policy.py`:19 cases for authored/local label limits and restoration,
  owned scrolling/work-area bounds, conditional visibility/focus/packing, coalesced
  callback teardown and word-boundary native image-button labels.
- `test_management_recovery.py`:19 cases for live token bounds, safe min/max order,
  text-aware credential viewport, owned-scroll adoption, deployment expansion,
  literal Macro tooltips and installed GTK API metadata.
- `test_configuration_recovery.py`:18 cases for current-page/scroll ownership,
  retained widget/hidden state, registered footer identity, HostPicker Enter and
  stable IDs, existing reversible form-label policy and GTK metadata.
- `test_shell_recovery.py`:19 cases for complete plain status values, RDP text
  bounds, tab font/density updates and idempotent geometry writes.

Tests execute source-extracted functions against strict/plain ports or inspect
installed typelibs; no GTK initialization/widgets or mapped allocation. Synthetic
identity/authentication/persistence/lifecycle/security regressions are reused.
An integration run exposed the pre-existing forbidden Run Command runtime import
cycle:1 failure/677 passes. Fixing module ownership made the unchanged architecture
membership test pass; no baseline relaxation. Subsequent integration:678 passes,
zero failures/skips. Final revision, exact commands and extra import commit checks
are recorded in the external recovery evidence and development state.

These passes do not establish UI startup, native allocation, focus/assistive use,
font/translation fit or visual acceptance. Existing mapped/visual tests remain
unchanged and unexecuted under the current authorization boundary.


## Final UI validation — 2026-12-12 (provisional, gate not green)

The owner authorizes the full gate, synthetic GTK geometry and candidate generation.
`test_layout_policy.py` retains every assertion and parameterizes the existing
visibility/focus test over direct and nested registered footer ownership; mocks now
provide the actual parent-chain contract. No baseline or expected result is relaxed.
New `test_recovery_geometry.py` with `recovery_geometry_fixture.py` measures real
mapped controls, scroll reachability, keyboard focus and owned callback cleanup.
The integrated56-case run reports46 PASS/10 FAIL, zero skips: eight Run Command
height cases and two Comfortable SSH Keys cases remain failures. Keep these assertions.
The tested bounded footer, saved-filter and recording-status fixes need focused
owner reacceptance; the original34-item acceptance applies to3d26e2b only.

New `test_recovery_snapshot_fixtures.py` covers opt-in64-scene inventory, synthetic
public metadata/operation guards, exact scroll restoration on success/failure and
16 actual dialog captures. The existing118 scenes remain unchanged. The capture
harness uses Gtk.Container.add to avoid calling a dialog's domain Add action and
triggers a native overlay-thumb fade by a one-pixel scroll restored in finally;
readiness predicate, thresholds, masks and approved artifacts are unchanged.
External evidence: `/home/farid/Documents/ophion-evidence/ui-final-acceptance-20261212/`.
Full regression/security/performance/visual failures are retained separately; these
new focused checks are not a substitute for mandatory final acceptance.

## Engineering stabilization — 2026-12-12

The owner explicitly authorized reconciliation of obsolete test composition with
approved product contracts. Original node names remain, including historical names
mentioning combo boxes and embedded Favorites. The original72 failures and 3 blocked
modals remain in external evidence; a passing replacement does not erase them.

| Tests | Original intent and obsolete assumption | Current behavioral coverage |
|---|---|---|
| Environment Sidebar, Environment Settings, Favorites, Sidebar toggle | Filtering, independent view state, keyboard/spacing and favorites; assumed global Environment controls and embedded Favorites | Dedicated Activity Rail views, both backends, exact approved outer/rail widths, native row-kind geometry, independent selection/expansion/search, favorite identity and actions. Existing timing and target-size bounds remain. |
| Child-group chooser, tree icons, color keys, collapsed Sidebar, favorite moves | Destination choice and metadata retention; used flat controls or tuple-only picker mocks | Real hierarchical snapshots, captured authoritative Destination, explicit selection, writable validation, staging/cancel, native icons, unchanged color/favorite/environment/credential metadata. |
| Window flows and transfer integrations | Temporary SSH/SFTP dispatch and URL password rejection; patched obsolete PromptDialog | Real QuickConnectDialog request and controller validation through bounded modal responses; no unintended Inventory write or connection on cancellation. |
| Local Terminal, native export, New Host | Existing navigation and privacy; assumed plain menu labels, hidden protected-export notice and old destination title | Native child labels, truthful protected/unprotected privacy text and conditional fields, approved destination wording; existing dispatch/default/validation assertions retained. |
| Macro UI and launcher | Encrypted recording lifetime and tooltip data; assumed replacing a retained draft and markup tooltip column | Documented retry/confirmed-discard lifecycle, retained exact steps on declined unlock/discard, released recorder on confirmed discard; native plain-text tooltip query, including markup-like names. |
| Spawn golden, authentication, terminal characterization, spawn-close safety | Spawn/security and secondary lifetime; passed a primary terminal or Mock widget and assumed synchronous spawn | Actual mounted secondary GTK/VTE owner, bounded event-loop synchronization, original argv/environment/PATH checks, explicit approved auth sentinel, exit/PID/stale-callback isolation. Golden artifacts remain unchanged. |
| Multi-run engine and fake SSH server | Concurrent execution results; cold alias import and unowned accepted channels could fail first | Deterministic cold-import contention, original patchable connector boundary, strong fixture channel lifetime through exec, bounded event synchronization. Command/output/result assertions remain. |
| Snapshot fixtures | Three-process byte equality and complete state | Native overlay-scrollbar readiness with exact adjustment restoration; capture popover ownership regression. The old tree-crop dimension assertion remains pending explicit owner disposition. |

The disabled Activity Rail selector now uses `text_disabled` rather than
`text_faint`; both palette values are byte-identical. The existing faint-color
allowlist is unchanged; added checks distinguish enabled and disabled roles.

New `test_operation_geometry.py` supplements the unchanged frozen recovery and
dialog-sweep assertions with full action-height/focus reachability, editor/output
allocation, stream/search retention, live density, inspector scrolling and forward
draft/validation checks. Hidden-action negative controls must fail these checks.
`test_presentation_work.py` verifies Destination selection/model/expansion retention
without redundant rebuilds and unchanged-versus-changed Settings preview rollback.
These work-count assertions supplement, not replace, mandatory timing thresholds.

`test_benchmark_evidence.py` verifies optional `OPHION_BENCH_REPORT` recording of
all seven alternating reference/current rounds without changing repeat count,
10%/5ms rules or exit status. Existing benchmark and snapshot baselines, comparator,
masks, architecture ratchets and security assertions are unchanged.

Per-node original/replacement purposes, exact assertion diffs, source hashes,
positive runs and deliberate negative controls are retained under
`/home/farid/Documents/ophion-evidence/engineering-stabilization-20261212/`.
Final integrated results and remaining approval boundaries belong in development
state; focused passes alone do not establish a successful mandatory gate.

The first stabilization gate exposed a further SSH Keys case: its longer synthetic
TMPDIR made the wrapped storage-location status consume three lines and exceed the
unchanged 652px ceiling. Four additive long-location cases retain the height/width,
table/inspector, action, exact text, tooltip and accessible-name checks. The status
now ellipsizes one visual line while retaining the complete non-secret value.
The existing new inspector-reachability test still requires its whole final field
to be contained; it first uses native `Adjustment.clamp_page` to reveal that field
instead of assuming absolute scroll-end aligns the field above bottom padding.
An oversized-field fault still fails that exact containment assertion, and restoring
the old wrapped status fails the unchanged height bound. Frozen recovery geometry
and dialog-sweep assertions remain unchanged. Evidence: `gate-diagnosis/geometry-*`
and `geometry/longpath-*` under the same external directory.


The second stabilization gate completed the full suite but exposed five additional
integration failures under its long synthetic TMPDIR. These are separate from the
original 75-node register. Private ssh-agent sockets exceeded the platform pathname
limit; old fixtures did not assert successful startup. The shared test helper now
uses a private 0700 short socket directory, requires a live empty agent before
publishing SSH_AUTH_SOCK, fails on startup/timeout, and reaps the process with bounded
cleanup. Key/data fixtures retain their original isolated directories. Startup and
cleanup fault cases preserve the negative tests' security meaning.

OpenSSH's installed prompt format displays only the first 100 bytes of a key path.
The two login fixtures had 126-byte paths: Ophion correctly refused their truncated
identity, so they never exercised the intended successful login or once-only retry.
Those positive fixtures now use a short private key directory; their original
assertions remain. A real synthetic SSH regression verifies that a long truncated
prompt requests no saved secret, feeds nothing, opens no session automatically, and
still permits explicit manual entry. The exact-identity guard and anchored prompt
parser are unchanged. Evidence and fault controls are in
`security-lifecycle/gate-followup/` under the stabilization evidence directory.

## Targeted closure: native menu fixture and installer validation — 2026-12-13

`WindowFlowTests.test_inventory_menus_remain_accessible_without_header_overflow`
retains its Host/group menu, Sidebar-toggle and action assertions. Its old hidden
WindowSandbox tree could not supply native row geometry: the original case exits
133 with fatal GTK criticals. The fixture now maps the same real tree using bounded
event-loop synchronization, verifies a realized native window and positive selected
row rectangle, and asserts the exact `popup_at_rect` anchor/gravity with no fallback.
The complete 11-test class passes under fatal criticals. An injected generic-menu
fallback fails the native-anchor assertion; no product guard or diagnostic suppression
was added. This is fixture validity, not a change to menu behavior.

The existing installer ShellCheck assertion is unchanged. Owner-authorized isolated
ShellCheck 0.10.0-1 provisioning verifies the Debian signed release, Packages record
and downloaded package hash; it adds no runtime dependency. A local array rename in
`install.sh` removes two warnings without altering the manifest or install/uninstall
behavior. All eight installer tests execute and pass with no skip. Exact commands,
source hashes, failed original runs and the negative control are retained under
`/home/farid/Documents/ophion-evidence/targeted-closure-20261213/menu-fixture/`
and `tooling/`. Final integrated validation remains a separate requirement.

## Targeted closure: Activity Rail crop and connecting phase — 2026-12-13

The owner authorized migration of the historical tree-only crop dimensions. The
old 283/407-pixel width assumed the entire Sidebar was tree content. The approved
Activity Rail contract reserves 37/57 pixels inside the existing 283/407-pixel
paned allocation. The replacement derives 246/350-pixel content widths from the
documented total, handle and rail tokens, independently of the measured allocation.
Height derives from the fixture's 15 visible rows, default 30/41-pixel pitch,
6/20-pixel top gap, two 3/7-pixel root gaps and existing eight-pixel overlay clearance:
470/657 pixels. Native font, renderer request, separator, every row rectangle,
root topology and all eight Host states must satisfy that independent contract.
Both themes and all three independent processes retain exact byte comparison.

An additional capture defect was established: the real connecting badge's
quantized pulse phase caused 54 differing pixels despite identical geometry. A
fixture-local draw handler now pins only that phase, retaining native animations,
connecting state, paint and timer ownership. Repeated preparation is idempotent;
mapped paint and destruction cleanup are asserted. A deliberately delayed render
reproduces identical bytes; removing the pin fails the phase assertion. Wrong
native width, extent height, missing rows and truncated PNG dimensions also fail.
The four-file capture/reference batch reports 109 PASS with no skips. All 118 legacy
and 64 supplemental scenarios, approved artifact bytes, comparator, masks and
thresholds remain unchanged. The new captures do not constitute reference approval.
Evidence: `/home/farid/Documents/ophion-evidence/targeted-closure-20261213/tree-crop/`.

## Targeted closure: Inventory projection work — 2026-12-13

New `test_inventory_performance_contract.py` cases preserve both backends, scoped
and unscoped first-match identity, native model replacement and external
insert/delete/reorder/change invalidation, signal destruction, detached row fields
and Host object identity. They also compare 7,728 icon input combinations, dynamic
protocol registration/replacement/removal and immutable descriptors. Empty
selection still clears the selection; it avoids a meaningless whole-model lookup.
Every required metadata callback and all six observed search rebuilds remain.

Measured work removed includes repeated ungrouped Environment traversal, repeated
selection scans, native GValue construction and immutable icon/enum allocation.
The index belongs to one completed population and invalidates on external native
changes; it does not cache secrets, authority or manager snapshots. Native stores
retain the fallback search. Existing 297 focused regressions pass; the later
103-test phase-two batch also passes. Ten fault families detect wrong identity,
stale indexes, shared row state, lost native Host values and icon semantics.
Initial invalid fault injection exited139; its corrected typed injection fails
the intended assertion. This failed diagnostic remains in the external evidence.

The five preliminary phase-one medians improved from 195.1/253.0/342.8/611.1/975.9
to 166.1/224.6/339.6/523.0/819.1ms for rebuild, refresh/rebuild, add, move and search.
These are focused measurements, not paired-threshold acceptance. Final full-gate
performance and integration remain pending. Evidence:
`/home/farid/Documents/ophion-evidence/targeted-closure-20261213/inventory/`.

## Targeted closure: configuration construction and capture work — 2026-12-13

Configuration pages now construct their final shared-header presentation directly;
plain SettingsPage retains its inline heading. Navigation creates its final row
with grouping metadata before insertion and reuses unchanged category headers.
New construction tests preserve first selection, dynamic ordering/filtering, draft
values, descriptions, accessibility and page visibility. The exact class-growth
allowance tightens SettingsPageLayout from98 to96; no limit expands.

Destination snapshot ancestry is reused only within one fresh snapshot. Tests
retain UUID/source/connection identity, direct Host counts, arbitrary row order,
all-branch cycle/orphan rejection, changed destination rejection and Folder
semantics. Existing select-in-place, pending-search and ancestor-only expansion
corrections remain unchanged. The source still performs required authority reads.

Store Environment capture avoids intermediate plain HostValue allocations while
retaining complete key/value extraction before permission callbacks. Connection
identity, raw metadata, ownership and permission guards still evaluate for each
Host in the same order. The snapshot import alias remains patchable; Folder
capture retains its existing path. New tests exercise callback-induced mutation,
reconnection, permission changes, foreign identity and stale writes. Public
signatures, serialization and mutation policies are unchanged. Exact focused
checks, fault controls and construction measurements are retained under
`/home/farid/Documents/ophion-evidence/targeted-closure-20261213/dialogs/`.
Final paired performance and uninterrupted integrated validation remain pending.


## Sidebar resize input/allocation recovery — 2026-12-13

No existing test assertion, reference geometry or threshold is changed.
`test_sidebar_resize.py` adds 20 parameterized native XTest cases across both
Light/Dark themes, Compact/Comfortable densities and both synthetic backends.
Assertions cover nine-pixel input/cursor/edge detection, one-pixel layout gap,
precise drag/reversal/fast motion, native minimum/maximum allocation, header
alignment, retained search/selection/expansion/model/terminal/scrollback/Broadcast
state, no rebuild/save per motion, keyboard handling, collapse/restore, font
changes, unmap cleanup, constrained Workspace and checked shutdown/new-window
width restoration. Motion injection accounts for native display scale; waits use
actual frame ticks and bounded existing event-loop polling.

Search setup waits for its actual `search-changed` signal before monitoring resize
side effects. Startup restoration is checked at normal width because the existing
<1100px narrow policy intentionally changes width. Earlier failed fixture runs
are preserved externally; meaningful drag/rebuild assertions remain unchanged.
Four external in-memory fault controls restore the original clamp/restore,
compressed handle motion or one-pixel CSS and require assertion failure.
No mocked `set_position` is presented as mouse evidence. No screenshot generation.


## 2026-12-13 — retire unsafe password-change inference

Owner explicitly forbids general terminal-input capture, inferred remote success
and credential writes without consent; architectural blocking is an authorized
outcome. This supersedes the old heuristic characterization, not ordinary login
save consent or authentication security assertions. No tests are deleted/skipped.

| Existing tests | Original assumption | Replacement security purpose |
|---|---|---|
| `test_password_change.py`, seven nodes (historical names retained) | New/retype matching, expiration and backspace reconstruct a candidate; success text accepts it | All seven conversations retain no candidate; mismatch/rejection remain fail-closed. |
| `test_gtk_terminal_helpers.py`, observe/poll/key nodes | Typed input staged; success text persisted; key payload cached | No staging/persistence/input cache; ordinary input observer still receives exactly the original payload. Auth-failure retry remains unchanged. |
| Terminal characterization stage/finalize and persistence nodes | Three-second fallback saves without remote proof; handler/fallback store writes and exception logging | No timer, commit listener, handler or fallback write; clear stale state without secret-bearing logs. The unused legacy store helper also rejects; ordinary consent uses the separate `save_host_password` service. |
| `test_password_recovery.py`, in-session change node | Inferred change updates private password | Reject request; private/shared/legacy passwords unchanged. Existing explicit save, unlock and failure tests unchanged. |

`test_password_change_boundary.py` adds untrusted expiration/sudo/MFA/key/master
prompts, secret-free representation, stale callback cleanup, exact shared records,
rebind/deletion/newer secrets and no provider entry. These prove refusal, not an
implemented password-change state machine or successful remote synchronization.
External fault controls restore the original tracker, stage timer, controller
write and legacy write helper separately; the corresponding revised assertions must fail. Evidence is
`/home/farid/Documents/ophion-evidence/ssh-password-change-20261213/`.


## Forced SSH synchronization corrective fallback — 2026-12-13

Additive tests only: `test_credential_sync.py` covers encrypted compare-and-replace,
lock failure, identity/provider/metadata conflicts, uncertain outcomes and two
processes competing for one secret. `test_credential_refresh.py` covers future
cache refresh without transport replacement and stale File Transfer completion.
`test_password_sync_integration.py` drives real VTE spawn/output/exit with a
synthetic PTY Debian conversation, then explicit manual entry and consent; tests
also reject stale username/generation, missing consent, deletion/modification,
spoofed output, dismissal and secret leakage. `test_password_sync_geometry.py`
checks mapped native dialog bounds/default/keyboard-close/cleanup in both themes,
densities and two font settings. Existing assertions, baselines and security
policies are unchanged. Intermediate new-test failures and exact final validation
are retained under `/home/farid/Documents/ophion-evidence/forced-password-fallback-20261213/`.

The initial clipboard probe incorrectly required GTK PRIMARY ownership to remain
unchanged; native masked selection legitimately exports bullets. The corrected
assertion prohibits the actual old/new secret, while copy/cut must preserve the
ordinary Clipboard marker. The initial Escape test omitted dispatch of GTK's
queued close action; it now waits for actual destruction with a bounded event-loop
predicate, retaining clearing/no-write assertions. Neither change relaxes an
existing product test. An initial collection command used the wrong patch-target
test path; no tests ran, and the command/error are retained separately.


Final cache-lifetime follow-up retains the existing File Transfer Endpoint rather
than discarding it. Only the factory for new backend authentication reads the
refreshed password; existing idle/live connections, limits and job ownership stay
intact. New tests use real Endpoint acquire/release and Event-synchronized in-flight
factory execution. The newly added tests' interim `endpoint is None` expectation
was replaced with stronger identity, usable-pool, fresh-new-authentication and
cleanup assertions. No pre-existing assertion was changed. The real FileBrowser
completion regression also checks that an invalidated old completion cannot close
the preserved pool or restore an old save offer.


## Connection failure lifecycle recovery — 2026-12-13

Four additive files cover actual connector/VTE/controller completion, mapped native
error dialogs, unchanged close/shutdown protection and shared-host/split Inventory
projection. Synthetic timeout exceptions travel through the real Paramiko worker,
queued error/abort callbacks and application presentation. VTE output/child-exit
signals and synthetic spawn completions exercise the native boundary; these are
not production-network or real-timeout end-to-end claims. Fault controls restore
interactive cleanup, omit final state, duplicate notifications, accept old bridge
completion, infer state from translated copy and authenticate after cancellation;
each must fail a behavioral assertion. Worker controls additionally cover dialog
policy, live resources and actual split-terminal destruction.

One existing fixture is corrected in
`test_password_recovery.TabFlowTests.test_dont_save_keeps_it_for_the_tab_only_and_never_asks_again`:
the old `_set_status("Disconnected", False)` left its synthetic child PID alive.
It now delivers the existing `_on_child_exited(..., 0)` boundary before reconnect.
All password-retention, spawn-environment and no-repeat-save assertions are unchanged.
This preserves live-PID reconnect protection instead of allowing replacement before
old child cleanup. No tests, security assertions, thresholds or baseline artifacts
were removed, skipped, relaxed or rewritten. Historical failed runs remain under
`/home/farid/Documents/ophion-evidence/connection-failure-20261213/`.


Additional integration reconciliation preserves the original intent explicitly:

- Terminal attachment characterization now invokes the registered close callback
  and verifies both current-client dispatch and rejection after client replacement,
  instead of requiring the old unguarded bound-method identity. All bridge arguments,
  start, focus, status, cleanup and resource assertions remain. Attachment-error
  logging must retain the exception type and exclude arbitrary exception text.
- The prior password-sync PTY fixture now expects FAILED for its three actual nonzero
  authenticated exits, and UNKNOWN for clean exits. Its no-automatic-dialog/no-write
  assertions are unchanged. Manual fallback remains available after resource-free
  UNKNOWN or FAILED outcomes; an additive test proves a surviving PID blocks entry.
  Independent verification, exact Credential binding, default-deny consent and
  encrypted conflict checks are unchanged.
- The real XTest toast probe first verifies the new requested modeless error dialog,
  explicitly dismisses it and verifies unchanged tab identity, then performs the
  original toast/underlying-widget click audit. The no-grab/no-extra-window assertion
  applies after that explicit Dismiss. Toast visibility, click-through, dismiss and
  native input assertions remain; no input is hidden behind an undismissed dialog.

The longer requested action labels exposed native Gtk.ButtonBox homogeneous minimum
width at font14. Local per-button natural allocation follows the existing password
Dialog policy; the original 640x480 work-area limits and all keyboard/action geometry
assertions remain unchanged.


The XTest follow-up exposed an independent probe timing assumption: an unrelated
transient Opening toast expired between pointer motion and button press, moving
the sticky error by54px. Native diagnostic logs record before/after allocations
and actual event targets. The probe now dismisses only non-error notifications and
waits for actual Revealer completion before measuring error-text/dismiss coordinates.
Its existing real-pointer no-pass-through assertion remains unchanged, with an
additional settled-layout assertion. No toast product/input-shape code was changed.


Two existing terminal input characterization fixtures now establish Connected
through `_set_status` instead of setting only the resource-active boolean while
leaving CONNECTING with no child. The explicit secondary-terminal test binds its
existing test double as the owner's secondary VTE as well as listing it in
`_terminals`. All feed/reset/paste/interrupt/no-active assertions remain unchanged.
These valid ownership fixtures preserve the new rejection of foreign panes and
prevent authentication input from becoming peer command input. Additive raw-PTY
native-key, clipboard, stale-generation and inbound Broadcast/Macro tests cover the
new Connecting route independently; the original blocked-key condition is retained
as an assertion-failing run.


The loopback unreadable-server test now expects **Connection refused** instead of
unclassified **Connection failed** for its deliberately closed local port. It still
requires no password prompt, no known-hosts file, and the safe explanation that the
server key could not be read. Native preflight now shares the final failure/dialog
path; no credential is sent. Additive tests preserve strict trust decline and reject
a declined modal response after a newer generation starts. The host-key detection
helper retains its specialized banner and identity data, while its caller alone
publishes the final failure notification (one ERROR, generic retry forbidden).

For linked SSH configuration, two rejection fixtures previously required
failure for a valid user option with a trailing comment and a quoted identity
filename containing a hash. The same pre-inspection and private-file
assertions now exercise forbidden SetEnv and LocalCommand directives. The
formerly rejected syntax has positive tests comparing effective options with
OpenSSH. The FIFO rejection assertion includes its newly identified source.
Two saved-Inventory Connect cases additionally verify the hash-containing
Known Hosts path through a loopback bastion and the destination's isolation
when bastion authentication fails.

Two linked-route tests that assert manual password entry and zero reads now
select an unreviewed client's manual fallback explicitly. Their existing
transport and credential assertions still run. The same destination UUID
also exercises automatic direct and linked login on the reviewed client.
The linked launcher suite uses production credential lookup, real OpenSSH
processes, a headless VTE PTY and loopback SSH servers.
