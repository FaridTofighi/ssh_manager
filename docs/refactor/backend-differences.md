# Where the two inventory backends differ (step 1.1)

`tests/test_inventory_backend_contract.py` runs one behavioural suite on the app store (`StoreConfigManager`)
and on the folder inventory (`ConfigManager`, `--base-dir`). These are the differences it found. For each one the
suite asserts only the `ok` flag, or the tree shape per backend. Neither implementation was changed to make
them agree (R3).

| # | Area | Store | Folder | How the suite asserts it |
|---|---|---|---|---|
| 1 | Messages | e.g. "Created group 'prod'.", "A group named 'prod' already exists here." | e.g. "Created parent group 'prod'.", "Parent group 'prod' already exists." (the words *parent* / *child group*) | only the `ok` flag; the message is a non-empty string |
| 2 | Name case | names are unique without regard to case: `PROD` clashes with `prod` | case-sensitive: `PROD` and `prod` are two groups (two folders) | `ok` per backend (`names_fold_case`) |
| 3 | Names and aliases | any readable text: spaces etc. (`bad name`, alias `a b`); no `/` | `[A-Za-z0-9._-]` for groups; aliases must not contain whitespace or control characters | `ok` per backend (`display_names`); `validators_for` agrees with each |
| 4 | Container groups in `tree` | `create_child_group("prod", "eu/db")` gives the entries `eu` **and** `eu/db` (every group is an entry) | only `eu/db` (a file); `eu` is just a folder | the tree shape per backend (`containers_are_entries`) |
| 5 | Read-only mode | a store opened read-only: every mutator returns `(False, "The inventory is open read-only.")` and nothing changes; `read_only_reason` explains why | `base_dir` is a single file: the group mutators fail ("… is a single file, so groups cannot be added to it …"), but **`add_host` and `delete_host` succeed and rewrite the file**; there is no `read_only_reason` | both: `read_only` is True and the group mutators fail; store only: host mutators fail too (`test_read_only_refuses_host_changes`). The folder behaviour is in `found-bugs.md` (#3). |
| 6 | Store-only members | `read_only_reason`, `child_host_count`, `add_hosts_bulk`, `group_id`, `host_id`, `all_host_ids`, `transaction`, `backup_before`, `changed_externally`, `create_group_path`, `last_duplicate_map`, `store` | absent | `StoreOnlyTests`, on the store only |
| 7 | Backups | deleting a group that holds hosts makes a backup first (`backup_before`) | no backups | not asserted (no shared behaviour) |

Messages and checks the two have in common (asserted on both): `ok` for every create / rename / duplicate /
delete / move of groups and hosts in the suite, refusing a duplicate name or alias, a missing group or host,
an empty name, a name with `/`, a move to the same place, an empty move and a move onto a taken alias; the
resulting `tree` (parents, child paths, aliases, host options).
