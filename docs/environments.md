# Environments — current product state

Current behavior is described in **Current implemented behavior** and the feature-step sections below. Earlier dated checkpoints and the original preliminary findings are preserved as historical evidence; they do not override the current implementation status.

## B1 combined-operation checkpoint — 2026-12-07

The owner approved the additional selection-capture call in `HostActions.bulk_tag_selected`. Store guards are now captured before the modal and retained through tag-induced refresh; Folder selection remains the original list. Verified normal combined writes preserve tags and set Environment, Cancel changes neither, post-tag Environment changes reject stale application, replaced UUIDs are not retargeted, and the existing Environment-plan reopen block is not bypassed.

**B1 remains blocked.** A required regression changes Environment and a note *during* the modal, before tag persistence. The unchanged whole-host tag save overwrites those newer fields with cached metadata; Environment then sees its expected old value and writes. The narrow selection-capture correction cannot prevent that earlier overwrite. A separate narrow Store tag read/merge/write correction has been proposed for approval; it is not implemented. Do not advertise complete combined-operation stale protection. The failing test remains intact. The earlier full gate below does not validate the additional code in this checkpoint.

Mapped success/Cancel/post-tag rejection were characterized in all four theme/density combinations using synthetic sessions. Expansion, nonzero scroll, focus, terminal identity/grid/text were preserved; complete multi-selection was not (two selected hosts became one on rebuild), also reproduced with the preserved pre-completion controller. This existing limitation is not accepted or fixed here. B2 Legacy/Coordinated modes remain design proposals, with no markers, locks or root restrictions added. Folder defects and all broader product limitations remain unresolved.

## Current implemented behavior — feature continuation, 2026-12-07

Packages A and Q retain scoped acceptance. Environment plans for the Store retain the original manager, connection, UUID and raw metadata preconditions. Writes read/check/merge inside the existing transaction; rejected stale plans cannot overwrite newer values or replacement hosts. Unrelated current metadata is preserved. Missing, empty, null, whitespace, aliases and unknown strings remain distinct preconditions; malformed values are conservatively rejected. Already-satisfied plans count as zero new writes. Confirmed rollback counts no writes; failed publication after commit produces a separate warning, and uncertain outcomes require reopening before further Environment plans.

Bulk tag additions now merge into authoritative current Store options using the original captured identity. They preserve Environment, notes, other metadata, connection fields and concurrent tag additions. The separate Environment operation keeps its original precondition: tags can succeed while a newer Environment causes stale rejection. Cancel changes neither. Tags and Environment are not one combined transaction.

Folder Environment writes use detached candidates, preventing a failed write from leaking its mutation into a later save. Captured plans conservatively check owner, live-object continuity, raw Environment and observed file revision; ambiguous reload/replacement or external changes require a fresh plan. A batch advances its own revision after successful writes. Bulk tags retain the original Environment preconditions through their own successful refresh. Failed persistence reloads disk state; an error after possible replacement is reported as uncertain, not rollback. Failed reconciliation blocks further Environment plans until reopening.

**Legacy Folder concurrency remains limited:** there is no cross-process coordination or durable host identity. Another process can race the revision check and atomic replacement. No marker, lock, enrollment, root restriction, new schema or persistent identity was introduced. General host editing and other persistence entry points do not acquire these Environment-plan guarantees.

Focused Store/Folder and Settings integration:86 tests passed. The full gate passed:2069 passed,1 documented skip,118 snapshot pairs. Sixteen mapped scenarios passed and12 captures were inspected across both themes/densities; existing multi-selection reduction on rebuild remains documented debt. Step6 export is implemented and undergoing its full gate; import, grouping, sidebar integration and production safety are not yet complete. Historical Relay comparison remains FAIL with owner disposition. Broader UX, accessibility, locale, performance and release acceptance remain open.

## Historical Phase 0 product description

This guide describes the interrupted implementation at `33867cd` and its pending filtering recovery. It is **not a feature-completion claim**. The [original v3 specification](specifications/environments-v3.md) defines intended behaviour; [development state](development-state.md) records current authorization and validation. Consult the [final reconciliation](phase-0-final-reconciliation-2026-12-03.md) for clause-level evidence.

## Implemented behaviour

Definitions live in application settings. Hosts retain plain text in `metadata["environment"]`; there is no new Environment ID or inventory schema column. Both the SQLite store and legacy folder inventory already carry this metadata. Missing settings seed Production, Staging and Development; an explicitly empty list is respected. Defaults are omitted on save; nondefault definitions and safety settings are serialized separately.

The registry resolves names and aliases with trimmed NFC/casefold comparisons. Unknown values are unlisted, neutral and not protected. Environment is product metadata, not authentication or access control.

Settings has an Environments page with add/edit/remove/reorder, found-in-hosts, match-to-list and safety controls. Host creation/editing and bulk actions use a noneditable dropdown with None, listed definitions and an extra unlisted choice. Manage opens Settings. Folder actions and opt-in canonicalization exist. Leaving a deleted environment unlisted is the default; optional reassignment/rewrite paths exist but have the known defects below.

## Historical preliminary findings (superseded where explicitly verified below)

Earlier focused tests verified default/empty serialization and normal registry cases; GTK tests verified normal settings Apply/Cancel, dropdown ordering/basic unknown preservation, template selection and bulk-result compatibility. These were limited suites, not complete product acceptance. See exact commands/counts in the reconciliation report.

- Filtering is interrupted: registry-aware tests call an unsupported legacy keyword and filtered ancestor reveal references a missing import. Package A is authorized to repair only this scope.
- Rename with a full alias list can discard an existing alias, including one classifying protected hosts. Live edit validation is less complete than loader validation.
- Some dropdown/snapshot/metadata paths strip untouched text; exact raw-value preservation is incomplete.
- Deferred write plans do not validate stale values or stable store identity. Failed legacy-folder changes can leak into later writes. Failure and missing-host reporting is incomplete.
- Settings-save failures are swallowed and can produce misleading success/dependent updates. Cross-store recovery is not complete.
- Live registry refresh is incomplete for open consumers; position-based CSS may conflict across windows. Callback lifecycle and write latency require validation.

Do not infer operational production safeguards from a checked setting. The protected flag and controls exist, but the full session/broadcast/multi-run/macro/connect protections specified in v3 are not yet implemented or accepted.

## Planned, not available as completed functionality

- Registry-aware filtering with canonical names/aliases and quoted names, with legacy API compatibility and normal tree interaction preserved (current authorized recovery).
- Native `.ophion` Environment **definition** export/import, scope/opt-out options, conflict policies, monotonic protection, canonical mapping, Review and after-commit save-failure handling. Legacy host metadata transport already exists; it is not definition transport. Format VERSION1 and crypto identifiers must remain unchanged.
- Group by Environment, namespaced expansion/selection state, accessible nonwrapping chips, folder-mode badges and Environment drag/drop.
- Protected session tab/header/terminal cues and operation confirmations, with live changes preserving terminal grid and scrollback.
- Complete cross-version, security, performance, visual/interaction, accessibility, packaging and phase-end acceptance.

The UI grouping mockup is currently unavailable. Newly captured screenshots characterize current behaviour and are not automatically approved baselines. This guide must be updated only as implementation and verification actually advance; never turn planned requirements into advertised behaviour prematurely.


## Environment export — implemented and verified (Step6)

The native export dialog includes definitions by default: all definitions for a whole inventory, or only referenced definitions for a group/host selection. Aliases resolve through the registry; host text is preserved. Unchecking Environments omits both definitions and host assignments. Reports count definitions, unlisted hosts and omitted assignments. Plain and encrypted version1 exports carry the same data and integrity protection. Safety preferences remain private application settings. An empty registry disables the checked option with a tooltip and preserves unlisted host text. See [export/import](export-import.md#environment-definitions-environment-step6) for the additive schema and compatibility entry point.

Focused export/native UI/golden tests44 pass; dialog/accessibility checks7 pass; eight actual export captures (defined/empty in both themes/densities) inspected. Full Step6 gate exited0:2082 passed,1 documented skip;118 live snapshot comparisons passed. Definition import is still the next step.


## Environment import — implemented, Step7 gate pending

The native wizard now reads and reconciles definitions, shows the environment option and conflict policy, and lists proposed additions/updates/kept definitions and protection in Review. Unlisted host text is preserved. Overwrite with environment import disabled preserves the existing host's authoritative raw assignment. Local definitions win by default; imported updates cannot remove protection or silently discard local aliases. Definitions-only imports are supported.

Settings publication occurs on the main thread after confirmed database commit. Save failure leaves committed hosts intact and is visible in the Result/report/notification; a concurrent local definition change is reported instead of overwritten. Cancel and confirmed failure do not apply definitions. These are native-import guarantees, not a resolution of all general Settings persistence or multi-window lifecycle debt.

Focused core/UI/compatibility checks pass, including fresh-profile round trip, idempotent Skip, exact overwrite-off preservation, limits, Unicode, rollback/uncertainty and save failures. Twelve final mapped scenarios across both themes/densities passed;16 captures individually inspected; simulated session/widget/grid/text preserved. Complete Step7 gate is pending. Grouping, sidebar integration and production safeguards remain unfinished.

Step7 validation checkpoint: full gate2118 passed/1 documented skip,118 live snapshot pairs; twelve mapped import outcomes across four theme/density combinations and16 inspected captures. Import settings-save and publication warnings are verified; this is not complete Environment, accessibility or release acceptance. Unicode badges are bounded after uppercasing, including case-expanding letters.

Step8 grouping core is implemented but not yet exposed by sidebar controls: registry order, aliases, No environment, unlisted/Other, restricted folder counts and collision-free expansion/selection keys. Existing Folders output and inventory identities are preserved. Step8 full gate passed (2137 tests,1 documented skip,118 snapshot pairs); user-facing mode switching/chips remain Step9 work.


## Environment sidebar — implemented, Step9 acceptance BLOCKED

The sidebar offers Folders and Environment modes when definitions exist. Environment groups follow registry order, then No environment and unlisted values (Other when there are more than five). Folder identities, colours and favourites remain shared across repeated branches; expansion state is separate per mode. Empty defined groups are dimmed when unfiltered.

The horizontal chip row shows counts respecting search and smart groups, independent of chip selection. Click one chip, use Ctrl/Shift for multiple, or clear with All/reset. Chips do not wrap; keyboard focus scrolls the row, Space/Enter activate a chip, and accessible names/tooltips include full names and counts. Nondefault mode/filter choices are saved without changing existing default persistence goldens. Folders mode shows listed-environment dots and badges; unknown values stay neutral.

Dragging hosts onto a defined Environment or No environment uses original guarded selection and existing write feedback; more than ten targets require confirmation. Read-only/shared targets are skipped, stale targets are rejected and folders cannot be dropped onto Environment headings. A physical-folder drop retains the assignment. Existing Folder concurrent-writer limitations still apply. Direct Settings navigation now opens the Environments page, including from Environment heading actions.

Focused and four-combination mapped checks pass, including selection/scroll and simulated terminal preservation. The complete Step9 gate failed:2181 passed,3 failed,1 skipped;71 of118 snapshot pairs failed. New controls alter existing geometry/keyboard traversal and reduce the Compact tree to27 rows against the required28. Two Comfortable tree-icon captures clip the final row. Step9 is uncommitted and not accepted; layout and feature-reference decisions remain necessary. References, thresholds and existing assertions are unchanged. Production safeguards remain unfinished.


### Step9 layout recovery checkpoint — pending visual acceptance

The corrected two-row selector/chip band preserves minimum targets and readable Relay typography while recovering28 complete rows in the existing Compact acceptance scene. Both themes/densities and220/300px sidebar minima were exercised. Keyboard traversal includes the new controls before Favorites and reverses without trapping focus; Space/Enter operate both chips and modes. Empty registries restore the previous search-to-tree spacing. Session grids and viewport geometry are unchanged in the measured scenes.

The earlier failed gate above remains historical evidence. Current focused checks pass except the unchanged binding no-Favorites geometry golden; the new118-image comparison still fails73 pairs against the pre-feature reference. All failed pairs have now been individually inspected and classified. Exact visible-control geometry and feature-reference disposition await owner approval. No reference/threshold change or Step9 commit; production safeguards and final acceptance remain unfinished. See development state and external `step9-layout-recovery` evidence for measurements and limitations.

### Step9 owner layout disposition and reference preparation

The owner approved the corrected two-row layout,24/26px targets and28-row Compact floor, the exact
populated-registry no-Favorites geometry, and four future tree-only reference sizes283x464/407x637.
The historical empty-registry geometry remains tested unchanged. This is scoped layout approval, not
final Step9 or full-feature acceptance. No production UI changed during reference preparation.

UX-S9-01 overflow discoverability, UX-S9-02 search/control spacing, UX-S9-03 long-label readability/full-name
access and UX-S9-04 selected/disabled contrast remain nonblocking review items, not confirmed defects.
The ten targeted volatile snapshot fixtures reproduce; six other path/clock-dependent fixtures still
prevent strict full-set reference hashes. No candidate image or feature-source reference is approved.
Historical Relay FAIL/disposition, remaining Folder/recovery/alias/publication/lifecycle and accessibility
limitations remain unchanged. Production Safety has not started.


### Step9 fixture follow-up (2026-12-07; no production behavior change)

Six additional synthetic path/clock fixtures now reproduce across three independent processes and both
full candidate sets. Existing ten corrected fixtures remain unchanged. The full set is not deterministic:
`compact-session-light.png` differs in its inactive session-tab header (117/118 images match). Strict
reference integrity remains FAIL and the candidate is UNAPPROVED. This tooling finding does not reopen the
approved Sidebar layout, replace historical references, establish a production regression cause, or imply
final Step9 acceptance. All previous product, accessibility and engineering debt remains unresolved.


### Step9 session-fixture follow-up (2026-12-07; no production behavior change)

The additional session snapshot variation was traced to VTE output delivery relative to tab focus. The
synthetic fixture now establishes the active tab before feeding unchanged real terminal output and waits
for the actual inactive activity marker. Five independent scene captures and both complete118-image sets
match exactly; all16 earlier corrections remain preserved. The candidate is ready for final reference owner
review, still UNAPPROVED. Historical comparison failures and F/A bootstrap/full-gate prerequisites remain.
No Sidebar redesign, production lifecycle fix, full Step9 or wider product acceptance is implied. All prior
Folder/recovery, alias/publication, registry/lifecycle, UX/accessibility and engineering debt remains.


### Step9 visual recovery proposal — 2026-12-07, not accepted

The latest owner review suspended the previous candidate approval. The current uncommitted Sidebar separates search, the segmented mode selector, horizontal filter chips and the inventory tree using existing density tokens. Focused chips retain their full focus boundary inside the horizontal viewport, including at supported minimum widths; long names ellipsize to available width and remain available through full tooltips and accessibility names. Filtering/grouping and existing result counts are unchanged. Compact and Comfortable have30/38px control targets respectively, with unchanged typography and row heights.

Mapped interaction and session preservation checks pass in both themes/densities. This is a design proposal: Compact currently shows25 complete rows in the binding28-row scene, and prior no-Favorites geometry expectations fail. Those contracts have not been amended. A new owner decision is required before reference preparation or acceptance. Prior reports and references remain historical evidence; no new approved baseline or completed Production Safety is implied. Broader debt listed in development state remains unresolved.


### Recovered Sidebar design accepted — 2026-12-07

The owner approved the recovered spacing, framed text-only selector, horizontal nonwrapping chips and focus clearance in both themes/densities. The narrow Compact acceptance amendment is25 complete rows in the existing populated-controls1920x1041 scene; host-row height, typography, terminal geometry and minimum widths remain unchanged. Exact empty/populated1200x800 geometry expectations are separately approved and documented in test-edit governance. This supersedes the pending design disposition above without rewriting its history.

The new deterministic118-image reference candidate still requires explicit owner review; no reference activation, F2/A or final Step9 acceptance follows. UX-S9-05 records the observed Comfortable CONNECTION MANAGER caption truncation at minimum width as a nonblocking review item. Overflow/full-name access and secondary/selected/disabled contrast reviews remain; no unmeasured contrast violation is asserted. All earlier product/engineering debt remains unresolved.


The approved recovered-layout contracts now pass the focused validation. Reference candidate preparation remains BLOCKED:116/118 equivalent captures match exactly, two tiled Comfortable scenes have unclassified scrollbar-state variation, and two Comfortable tree-icon crops omit final status/shared rows. No production layout or fixture was changed to hide these findings. Design approval remains scoped; a new immutable reference and final Step9 acceptance are still pending.

## Operational-reliability management recovery — 2026-12-07

Settings → Environments is now visible from normal Settings navigation and direct
Manage actions. The existing page supports user-defined names, colors, badges,
protected flags, aliases and ordering; it is not a second registry subsystem.
Create/edit validation rejects duplicate names/aliases and an overflowing rename
alias list instead of silently discarding a prior alias. Associated-host deletion
keeps the existing explicit choice to leave unlisted assignments or move them.

Settings are saved from a detached candidate before definitions are published or
requested host rewrites begin. A failed save leaves definitions and hosts intact.
Stale Settings dialogs are rejected when another window changed the registry.
Confirmed saved definitions with failed host rewrites or view refresh produce
truthful partial feedback; settings and inventory remain separate operations.
This is not a new cross-store atomic transaction or universal recovery guarantee.

Windows of the same application/profile share the registry. Open Environment
combos refresh and retain untouched raw aliases and unknown values; choices come
from the current registry. Destroyed views unsubscribe and late page callbacks
cannot update them. Dark Mode badge colors now use the actual theme property.
Restart persistence and mapped create/assign/rename/delete workflows are exercised
with synthetic Store and Folder inventories in both themes/densities. Configuring
protected environments does not establish completion of Step10's broader safeguards.

The approved recovered Sidebar design and narrow25-row Compact contract remain.
The complete snapshot set now includes all Comfortable connecting/shared icon rows;
reference approval remains a separate owner decision. Broader Folder concurrency,
recovery, lifecycle, accessibility, locale and performance debt is not waived.


## Step9 scoped acceptance — AAE Mission02, 2026-12-07

The recovered Sidebar design and its owner-approved geometry/density are now
validated by the complete local mandatory gate against the committed approved
118-image reference. Folders/Environment grouping, horizontal multi-select chips,
counts/badges, per-mode state and guarded assignment retain their existing
behavior. The active reference source is
`a57985e9963def1fbcc515562467ad2307c2aa4c`; its exact owner decision and immutable
artifact are repository-accessible. This closes Step9's reference/gate blocker.

Step9 acceptance is local and scoped. Ubuntu renderer compatibility and actual
remote CI remain unverified. Existing UI/UX/accessibility, Folder concurrency and
broader engineering debt are not waived. Protected Environment settings remain
configuration; Step10 Production Safety and Step11 final integration have not
been implemented or accepted by this checkpoint.


## Activity Rail integration — 2026-12-08

The owner's new navigation direction replaces the horizontal mode selector with
Folders, Environments, Favorites and Tags views. Existing Environment grouping,
registry order/aliases, No environment, unlisted values, protected metadata and
assignment guards remain authoritative. Environment chips now appear only in
Environments and never invisibly filter Folders/Favorites/Tags. Empty registries
still support the Environments view. Each view retains session-local history;
only the existing Folders/Environment startup mode is persisted. No registry or
inventory format changes, new Production Safety enforcement or broader Step10–11
acceptance follows. The previous scoped Step9 checkpoint remains historical evidence.

The redesigned navigation is implemented with focused nonvisual checks; visual and
interactive UI testing is deferred to the owner by explicit mission exemption.
Existing reference governance and CI remain unchanged. Affected Sidebar scenes and
old embedded-Favorites geometry await consolidated reference maintenance after owner
inspection; prior product, backend and engineering debt remains recorded.

### Searching an Inventory view

Host search uses the active rail view and its filters. For example, selecting
the Production chip and searching for a tag retains both conditions. A favorite
folder contributes its matching descendant hosts. A host occurring under two
matching tags or favorites counts once. List shows that host once; Tree keeps
the relevant branches. Switching presentation retains the query, Exact setting
and valid selection. See the [Inventory search guide](../README.md#find-a-host-in-inventory).
