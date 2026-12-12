# Native configuration design standard: Settings and Hosts

The [Management and Operations Workspace standard](management-design-system.md)
extends these components to existing resource managers and operations tools.
Settings action-group compatibility functions delegate to shared native helpers;
the accepted Settings composition and behavior remain unchanged.

## Saved credential selection (corrective standard, 2026-12-12)

Use `widgets.credential_picker.CredentialPicker` for compatible single-credential
selection, supplied with authoritative non-secret `CredentialChoice` metadata.
Quick Connect is the first consumer; existing Host selectors are not redesigned.
Native model/filter rows contain a credential icon and separate primary name and
secondary username cells. Search matches names/usernames, never IDs or secrets.
No authentication type is inferred from absent metadata. Native arrow navigation
is distinct from click/Enter commitment. Search/population never choose a credential.

The selected card replaces the list, names the effective ID's metadata and exposes
an explicit selected label/checkmark. Its trailing Clear selection icon reserves
space, remains visible without hover, strengthens on hover/focus and returns focus
to search. Clear is not deletion. A single pure selection state is authoritative
for both card and form; refresh updates renamed records by ID and invalidates
missing/ineligible ones without selecting a replacement. The owner supplies registry
refreshes and performs final secure validation; the widget cannot resolve secrets.

Use a bounded independent list scroller, density-derived row padding, ellipsis and
full plain-text metadata tooltips. Manage credentials is a compact secondary action.
Quick Connect keeps its semantic description/header and response/footer outside an
explicit scrolling form, with initial Address section reveal and destroy-safe idle
cleanup. The opt-in compact management shell is reused; do not change generic
Settings cards, SearchableList or BaseDialog sizing for unrelated consumers.

Previous Credential Picker UI: REJECTED BY OWNER.
Corrected visual and interactive UI testing: DEFERRED TO OWNER — EXPLICITLY AUTHORIZED.
Intentional picker and Quick Connect geometry changes await consolidated owner
inspection and reference maintenance. No approved artifacts or CI rules change.

## Inventory destination selection

`GroupPickerDialog` is the reusable Choose destination surface. Its public
constructor and `(parent, child, create_child)` result remain compatible with
existing Move and group-creation callers. `DestinationTree` presents actual
folders and configuration-file containers through one native TreeStore. Store
UUIDs identify destinations; Folder paths retain their existing backend semantics.
Environment, Tag and Favorites grouping labels are not writable destinations.

Reuse BaseDialog response actions, Settings headers/sections/validation, semantic
icons and `.settings-window` Relay surfaces. Destination-tree surface rules are
scoped to that component. The resizable Large dialog uses the existing 760px width
and 600px initial height, density scaling and monitor clamping. Only its tree scrolls;
header, full-path summary and footer remain outside the scroller. Native focus
outlines remain enabled. Actual geometry and accessibility require owner inspection.

Search matches case-insensitive names and full paths across collapsed branches.
Results retain ancestors, labelled as context where they do not match. Ordinary
expansion is separate from temporary search reveal. Filtering never selects a
replacement or changes the main Sidebar. Full paths remain accessible in tooltips
and the selectable, wrapping summary. Counts describe directly contained Hosts,
excluding descendants, from cached Inventory metadata. Initial selection is explicit
only; expanding a row never submits the dialog.

New folder opens a temporary name form under the selected writable container.
Staged rows are labelled **New — not created**. Store parents can hold Hosts directly.
For Folder inventories, directories are creation/navigation anchors and configuration
files are Host destinations; files cannot contain new folders. Backend validators,
duplicate matching and `.conf` normalization remain authoritative. No artificial
root is created. An empty inventory needs a group through existing Inventory actions;
empty nested filesystem directories absent from the authoritative tree are not
discovered by a new filesystem scan.

Add Host uses an unambiguous real writable selection directly, including templates
and explicit Quick Connect Save to Inventory. Organization contains a retained
Inventory location card and Change action opening this same picker. Changing or
cancelling a choice never rebuilds Host fields or changes authentication, protocol,
Environment, tags or notes. Edit Host retains its existing behavior; Move remains
a separate existing action using the shared picker.

The GTK-free `destinations` module owns projection, search, staging and authority
checks. `controllers.host_destination` owns the Add Host write sequence. Presentation
widgets never persist Inventory. Submission checks Store UUID/path/store identity
and Folder base/file/ancestor identity before mutation. Removed, moved, replaced
or unavailable destinations require reselection. Folder inventories have no durable
UUID: identity checking begins at capture; this does not add cross-process atomic
locking or change backend transactions.

New folders stay staged until Host acceptance. The existing create-group then
add-host writes remain separate. If the group saves but Host saving fails, retain
the form and report the partial outcome. Keep that folder on cancellation and never
automatically delete it; retry uses the existing created group. Failed Host writes
retain the backend's existing isolation and do not publish a new Host. Host
and credential writes remain independent, with existing partial-outcome feedback.

For this 2026-12-11 mission:
**Visual and interactive UI testing: DEFERRED TO OWNER — EXPLICITLY AUTHORIZED.**
Destination and Add Host scenes intentionally change. GUI tests, screenshots,
snapshots and reference generation/approval are deferred. Approved artifacts,
comparators, thresholds, masks and normal CI remain unchanged.

The owner-authorized Settings redesign translates `Redesign Settings UI.zip`
(SHA-256 `a8c52a40e3763f2bf1718c8b511f3d596cf9312f2da45d422016a7d1eba456e5`)
into native GTK3. The prototype defines visual direction; Ophion defines actual
capabilities, defaults, validation, persistence and security. Its scripts are not
application dependencies. Native screenshots still require owner visual approval.

## Composition and ownership

`PreferencesDialog` remains the public composition root and value collector.
Its existing builder methods delegate to personalization, connection and workspace
page modules. Keep these signatures and control attributes compatible.
`PreferencesLayout` supplies the common configuration shell over `SettingsPageLayout`.
Its default metadata and behavior remain Settings-specific. `HostLayout` specializes
only navigation metadata, identity and reset availability; it reuses that same shell.

The left column contains a Settings title, truthful device-preferences subtitle,
search, grouped native list navigation and independently scrolling page links.
The main column contains a fixed category/title/description header, a scrolling
page body and persistent GTK response actions. Page widgets are retained across
navigation and search; never rebuild them just to change the selected page.

Group pages as Personalization (Appearance, Terminal, Keyboard Shortcuts),
Connections (Connection, SSH Security, Secrets Policy, Security), and Workspace
(File Transfer, Remote Desktop, Git Sync, Audit Logging, Inventory, Environments).
Respect existing capability-dependent availability. Do not merge trust policy,
plain-text credential policy and secure credential operations.

Search static page titles, translated category names and explicit meaningful
keywords, never entry values or credentials. Enter and Down select a matching
native navigation row; normal Tab, Shift+Tab and arrow navigation remain available.
Direct navigation clears a filter that would hide the destination. No-result
feedback must preserve the current draft.

## Page anatomy and components

- Use `SettingsSection` cards, reusing existing `FormRow` labels, help text,
  validation and mnemonic relationships. No page-local duplicated CSS provider.
- `SettingsField` aligns labels and values in wide content and stacks them at
  narrow widths. Width requests must allow resizing through the breakpoint;
  never preserve a wide allocation as a new minimum window size. Declare and
  implement height-for-width measurement before allocation: changing orientation
  only while allocating children can leave parents reserving the old row height.
- Use native buttons, entries, switches/checks, radio choices, spin buttons,
  combos and existing file/color/font selectors. `ChoiceCards` supplies native
  radio semantics and stable IDs for theme choices.
- Reuse existing accent/icon color pickers and their truthful previews. Retain
  original preset identities and automatic/inherited color semantics.
- Reuse wrapping action rows, existing shortcut capture/conflict dialogs,
  Environment editors, registry validation and security confirmation services.
  Registry names retain full-name tooltips; lists and tables must remain usable
  with large collections and long Unicode labels.
- A status row describes observed service state. Do not substitute a green badge,
  fictional version, credential count or cloud-profile status for an actual result.
- An immediate/destructive operation must identify its scope and retain its
  existing confirmation. Cancel is not a rollback of a completed external action.

## Tokens, themes and responsive behavior

`theme/settings.py` defines shared configuration geometry and stylesheet rules. All
selectors are descendants of `.settings-window`; colors use the existing Relay
semantic palette and current user accent. Do not alter workspace/Sidebar tokens
to make Settings look different. Light, Dark and Follow System retain existing
theme resolution. Density changes update geometry without reconstructing controls.

The named Settings size is1040×760 in Comfortable; the existing density scaling
gives884×646 in Compact. Both use the existing monitor/parent clamping policy.
Navigation uses220/248px, page padding20/28px, section padding16/20px and section
gaps12/16px for Compact/Comfortable. These are scoped Settings tokens, not changes
to the inventory Sidebar. Keep original supported smaller windows usable with
wrapping/scrolling, readable type and reachable footer controls.

Use primary text for field labels and headings, secondary text for explanations,
accent tint/text for selection, and the existing focus token for keyboard focus.
Keep non-color state cues and native accessible names. Do not copy the prototype's
globally disabled outlines or tiny explanatory text. Check actual composed
foreground/background contrast in both themes; disabled controls and untested
assistive technologies must not be represented as measured accessibility passes.

## Drafts, saving and resets

The dialog-local lifecycle owns draft comparison and reversible previews. Failed
checked persistence retains the same dialog and values. Save success follows
actual persistence; committed changes with a publication/UI-state failure report
a partial outcome, not a rollback or an invitation to replay host mutations.
Concurrent settings changes must not be silently overwritten by an old dialog.

Cancel, window close and Escape share an explicit discard policy for dirty drafts.
Previewing accent/default icon colors must not persist them before Save. Preserve
existing checked Environment publication and guarded host rewrite outcomes.

Footer reset invokes only existing, explicitly scoped reset operations: appearance
colors, keyboard bindings, or Environment definitions/preferences. Other pages
have no invented global reset. Explain the scope before destructive or broad
changes. Ordinary field edits never perform credential/security operations.

## Adding or changing a Settings page

1. Add real fields/actions to the coverage inventory with their settings keys,
   defaults, validation, conditional states and persistence owner.
2. Register a semantic icon, group, translated title/description and safe search
   keywords; preserve direct-navigation callers.
3. Compose shared cards and native controls; keep business and persistence rules
   in their existing services/controllers, not generic view components.
4. Test value round trips, actual Save/Cancel/error outcomes, lifecycle cleanup,
   keyboard reachability, long text, narrow layouts and both themes/densities.
5. Inspect mapped GTK output. Record intentional visual changes and prepare one
   review candidate; never automatically promote screenshots into references.

Follow the existing master engineering contract and AAE validation tiers. This
standard supplements them; it does not waive API/architecture/security ratchets,
snapshot integrity, visual approval or unresolved product acceptance requirements.

## Host configuration

Add Host, Edit Host, Duplicate Host and Save to Inventory share `HostDialog`.
Keep its existing methods, control identities and constructor patch targets.
`host_pages` composes General, SSH connection, Authentication, Organization,
Notes, SSH Options and Permissions. The existing TransferPage, four RdpPages
and lazy ForwardsPage use `SettingsSection`/`SettingsField` and retained controls.
`HostLayout` supplies grouped, searchable navigation and fixed page headers:
Host (General, Organization, Notes), Connection (SSH connection, Authentication),
Protocol (File transfer and four RDP pages), Advanced (SSH Options, Port Forwarding,
Permissions). Search static page/field keywords only; never index draft values.

The Host default is 1040×720 before density scaling, using the existing Settings
width for connection forms and RDP tables, with a shorter body than Settings.
Keep BaseDialog's parent/monitor clamp and resize support. No new minimum size,
font reduction or global surface override is introduced. The `.settings-window`
class deliberately scopes the same semantic colors, density, radii and focus rules
to these configuration dialogs; do not add a parallel Host CSS provider.

Keep native GTK response buttons in the persistent footer: Cancel and Add host
for creation/copies, Save changes for edits. Do not expose Settings Reset for Hosts.
Changing pages/search/protocol presentation must retain the same draft widgets.
Protocol pages remain lazy; Folder inventories retain their SSH-only restriction.
Preserve user-entered ports, existing switch/discard confirmation, credential
selection, password masking and private-password Change/Clear behavior.

Notes use a resizable plain-text editor with automatic wrapping. The current
inventory format rejects CR/LF in string metadata; validate that constraint inline
and retain the draft, rather than stripping text or changing the persistence format.
Whitespace within supported notes is preserved. Invalid fields select their actual
page and receive focus; protocol error targeting uses existing validator messages
without changing validation or exposing secret arguments.

`host_draft` creates detached values, retains edit identity and unknown metadata,
and clears identity for copies. The controllers still own folder selection,
read-only checks, inventory writes, credential services and publication. Host and
credential writes remain independent transactions: report a partial outcome if the
host saves but credential publication fails; never claim rollback of the host.
Do not recreate registries, save on navigation or modify active sessions.

For future Host fields, extend the coverage inventory, use the shared cards and
semantic tokens, preserve protocol-specific visibility and provide field-level
validation navigation. Existing generic components must not depend on Host models.
The owner's 2026-12-08 mission waives GUI/visual validation only for this redesign:
**Visual and interactive UI validation: DEFERRED TO OWNER — EXPLICITLY AUTHORIZED.**
No GUI tests, screenshots, snapshots or reference candidates were run/generated
for this mission. Existing CI tests and reference governance remain unchanged;
intentional Host reference deltas require future consolidated maintenance.

## Stable page ownership — architecture recovery, 2026-12-12

Settings/Host shared footer mounting opts BaseDialog consumers into owned scrolling.
The retained navigation, page stack and registered response buttons stay outside
an automatic whole-body wrapper. Host's existing explicit clamp-only override is
preserved. Page switching and density changes do not reconstruct fields or drafts.
The existing reversible wide-label policy remains; sixteen characters is a wide
form-column budget, not a universal window minimum.

Native and MobaXterm import use one small `dialogs.import_layout` composition helper:
nonhomogeneous stacks consider the current page; ordinary forms own a page scroller,
while table, mapping and report pages keep their existing viewports. Long complete
names/mappings can scroll horizontally. Compose wrappers before mapping and never
show_all retained conditional controls as part of resizing. Import planning,
credentials, cancellation, checked commits and reports remain authoritative.

Export's passphrase controls already expand through SecretEntry and vertical-box
fill; no protection/default/encryption change was needed. Quick Connect retains its
explicit form scroller, selected CredentialPicker card and persistent Connect/Cancel.
Destination selection retains its tree-owned scroller and operation-specific identity
validation. HostPicker search Enter now invokes the existing selection action,
without activating the enclosing dialog's Save response.

See [UI/UX baseline §23](ui-ux-baseline.md#23-master-ui-architecture-recovery--2026-12-12)
for source evidence, unchanged intentional dimensions and pending runtime acceptance.
