# Management and Operations Workspace standard

This extends the [shared configuration standard](settings-design-system.md) and
[Relay design system](ui-design-system.md). Use native GTK3 and the actual service
contracts. A management window is not a second registry, and an operations window
is not a new executor.

## Shared presentation and ownership

`widgets.management` provides `configure_dialog`, `configure_table`, `ActionBar`,
`DetailsInspector`, `configure_plain_tooltip` and opt-in `configure_compact_dialog`.
Headers and footers share Settings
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

### Compact credential management (owner corrective mission, 2026-12-12)

Credentials uses the native window title, a concise description, wrapping global
actions, full-width search, an expanding native list, compact selection actions,
provider information and Close. It has no permanent details pane or nested section
cards. The existing Credential Editor remains the detailed view. Keep the public
`dialog.toolbar` extension slot in the global action group: AppDialogs inserts SSH
Keys after construction. Do not move Import/Export or navigation into storage details.

`configure_compact_dialog` is an additive, idempotent shell for this composition.
It leaves the caller's native list/scroller and BaseDialog lifecycle intact. Its
scoped density spacing does not alter existing full-header or inspector consumers.
Cards and DetailsInspector retain their configuration/metadata responsibilities;
they are not defaults for every list, search field or essential action. Their natural
height and padding must be accounted for by the containing layout. Known Hosts,
SSH Keys and Tunnels retain their bounded vertical detail regions unchanged.

The list retains Name/Username, stable IDs and existing selection/ordering semantics.
Long values cannot reserve action-button width; selection summaries are ellipsized
and expose full metadata through plain tooltips and the authoritative editor. Only
existing provider metadata is read for the storage row; selection/search never resolves
passwords. Empty and no-match states retain the same expandable content region.

Previous UI implementation: REJECTED BY OWNER.

Corrected visual and interactive UI testing: DEFERRED TO OWNER — EXPLICITLY AUTHORIZED.

Source/static checks do not establish rendered fit or acceptance. Credentials scenes
require consolidated owner-approved reference maintenance; other tools are not
redesigned or claimed visually accepted by this correction.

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

### Run Command split operations layout

The original eight-tool Run Command composition was rejected by the owner. Its
Settings cards packed the editor without expansion inside a scrolling setup pane;
a fixed 260px vertical split hid later tools, a fixed 560px table split crowded the
output, and the execution controls lived below results. The corrective standard is
two native Paned regions: configuration above results, then Host results beside
output. Initial proportions are applied once (48% configuration, 37% table); user
splitter positions remain authoritative afterward. The native window title provides
identity without another large content title. Close remains in a compact footer.

Configuration packs targets, wrapping command tools, a directly expanding editor,
bounded expandable options and Run/Cancel in that order. Options use existing
Settings fields and unchanged defaults. Each text/table viewport scrolls itself;
this operational dialog clamps to the normal work-area limit without the general
BaseDialog outer-body scroller. Density changes update viewport minima without
replacing models or restarting work. A normal native window hint permits window
manager maximize behavior while retaining modal/lifecycle ownership.

Results use a compact heading/count/progress row, separate filters/comparison
controls, a table/output split and contextual recovery actions. The empty state
replaces both empty panes until actual result records exist. All native table
columns remain. Selected identity/status occupy compact plain-text lines with full
values accessible. stdout/stderr selectors stay visible above a dedicated full-width
search row and a flexible output viewport. Expand Output hides the existing table;
Restore Split View restores its prior position without copying buffers or changing
the selected Host, stream, query or result model. Search matching and output contents
remain unchanged; cancellation is counted only from actual engine results.

`multirun_layout` owns configuration composition; `multirun_output` owns output-only
presentation state. `ResultsView` retains authoritative result models and callbacks.
Scoped `.multirun-window` CSS changes spacing only for this tool; the shared shell,
Settings, deployment and other six tools retain their APIs and behavior. This is
an implementation standard, not a claim of owner visual acceptance. Corrected
Run Command scenes await consolidated approved-reference maintenance.

### SSH key deployment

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

## Recovery layout contract — 2026-12-12

Use the [five presentation families](ui-architecture.md#presentation-families-and-scroll-ownership)
when composing compatible tools. A modern surface does not require a section card
around every region. Credentials retains its compact native-title/full-width-list
correction; Run Command retains configuration/results and list/output splits.
Their previous owner rejection is historical evidence, not acceptance of the fixes.

Compositions that already own expanding viewports call
`BaseDialog.use_owned_scrolling()` before mapping: Credentials, Known Hosts, SSH
Keys, Tunnels and public-key deployment. Header, search, contextual actions and
response footer are not automatically wrapped when content is tall. Fixed chrome
still needs a bounded minimum; this policy does not override GTK child minima.
Quick Connect, Run Command and Destination Picker retain existing compatible
explicit scrolling/clamping implementations.

`dialogs.management_layout.bind_viewport_height` updates existing token-derived
SSH Keys/Tunnels bounds on style changes, without replacing content or selection.
CredentialPicker uses native renderer text-height requests alongside the existing
density floor. Known Hosts' intentional bounded90–180px metadata region remains.
Deployment's result grid and table receive the section's expandable allocation;
its remote installation and local Inventory outcomes remain distinct.

`DetailsInspector` continues to accept explicit non-secret fields. Its reuse of
SettingsSection alone is not a reason to replace it. Keep optional metadata bounded
and independently scrollable; essential actions must not depend on a narrow
inspector. Full values use selectable text/plain tooltips. Ordinary action labels
wrap at word boundaries, including native image-button labels; technical values
may retain character wrapping. Native FlowBox grouping preserves action handlers
and keyboard paths. Do not introduce a second toolbar or secret-preview system.

Search occupies a distinct flexible row, keeps clear behavior and authoritative
selection independent of the visible filter. Native list models remain preferred.
A persistent footer contains only necessary status and response actions, with
native focus and response registration retained. No new universal shell, global
CSS provider, token values or action dispatch layer was added.

Current evidence and all thirty findings are in
[UI/UX baseline §23](ui-ux-baseline.md#23-master-ui-architecture-recovery--2026-12-12).
That source-only recovery checkpoint deferred mapped testing. The subsequent
owner acceptance and authorized full validation are recorded in
[UI/UX baseline §24](ui-ux-baseline.md#24-owner-acceptance-of-ui-architecture-recovery--2026-12-12).
Run Command and Comfortable SSH Keys constrained-height failures remain open;
focused post-review corrections require reacceptance. Candidate generation is
authorized, but reference activation and integration remain pending.

## Stabilization of dense operational controls — 2026-12-12

The subsequent stabilization corrects the measured constrained-height failures;
the preceding failed evidence remains historical. Dense Run Command and SSH Keys
action groups reuse `ActionBar` inside a native horizontal scroll viewport. Labels
retain their complete single-line text and styled height; keyboard focus reveals
offscreen actions. Other ActionBar consumers retain their established wrapping.
This local composition is not a replacement toolbar framework.

Run Command keeps its vertical configuration/results split and horizontal
host/output split. Expanded options share the editor region with independent
scrolling, while Run/Cancel remain below it. Native font metrics protect at least
two editor/output lines; density-bound option minima update in a valid order.
Initial splitter fractions are applied only after mapping, then callbacks detach
so user adjustments remain authoritative. The body owns the outer footer inset.

SSH Keys uses the compact existing shell and one selection-action strip, with at
least five table rows and a bounded, independently scrollable metadata inspector.
Its storage-location summary occupies one ellipsized visual line, with complete
plain-text tooltip and accessible name; long paths must not displace the list or
actions. The selected key's complete path remains available in the inspector.
ForwardDialog retains all three forwarding choices in a native maximum-two-column
flow, fitting its existing width contract without changing defaults or validation.
These visible changes require scoped owner reacceptance; mapped engineering checks
do not replace it. See the current checkpoint and UI/UX baseline for actual results.
