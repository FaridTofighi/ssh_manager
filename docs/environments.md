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
