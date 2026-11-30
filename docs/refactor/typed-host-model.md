# Design note: a typed host model (refactor phase 5.3)

**Status: proposal. The migration described here is out of scope for the refactor and must not start without
the owner's approval.** Phase 5 added only the read-only views (`ophion/hostmodel.py`) and `Result`
(`ophion/results.py`); no existing code uses them.

## Today

A host is a `HostEntry` (`ophion/config.py`) with free-form data:

* **`options: Dict[str, str]`**: SSH options under any key spelling (`HostName`, `hostname`, `Host` …). They are
  read through `HostEntry.option(*names)`, which is case-insensitive and treats empty as `None`. `tags` is also
  kept here, as a comma-separated option.
* **`metadata: Dict[str, Any]`**: app data in free-form dicts. The code reads:
  * `rdp` (17 readers), `transfer` (12), `forwards` (7), `permissions` (3), `notes` (3);
  * `service`, `owner`, `environment` and `default_session_profile_id` (2 each).
* **`protocol`**: `ssh` / `sftp` / `ftp` / `ftps` / `rdp`. **`id`**: stable in the app store, `""` in folder
  inventories.

**Storage.** The app store (`inventory/store.py`) keeps `hostname`, `port` and `user` as columns and the rest as
`options_json` / `metadata_json`. Folder inventories keep OpenSSH config files, with app data in
`# meta key=value` comments. Exports (`.ophion`) carry options and metadata as they are. Each consumer parses its
part of `metadata` on its own (`TransferSettings.from_json`, `RdpSettings…`, the tunnels model), with its own
defaults and warnings.

**What that costs.**
* Every reader re-implements the lookup rules.
* A misspelt key is silently a default.
* There is no single place that knows which fields exist, so a schema change has no checklist.

## Target

A frozen, typed `Host` with typed parts. It is built from a `HostEntry` (or a store row) by **one** parser per
part, and written back by **one** serializer per part:

```
Host
  identity:   alias, id, protocol, parent_group, child_group
  ssh:        SshSettings (hostname, port, user, identity_file, proxy_jump, proxy_command, extra: Mapping)
  transfer:   TransferSettings | None   (metadata["transfer"])
  rdp:        RdpSettings | None        (metadata["rdp"])
  forwards:   Tuple[Forward, ...]       (metadata["forwards"])
  facts:      tags, notes, environment, owner, service, permissions, default_session_profile_id
  unknown:    Mapping[str, Any]         (metadata keys nobody reads: kept and written back unchanged)
```

`ophion/hostmodel.py` already has `SshSettings`, `TransferSettings` (read through the existing parser) and
`HostFacts`. Its tests compare them with today's accessors over a corpus, and that comparison is the pattern for
each further part.

## Migration (if approved), each step behind the same gate as the refactor

1. **Complete the read-only views.** Add `RdpSettings`, `Forward` and `Permissions`, each delegating to the
   existing parser, with a corpus equality test like `tests/test_hostmodel.py`.
2. **Round-trip tests first.** For every storage form, *parse → view → serialize* must give byte-identical data
   for the corpus, and the cross-version harness must stay green:
   * store rows (`options_json` / `metadata_json`);
   * OpenSSH config files with `# meta` lines;
   * `.ophion` exports (plain and encrypted).

   Unknown keys and key spellings must survive (e.g. `HostName` must not become `hostname` in a file the user
   wrote). An option spelt twice in different case is a real case to keep.
3. **Readers migrate one module per commit.** Each one reads the typed view instead of `metadata.get(…)` /
   `option(…)`. This is the same mechanical, gated recipe as phase 4.1, with patch checks where tests patch the
   old accessors.
4. **Writers last.** Dialogs and importers build a new frozen `Host` (`dataclasses.replace`), and one serializer
   writes it back to `options` / `metadata`. `HostEntry` stays the storage object throughout.
5. **Only then, and only with a schema version bump, consider a store schema change** (typed columns for RDP and
   transfer). This needs a migration with a backup, and pre-refactor builds must still open the data (R9: additive
   columns, old JSON kept).

## Risks

* **Lossy round trips.** Key spelling, ordering, duplicates, unknown keys and values a parser coerces (`"no"` →
  `False`) are all at risk; the parsers today already drop invalid values with a warning. Mitigation: views keep
  the raw source next to the parsed value, and serializers write the raw form back for fields nobody edited.
* **Defaults that differ per reader.** Some code reads `option("port")` and some uses
  `host_connection_params()`, which falls back to the protocol default. The view has to expose both (it already
  does: `port` and `port_number`).
* **Folder inventories.** OpenSSH files are user-owned, and `ConfigManager` rewrites whole files. A typed writer
  must not reformat lines it did not change.
* **Security.** Passwords are never in options or metadata (credential references only); typed models must keep it
  so (R8). `ProxyCommand` runs a command: options reach the `ssh` argv only through `ssh_command.build_ssh_command`, and a
  typed model must keep that the only path.
* **Scope.** Many readers in GTK and core code (`rdp` alone has 17). The migration is weeks of gated, mechanical
  steps, not one change.

## Decision for the owner

1. Approve or decline step 1 (more read-only views). It is low risk, like phase 5.
2. Steps 2–5 change how data is written. Each would be its own planned phase, with its own safety net.
