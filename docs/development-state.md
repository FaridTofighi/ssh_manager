# Ophion development checkpoint

Updated: 2026-12-05. Branch `feature/environments`; HEAD `33867cd7c8cab1d04f389e7a39712fb2b46cd1af`.

**Current outcome: Package A BLOCKED; current technical gate is green; historical Relay disposition remains pending. Latest final UX checkpoint is at the end of this document. Earlier checkpoints remain historical evidence.**

## Authority and authorization

Read [AGENTS](../AGENTS.md), [complete master contract and separate authorization](engineering/master-contract.md), [original Environment v3](specifications/environments-v3.md), [architecture](architecture.md), [UI architecture](ui-architecture.md), and [Relay](ui-design-system.md).

Approved execution: **P (governance) → V0 (rendered product characterization) → A (filter recovery)**. P and V0 precede implementation. A proceeds only if V0 limitations permit meaningful filter/sidebar validation. B/C/D/E/F/Q/G6–G11, commits, pushes and releases are not authorized. If a mandatory gate is blocked out of scope, investigate/report and stop.

## Preserved starting state

- Pre-existing source edits: `ophion/gtkui/controllers/tree.py`, `tree_controller.py`; do not overwrite/revert them.
- Preserved untracked reports: [initial audit](phase-0-engineering-audit-2026-12-03.md), [review](phase-0-audit-review-2026-12-03.md), [final reconciliation](phase-0-final-reconciliation-2026-12-03.md).
- `.github/workflows/tests.yml` exists and is unchanged; no restore action required.
- P creates only root AGENTS, master-contract, original specification, this checkpoint and the product guide. V0 adds `docs/ui-ux-baseline.md`; screenshots remain outside the repository. A expected paths are exactly final reconciliation §6 plus this checkpoint and its validation report.

## Stage and defect inventory

Original §12 stages: 1 model/registry/settings **partial**; 2 theme/display **partial**; 3 settings **partial**; 4 combo/bulk/folder **partial**; 5 filtering **incorrect/interrupted**; 6 export definitions **not implemented**; 7 import definitions **not implemented**; 8 grouping core **not implemented**; 9 sidebar/grouping **not implemented**; 10 production safety **model/settings only**; 11 docs/final validation **partial**. Existing metadata transport is not completion of stages6/7.

Confirmed prior defects: filter keyword TypeError; reveal missing-import NameError; stale plans overwrite newer values; path reuse can target replacement ID; failed folder mutation can leak into a later successful write; incomplete failed/missing outcome reporting; swallowed settings-save failure; rename at alias capacity loses an alias; controller constructs SetEnvironmentDialog contrary to documented boundary. CSS namespace collision demonstrated; actual multi-window visual consequences, stale callbacks/destroyed owners and main-thread write latency remain unverified risks.

The grouping mockup remains unavailable. No complete current full-gate, cross-version, benchmark or packaged validation exists. **No verified green checkpoint for the current Environment working tree.** Historical baseline `901f5d5`/spec statement1901 passed1 skipped is not a freshly validated green point.

## Decisions and evidence

Approved A: exact legacy `filter_host(host, terms, favorite=None)` and `search_reveal_keys(rows, query, terms, favorite=None)`, including annotations/defaults/module attributes; explicit resolved functions with one authoritative implementation. Mechanical feature test migration allowed with assertions preserved and test-edits record. No API baseline or allowlist changes.

Future directions accepted in principle only: stable identity/stale rejection, truthful partial writes/detectable saves, alias/raw-metadata preservation, existing noneditable ComboBox, synchronized window registries through app Settings, existing TaskRunner, narrow dialog relocation, mandatory static gate after A, measured performance and visual/UX acceptance.

Prior evidence (not rerun during governance creation): focused model/host/tree39 pass1 fail; GTK settings/combo37 pass; boundary/theme/tasks53 pass; API/metrics checks pass; Ruff0.14.2 F401/F821 fail; mypy1.18.2 eight files pass. Exact commands/limitations are in final reconciliation §2.2. Sixteen prior snapshots at `/tmp/ophion-phase0-visual-_9ebda21`, seven inspected, no approved comparison. New V0 evidence must supersede this limitation explicitly, not erase history.

## Current checkpoint

Package P **complete**: source archives extracted directly from exact user messages in the local task transcript, with all75 master sections and all15 v3 sections verified. SHA-256 equality to original bodies passes; duplicate master messages match. Complete current authorization is preserved separately as an amendment. Local links in AGENTS/state/product guide resolve. Scope/precedence reviewed: later P→V0→A authorization supersedes original read-only Phase0 boundary only for approved work. All three report hashes and both pre-existing source-file hashes unchanged. No implementation edits by this execution yet.

Earlier V0 checkpoint (superseded below): **V0 BASELINE BLOCKED** pending approval of the temporary characterization driver proposed in [UI/UX baseline §16](ui-ux-baseline.md#16-remaining-authorization-and-readiness-boundary). Existing infrastructure was exhausted for the prioritized missing actual-page/filter/focus captures; no additional driver was created. Package A remains authorized but **not started**, because its V0 prerequisite is incomplete.

New artifacts: `/tmp/ophion-pva-20261203-MA2zSW`; screenshot manifest includes30 inspected images (all16 prior images,12 new existing-scenario images,2 comparison artifacts). Files remain outside Git and are not approved references. Exact commands, matrix, diagnostics and limitations are in [UI/UX baseline](ui-ux-baseline.md).

New validation: V01 density/accessibility/tile-focus/Environment suites printed67 passed with enclosing exit143; exact repeat67 passed,0 skipped,exit0. V02 sidebar/native UI/tree/smart groups/dialog sweep:52 passed,1 failed,0 skipped,exit1. Known in-scope failure reproduced through actual-window `WindowTests.test_filter_reveals_matches`, NameError at `tree.py:634`. No tests were modified. Historical Relay comparison exit1: three regional/three landmark threshold failures before A; references unchanged. GDK fatal-critical diagnostic traps in GTK size allocation; Python `py-bt` unavailable; exact application-level origin unverified. No dependency installed.

Package A API/metrics/static/full-gate acceptance: not executed in this execution, no new green checkpoint. Next authorized action **after specific V0 infrastructure approval**: implement only the temporary characterization driver, capture actual Environments/Tags & Notes/filter/focus/minimum-width cases, inspect all outputs, decide V0 readiness, then proceed to A only if its interactions can be meaningfully validated. Do not fix reference/GDK or other out-of-scope defects.

Outstanding owner decisions for later packages remain final reconciliation §13; they do not block A unless an affected mandatory validation cannot run or exposes out-of-scope failure.

## V0 completion checkpoint — 2026-12-04, before A

Owner authorized the temporary driver and durable bundle. **V0 BASELINE READY WITH LIMITATIONS**, rationale/evidence in UI/UX baseline §17. Durable evidence: `/home/farid/Documents/ophion-evidence/2026-12-03-pva`;66 new final mapped screenshots individually inspected, original30 and comparison/logs preserved. Four theme/density runs plus keyboard light/compact and dark/comfortable supplements exit0; application filter NameError remains captured, not bypassed. No GDK move_resize assertion in mapped runs; offscreen root cause unverified. Direct Settings/Manage navigation displays Appearance until user reselects pages; plain rebuild shifts scroll and excluding selection loses it on clear. These pre-existing defects are retained; no blanket UX acceptance. Screen-reader bridge disabled; translated-locale/full accessibility and other-package workflows remain unverified.

Both source hashes still match the pre-existing interrupted edits. No implementation/test/tool/reference modification during V0. Next authorized action: **Package A only**, exact approved six paths plus checkpoint. Preserve pre-A bundle; fix missing resolver import while retaining legacy attribute/signatures; mechanically migrate Environment-aware tests, add focused regressions, execute required static/API/architecture/full gate with snapshots. Baseline readiness does not waive any mandatory failed acceptance check. No verified green checkpoint yet.

## Package A checkpoint — 2026-12-04, blocked after full gate

Approach A recovery implemented within the approved paths. New production edit is only the missing `filter_host_resolved` import plus explicit retained `filter_host` re-export in tree.py. Pre-existing wrapper/resolver edits in tree_controller.py preserved byte-for-byte. Five Environment-aware test call sites migrated; six new behavioural regression methods in the three authorized files; test-edits record updated. No architecture/API baseline/allowlist/token/gate/dependency change.

Before:60 passed2 failed (TypeError and NameError). After:55 targeted tests passed0 skipped; API0 changes, architecture0 regressions, Ruff0.14.2 pass, mypy1.18.2 eight files pass, whitespace pass. Full required `bash tools/refactor_gate.sh --snapshots`: **exit1;1975 passed1 failed1 skipped**. Security93 tests, cross-version, smoke and118-image snapshot comparison pass. The failure is an existing documentation terminology rule conflicting with the exact original specification archive created in P. It is a newly exposed governance integration conflict, not a filtering regression. Exact failure and permitted remediation proposal: [durable completion report](/home/farid/Documents/ophion-evidence/2026-12-03-pva/package-a-report.md). The required guard file is outside A's authorized scope; neither it nor the original source was altered.

Seven post-A light/compact mapped images inspected: correct two-host Environment result, sessions intact; existing scrolling/selection limitations remain. Three other post-A mapped combinations and full accessibility remain unverified. Historical Relay comparison still fails separately from the passing live refactor comparison. No unconditional Package A or feature acceptance.

**PACKAGE A BLOCKED.** No all-required-checks green checkpoint. Further implementation stopped. Next action requires owner approval for a narrowly scoped archival-source/terminology-guard reconciliation, followed by failed-check/full-gate validation and remaining mapped comparison. Scroll/excluded-selection and historical visual acceptance decisions also remain. Do not proceed to other work packages or commit. Branch/HEAD unchanged; all prior reports preserved. Evidence root and complete inventory: `/home/farid/Documents/ophion-evidence/2026-12-03-pva`.


## P/A reconciliation checkpoint — 2026-12-04

Owner explicitly authorized changes only to the existing terminology guard, R4 record, this checkpoint, UI/UX baseline and execution report; completion of mapped validation/mandatory checks; no further production repair. This supplements the earlier authorization without rewriting the immutable master/specification archives. P→V0→A scope remains; B–F/Q/G6–G11, staging/commits/pushes and dependencies remain unauthorized.

Archive reconciliation implemented: exact repository path, complete approved historical line/context, one occurrence, exact source-body hash/provenance and separate container hash validated before exempting that one line. Other production/UI/docs scanning unchanged; malformed body/markers/provenance/count/container/line endings fail closed. Eight new negative/positive methods; guard13 passed0 skipped exit0. Specification source-body SHA remains1599a2886e00439b6f4c2443201ba861487f8d4936bd7956cb8d39c6954e7739; master body remains3006861962281d12f27e4a47a507c6ea62361afb8727fc76f860fe4c63a99507. Three prior reports and all368 recorded production/tool/archive/report files unchanged. No additional application implementation change.

Four post-A theme/density runs completed exit0,9 screenshots each (all36 individually inspected),13 scoped interaction assertions each. Evidence: `/home/farid/Documents/ophion-evidence/2026-12-03-pva/reconciliation-20261204/`. Exact driver, logs, argv/exits, versions, screenshot/behaviour/image-comparison manifests retained. Prior blocked report preserved as `before-package-a-report.md`; updated root `package-a-report.md` contains full acceptance assessment. Baseline §19 records the new checkpoint.

Current independent checks: exact pre-A selection68 passed; A selection55 passed; API0 changes; metrics0 regressions; patch targets/shims/boundaries pass; Ruff0.14.2 and mypy1.18.2 (8 files) pass; whitespace pass. Actual optional installer skip reason captured: shellcheck absent, bash syntax check passed. No installation or AppImage policy change.

**Full gate BLOCKED/incomplete:** `bash tools/refactor_gate.sh --snapshots` enclosing command exited143 during suite; no final summary/counts/gate exit. Two failure markers map by collection order to dialog-sweep candidates. A single diagnostic of those2 nodes passed; their full-suite failure causes and termination source remain unverified. Do not call this a passing gate, reuse the old suite count as current, or infer current security/cross-version/snapshot/smoke passes for stages not reached. Previous118-image pass and historical Relay failure are preserved separately. Exact names/logs/commands in durable report.

**Mandatory UX blockers:** unchanged rebuild scroll jump (compact1235→1590; comfortable1886→2173) violates A scroll preservation. Excluded-selection restoration requires explicit reconciliation with the architecture's visible-only/no-auto-expansion rule; working Environment filtering exposes the existing loss seen before A in ordinary no-results search. Direct Manage still opens Appearance, an existing stage3/4 product defect outside current filter correction scope. No repairs made; minimum proposed scopes/tests and owner decisions are in report §8. Historical visual, offscreen GDK and full accessibility limitations remain disclosed.

Current tracked diff has7 files: previous6 A paths plus the guard. New governance/baseline/Phase0 documents remain untracked; workflow/gates/baselines untouched. Branch/HEAD unchanged. Full diff and preservation manifest reviewed; no all-required-checks green checkpoint.

**PACKAGE A BLOCKED. Next action requires owner decision:** approve narrowly scoped scroll restoration and selection semantics/correction; authorize focused interrupted-gate investigation and a controlled complete gate. Consider direct Manage separately. Proposed logical Git boundaries are report §11; none authorized for staging/commit. No further task, gate retry or implementation is in progress.

## Authorized final UX recovery — 2026-12-04 (in progress)

The owner's latest authorization supersedes the preceding stop: production changes are restricted to `ophion/gtkui/controllers/tree.py`; regressions to the two approved tree/Environment UI test files; this checkpoint, baseline, R4 record and external report may be updated. The accepted historical archive reconciliation is frozen. No other package, API/baseline/allowlist change, staging or commit is authorized.

Approved transient selection policy: search and parsed filter terms (including a smart group's existing query) form one temporary context. A host excluded from results is not actionable. Retain its existing `(parent, child, alias)` identity and pre-context viewport only for restoration after every constraint clears, only if still present and visible under user expansion. Never open a closed group for restoration. New explicit selection or deselection supersedes history; explicit scrolling supersedes the stored viewport. Repeated constraints do not replace the original history; stale/deleted/moved identities are not remapped through a new identity scheme. History stays controller-local and never enters settings, inventory or action targeting.

Pre-edit evidence and source hashes are preserved at `/home/farid/Documents/ophion-evidence/2026-12-03-pva/ux-recovery-20261204`. Focused diagnosis demonstrates GTK layout/cursor movement overwrites synchronous scroll restoration; after-allocation restoration corrects it. Initial new regressions passed; an additional user-scroll-before-allocation test exposed a timing race and its failed log is preserved. The bounded correction now includes one replaceable allocation target and a cancellable one-frame user-scroll capture. Validation is in progress; no acceptance or green full-gate claim.

## Final UX validation continuation — 2026-12-05 (in progress)

An initial complete gate exited0 (2002 passed,1 skipped;118 snapshot pairs passed). A subsequent required targeted selection then failed the new excluded-selection scroll assertion:1295 instead of1235. That green gate is preserved as a historical result, not a verified checkpoint for the final correction. Bounded passive diagnostics did not reproduce the natural trigger; its exact GTK-internal cause remains unverified. A deterministic60px adjustment after allocation reproduces the failure against the preserved earlier source.

The scoped correction now consumes the viewport target once after painting, with explicit navigation, new rebuild and destruction cancellation. A one-frame capture handles explicit scrolling before layout; no persistent state, repeated idle loop or timer was introduced. GTK destruction can already disconnect tracked handlers, so cleanup tests connection state.21 new preservation tests cover these boundaries; final targeted, four-combination mapped and full-gate validation is running with a detached supervisor and durable process/exit records. Do not infer acceptance from the earlier result.

## Final Package A UX recovery checkpoint — 2026-12-05

This is the latest checkpoint and supersedes all earlier in-progress/blocked technical results without erasing them. Branch/HEAD unchanged. Authorized production change is only `ophion/gtkui/controllers/tree.py`;21 additive preservation methods in `tests/test_environments_settings_ui.py`; R4, baseline and this checkpoint updated. Other pending earlier A edits and the accepted source-archive guard are unchanged. All three Phase0 reports, both original source archives, gates, allowlists, thresholds and visual references remain hash-identical to their preserved starting versions. No staging, commit, reset, stash, push, dependency or real-profile modification.

**Current technical validation PASS:** exact pre-A file selection89 passed; complete A selection76 passed (including all21 new preservation methods); accepted archive guard13 passed; API0 missing/changed; architecture0 regressions; boundaries, patch targets and alias shims pass. Configured Ruff0.14.2 and mypy1.18.2 (eight modules) pass independently. No final targeted warning. Four mapped theme/density runs exit0,112 assertions pass and48 screenshots individually inspected. Sidebar minima220/300px, restored scroll1235/1886, explicit newer selection/deselection/scroll, bounded callbacks and simulated session/widget/grid/text preservation evidenced. See baseline§21 and exact command/inspection manifests.

**Complete mandatory gate PASS:** `bash tools/refactor_gate.sh --snapshots`, exit0; UTC2026-12-05T05:59:15.211332 to06:10:54.427245,699.22s, PID/PGID303871. Full suite2005 passed,1 skipped; security93 passed; cross-version both directions; smoke;118-image snapshot comparison; API/metrics; configured static checks all pass. Actual optional installer skip: shellcheck absent, bash syntax check passed. AppImage smoke remains disabled under existing policy; phase-end benchmarks were not requested/executed, so performance/release acceptance is not claimed. Complete logs and final exit record are durable. The earlier2002-pass gate is superseded because the later60px targeted failure required the after-paint correction; both remain preserved.

Latest verified technical checkpoint is this uncommitted source: tree SHA-256 `73a02930b045cb497a29891ffae649b752be90e2c27f3cfc410e40882c7a411f`; Environment UI tests `3d143f3e75d348d98c479808910aa368c6a7aee281e6105b7bf6c0c1a6ea9bd6`. This is not a fully accepted product/feature checkpoint. Full diff reviewed; the controller stays573 lines under its unchanged existing exact allowance. No new public contract, parser, design token, persistent state or terminal lifecycle change.

**PACKAGE A BLOCKED solely on the remaining mandatory historical Relay owner disposition after current scoped technical validation.** Historical regional/landmark thresholds still fail and are not waived by the green live comparison. Review the exact intentional/unclassified differences in the external owner-review package. Original offscreen GDK cause remains unverified; no corresponding assertion occurred in mapped runs, which does not establish causation. Keep UX-N1 (direct Manage navigation), comfortable label overlap/initial sidebar width, resize residue, status/chip clipping, long-path dialog geometry, full accessibility/keyboard/translated-locale and later feature/performance/release requirements visible. No other package is authorized.

Final report: `/home/farid/Documents/ophion-evidence/2026-12-03-pva/ux-recovery-20261204/package-a-final-ux-recovery-report.md`. Durable inventory/index, exact drivers, before/after source hashes, raw state, screenshots, original failure logs and historical review package are in that directory. Previous reports are preserved. Next action is owner review of the historical visual disposition and Package A decision; UX-N1 or any future implementation requires separate explicit approval. No further implementation or validation process is left running after report delivery. Proposed Git checkpoint boundaries are review proposals only.
