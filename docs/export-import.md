# Ophion export and import (`*.ophion`)

Ophion's own file format: the inventory's groups and subgroups (any
depth), hosts of every protocol with their settings, colours, notes, tags and
credential *references*, in one file that Ophion on another computer (or
after a reinstall) imports again without loss. It never contains a password.

Code: `ophion/native_format.py` (format, integrity, encryption),
`ophion/exporters/native.py` (export), `ophion/importers/native.py`
(import), `gtkui/dialogs/native_export.py`, `gtkui/dialogs/native_import.py`,
`gtkui/controllers/native_transfer.py`.

## Exporting

* App menu → **Export → Ophion Export (.ophion)…** (the whole inventory).
* A group's context menu → **Export Group…** (the group and its subgroups).
* A host's context menu → **Export Selected Hosts…** (the hosts selected in the
  sidebar, with the groups they are in).
* The action *Export as Ophion file (.ophion)* can get a shortcut
  (Settings → Keyboard Shortcuts).

The dialog asks what to export and what to include: **Colours** (on),
**Notes and tags** (on), **Credential references — names and usernames only**
(on), **Smart groups** (off), and **Protect with a passphrase** (off; recommended).
The passphrase is typed twice, gets a strength hint and is never stored.
Without one, the dialog says: *This file lists your servers, users and
settings. It contains no passwords.*

The structured dialog separates scope, included metadata, protection and privacy.
Passphrase controls appear only while protection is enabled. Environment inclusion
retains its existing option and definition-only settings exception. Smart-group
availability still follows existing stored definitions; no new support is added.
An unavailable or changed selected scope is rejected; it never
silently expands to the whole Inventory. The same UUIDs and source are checked again
after the file chooser. Server addresses, usernames, notes and classifications may
still be sensitive even though secret contents are excluded. The format, encryption
and import compatibility remain unchanged; see the
[management standard](management-design-system.md#destination-and-export-configuration).

The file (default name `ophion-YYYYMMDD-HHMM.ophion`) is written atomically
with mode 0600; the file chooser asks before replacing a file; an unwritable
folder shows the system's error. Read-only inventories can be exported. A
toast reports the result; **Details** opens the export report (counts per
protocol, colours, credentials referenced, fields removed, warnings).

**Never exported:** passwords (credentials, host-specific passwords), private
key files (only their paths), TLS
certificate pins, macros, the master password, application settings,
history and activity, window state.

### Exporting a group or some hosts

An exported group becomes a **top-level** group in the file: its own name is
kept, the path above it is not (import it under any group you like). With
selected hosts, the file holds the groups that contain them (with their
names, notes and colours) and only those hosts.

## The secret audit

Besides passwords (which are never read), the exporter removes everything in a
host's own data that could be a secret, and counts each removal in the report
(names of fields and hosts only, never values):

| Where | What is removed |
|---|---|
| SSH options | any key containing `password`, `passwd`, `pwd`, `secret`, `token`, `passphrase` (any case) |
| `ProxyCommand`, `LocalCommand` (and any value mentioning `sshpass` or `--password`) | the value after `sshpass … -p`, `--password` / `--password=`, `SSHPASS=` is replaced by `<removed>`; the command stays and is listed in the report (ssh's own `-p` port flag is left alone) |
| `identityfile` | kept (a path is not a secret) and listed in the report: the key itself is not exported |
| links left by removed features | removed |
| `metadata.transfer` (FTP/FTPS/SFTP) | `pinned_sha256` (certificate pin) and any password-like key; `anonymous_password` is kept (the `anonymous@` convention, not a secret) |
| `metadata.rdp` | `pinned_sha256`, the gateway's local `credential_id`, any password-like key; `via_ssh` becomes `via_ssh_ref` |
| any other metadata | password-like keys, at any depth |

## The format (version 1)

One UTF-8 JSON document (no BOM, LF line ends, one-space indent, keys in a
stable order: two exports of the same inventory differ only in `exported_at`).
Media type `application/x-ophion+json` (files from SSH Manager, typed `application/x-ssh-manager+json`, still
open), extension `.ophion`.

**Earlier exports:** versions before this one named the same file `*.sshm`, and they are still imported. Only
the extension changed, not the content: an `.ophion` file renamed to `.sshm` opens in an older version. The
format ids below kept their old names on purpose: renaming them would make existing files unreadable
(`docs/rename-audit.md`). A name typed without an extension gets `.ophion`; a typed `.sshm` is kept.

```json
{
 "format": "ssh-manager-export",
 "version": 1,
 "app_version": "1dce51f",
 "exported_at": "2026-10-30T12:00:00Z",
 "scope": "all",
 "counts": {"groups": 3, "hosts": 2,
            "by_protocol": {"ssh": 1, "rdp": 1, "ftp": 0, "ftps": 0, "sftp": 0}},
 "options": {"colors": true, "notes": true, "credential_refs": true, "smart_groups": false},
 "groups": [
  {"name": "Prod", "note": "production", "color": "#AA0000", "position": 0,
   "hosts": [
    {"ref": "h1", "alias": "web-01", "protocol": "ssh", "hostname": "web1.example.org",
     "port": 22, "user": "deploy",
     "options": {"proxyjump": "jump@bastion", "identityfile": "~/.ssh/id_ed25519"},
     "metadata": {"tags": ["web"], "notes": "main site", "environment": "production"},
     "color": "", "position": 0,
     "credential": {"ref": "c1", "mode": "shared"}}],
   "children": [
    {"name": "Windows", "note": "", "color": "", "position": 0, "children": [],
     "hosts": [
      {"ref": "h2", "alias": "dc-01", "protocol": "rdp", "hostname": "dc1.corp",
       "port": 3389, "user": "administrator",
       "metadata": {"rdp": {"v": 1, "domain": "CORP", "via_ssh_ref": "h1"}},
       "color": "#123456", "position": 0,
       "credential": {"mode": "host-specific"}}]}]}],
 "credentials": [{"ref": "c1", "name": "Ops account", "username": "deploy"}],
 "smart_groups": [],
 "integrity": {"sha256": "…"}
}
```

* **A tree:** a group holds hosts **and** subgroups (`children`), any depth;
  empty groups are exported. `position` keeps the sidebar order.
* **Names verbatim**, as stored.
* **`ref`** values are sequential in tree order (`h1…`, `c1…`); database ids
  never appear in the file.
* **Hosts:** every field except `alias` is optional. `protocol` is the
  registry id (`ssh`, `rdp`, `ftp`, `ftps`, `sftp`); other ids are kept as they
  are. `options` are the SSH options; `metadata` carries tags, environment,
  owner, service, notes, permissions, the default session profile, and the
  per-protocol settings `transfer` and `rdp` in full (after the secret audit).
* **Credentials:** a host using a shared credential points to an entry of
  `credentials` (name and username only: used to suggest a match when
  importing). `{"mode": "host-specific"}` marks a host-specific password.
* **Colours:** `#RRGGBB` or `#RRGGBBAA`, `""` for none. Exported from the tree's
  colours: groups by `"<top>"` / `"<top>/<child>/<…>"`, hosts by
  `"<top>::<child path>::<alias>"`.
* **Integrity:** `integrity.sha256` is the SHA-256 of the canonical JSON
  (sorted keys, separators `,` and `:`, UTF-8) of every top-level key except
  `exported_at` and `integrity`. A mismatch means the file was edited: the
  wizard warns and asks before importing (hand-edited files are fine). A
  missing `integrity` is accepted.
* **Versions:** `version` is an integer; Ophion imports versions 1 to its
  own and refuses a newer one ("created by a newer Ophion"). Unknown keys
  are ignored; unknown protocols and metadata keys are kept.

### With a passphrase

```json
{"format": "ssh-manager-export-encrypted", "version": 1,
 "kdf": {"name": "pbkdf2-sha256", "iterations": 600000, "salt": "<base64, 16 bytes>"},
 "cipher": "aes-256-gcm", "nonce": "<base64, 12 bytes>", "data": "<base64>"}
```

`data` is the plain document encrypted with AES-256-GCM; the key is
PBKDF2-HMAC-SHA256 of the passphrase with the stored salt and iteration count
(at least 600 000). The header (`format`, `version`, `kdf`, `cipher`, `nonce`)
is authenticated: changing it makes decryption fail.

## Importing

App menu → **Import → From Ophion Export (.ophion)…**, the empty sidebar's
**Import an Ophion export…**, or the action *Import an Ophion export
(.ophion)*. The file is recognised by its content, not its name: `.ophion`,
`.sshm` (SSH Manager), `.json` or any other name. The file chooser's
"Ophion exports" filter lists all three. The wizard
follows the MobaXterm one (`docs/import-mobaxterm.md`):

1. **File** — the summary: who exported it and when, groups, hosts per
   protocol, colours, credential references, the integrity check. An encrypted
   file asks for the passphrase (a wrong one: an inline error, retry after a
   short pause).
2. **Destination and options** — at the top level or **under an existing
   group** (a searchable list); *Import colours* with the policy for groups and
   hosts that already have one (**only where there is none** — the default —,
   **replace**, **don't change**); *Import notes and tags*; SSH / RDP /
   FTP-FTPS-SFTP; *Skip empty groups*; *Import smart groups* (when the file has
   some).
3. **Groups to import** — the file's groups with check boxes and host counts;
   unticking a group leaves out its branch; a filter box.
4. **Credentials** — every user found in the selected hosts (the referenced
   credential's username, else the host's user; case-only variants marked ⚠;
   `(no user)`; the protocols as tags; where each came from in the tooltip).
   For each: an existing credential, **None (keep the user as written)** or
   **Create new credential…** (the password is typed there — it is never in
   the file). A **default credential** fills the rows not set by hand. A
   credential with the same name and username as the file's reference — or,
   failing that, the only credential with that username — is chosen and marked
   **matched**. *Next* waits until every row is decided; with no credentials at
   all: *Create New Credential…* or *Import without Credentials*. Hosts with a
   host-specific password ask for it on first connect.
5. **Hosts that already exist** — the same host is the same group, protocol,
   host name, port and user (host name and user in any case); a different user
   is a different host. **Skip** (default), **Import a copy “… (2)”** or
   **Update the existing host** (asks with the count; a database backup first;
   the alias and id stay; options, user, metadata, colour and credential
   binding are updated). Existing groups with the same path are merged, so
   importing the same file again with *Skip* changes nothing.
6. **Review** — the summary and the copyable report; **Import**.
7. **Result** — written in one database transaction; *Cancel* / *Esc* before
   the end undo it; a failure leaves the inventory exactly as it was ("Import
   failed, no changes were made"). The report is saved next to the MobaXterm
   ones (`<data dir>/imports/ophion-import-*.log`, mode 0600).

What the import does:

* A host mapped to credential *C* gets `User = C.username` and is bound to *C*;
  with None the user stays as written; jump-host users stay as written.
* A host-specific password becomes a host-specific credential **without** a
  password (asked on first connect).
* `via_ssh_ref` becomes the new id of that host; when that host is not
  imported, the tunnel is left out (warning).
* Colours are saved to the UI state **after** the database commit, under the
  final names (renamed or numbered groups included, under the destination);
  if that save fails, the import stays and a warning says so.
* Key file paths are kept as they are; the report lists hosts whose key file
  does not exist on this computer.
* Imported hosts get no "imported from" marker: export → import → export gives
  the same file.

## Limits and checks

* File ≤ 50 MB, nesting ≤ 32 levels, ≤ 200 000 hosts, text fields ≤ 4 096
  characters (notes ≤ 64 KB): what is over is left out and reported.
* Names follow the MobaXterm import's rules (`/` becomes `∕`, at most 128
  characters, empty names numbered, duplicates numbered "(2)"), all reported.
* Host names, users and jump hosts starting with `-` are refused; ports
  1–65535 (else the protocol's default); colours `#RRGGBB(AA)`; control and
  bidi-override characters are removed.
* JSON errors give the line and column; a truncated or non-UTF-8 file gets a
  plain-language message.
* Nothing in the file is executed, resolved or connected to.

Speed on the development machine: 1 200 hosts — read 0.02 s, plan 0.02 s,
commit 0.06 s, export 0.02 s; 10 000 hosts — read 0.2 s, plan 0.16 s, commit
0.5 s, export 0.12 s.


## Environment definitions (Environment step6)

Native export includes **Environments (names, colours and protection)** by default. Whole-inventory exports include every defined environment in Settings order; group and selected-host exports include only definitions resolved from the exported hosts' names or aliases, in the same order. Unlisted host Environment text is preserved verbatim and counted in the report. With an empty registry, the checkbox is disabled with an explanatory tooltip and host text remains included.

Uncheck the option to omit both definitions and each exported host's `metadata.environment`; other metadata follows the existing Notes and tags and security rules. This changes the exported copy only. Environment colours are semantic definition data, independent of group/host colour inclusion. Safety confirmation toggles are application preferences and are never exported.

The additive version1 `environments` list follows `credentials`. Each entry contains `name`, `color`, `badge`, `protected`, and `aliases`, for example:

```json
"environments": [
  {"name": "Production", "color": "#C62828", "badge": "PROD", "protected": true, "aliases": ["prod", "prd", "live"]}
]
```

The integrity hash covers this list; encrypted exports carry it inside the encrypted document. The format identifiers and version remain unchanged. Older readers ignore definitions and retain host Environment text. Application settings remain excluded except for these explicitly selected definitions. Definition import/reconciliation is the next implementation step and is not yet available.

For integrations, `build_export` retains its exact legacy signature and default document bytes. `build_export_environments(..., environments=...)` is the additive Environment-aware entry point; both use the same inventory builder and definition decoration. `ExportOptions.environments` is a keyword-only option, preserving existing positional arguments. No existing persistence golden was regenerated.


## Importing environment definitions (Environment Step7)

Import Environments defaults on and appears when the file contains definitions or host assignments. Keep mine adds missing definitions and preserves matched local definitions. Also update colour, badge and protection updates styles and merges aliases; it never removes existing protection or displaces existing aliases. Names and aliases match using the registry's NFC/casefold rules. Ambiguous matches and the 24-definition/8-alias limits are reported in Review. Host values with a match are written using the canonical local name; unmatched text is preserved and counted.

Turning the option off imports neither definitions nor host assignments. When updating an existing host, its current Environment key/value is preserved inside the database transaction, including a missing key, empty string or null. The existing Notes and tags option retains its existing overwrite behavior; this Environment exception does not change it.

Definitions are saved only after the inventory transaction commits, on the GTK thread. The Result, copyable report and notification distinguish committed hosts from a failed settings save. A changed local definition list is not overwritten by a stale import plan. Failed or cancelled inventory transactions return no definition changes; uncertain commit/rollback outcomes require reopening before another import. A failed view refresh after confirmed commit is a warning, not a claim that imported hosts were rolled back.

The legacy planner/commit signatures remain available. `plan_native_environments(..., local_environments=...)` supplies local definitions; `commit_native_deferred` is the worker entry point and `publish_native` publishes on the owner thread. `save_settings_checked` uses the same settings serializer and atomic writer but exposes write errors; existing best-effort `AppSettings.save()` callers remain compatible.

New and old builds import each other's files without changing format version1. Older builds ignore the definition list and retain host Environment text. The cross-version harness now imports both plain and encrypted files into fresh stores and verifies this behavior explicitly. Existing persistence goldens are unchanged; a separate Environment round-trip golden covers the additive format.

## Moving linked jump hosts between Store inventories

Use a native Ophion export for an SSH destination that uses Inventory hosts as jumps. Include the destination and each hop to move the whole route. A native file containing a linked destination uses version 2 with the `linked-proxy-jumps` feature. Ordinary exports continue to use version 1. Encryption preserves the version and the same import rules.

The exporter writes the hops in order using host references local to the file. The importer maps them to the Store IDs it actually creates or explicitly updates in that import. If a hop is outside the export, excluded in Review, or skipped as a duplicate, its position stays in the route as an unavailable hop. Import reports the omission. Select a replacement jump host or remove the link in the host editor before connecting. Matching aliases, addresses or pre-existing IDs cannot repair an omitted reference automatically.

Folders and OpenSSH configuration files lack Store host identities. OpenSSH export refuses a linked destination before replacing the output file. Folder editing cannot save a linked route. Manual OpenSSH ProxyJump configurations continue to use their existing format.

**Close older Ophion clients before using linked routes and use a route-aware build for every client opening that inventory.** The Store still uses SQLite schema version 2. Each linked SSH destination carries a blocking `ProxyCommand /usr/bin/false` for consumers that pass its options through. Earlier builds can still open and edit this schema, overwrite that option from an older view, or export database-local IDs. Their edits, connection tools and native exports of linked inventories are unsupported. Older native readers reject a version 2 export. The current importer rejects older files that contain raw linked Store IDs.
