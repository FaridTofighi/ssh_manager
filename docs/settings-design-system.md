# Native Settings design standard

The owner-authorized Settings redesign translates `Redesign Settings UI.zip`
(SHA-256 `a8c52a40e3763f2bf1718c8b511f3d596cf9312f2da45d422016a7d1eba456e5`)
into native GTK3. The prototype defines visual direction; Ophion defines actual
capabilities, defaults, validation, persistence and security. Its scripts are not
application dependencies. Native screenshots still require owner visual approval.

## Composition and ownership

`PreferencesDialog` remains the public composition root and value collector.
Its existing builder methods delegate to personalization, connection and workspace
page modules. Keep these signatures and control attributes compatible.
`PreferencesLayout` specializes the existing layout exclusively for Settings;
Host dialogs continue using `SettingsPageLayout` unchanged.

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

`theme/settings.py` defines Settings-only geometry and stylesheet rules. All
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
