# Environments — current product state

This guide describes the interrupted implementation at `33867cd` and its pending filtering recovery. It is **not a feature-completion claim**. The [original v3 specification](specifications/environments-v3.md) defines intended behaviour; [development state](development-state.md) records current authorization and validation. Consult the [final reconciliation](phase-0-final-reconciliation-2026-12-03.md) for clause-level evidence.

## Implemented behaviour

Definitions live in application settings. Hosts retain plain text in `metadata["environment"]`; there is no new Environment ID or inventory schema column. Both the SQLite store and legacy folder inventory already carry this metadata. Missing settings seed Production, Staging and Development; an explicitly empty list is respected. Defaults are omitted on save; nondefault definitions and safety settings are serialized separately.

The registry resolves names and aliases with trimmed NFC/casefold comparisons. Unknown values are unlisted, neutral and not protected. Environment is product metadata, not authentication or access control.

Settings has an Environments page with add/edit/remove/reorder, found-in-hosts, match-to-list and safety controls. Host creation/editing and bulk actions use a noneditable dropdown with None, listed definitions and an extra unlisted choice. Manage opens Settings. Folder actions and opt-in canonicalization exist. Leaving a deleted environment unlisted is the default; optional reassignment/rewrite paths exist but have the known defects below.

## Verified subset and known defects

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
