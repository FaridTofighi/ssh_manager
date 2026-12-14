# Ophion GTK UI architecture

## Presentation families and scroll ownership

The recovery branch introduces an additive allocation policy, not another window
hierarchy. Native widgets and existing Relay components remain shared. A family
chooses its expanding region, scroll owner and response placement explicitly:

| Family | Expands / scrolls | Header and footer | Width, resize and focus contract |
|---|---|---|---|
| Application Shell | Workspace and session panes; Sidebar tree and tabs have independent navigation | Existing header/Activity Rail/status stay in shell | Preserve approved Sidebar minima and terminal grids; bounded labels expose full values; retain widgets through density changes. |
| Configuration | Retained Settings/Host pages, Quick Connect form, export/import configuration | Page identity and response controls outside the owned scroller | Height-for-width labels and native work-area clamp; page/draft state survives selection and resizing. Simple short dialogs retain automatic body fallback. |
| Management | Native resource list/table; optional bounded metadata inspector | Compact contextual actions and persistent Close | Main list owns expansion; essential actions stay outside narrow inspectors. No permanent Credentials inspector. |
| Operations | Command editor/results splits, deployment results or transfer panes | Operation controls remain adjacent to configuration; responses stay outside results | Native splitters preserve user allocation; independent viewports retain models/output/jobs. Minimum-size tradeoffs require mapped evidence. |
| Selection | Destination or Host target tree/list | Search/context and selected summary/actions remain distinct | Stable IDs, own expansion/search state, no persistence from generic selector; direct parent selection and eligibility stay domain-owned. |

`BaseDialog.use_owned_scrolling()` is an opt-in before mapping for compositions
that already own viewports. It prevents generic outer-body reparenting while
retaining the established 85% work-area height clamp. It does not magically solve
oversized fixed chrome: consumers still own meaningful minima and accessible
responses. Existing compatible private overrides remain available. Simple dialogs
continue using automatic form scrolling. That fallback now shows only its new
wrappers, retaining child visibility, packing and focus; it does not call show_all
on existing content. Retain the direct content branch containing the registered
response area: GTK may place the ButtonBox inside a wrapper. Comparing only the
ButtonBox to direct children incorrectly moves that wrapper into the viewport.
Quick Connect and the form fallback share `content_branch` for this purpose.
Never put persistent responses inside a scrollable page.

`dialogs.layout_policy` keeps automatic width constraints separate from authored
label caps, uses actual local allocation when available, and coalesces resize/style
updates with destroy cleanup. Enlarging/re-scaling may restore an automatic cap;
explicit caller changes replace it. This is native request negotiation, not geometry
acceptance or a substitute for local container design. Ordinary action labels wrap
at word boundaries, including labels nested in native image buttons. Technical paths
and metadata may retain WORD_CHAR wrapping for full-value access. Shared
DetailsInspector remains non-secret and optional; its configuration-card ancestry
alone is not evidence of a defect. Bounded consumer viewports are preferred over
placing essential controls inside it.

The source-only recovery checkpoint did not establish runtime fit. The later
scoped owner acceptance and authorized mapped validation, including remaining
failures and unverified conditions, are recorded in
[UI/UX baseline §24](ui-ux-baseline.md#24-owner-acceptance-of-ui-architecture-recovery--2026-12-12).
No general accessibility or all-work-area acceptance is implied.

### Current presentation dependencies

`BaseDialog` supports simple-form fallback plus the additive owned-scroll policy.
Settings and Host share `PreferencesLayout`/`SettingsPage`; native/MobaXterm import
share current-page scroll composition. Generic `configure_dialog` still supplies
identity styling, not a mandatory scroller. `configure_compact_dialog` remains the
Credentials/list-specific shell; `configure_command_shell` and `compose_workspace`
retain Run Command's correction. No common helper chooses or mutates domain targets.

Management presenters own their native table, search and action regions. Optional
`DetailsInspector` consumers are Known Hosts, SSH Keys, Tunnels and deployment;
Credentials uses its existing editor instead. Management ActionBar consumes the
shared wrapping action group; session icon toolbars retain their distinct existing
icon-button composition. Macro tooltip adapters reuse management's plain-text helper.

Quick Connect's `_CredentialList` compatibility surface derives from CredentialPicker;
pure CredentialSelection remains the effective identity. Destination consumers share
GroupPickerDialog/destinations; command and key deployment share TargetChooserDialog.
A destination is a writable container, a target is an eligible existing Host. These
selection models are not merged. The output module owns output metadata composition;
the previous Run Command layout function remains a compatible delegate.

One existing application theme provider owns scoped Settings/management/session CSS.
New layout helpers introduce no provider or tokens. Source dependency inventory and
method-preservation manifests are retained externally with recovery evidence;
name-based call counts are not treated as proof of dynamic runtime ownership.

## Management and operations tools

The [Management and Operations Workspace standard](management-design-system.md)
defines shared native presentation for Credentials, Known Hosts, SSH Keys, Tunnels,
multi-host commands, public-key deployment, Host moves and Ophion export.
`widgets.management` and `widgets.action_groups` reuse Settings components and
Relay tokens; domain presenters keep models/actions explicit. Existing controllers,
registries, engines and persistence remain authoritative. Target selection remains
distinct from writable destination selection. No generic executor or serializer is
introduced. Historical GUI exemptions and later owner acceptance/full validation
authorization are recorded separately in development state; reference activation
remains an explicit owner decision.

## Universal session creation and temporary authentication (2026-12-11)

`widgets/session_launcher.py` shares the native New Session menu between the
selection-independent Workspace header and SessionStrip. Window actions remain
`new-local-tab` and `quick-connect`; no connection code lives in the widget.
`dialogs/quick_connect.py` reuses SettingsSection, ChoiceCards, SecretEntry and
the metadata-only `widgets.credential_picker.CredentialPicker`. Its pure
`CredentialSelection` owns the effective ID independently of native row navigation
and filtering. Click/Enter commits selection; Clear removes only that form reference.
The explicit QuickConnectLayout retains fields in one form scroller, with header,
feedback and response actions outside it. A pure request value excludes inactive authentication fields and
secret-bearing repr output. `controllers/quick_connect.py` owns parsing, modal
reentrancy, owner/context revalidation and the synchronous request handoff.

`temporary_connection.py` holds runtime-only Host identity and a shared credential
reference outside persisted metadata. CredentialController guards temporary entries
against Inventory lookup, legacy password fallback and saving. Native SSH, Paramiko,
file-browser and RDP sessions retain their existing connection engines and receive
the same deferred credential provider. `session_initialization.py` seeds only a newly
created session's existing transient manual-password field; Paramiko consumes its
initial value once. Split preparation creates a fresh provider without copying a
primary terminal password. `session_auth.py` reuses nonterminal resolution/retry
guards, and `session_identity.py` prevents temporary/persistent lookup collisions.

Quick Connect does not acquire Inventory identity by matching an address. Saved
references pin username/store identity; account changes fail closed, password changes
are re-read, and normal private-key/agent/passphrase policy is retained. No new
credential cache, auth engine, registry, format, encryption or runtime dependency.
Explicit Save to Inventory retains the existing Add Host transaction and credential
binding workflow. Temporary pages are excluded from Broadcast before publication.

The owner waived GUI/visual testing for this mission; focused pure/static checks do
not establish interactive authentication, geometry or accessibility acceptance.
Header and Quick Connect visual-reference maintenance remains pending; approved
artifacts, CI and comparison governance are unchanged.

Layers, the rules the tests enforce and the seams (`InventoryBackend`, `TaskRunner`, `ControllerBase`, the
terminal components) are in `architecture.md`.

```
ophion/
  gtk_main.py           CLI entry → SSHManagerApplication
  gtk_app.py, gtk_terminal.py, password_dialog.py, vte_bridge.py, connector.py
                        alias shims (phase 4.3): the same modules as ophion/gtkui/<name>.py
  config_viewer.py      GTK-free config lint/save helpers (+ lazy dialog re-export)
  tasks.py              TaskRunner, CancelToken (GTK-free; gtkui/tasks.py delivers on the main loop)
  gtkui/
    gtk_app.py          SSHManagerApplication + SSHManagerWindow (composition root) + re-exports
    gtk_terminal.py     TerminalTab (one session) and TerminalNotebook (workspace): delegators to terminal/
    terminal/           the tab's and notebook's components: stats, spawn, input, broadcast, hostkeys,
                        auth, tiles, labels, toolbar, pages (see architecture.md)
    password_dialog.py  re-export of gtkui.dialogs.password
    vte_bridge.py       Paramiko channel ↔ Vte.Terminal
    connector.py        Paramiko connections (worker thread, GLib callbacks)
    tasks.py            GlibDispatcher, run_task()
    shortcut_keys.py    is_favorite_key (a leaf: used by the tree and the Favorites list)
    constants.py        RowKind, TreeColumn, Icons
    i18n.py             _() / ngettext()
    validation.py       alias, port, host name and group-name validators
    menu_spec.py        MenuItemSpec / MenuSection / menu_layout()      (GTK-free)
    view_models.py      DetailContent / DetailAction / status_text()      (GTK-free)
    host_facts.py       relative time, latency levels, auth summary, breadcrumbs, connection text (GTK-free)
    health.py           compute_health() for the top-bar indicator     (GTK-free)
    workspaces.py       workspace (inventory) list, recent inventories   (GTK-free)
    identity.py         avatar initials of the local user              (GTK-free)
    latency.py          LatencyProbe: threaded, cached TCP connect timing
    host_history.py     HostHistory: last connected + activity (.host_history.json)
    unlock_flow.py      start-up: set / ask for the master password, recovery key, key file missing
    migration_flow.py   the dialogs of the move to the key file (ophion/migration.py does it)
    assets/icons/       bundled sshm-*-symbolic.svg outline icons
    assets/app-icon/    the application icon "ophion" (hicolor PNGs from data/icons, see "Icons" below)
    theme/              density (Compact/Comfortable presets), tokens (palette; live Space/Size/
                        Layout/FontScale views), stylesheet generator, fonts, css_dark/css_light,
                        loader, terminal_schemes
    widgets/            chips, status_dot, dot, toast, empty_state, ready_state, secret_entry,
                        icon_button, menus, forms, icons (SvgIcon), searchable_list
    dialogs/            base, confirm, prompt, files, secrets, settings_layout, list_manager,
                        host_dialog, preferences, credentials, credentials_transfer, group_picker,
                        child_group_chooser (New Host / drop on a top-level group: search +
                        list of its child groups, "Create new group"), config_viewer, password,
                        bulk_tag, native_export / native_import (the .ophion export dialog and
                        import wizard), security_page (Settings → Security)
    views/              header (top bar), sidebar, session_tree, host_page, workspace, statusbar
    controllers/
      base.py               ControllerBase: notify/settings/… forwarded to the window at call time
      ports.py              AppContext and its Protocols (what controllers use of the window)
      ui_state.py           UiState + load/save (tolerant)                 (GTK-free)
      notifications.py      ToastController + MessageHistory               (GTK-free)
      tree_controller.py    search/filter parsing, row building, empty states (GTK-free)
      details_presenter.py  selection → DetailContent, quick-connect parser (GTK-free)
      context_menus.py      MenuSpec builders for the tree                  (GTK-free)
      shortcuts.py          action table, accelerators, Gtk.ShortcutsWindow
      actions.py            WindowActions facade for menus/presenter
      tree.py               TreeController: rebuild, selection, smart groups, context menus
      drag_drop.py          DragDropController
      session_controller.py SessionController: open hosts, Paramiko, status, audit log, quick connect
      credentials_controller.py  credential resolution, permissions, password persistence
      host_actions.py       HostActions: create/edit/duplicate/move/tag/delete hosts
      group_actions.py      GroupActions: parent/child group CRUD
      inventory.py          reloads, shared inventory polling, Git watch
      app_dialogs.py        settings, credentials, config file, about, shortcuts
      security.py           SecurityActions: Settings → Security (unlock mode, recovery key, saving off)
      layout.py             sidebar visibility and width, focus mode, narrow variant, brand alignment
      colors.py             per-item tree colors
      native_transfer.py    NativeTransferController: .ophion export (dialog, worker write) and import
                            (wizard, then colours / smart groups saved after the commit)
      host_page.py          HostPageController: page content, ready state, tabs, latency, history
```

## Responsibilities

- **Views** build widgets and expose callbacks or attributes. They hold no
  inventory logic. Examples: `SidebarView.on_search_changed`,
  `SessionTreeView.populate(rows)`, `HostPageView.set_content(content)`.
- **Controllers** contain the UI logic and never construct widgets, apart
  from opening dialogs. Each one gets the window (`self.win`) to reach shared
  services (`manager`, stores, settings) and its sibling controllers
  (`win.tree`, `win.sessions`, …). They subclass `ControllerBase` and use its
  forwarders (`self.notify(…)`, `self.settings`, …) rather than `self.win._…`.
- **Tree expansion state** lives in `SessionTreeView.expanded_keys`: the
  `(kind, parent, child)` keys of the groups opened in this session.
  - **Startup:** a new view starts empty, so **every launch shows all groups
    collapsed**. The set is never persisted (not in `.ui_state.json`,
    settings or workspace files), and old keys found there are ignored.
  - **Rebuilds:** `populate(rows)` fills the store with the model detached,
    then expands exactly those rows, parents first. Keys of deleted groups are
    dropped. `TreeController.remap_group_keys` carries an open group across
    a rename or move.
  - **Search and filters:** `TreeController.rebuild` passes
    `populate(rows, temporary=search_reveal_keys(...))`. The ancestors of
    the matches open without touching `expanded_keys`, so clearing the
    search restores the user's view.
  - **Selection:** `restore_selection` never expands anything; a previous
    selection inside a closed group is simply not re-selected. User actions
    (`select_host` / `select_*_group`, `reveal=True` by default) open the
    ancestors via `reveal_path`.
  - **Imports:** `reveal_imported` opens only the first level of the
    imported top-level groups.
  - **Temporary opens:** rows opened by drag hover or GTK's type-ahead search
    are closed again afterwards.
  - **Helpers:** `set_row_expanded` / `set_row_collapsed`, `expand_to_row`,
    `expand_all_rows` and `collapse_all_rows`.
- **GTK-free modules** hold logic worth testing without a display: tree
  rows, filters, menus, toast rules, UI state, validation and presenters.
- **`SSHManagerWindow`** creates services and controllers, builds the views,
  connects view callbacks to controller methods, registers actions, and
  loads and saves `UiState`.

## Window layout

```
HeaderView (top bar: 44 px Compact, 76 px Comfortable)
Paned ─┬─ SidebarView ─ ActivityRail · contextual header/search/chips · SessionTreeView · bulk bar · Keys footer
       └─ HostPageView ─ page bar · host header ·
                         Overlay[ TerminalPage(ReadyState | TerminalNotebook) + HostPanel ] ·
                         info bar (docks the current session's status bar)
TerminalNotebook ─ SessionStrip (tabs · + · all-sessions ▾ · toolbar) · broadcast strip ·
                   Stack[ placeholder | Notebook (pages, tabs hidden) | tile grid ]
```

There are no content tabs. The host bar (page bar + host header) shows the
host of the session in front, or the tree selection when no session is open
(`HostPageController.selection()`); selecting another host in the tree never
switches tabs. Host details and activity live in `HostPanel`, a `Gtk.Revealer`
over the right edge of the session area (below the session strip), opened by
the ⓘ button, Ctrl+I/F9, the `···` menu or the ready state's *Host details*
link, and closed by Esc, a click elsewhere in the workspace or its close
button. The header's activity popover has *All* / *This host* filters.

`SessionStrip` replaces the notebook's own tab row so `+` can follow the last
tab: one focusable `SessionTab` per session (status dot, ellipsized label,
close button, tooltip from `TerminalNotebook.tab_tooltip`), overflow chevrons,
drag-to-reorder (`notebook.reorder_child`). Labels come from the pure
`gtkui/tab_labels.session_tab_labels()`: name / IP / both
(`TerminalNotebook.set_label_mode`, Settings → Appearance → Tab label, saved as
`tab_label_mode`), stable duplicate counters, and Rename overrides.

In Compact, `HostPageView.apply_density()` re-parents the same widgets:
- **Host bar:** the page bar is hidden; its ⓘ, *More* and primary buttons
  move into the host header, which becomes the one-line host bar.
- **Session strip:** 33 px, directly under the host bar (tile mode gives the
  toolbar its own row instead).
- **Status bar:** the info bar becomes one line, with the session stats on
  the left and the fields on the right.

### Active pane

Split panes and tiles share one activation path. The pure
`gtkui/pane_activation.ActivePane` keeps the ordered panes and the one active
pane: there is exactly one, a new split is active, closing the active pane
activates its neighbour, a re-layout keeps it, and re-activating it is a no-op.
- **Tab level:** `TerminalTab.activate_pane(term)` updates the `ActivePane`,
  restyles the frames once, reports to the notebook (`on_activated`) and moves
  keyboard focus.
- **Workspace level:** `TerminalNotebook._on_tab_activated(tab)` makes the
  tab current. Tile mode syncs the tile frames, toolbar and host/status bar;
  tabs mode switches the page. `TerminalNotebook.activate_pane(tab, term)` is
  the public entry point.
- **Callers:** clicks, Alt+arrows, Ctrl+Tab, Alt+1…9, the session strip, new
  and closed splits, and the terminals' own focus-in all go through it.
- **Layout changes:** tile ↔ tabs and closing a session preserve the current
  session and restore terminal focus after mapping (`_set_tile_mode`,
  `close_tab`, `_focus_after_layout`). The notebook's switch-page is ignored
  while the layout is rebuilt. A user toggle (`_as_user`) always hands the
  keyboard back; other changes do only if focus was in the sessions area. See
  `tests/test_gtkui_tile_focus.py`.

`PaneFrame` is an input-only `Gtk.EventBox` around the styled box
(`frame.style()` carries `pane-frame` and the state classes). Every GdkWindow
inside the pane is then below it, including the terminal, scrollbar, header
buttons, footer, padding and border. Its capture-phase `GestureMultiPress`
(all buttons) activates the pane and never claims the sequence, so VTE still
gets the press. A press inside a split pane of a tile is left to that pane's
own frame. The divider, the tile gutters and the scroll wheel never activate.

**Header buttons: the hit area must equal the drawn area.**
- **No window in a button:** widgets that only draw (`SvgIcon`, `Dot`,
  `StatusDot`, `AppLogo`) have no GdkWindow (`set_has_window(False)`). A
  `Gtk.Button` takes the pointer through its own input window, raised above
  its children when it is mapped. An icon with a window of its own that is
  swapped in later (`IconButton.set_icon`, as zoom ↔ restore does) would be
  stacked above it, and only the button's edges would react.
- **No size changes on hover:** never change size-affecting CSS (padding,
  border, margin) on hover or focus; change colours only.
- **Fit inside the header:** header controls must be at most the header's
  inner height and vertically centred. Size them as icon buttons (`flat
  toolbar-icon`, like zoom, close and the tile's broadcast toggle), never as
  taller pills (see `tests/test_gtkui_pane_header_geometry.py`).

`tests/test_gtkui_pane_header_hitarea.py` checks both.

### Density

`theme/density.py` holds the presets and the active one. Views implement
`apply_density()`, which sets every token-driven size, margin and icon size
and runs at construction. `SSHManagerWindow.set_density()` activates a
preset; `_on_density_changed()` then does the following in order:
1. reloads the CSS and re-applies the base font;
2. calls `apply_density()` on the top bar, sidebar, tree, notebook and host page;
3. moves a default-width sidebar to the new default
   (`LayoutController.on_density_changed`).

Dialogs, menus and popovers read the tokens when they are built.

### Focus mode

The `toggle-maximize` action (F11, Ctrl+Shift+M, the avatar menu and the
session toolbar's overflow menu) hides the top bar, sidebar, host bar and
status bar. The tabs or session row, the broadcast strip and the terminal
stay. Esc leaves focus mode unless a terminal has focus; if broadcast is on,
the first Esc stops broadcasting. The state is saved as `terminal_maximized`.

`HostPageController.refresh()` turns the tree selection into a
`HostPageContent` (host, group, multi-selection or overview) and is called on
selection, status, session, history and theme changes. `TerminalNotebook`
composes the workspace: its session toolbar sits at the end of the tab strip
in tabs mode and on its own row in tile mode, and the current tab's
`SessionStatusBar` is reparented into the info bar (`set_status_dock`). It
reports output through the `log(message, level)` callback and session changes
through `on_sessions_changed`.

The pane separator is the sidebar border; `LayoutController` keeps the top-bar
brand block exactly as wide as the sidebar so the two dividers line up.
One control per function: the sidebar toggle lives in the top bar, never in the
sidebar itself (`HeaderView.sidebar_toggle_button`, after the wordmark, so it
stays put when the brand block changes width).

### Where a new host goes

`HostActions.prompt_new_host`, the group's right-click **New Host…**
(`create_host_in_current_group`) and **Import .rdp Files…**
(`RdpFileActions.import_files`) use the selected row
(`HostActions.selected_target`). A right-click selects the clicked row first.

| Selected row | New host goes to |
|---|---|
| A host | That host's group |
| A sub-group | That sub-group |
| A top-level group (app store) | The top-level group itself, `(group, "")`; the tree lists such hosts under the group |
| A top-level group (folder inventory) | A child group you choose: hosts live in its `.conf` files |
| Nothing, or a shared (read-only) inventory | A group you choose ("Choose a Group for the New Host") |

## Adding things

### A new dialog

1. Subclass `BaseDialog` in `gtkui/dialogs/`. Pick a `DialogSize`, add
   content with `add_body()`, then `add_cancel()` and
   `add_primary(_("_Action"), destructive=…)`.
2. Use `FormSection` and `FormRow` with validators from `validation.py`, and
   call `set_response_validator(lambda r: not is_accept(r) or section.validate())`.
3. Provide an `ask()` that runs, reads the values, destroys the dialog and
   returns a result. Call it from a controller.
4. **Width:** every wrapping label in a dialog uses `widgets.forms.wrapped_label`
   (`width_chars` / `max_width_chars`; pass `width=` for a pixel budget). A
   wrapping label without them asks for its unwrapped width, and a
   non-resizable dialog would open that wide; the password dialog opened at
   831 px instead of 420. `BaseDialog` also enforces the rule before every
   show:
   - **Labels:** `fit_wrapping_labels` limits every wrapping label to the
     dialog's text width, in the label's own font.
   - **Window:** `width_limit` caps the dialog at its `DialogSize`, 85 % of the
     work area, and a narrower parent window (at least 320 px). A dialog
     whose content still asks for more is logged at debug level and opened
     at the limit, resizable, so the text wraps.
   - **Large screens:** keep the standard width.
   - **Minimum width:** a resizable dialog opens at its minimum width when
     that is wider than the limit, so fixed rows must be able to shrink too.
     `settings_layout.let_shrink` wraps the labels and check boxes and
     ellipsizes the combos of a page (Preferences and the Host dialog, also
     for the pages they fill later); buttons beside a field go on the next
     line; colour swatches are eight to a line (`widgets/accent_picker.py`).
     Rows of many buttons are split into fixed lines by purpose (Known hosts,
     Tunnels, SSH keys, Multi-Run); entries that expand get a small
     `width_chars` (the default minimum is 150 px).
   - **Checked by** also: `test_fixed_content_fits_the_standard_width_too`
     (every dialog's minimum width, both densities).
   - **Checked by:** `tests/test_dialog_sweep.py` builds every dialog with
     long messages; `python3 -m tests.dialog_sweep` prints the table.
5. Never put a list that grows with the inventory (groups, hosts) into a
   message: use `widgets/searchable_list.py` (one `TreeView`, filtered) or
   "first N … (+M more)". `BaseDialog` caps any dialog at 85 % of the
   monitor's work area (the body scrolls) and `PromptDialog` scrolls long
   messages, but that is a safety net.

### A new action, shortcut or menu entry

1. Add an `ActionSpec` to `controllers/shortcuts.py`, with accelerators if it
   needs them. It then appears in the shortcuts window automatically.
2. Map its name to a controller method in `SSHManagerWindow._register_actions`.
3. For a context-menu entry, add a `MenuItemSpec` to the right section in
   `context_menus.py`. If it needs a new callback, add a one-line method to
   `WindowActions`.

### A toast

```python
self.win._notify(_("Copied."), Level.SUCCESS)           # auto-dismisses
self.win._notify(_("Upload failed."), Level.ERROR,      # stays 30 s (warnings 20 s), always in history
                 action_label=_("_Retry"), action=retry)
```

Use `Level.INFO` for hints. Every toast is also recorded in the message
history popover in the header bar.

## Theme

- **Source of colours:** `theme/tokens.py` holds the light and dark palettes,
  as roles; the stylesheet and cairo-drawn widgets read them through
  `current_palette()`. Literal colours exist only in the token modules
  (enforced by tests).
- **Switching:** `ThemeManager` (`theme/loader.py`) keeps one CSS provider,
  swapped on every change. Its listeners (`callback(is_dark)`) let drawn
  widgets repaint.

### Accent colour

- **Choosing it:** Preferences → Appearance → Accent colour
  (`widgets/accent_picker.py`): ten presets or a custom `#RRGGBB`.
  - Each choice is applied at once (`ThemeManager.set_accent`); Cancel
    restores the previous accent.
  - It is saved as `accent_color` in the UI state, next to `theme_mode`, and
    applied before the window is built. A missing or invalid value means
    `"default"`.
- **Default:** `"default"` returns the palette itself (today's green): no change
  for anyone who never picks a colour.
- **Accent roles** (`theme/accent.py: ACCENT_ROLES`): `accent`, its hover and
  pressed shades, `accent_text`, `accent_tint`, `accent_soft_border`,
  `on_accent`, `bg_selected`, `focus_ring`, `pane_border_focus`,
  `pane_header_bg_focus` and `avatar_bg` (the avatar shows its initials in
  `on_accent`).
- **Derivation** (`derive_accent(base, dark)`, pure Python):
  - **Hue and saturation:** kept from the chosen colour.
  - **Button:** the lightness is tuned per theme so the button text (white,
    else near-black `#0B1210`) reaches 4.5:1 and the button 3:1 on the
    surface. Hover and pressed step away from the text colour.
  - **Selected row and focused header:** the accent mixed into the theme's
    surface (about 9–10 %), less if text or icons would lose contrast on it.
  - **Links and focus ring:** a lighter shade in the dark theme; the button's
    own shade or darker in the light theme.
  - **Unreadable colours:** a colour that cannot pass by lightness alone loses
    saturation step by step, and `adjusted` is set (the picker says "Adjusted
    for readability").
  - **Guarantee:** every `CONTRAST_PAIRS` row passes, for the presets and for
    200 random colours, in both themes (`tests/test_accent.py`).
- **Never changes with the accent:** success / connected, warning, danger,
  info, the broadcast violet, neutral text and surfaces, environment badges,
  and the terminal colours (including the dark scheme's selection `#28443a`).
  A hue within ±25° of the broadcast violet only gets a hint in the picker.
- **Adding a preset:** add `(id, English name, base colour)` to
  `ACCENT_PRESETS` in `tokens.py`. The picker shows it (named
  "<Name> accent"), and the tests check its contrast and that its lightness
  alone changes.

### Inventory Activity Rail and contextual projections

`widgets/activity_rail.ActivityRail` selects four `InventoryView` values, in order:
Folders, Environments, Favorites and Tags. Its bottom Settings gear dispatches the
existing `win.settings` action; it is not a fifth view. `SidebarNavigation` composes
the rail alongside one `SidebarView` content shell. Keys remains in the content
footer. The old horizontal mode row and embedded Favorites are detached, nonfocusable
compatibility objects, destroyed with their owners; they are not parallel UI surfaces.

`controllers/environment_sidebar.EnvironmentSidebarController` coordinates the
views, registry subscriptions and pure projections. `TreeController` constructs
searched inventory rows once per rebuild and populates one `SessionTreeView` model.
Switching views rebuilds this display projection without refreshing inventories,
pruning credentials or saving favorite associations. There are no four inventory
stores, duplicate Environment/tag registries or persistent cached tree models.

- **Folders:** the actual hierarchy and ordering, with Environment badges and all
  existing actions. The dedicated Environment filter does not affect this view.
- **Environments:** the existing `env_grouping` projection, registry aliases,
  unlisted/No environment rules and horizontal chips. Empty registries do not force
  a switch to Folders. Protected metadata does not imply Production Safety enforcement.
- **Favorites:** `inventory_projection.favorites_rows` resolves existing favorite
  keys in persisted order. Favorite folders retain their actual subtree; separately
  starred descendants remain independent roots with distinct display scopes. The rail
  item is always present, including the dedicated empty state. Existing Store UUID
  and Folder path keys, limits, rename/remap hooks, read-only restrictions and
  per-inventory `.ui_state.json` storage remain. Removing a favorite removes only its
  association. Legacy `favorites_expanded` remains readable but is not repurposed as
  persisted expansion state for the new tree. Starring updates the active Favorites
  projection through the existing listener; every repeated Host occurrence gets status
  updates. Ctrl+D remains tree-local; terminal end-of-input is unchanged.
- **Tags:** existing comma-separated Host tag options are trimmed and lowercased
  exactly as existing tag search; first spelling is retained for group labels.
  Chip multiselection uses OR. Explicit advanced filter expressions retain their
  existing AND semantics. A Host can appear in multiple groups, but contextual totals,
  selected-host actions and drag payloads deduplicate the same underlying object.
  `RowKind.TAG` is a virtual group, outside `GROUP_KINDS`: only expand/collapse actions,
  no folder mutation or tag-assignment drag semantics. Hosts and real nested folders
  retain existing context menus and inventory paths. Empty tags create no fictional group.

Display scopes distinguish `tag`, `favorite` and existing Environment projections.
They never replace real Host IDs or inventory keys. Environment badges remain on
Folders/Favorites/Tags Host rows. Shared inventory identity is separate from personal
identity; missing/deleted objects cannot retarget a stored UUID selection by name.

`inventory_view_state` stores each view's search, advanced filter, expanded keys,
selection and scroll anchor in memory. Environment and tag chip selections remain
separate coordinator state. The one existing tree restoration lifecycle is reused;
search-reveal expansion is temporary, and selecting a view never activates a Host.
Folder remapping updates inactive histories. Inventory-source changes clear stale
selection/expansion histories. Only existing `folders`/`environment` startup mode
and prior UI-state fields are persisted; Favorites/Tags do not widen the schema.

`controllers/inventory_layout` receives explicit sidebar/paned ports at composition.
The content-footer collapse action keeps only the rail; selecting a view or focusing
search restores content and its saved width. The existing Sidebar toggle and focus
mode still fully hide the Sidebar for maximum terminal space. Rail-only width is
never saved as the expanded width. No terminal/session widget is reconstructed.

This replaces the embedded-list geometry contract: old Favorites UI goldens and
exact header allocations require consolidated reference maintenance, not weaker
assertions. See [Relay design system](ui-design-system.md#inventory-activity-rail)
for geometry and acceptance status.

### Tree colours

**Resolution order.** `ColorController.item_color_for(parent, child, alias)`
(`controllers/colors.py`) is the one resolver. The tree (through
`TreeRow.color`), the details header's icon tile and the group pickers'
folder icons all use it. In order:
1. the host's own colour (hosts only);
2. the nearest coloured group above the item: its own path, each shorter path,
   then the top-level group (`a/b/c` → `a/b` → `a` → the top-level group);
3. the default for its kind: "Default group colour" or "Default host colour"
   (Preferences → Appearance);
4. `""`: the theme's `icon_default`. This is "Automatic", today's behaviour.

**Readability guard.** A default is drawn at the nearest lightness that keeps
3:1 against the tree surface and the selected row of the current theme
(`theme/accent.readable_color`; hue and saturation are kept). The stored value
never changes, and the picker says "Adjusted for readability in the
light/dark theme." Per-item colours are drawn exactly as the user chose them.

**Live changes.** A new default or a theme switch updates the colour column of
the open tree in place (`TreeController.recolor`), so selection, expansion and
scroll stay.

**Storage.** The defaults are display preferences in the UI state
(`default_group_color` / `default_host_color`, next to the accent colour).
They are never exported: an item without its own colour exports `color: ""`.

**Never recoloured:** status badges, the read-only lock and the broadcast
violet.

**Context menu.** "Use Default Colour" removes only the item's own colour.

**Per inventory.** `UiState.inventory_colors` holds one
`{"groups": {…}, "hosts": {…}}` per inventory (the resolved inventory path, as
for favorites); `ColorController.activate()` picks the active one at start and
on a workspace switch (`InventoryController.load_workspace`), and edits go to
those dicts in place. The flat `group_colors` / `host_colors` keys are still
written with the active inventory's colours, for older versions. A file from
before (no `inventory_colors`) had one set for every inventory: it is kept as
`unscoped_colors`, and each inventory, the first time it opens, takes the
entries that match its own items (what it showed before, without the other
inventories' and the orphaned ones). A store that failed to open (read-only and
empty) does not take its share yet. Colours of `[Shared] …` rows go with every
inventory, as the shared inventory shows next to each one.

**Keys follow the item.** Per-item colours are keyed by path (groups
`parent` / `parent/child`, hosts `parent::child::alias`) in both inventory
kinds. `ColorController.move_host` / `move_group` (`remap_color_keys`) carry
them after a rename or move (Edit, Move, bulk move, drag and drop, group
rename and move, next to the credential and favorite sync) and drop stale keys
at the new place; `forget_host` / `forget_group` remove them after a delete.

## Icons

- **Application icon:** the icon name is `ophion`: a spiral mark (orange,
  cream, dark green) on a transparent background, with no tile. Its files are
  in `gtkui/assets/app-icon/hicolor/<size>x<size>/apps/ophion.png` (16, 22, 24,
  32, 48, 64, 96, 128, 256, 512 px).
- **Source:** `data/icons/source/SOURCE_ORIGINAL_UNMODIFIED.png`, the approved
  artwork byte for byte (raster, RGBA). `tools/prepare_ophion_icon.py` makes
  every size from it (Pillow + numpy, development only):
  - **Crop:** a square centred on the mark's opaque core, with 6 % padding.
  - **Resample:** each size is a downscale of that square.
  - **Nothing else:** no recolouring, smoothing, sharpening or retouching.
  - **Result:** the mark fills 87–92 % of each square, centred within 1 px
    (asserted by `tests/test_app_icon.py`).
  - **Regenerate:** `python tools/prepare_ophion_icon.py`. Change the script,
    never the PNGs.
  - **Haze:** the source's faint background haze is kept; inside the square its
    alpha is at most 2/255. `--clear-haze` exists but is not used.
- **Raster only:** there is no vector and no `ophion.svg` (an SVG wrapping the
  PNG would mislead). Sizes above 1024 px, or print use, need a vector redraw.
  At 16 px the three bands merge into a spiral blob.
- **Startup:** `install_app_icon()` (`widgets/icons.py`) adds the hicolor
  folder to the icon theme search path and makes `ophion` the default icon of
  every window and dialog, before the first window opens. If the theme cannot
  find it, the packaged files are used; a missing icon never stops the app.
  No window sets an icon of its own.
- **Where it shows:**
  - **Header brand slot:** `widgets/app_logo.py` draws the mark as it is, with
    no clip, border or shadow. It uses the smallest PNG at least as large as
    the slot at the screen's scale, scaled down with HYPER, never enlarged.
  - **About logo:** at 128 px; the theme's drop shadow is removed.
  - **"Add your first host" welcome:** the mark at 128 px instead of the card
    (`ReadyState.set_content(logo=True)`).
- **Transparent in both themes:** the header, welcome and About marks are
  drawn as they are, directly on the background. There is no plate, outline,
  glow or shadow, and the mark fills the header's brand slot.
- **Known limitation:** the cream band is weak on white, and the dark-green
  accent on near-black; at header size the mark reads as an orange ring. This
  is the owner's decision. It is not handled by recolouring, and the artwork
  is never changed in code.
- **Packaging:** the AppImage installs the same files under
  `usr/share/icons/hicolor` (`packaging/appimage/build.sh`). Its desktop
  entry says `Icon=ophion`, and `StartupWMClass` is the application id, which
  is also the X11 `WM_CLASS` (`GLib.set_prgname` / `Gdk.set_program_class`
  in `SSHManagerApplication`). The per-user launcher (`desktop_integration`)
  copies them to `$XDG_DATA_HOME/icons/hicolor` and refreshes changed files
  at every start.
- **Adding a size:** add `n` to `SIZES` in the script and to `APP_ICON_SIZES`,
  run the script, and make sure the size is in the hicolor theme's
  `index.theme`. The build script copies every size folder.
- **Symbolic icons:** the UI's own `sshm-*-symbolic.svg` icons are separate
  (`assets/icons`, `make_icon`).

## Performance budgets

**Measure on a large inventory.** Run

```bash
python3 tools/bench_large_inventory.py                       # median of 3 runs, every operation
python3 tools/bench_large_inventory.py --profile "tree.rebuild()"   # cProfile top 25 of one operation
```

It needs a display and builds a throw-away inventory in a temporary HOME:
3 top groups × 333 deep child groups × 4 hosts (3,996 hosts, about 1,000
groups; `tests/large_inventory.py`). Dialogs are built, never run.

**Budgets** (asserted by `tests/test_host_dialog_perf.py` on that inventory;
when the 10-host time is slow, 3× that time is allowed instead):

| What | Budget | Measured |
|---|---|---|
| New Host dialog (SSH) | < 0.5 s | 29 ms (was 3.9 s) |
| Edit RDP host dialog | < 1.0 s | 85 ms (was 3.8 s) |
| SSH-tunnel list, 20,000 rows | < 150 ms | |
| `tree.rebuild()` | (not asserted) | 130 ms (was 356 ms) |

**How the dialog stays fast:**
- **RDP and File transfer pages:** empty shells until the protocol needs them
  or the page is shown (`HostDialog._ensure_rdp_pages`,
  `HostDialog.transfer_page`).
- **Lists the dialog needs only later:** the tunnel hosts and the other
  hosts' forwards are callables, asked at that moment.
- **The SSH-tunnel row:** more than 30 SSH hosts get a searchable popover
  (`widgets/host_picker.py`) instead of a combo box, which measures every item.
- **Tunnel hosts query:** `InventoryStore.list_ssh_host_labels` reads only
  `(id, alias, hostname)` in one query.

**Filling GTK models fast:** use `insert_with_values` (TreeStore) or
`insert_with_valuesv` (ListStore), not `append`. The `append` override
converts each value in Python; it was 0.4 s of a 4,000-host tree rebuild, and
5× slower for a list.
- **Python objects:** pass them as `GObject.Value(GObject.TYPE_PYOBJECT, obj)`.
- **Filters:** fill a new store before a `TreeModelFilter` watches it.

## Lifetimes and cleanup

- `ToastController.shutdown()` (overlay destroy and window destroy) cancels
  the auto-dismiss timers.
- `InventoryController.shutdown()` removes the shared-inventory poll and
  stops the Git watcher thread.
- `HostPageController.shutdown()` removes the latency and clock timers and
  invalidates pending latency probes (late results are dropped).
- `TerminalTab.destroy()` stops stats polling, password-change polling and
  the Paramiko bridge.
- The window removes its `ThemeManager` listener on destroy, and
  `SecretEntry` disconnects its keymap handler.
- `SSHManagerWindow.closing` suppresses UI refreshes that destroy-time
  signals would otherwise trigger.

## Tests

| Area | Tests |
|---|---|
| Tokens, CSS generation, contrast, terminal schemes | `test_gtkui_theme.py` |
| Host facts, latency probe, host history | `test_gtkui_host_facts.py` |
| Health, identity, workspaces | `test_gtkui_relay_helpers.py` |
| Validators, menu specs, toast rules, dialogs and widgets | `test_gtkui_components.py`, `test_gtkui_dialogs.py` |
| Tree rows, filtering, empty states | `test_gtkui_tree.py` |
| Workspace, broadcast, spawn path | `test_gtkui_workspace.py` |
| Accessibility, accelerators, shortcuts window | `test_gtkui_accessibility.py` |
| Surface colors: sidebar pixels per GTK theme, mode and focus state; sidebar CSS lint | `test_gtkui_surfaces.py` |
| Density: preset keys and floor, setting round-trip, CSS per theme × density, 11 px floor at 10/11/14/24 pt, runtime switch with a live session, real 1920 × 1041 layout (terminal share, bands, tree rows), host panel never resizes the terminal, tab overflow | `test_gtkui_density.py` |
| Session tab labels (modes, ports, IPv6, duplicates, stable counters, rename), tab-label setting | `test_gtkui_tab_labels.py` |
| Tree icons: icon choice, sizes per density, token contrast, status → badge (pure), SVG fill-only lint; rows rendered to cairo (ink size and centring, not a blob / not empty, colors, user tint, badge and cut-out ring on normal / hover / selected, lock, counts-only right edge, HiDPI, pulse, drag icon), GTK symbolic loader, 2,040-row cache and timing | `test_tree_icons.py`, `test_gtkui_tree_icons.py` |
| Pane activation: state machine (pure); real button presses on every region of split panes, 2/4/6 tiles and duplicated sessions (offscreen, hit-tested like GDK), press still reaches VTE, drag selection, divider/gutter/wheel, no-op re-click, broadcast source | `test_pane_activation.py`, `test_gtkui_pane_clicks.py` |
| End-to-end flows on the real window (top bar, tree, host page, session strip, bulk bar) | `test_gtkui_window_flows.py` (fixture: `tests/gtk_window_fixture.py`) |

GTK tests skip when `Gtk.init_check()` fails. Windows are never mapped and
latency probing is disabled, so tests never open sockets.

`tools/run_gtk_tests.py` runs any command on a private X server (Xvfb, else
Xephyr) with fixed settings: 1920 × 1200 at 96 dpi, Adwaita and Sans 10 from a
temporary `XDG_CONFIG_HOME`, GSettings in memory, its own D-Bus session whose
configuration has no service folders, so nothing can be started on it (a
Flatpak sync client started on an earlier version of it asked for a login in a
browser; portals, gvfs and online accounts started too), `XDG_DATA_DIRS`
without Flatpak exports, and a no-op default handler for
links, files and folders whose calls it lists at the end. Under a desktop
compositor an unseen window may never get a frame, so CSS changes and layout
are never applied (stale sizes after a density switch); with a private server
frames run. Pixel goldens that depend on the display are taken under the runner
and compared only when `OPHION_TEST_DISPLAY` is `private-96dpi`. Without a
compositing window manager GTK draws the window `solid-csd`, where Adwaita pulls
the title bar 1 px over the window border: `chrome_budget` reports
`solid_csd` and the top bar check allows for it.

The fake SSH server (`tests/fake_sftp.py`) really runs the commands tests send
(`sh`, in its temp root): they run in a new session without a terminal, and
`GUARDED` names (`sudo`, `su`, `pkexec`, `doas`, `reboot`, `shutdown`,
`poweroff`, `halt`, `systemctl`) resolve to stubs that fail like a host where
sudo needs a password. Before that, the Multi-Run sudo test ran the real
`sudo`, which asked for the password on the terminal.

`tests/__init__.py` sets `OPHION_REMOTE_STATS=off` for every run (pytest and
unittest): with it, `TerminalTab._fetch_stats_thread` fetches no remote
statistics (no `ssh`, no live connection) and the status bar shows N/A. Tests
that mark a fake session connected start its stats timer; before, that ran the
real `ssh` to made-up hosts every 10 s, also from earlier tests' sessions (96
tests). Tests of the stats call the fetch functions themselves, with
`subprocess.run` mocked.

Snapshots use the Compact density unless a scenario pins one: the `relay-*`
scenarios use Comfortable, and `SSHM_DENSITY` overrides it for a whole run.
The `compact-*` and `comfortable-session-dark` scenarios print and save a
chrome budget (`<name>-budget.md`): band heights, plus the terminal's share of
the window measured from real allocations.

`tools/ui_snapshots.py <dir> [scenario …]` renders the screenshots in
`docs/ui-after/` offscreen at 96 dpi (device pixels under `GDK_SCALE=2`),
including `relay-match` (the reference scene at 1852 × 934), `relay-dark`
and `relay-compact`. `tools/compare_to_reference.py
docs/ui-after/relay-match.png --out docs/ui-after` writes `relay-diff.png`,
`relay-side-by-side.png` and `relay-report.md` and exits non-zero when a
region exceeds 3 % mean error or a landmark is more than 2 px off.

`tools/debug_surfaces.py` walks every widget (internal children, popovers and
TreeView's `.cell` nodes included) under each installed GTK theme and app
mode, and flags opaque backgrounds that are not palette surface tokens.
`--verbose` prints every node and `--interactive` opens the app with
`GTK_DEBUG=interactive`. `tools/ui_snapshots.py docs/ui-after
sidebar-surfaces` writes per-theme sidebar crops and
`sidebar-surfaces-after.md`.

`tools/ui_snapshots.py docs/ui-after neutral-dark-match` renders the
neutral-gray dark mock's scene (Comfortable layout, 115 dpi, 444 px sidebar).
`tools/compare_neutral_dark.py docs/ui-after/neutral-dark-match.png` compares
its flat color areas with `docs/ui-target/neutral-dark-palette.png` and checks
the sampled pixels against the palette tokens. It writes
`neutral-dark-report.md` and exits non-zero on a mismatch. The `popovers-dark`
and `toasts-dark` scenarios render the header popovers and one toast of each
level.


### Split connection authentication ownership (2026-12-08)

`controllers/split_connection.py` binds fresh Host preparation to the normal SSH
opener, using the existing credential controller and shared local-permission
confirmation. Store lookup retains UUID identity; Folder endpoint/source-file
changes fail closed. The callback carries metadata and deferred providers, never
an existing terminal's password. No inventory or credential data is written.

`split_terminal.SplitConnection` supplies pane-local ownership to the existing
`TerminalTab` engine through `_SplitTerminalTab` in the composition root. This
avoids an import cycle and keeps existing patchable authentication/spawn/host-key
methods authoritative. It adopts the already-created secondary VTE, retaining the
containing tab's input, mouse, Broadcast, focus and pane-frame ownership. Only
normal authentication output and security/retry banners belong to the child.
Auxiliary no-save policy remains intact; primary password-change tracking never
consumes secondary output/input. Native split transport remains unchanged.

Pending startup/retry and child status feed existing split close-protection state.
Transitions invalidate the authoritative input revision so earlier asynchronous
paste/macro contexts cannot survive a replacement connection. Destruction cancels
pane authentication sources/dialogs; delayed spawn callbacks use the existing
abandoned-child guard. Local shell splitting remains on its existing path.

For this fix only, all functional/integration/visual tests are explicitly deferred
to the owner. Source/static results are not evidence of working authentication or
runtime interaction. Existing CI, tests, reference artifacts and thresholds remain
unchanged. No vertical/nested split feature is introduced: the current action
creates one horizontal two-pane split, while session duplication uses normal open.


### Shared File Transfer presentation (2026-12-08)

`file_browser/tab.py` remains the session/connection and transfer composition root.
`workspace.py` builds shared protocol/security/tools chrome and synchronizes existing
pane actions and transfer counts. `presentation_state.py` is GTK-free display policy:
connection-aware security claims and toolbar availability, not authorization.
`pane.py` retains filesystem navigation, models, selection, operation callbacks and
DnD; `pane_layout.py::PanePresentation` owns native composition, responsive path
controls, row styling, theme/density listeners and their teardown. Existing exported
widget attributes and patchable module names remain available.

`transfers.py` and `properties.py` retain public dialog/panel APIs and operation
handlers. `transfer_widgets.py` and `property_widgets.py` compose native rows/cards;
`transfer_presentation.py` computes job action state and guards delayed dialog results.
Shared Settings form components and wrapping action rows are reused. No transfer
backend, queue, credential, persistence or session routing implementation is duplicated.
All remote work stays behind the existing worker/dispatcher and backend boundaries.

`theme/file_transfer.py` contributes scoped rules to the single application CSS
provider, using existing palette and density tokens. No global TreeView restyling,
new theme provider or runtime dependency. Theme/density updates do not reconnect or
reload directories. The unparented desktop-drop pane is explicitly destroyed by the
existing tab teardown, including its new listener cleanup.

Owner exemption: only focused pure/source/static checks run for this mission;
interactive behavior, allocation, visuals and accessibility acceptance await owner
inspection. Existing visual governance and CI remain mandatory and unchanged.


### Macro Management Sidebar tool (2026-12-08)

`sidebar_views.SidebarViewId` describes rail destinations; `InventoryView` remains
strictly the four inventory projections. `SidebarNavigation` retains inventory and
tool pages in one native stack, sharing rail/Keys/collapse chrome. Switching Macros
does not rebuild the inventory, reconnect a session or persist another view setting.
Background inventory updates cannot replace the visible tool. Search shortcut focus
follows the visible page; full-hide and rail-only collapse retain their prior behavior.

`views/macro_management.py` owns native list/search/selection/scroll and action
intentions. GTK-free `macro_list.py` restricts list data to stable ID/name/shortcut/
step count. `controllers/macro_management.py` binds existing MacroController methods,
settings and effective shortcut information to that view. Catalog notifications
refresh metadata; session and recorder ticks update availability/status only. Matching
metadata does not rebuild the list. No command bodies enter row projections.

MacroController remains the owner of store, recorder, players and shortcut extras.
Focused `macro_lifecycle`, `macro_recording` and `macro_editing` helpers separate
observer cleanup, original recording connection identity, pending draft/editor
orchestration and truthful mutation outcomes. Existing shutdown preflight invokes
recording completion and rechecks session/recording changes before teardown. The
Quick Launcher and direct shortcuts retain their shared invocation/target engine.
No new store, recorder, executor, security policy, persistence format or dependency.

The owner explicitly defers GUI/visual testing for this mission; only pure/source/
static checks run. Runtime interaction, allocation and accessibility await owner
review; visual CI/reference infrastructure is unchanged.

## Engineering stabilization boundaries — 2026-12-12

Dense operation allocation now uses the existing ActionBar through a small local
`dialogs/operation_layout.py` composition. Configuration, result identity, handlers,
services and job ownership remain with their existing controllers/dialogs. Native
split initialization waits for mapping; it never resets a later user adjustment.
The management design standard describes the bounded Run Command, SSH Keys and
ForwardDialog corrections and their pending scoped owner reacceptance.

DestinationTree reuses its populated snapshot when changing only initial selection;
a pending search-text change still rebuilds the projection before selection. Native
bulk row insertion retains all metadata, escaping and identities. Selecting a folder
expands its ancestors, not the folder itself. Cancelling unchanged Settings avoids
an unnecessary Inventory recolor; changed previews still roll back through the
existing authoritative color path. Neither optimization caches secrets or bypasses
submission validation, source identity or persistence.

SFTP socket setup resolves the completed `ophion.connector` alias through the import
lock before reading its existing patchable proxy function. This closes a demonstrated
concurrent cold-import race without changing the shim, proxy/security policy or
backend API. Secondary-session tests exercise the existing mounted asynchronous
SplitConnection lifecycle; production spawn/authentication ownership is unchanged.

Snapshot capture remains the existing framework. Its native popover ownership and
paint-readiness fixes affect capture lifecycle, not application presentation or
reference approval. Approved artifacts, masks, comparison thresholds and activation
requirements remain immutable. Optional benchmark evidence records original rounds
without changing timing methodology or gate verdicts.

## Targeted closure: measured construction work — 2026-12-13

SessionTreeView's lookup index belongs to one completed native model population.
It preserves first matching scoped/unscoped row identity and invalidates on external
insert, delete, reorder, row change or model replacement. Native lookup remains the
fallback. Signal ownership ends with the view; no index survives a fresh population.
Ungrouped Environment decoration traverses once and returns detached rows while
retaining original Host objects and all metadata. Immutable icon descriptors contain
only fixed icon names/roles; protocol resolution and theme colors remain live.
No secret, permission, mutable Inventory or cross-rebuild authority cache is added.

Configuration pages construct their final shell header/navigation composition
without first creating disposable labels. Plain SettingsPage keeps its inline
heading. Dynamic rows, selection, search, descriptions and draft controls retain
existing ownership. Destination ancestry reuse is local to a fresh snapshot and
does not replace required Store reads, source validation or submission checks.

Store Environment capture materializes every key/value before callbacks and builds
only the final guarded values. Connection token, raw metadata, ownership and
permissions retain their per-Host evaluation order; replaced snapshot aliases and
Folder file provenance remain supported. No write/persistence/authentication policy
changes. These optimizations are covered by behavior and fault tests; their measured
improvements do not waive the still-failed historical performance gate.


## Main Sidebar resize ownership

The main GtkPaned remains the width/gesture/keyboard owner. Its Sidebar child stays
`resize=False, shrink=False`; the Workspace expands with its native minimum.
LayoutController applies the existing maximum synchronously in `on_paned_position`,
then synchronizes the Header brand request. Show and narrow-mode transitions set
position synchronously; no idle width setter may override a later density change
or drag. Collapse/reopen and startup retain their existing explicit transitions.
Header requests do not write the Paned position. State collection reads that
position when expanded, otherwise the retained expanded width; shutdown saves it
through the existing checked UI-state writer. Drag notifications do not write disk.

Scoped main-paned CSS gives the separator a 9px border/input box and symmetric −4px
margins, preserving the 1px layout gap and centered 1px line. Hover and native
keyboard focus use Relay semantic colors; a widget-owned event-after observer adds
active-drag color without changing allocation or consuming input. The observer
clears on release, broken grab or unmap. On realization, only the native handle's
motion compression is disabled: crossing that moving window must not leave the
latest motion queued until a subsequent event. No replacement gesture, custom
pointer grab, polling timer, global event handler or new persistence field is used.

Native pointer evidence and owner-review limitations are recorded in development
state and the focused Sidebar resize report. Existing width/density tokens and
Sidebar/rail/tree crop geometry remain unchanged.
