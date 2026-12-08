# The inventory backend contract (step 1.1)

What the GTK layer uses on the inventory manager (`win.manager`), derived mechanically by
`tools/backend_usage.py` (AST of `ophion/gtkui/**`, `gtk_app.py`, `gtk_terminal.py`; rerun it to refresh the
table) and compared with the two implementations: the app store (`StoreConfigManager`,
`ophion/inventory/manager.py`) and the legacy folder inventory (`ConfigManager`, `ophion/config.py`,
`--base-dir`). The Protocols are in `ophion/inventory/backend.py`.

## Members

| Member | Store | Folder | Only through getattr/hasattr | Notes | Used in |
|---|---|---|---|---|---|
| `add_host` | yes | yes |  | Shared. Store: sets `host.id`, keeps the alias the store stored. Folder: validates the alias as an OpenSSH token. | gtkui/controllers/host_actions.py, gtkui/controllers/rdp_files.py |
| `all_host_ids` | yes | no | yes | Store only; the credentials controller prunes bindings of deleted hosts with it (`getattr`). | gtkui/controllers/credentials_controller.py |
| `allows_display_names` | yes | yes | yes | Shared class attribute: `True` for the store, `False` for folders; picks the validators (`validators_for`). | gtkui/controllers/credentials_controller.py, gtkui/controllers/group_actions.py, gtkui/controllers/host_actions.py, gtkui/controllers/rdp_files.py |
| `base_dir` | yes | yes |  | Shared. Store: a property, the database file. Folder: an attribute, the folder (or the single file). | gtk_app.py, gtkui/controllers/app_dialogs.py, gtkui/controllers/colors.py, gtkui/controllers/favorites.py, gtkui/controllers/host_page.py, gtkui/controllers/inventory.py, gtkui/controllers/store_actions.py, gtkui/controllers/tree.py |
| `changed_externally` | yes | no | yes | Store only (`getattr` in the 2 s poll of `gtk_app`). | gtk_app.py |
| `child_host_count` | yes | no | yes | Store only (`getattr`): hosts in a group and its subgroups, for delete confirmations. | gtkui/controllers/group_actions.py |
| `create_child_group` | yes | yes |  | Shared. A `/` path creates the missing holders. | gtkui/controllers/group_actions.py, gtkui/controllers/host_actions.py, gtkui/controllers/rdp_files.py |
| `create_parent_group` | yes | yes |  | Shared. | gtkui/controllers/group_actions.py |
| `delete_child_group` | yes | yes |  | Shared. Store: a backup first when the group holds hosts. | gtkui/controllers/group_actions.py |
| `delete_host` | yes | yes |  | Shared. | gtkui/controllers/host_actions.py |
| `delete_parent_group` | yes | yes |  | Shared. Store: a backup first when the group holds hosts. | gtkui/controllers/group_actions.py |
| `duplicate_child_group` | yes | yes |  | Shared. Store: sets `last_duplicate_map`. | gtkui/controllers/group_actions.py |
| `duplicate_parent_group` | yes | yes |  | Shared. Store: sets `last_duplicate_map`. | gtkui/controllers/group_actions.py |
| `group_id` | yes | no |  | Store only. Its two direct reads are behind `allows_display_names is True` (host_actions) and `getattr` (favorites). | gtkui/controllers/favorites.py, gtkui/controllers/host_actions.py |
| `last_duplicate_map` | yes | no | yes | Store only (`getattr`): old host id → new host id, to copy credential bindings. | gtkui/controllers/group_actions.py |
| `move_child_group` | yes | yes |  | Shared. | gtkui/controllers/drag_drop.py |
| `move_hosts` | yes | yes |  | Shared. Keys are `(parent, child, alias)`. | gtkui/controllers/drag_drop.py, gtkui/controllers/host_actions.py |
| `read_only` | yes | yes |  | Shared property. Store: opened read-only (locked, too new, …). Folder: `base_dir` is a single file. | gtk_app.py, gtkui/controllers/app_dialogs.py, gtkui/controllers/colors.py, gtkui/controllers/credentials_controller.py, gtkui/controllers/favorites.py, gtkui/controllers/inventory.py, gtkui/controllers/mobaxterm_import.py, gtkui/controllers/native_transfer.py, gtkui/controllers/rdp_files.py, gtkui/controllers/store_actions.py |
| `read_only_reason` | yes | no |  | Store only. Every direct read is behind `getattr(manager, "store", None)` (gtk_app, app_dialogs, store_actions). | gtk_app.py, gtkui/controllers/app_dialogs.py, gtkui/controllers/store_actions.py |
| `refresh` | yes | yes |  | Shared: reloads `tree`. | gtk_app.py, gtkui/controllers/tree.py |
| `rename_child_group` | yes | yes |  | Shared. Store: a `/` path moves the group under new holders. | gtkui/controllers/group_actions.py |
| `rename_parent_group` | yes | yes |  | Shared. | gtkui/controllers/group_actions.py |
| `store` | yes | no |  | Store only: the `InventoryStore`. `getattr(manager, "store", None)` is the UI's "is this the app store" test. | gtk_app.py, gtkui/controllers/app_dialogs.py, gtkui/controllers/host_actions.py, gtkui/controllers/inventory.py, gtkui/controllers/mobaxterm_import.py, gtkui/controllers/native_transfer.py, gtkui/controllers/store_actions.py |
| `transaction` | yes | no | yes | Store only (`getattr` in ssh_keys_deploy): several changes, one refresh. | gtkui/dialogs/ssh_keys_deploy.py |
| `tree` | yes | yes |  | Shared: `{top-level group: {child path: GroupConfig}}`. | gtkui/controllers/app_dialogs.py, gtkui/controllers/colors.py, gtkui/controllers/credentials_controller.py, gtkui/controllers/favorites.py, gtkui/controllers/group_actions.py, gtkui/controllers/host_actions.py, gtkui/controllers/host_page.py, gtkui/controllers/inventory.py, gtkui/controllers/multirun.py, gtkui/controllers/rdp_files.py, gtkui/controllers/session_controller.py, gtkui/controllers/ssh_keys_controller.py, gtkui/controllers/store_actions.py, gtkui/controllers/tree.py, gtkui/controllers/tunnels.py, gtkui/dialogs/group_picker.py, gtkui/dialogs/multirun.py, gtkui/dialogs/ssh_keys_deploy.py |
| `update_host` | yes | yes |  | Shared. Store: by `host.id` when set, else by the original alias. | gtkui/controllers/host_actions.py, gtkui/controllers/tunnels.py, gtkui/dialogs/ssh_keys_deploy.py |

Not counted (another object called `manager`): the `TunnelManager` in `gtkui/controllers/tunnels.py` /
`gtkui/dialogs/tunnels.py` and a button in `gtkui/dialogs/host_key.py`.

## The Protocols

* **`InventoryBackend`** — exactly the members both implementations have: `tree`, `base_dir`,
  `allows_display_names`, `read_only`, `refresh()`, the eight group mutators, `add_host`, `update_host`,
  `delete_host`, `move_hosts`. The shared signatures are identical (only the return annotation is spelled
  `Result` in the store), and `tests/test_inventory_backend_contract.py` checks that they stay so.
* **`StoreBackedInventory(InventoryBackend)`** — the store's extra members: `store`, `last_duplicate_map`,
  `read_only_reason`, `changed_externally`, `transaction`, `group_id`, `host_id`, `all_host_ids`,
  `backup_before`, `child_host_count`, `create_group_path`, `add_hosts_bulk`.
* **`has_store(manager)`** — `getattr(manager, "store", None) is not None`, for new code. The existing
  `getattr(manager, "store", None)` sites are unchanged (follow-up, see `phase-1-report.md`).

`read_only_reason`, `child_host_count` and `add_hosts_bulk` belong to `StoreBackedInventory`, not to the shared
Protocol: `ConfigManager` has none of them, and the UI relies on that — it probes `child_host_count` with
`getattr`, so giving the folder backend these members would change behaviour.
