# Management and Operations Workspace standard

This extends the [shared configuration standard](settings-design-system.md) and
[Relay design system](ui-design-system.md). Use native GTK3 and the actual service
contracts. A management window is not a second registry, and an operations window
is not a new executor.

## Shared presentation and ownership

`widgets.management` provides `configure_dialog`, `configure_table`, `ActionBar`,
`DetailsInspector` and `configure_plain_tooltip`. Headers and footers share Settings
surfaces; tables retain native models, columns, sorting, selection and keyboard
behavior. ActionBar wraps real buttons without replacing their handlers. The
underlying `widgets.action_groups` helpers are shared with Settings through its
existing compatibility functions. No duplicate CSS providers are installed.

DetailsInspector accepts an explicit sequence of labelled plain-text values.
Domain presenters decide which metadata is appropriate; never serialize a model
automatically into an inspector. Secrets, command bodies and private-key material
must not appear in general management lists or searches. Full public metadata is
selectable in inspectors. Tooltips use text, not unescaped markup.

`theme.management` contributes scoped `.management-window` rules to the existing
theme generator. Surfaces, accent, focus, text and borders use Relay roles. Native
row padding derives from density tokens without fixing font height. Theme/density
changes redraw presentation; they do not reload directories, resolve credentials,
connect, start operations or rewrite configuration.

Retain BaseDialog's modality, parent/monitor clamp and response ownership. Use
bounded scrolling for details/configuration and independently scrolling native
tables or output views. Operational panes are resizable. Headers, actions and
results must not compete through rigid minimum heights. Actual fit, focus and
accessibility still require owner acceptance.

## Resource management

Credentials, Known Hosts and SSH Keys use searchable metadata, native tables,
selection details and contextual actions. Global import/export/create/navigation
actions remain separate from selected-record changes and destructive actions.
Retain stable IDs or authoritative record references, and never choose another
record automatically because filtering hides the current selection.

| Tool | Presentation and preserved capabilities |
| --- | --- |
| Credentials | Name/username search, saved credential table, selected details, Add/Edit/Delete, Import/Export and SSH Keys. Provider status reflects existing metadata; list rendering does not read passwords. |
| Known Hosts | Existing four filters, search, seven columns, full fingerprints/details, verification, copy, delete, import, selected export and backup navigation. Stored records and Inventory matches are not proof of current cryptographic verification. |
| SSH Keys | Metadata search, key table and full details, Generate/Import/Deploy, public-key copy/show/derive, passphrase change, rename/delete and folder navigation. Unknown protection state stays unknown. |

Associated editors reuse SettingsSection, ChoiceCards, FormRow and SecretEntry.
Existing validation, confirmations, safe defaults, key algorithms and storage
formats remain authoritative. Credential-file export and Ophion Inventory export
remain separate workflows with different secret policies.

## Runtime and multi-host operations

Tunnels retain their configured forwards and authoritative runtime status. The
manager presents Name, Type, Listen, Destination, Status, Connections and Traffic,
plus real state summaries, search, selection actions and an empty state. Dynamic
forwarding is a SOCKS destination, not a fabricated fixed endpoint. Add/Edit Forward
reuse native configuration components. Closing the window retains the engine's
existing ownership; presentation changes do not stop or start tunnels.

Run Command separates targets, command/options and results. Multiline commands,
shell selection, variables, saved commands/history and all existing options remain.
Results preserve filters, exact stdout/stderr, output search/copy, grouping/diffs,
exports and recovery actions. Loading a command or selecting a result never executes
it. The existing confirmation, job, queue, output limits and cancellation policies
remain in force; target checks reject material changes rather than broadening a run.

Install SSH Key separates searchable public-key identity, targets, deployment
options and results. Full fingerprints and public-key availability remain visible.
The existing IdentityFile option keeps its original default and explicit Apply action. Remote
installation and local Inventory configuration are distinct outcomes; a failed
local save is not reported as successful installation configuration. Retry Failed,
Copy Report and Apply Key Setting retain their authoritative scopes and services.
Private keys are never transferred by the deployment presentation.

Both operations reuse the existing `TargetChooserDialog`: one real Inventory Host
projection, hierarchical search and operation-specific eligibility. Do not use the
writable destination picker to select execution targets. Preserve stable Host
identities, deduplication, exact reviewed scope and existing task cleanup. Shared
result/status presentation does not merge the command and deployment engines.

## Destination and export configuration

Move Host uses the existing `GroupPickerDialog` and GTK-free destination model.
Its operation context distinguishes selected Hosts/current locations from the
chosen destination. Current-location no-ops are disabled; source and destination
identity are checked before the existing backend move. Store and Folder semantics,
staged folder creation, collisions, credential/favorite/color associations and
session ownership remain intact. Folder identity remains path-based with conservative
submission checks, not a new durable UUID or atomic filesystem transaction.

Export inventory uses separate scope, metadata, protection and privacy cards.
Unavailable selection scopes cannot become whole-inventory exports silently.
Passphrase fields appear only when protection is enabled; the original default,
validation, encryption and format remain unchanged. Smart groups follow actual
implementation eligibility. Inventory exports exclude secrets but can still contain
sensitive infrastructure names, addresses, usernames, notes and classifications.
Use the existing exporter, file chooser, overwrite policy and checked writes.

## Lifecycle, validation and reference maintenance

Keep domain operations in existing controllers/services and presentation helpers
free of direct persistence. Reuse TaskRunner/dispatcher boundaries; disconnect
listeners, release callbacks and reject stale owners. Preserve public methods,
compatibility shims, patch targets, architecture boundaries and class-size ratchets.

For the owner's eight-tool modernization mission:

**Visual and interactive UI testing: DEFERRED TO OWNER — EXPLICITLY AUTHORIZED.**

Focused pure security/identity/persistence/lifecycle tests and mandatory static
checks provide engineering evidence, not visual or interactive acceptance. No GUI
tests, mapped walkthroughs, screenshots, geometry campaigns, snapshots or full gate
are run for this mission. All eight tools and associated dialogs intentionally change
appearance. Consolidated owner acceptance and visual-reference maintenance remain
pending; approved artifacts, comparison thresholds, masks, CI and reference
approval requirements remain unchanged.
