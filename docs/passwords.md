# Passwords

How the terminal finds the password for a connection, when it asks for one,
and how it knows a login worked. Code: `ophion/auth_flow.py` (no GTK),
`CredentialController.resolve_password` and `TerminalTab` in
`ophion/gtkui/gtk_terminal.py` (its authentication part in `ophion/gtkui/terminal/auth.py`).

## Managing reusable credentials

The Credentials window has Add Credential, Import, Export and SSH Keys in its top
action group. Search matches shared credential names and usernames only. The
full-width list retains Name and Username; select a row to use Edit or Delete in
the contextual action bar below it. Full selected name/username values remain
available through its tooltip and the existing editor. Selecting a row does not
read its password. There is no permanent right-side details inspector.

The compact storage row reports the configured provider and its known availability;
it does not test authentication or unlock the store. Add/Edit, safe cancellation,
delete confirmation and reference handling keep their existing behavior. Credential
Export remains an explicitly requested encrypted credential-file workflow; it is
separate from Inventory export. Nothing is exported by selection or search.

The 2026-12-12 layout correction awaits owner visual and interactive inspection.

## Where passwords are stored

Saved passwords live in `passwords.json` (version 3), encrypted with AES-256-GCM
under one key that the master password protects (`keybox.json`). The OS
keyring is **no longer a password store**, and there is **no plain-text
fallback**: either saving is on (the encrypted file) or it is off
(**Don't save passwords**, every connection asks). Passwords that older
versions kept in the keyring or in an older `passwords.json` are moved
automatically at the first start. How the key works, the unlock modes, the
recovery key, the migration and what this does and does not protect against:
[`docs/security.md`](security.md).

## Where the password comes from

The order below describes persistent Inventory hosts. Quick Connect's explicit
saved-credential source resolves only the selected shared credential ID, with no
binding/address fallback. A temporary session pins the credential username and store
identity and checks them on reconnect/split; changed password contents are re-read.
Removal, locking or account changes produce a safe error. Manual Quick Connect uses
only submitted details and existing interactive authentication, never unrelated saved
credentials. No temporary host binding or password is persisted. See
[Quick Connect](protocols.md#quick-connect-urls).

Each connection resolves its password once per attempt, **read-only**, in this
order (`PasswordResolution.source`):

1. **credential** or **host:** the password of the credential bound to the
   host. It is `host` when that credential is the host's own (see below);
2. **legacy:** the per-host secret stored by older versions under
   `(host name, port, user)`;
3. **none:** nothing is stored.

Resolving never writes. Older versions copied the credential's password into
the legacy per-host secret on every connect; that is gone, so a shared
credential stays the single source of its password.

A locked or broken secret store (`SecureStoreError`) is treated as "no
password". It shows "Credential '…' is unavailable." and logs the error type
only; the terminal never blocks on it.

## Passwords: credential vs host-specific

In the host dialog, **Credentials → Password** chooses where the host's
password comes from:

- **Use the credential's password** (default): the password of the
  credential chosen above. Every host bound to that credential shares it. The
  option is unavailable until a credential is chosen.
- **Use a password specific to this host:** the host gets its own password.
  The shared credential is not changed.
  - **Status:** "Saved" or "Not set — you will be asked when you connect".
  - **Change… / Clear:** replace or remove the saved password. An empty entry
    keeps the saved one.
  - **Save and Cancel:** nothing is stored before **Save**; **Cancel**
    discards every change.

A host-specific password is a **private credential**: an ordinary
`Credential` with `private: true`, bound 1:1 to the host through the usual
bindings (`credentials.json`, keyed by the host id; by
`parent::child::alias` in folder inventories). Its secret is stored like any
credential's (`credential:<id>` in the encrypted password file).

- **Fields:**
  - `based_on` remembers the shared credential it replaced.
  - Its username is the shared credential's (or the host's User when none),
    updated on every Save.
- **Hidden:** `CredentialStore.list()` leaves it out. The credential manager,
  the host dialog's credential list and the MobaXterm import never show it.
  `list(include_private=True)` and `get()` still return it.
- **API:**
  - `create_private(host_key, username, password)` binds the host in one
    save. When the host already has one, it is updated instead.
  - `update_private`, `private_for_host`, `is_private`, `shared_for_copy`.
  - **Phase 3** saves a password for a host with
    `CredentialController.apply_host_credentials(host, shared_id,
    PasswordChoice(host_specific=True, password=…))`.
- **Lifecycle (no orphans):** whenever a change of bindings leaves a private
  credential bound to no host, it and its secret are deleted in the same
  save. That covers:
  - host deleted;
  - re-bound to another credential, or unbound;
  - "Use the credential's password" chosen again (after a confirmation);
  - another credential chosen while in host-specific mode (after a
    confirmation);
  - group deleted;
  - bindings of deleted hosts pruned;
  - another binding renamed onto the host.

  Renames and moves keep it: ids are stable, and folder keys are re-keyed.
- **Copies:** duplicating a host or a group binds the copy to the **shared**
  credential the original's password replaced (none if it was deleted). The
  notification says the host-specific password was not copied.
- **Display:** host details show "Password: credential ‘X’" or
  "Password: host-specific", and Auth reads "Host-specific password". The tree
  tooltip shows the same line. The value is never shown, logged, exported or
  written to host options or metadata.
- **Locked store:** with a password file that cannot be opened, saving
  turned off, or a migration that has not finished, Save keeps the dialog
  open with the reason and changes nothing. If saving still
  fails afterwards, "Could not save the password for ‘…’. Nothing was
  changed." is shown and every store is rolled back.
- **Every connection uses it:** terminal tabs, Reconnect, Duplicate Session,
  remote stats and the Paramiko connector all resolve through
  `resolve_password`.
  - **Split panes:** each pane now uses an independent instance of the normal
    native SSH authentication flow. The current Host and credential provider are
    resolved again; the original session's typed password is never copied.
    Saved credentials, key passphrases, host-key checks and manual fallback follow
    the existing native connection rules. Auxiliary panes still do not offer to
    save passwords or infer password changes from typed input. Split transport
    remains native OpenSSH even when the original tab uses Paramiko.
    Removed Store IDs and changed Folder endpoints require reopening the Host;
    a Folder path is not a durable UUID. Temporary hosts are not persisted.
  - **File transfer:** FTP, FTPS and SFTP use the existing credential services
    through their file-browser connection controller; see [file transfer](file-transfer.md).
    Broadcast only sends keystrokes and does not resolve credentials.

## Moving credentials to another computer

**Credentials → Export…** writes the shared credentials with their passwords
to a `.sshcred` file, always encrypted with an export passphrase you type
twice (scrypt n=32768, r=8, p=1 and AES-256-GCM, the header authenticated; it
is not the master password and is never stored). Host-specific passwords stay
on this computer. **Import…** asks for the passphrase, lists the credentials
with a check box each and, when a name is already used, skips it, numbers it
"(2)" or keeps the existing one if its username and password are the same.
A wrong passphrase, a changed file or a newer format writes nothing. Code:
`ophion/credentials_export.py`, `ophion/aead.py`.

## What triggers the password dialog

- The **first attempt** has no stored password (and `sshpass` is installed).
- An attempt **failed authentication** (`AuthOutcome.AUTH_FAILED`: `sshpass`
  exit 5, "Permission denied, please try again", "Permission denied
  (…password…)", "Authentication failed").

Nothing else asks for a password. `classify_exit` keeps these apart:

| Outcome | Examples | Prompt? |
|---|---|---|
| `AUTH_FAILED` | sshpass exit 5; "Permission denied, please try again" | yes |
| `HOSTKEY` | sshpass exit 6; "Host key verification failed" | no |
| `NETWORK` | connection refused / timed out, unknown host name | no |
| `NO_PASSWORD_METHOD` | "Permission denied (publickey)" | no, says the server does not accept password login |
| `OTP_REQUIRED` | "Verification code:" | no |
| `OTHER` | "Too many authentication failures", other exits | no |

- **Limits:** at most **3** password prompts per connect, at least 1 s
  apart. Connect and Reconnect start a fresh count. Closing the tab removes
  every pending timer.
- **Nothing is deleted:** a rejected password never deletes or changes a stored
  secret.
- **Nothing is saved silently:** a typed password that worked is kept **in
  memory for that tab** and reused by its Reconnect. It is written only when
  you answer **Save for this host** (below).

## Recovery after "Permission denied"

The flow is a per-tab state machine (`PasswordFlow` in
`ophion/auth_flow.py`). The GTK side only shows its texts.

1. **First attempt:** the resolved password (credential, host-specific or
   legacy). With none stored, the password dialog opens first.
2. **On `AUTH_FAILED`,** after ≥ 1 s, a non-blocking dialog asks again.
   - **Title:** "Password for ‘web’".
   - **Text:** "‘web’ rejected the saved password (credential ‘Ops’). Enter
     the password for `alice@10.0.0.10:22`." The phrase names the source: a
     credential, a host-specific password, a saved password, or the password
     you entered.
   - **Buttons:** **Retry** / **Cancel**, and "Attempt N of 3".
   - **Cancel, Escape or an empty entry:** stops the flow. The red banner
     with **Reconnect** stays.
3. **Retry:** the typed password goes to the next `sshpass` spawn (through
   `SSHPASS`, never argv) and is held in memory only.
4. **After a verified login** (LocalCommand sentinel, or the heuristic) with
   a typed password, the tab asks **once**: "Save this password for ‘web’?"
   - **Text:** "Login succeeded with the password you entered. Saving it
     makes this host use its own password from now on. The credential ‘Ops’
     and other hosts are not changed." With the heuristic it says "Login
     appears to have succeeded…".
   - **Save for this host** (default): stores the password as the host's
     private credential (`CredentialController.save_host_password`).
     - **Host looked up again:** by id, or by path in folder inventories, in
       case it was renamed, moved or deleted while the dialog was open.
     - **Phase 2 API:** it creates the private credential or updates it. The
       shared credential is untouched.
     - **Result:** the tree and details refresh to "Password:
       host-specific", and "Password saved for ‘web’." is shown.
   - **Don't save** (also Escape or closing the window): the password stays
     in this tab only. This tab does not ask again; a later connect starts
     from the normal resolution order and may ask again.

**When the save dialog does not appear**

- the password came from a store and worked;
- the typed password equals the stored one (nothing is said);
- it was already asked in this tab;
- `sshpass` is missing (success cannot be verified; the existing warning
  stays);
- auxiliary sessions (split panes, Paramiko stats);
- host-key, network, publickey-only, OTP and "too many authentication
  failures" outcomes (no password dialog at all).

**Edge cases**

- **Hosts that cannot be edited:** `can_edit=false`, a read-only inventory,
  or a secrets policy that forbids unencrypted passwords. They show **Use for
  this session** instead of **Save for this host**; nothing is written.
- **Save errors** (a password file that cannot be opened or written, saving
  turned off, an unfinished migration):
  - the dialog stays open with the reason and **Retry Save**;
  - the session stays connected;
  - only the error type is logged.
- **Host deleted while the dialog was open:** "‘web’ no longer exists; the
  password was not saved."
- **Tab closed or window destroyed with a dialog open:** the dialog is
  dismissed, nothing is done, and every GLib source is removed.
- **Reconnect with a retry dialog open:** the dialog is closed.
- **Several tabs failing at once:** each shows its own dialog titled with
  its alias. The state is per tab, with no shared or global state (a queue
  is out of scope).
- **Password changed inside a session** (`passwd`) or forced PAM expiration:
  no terminal input is captured and no stored password is inferred or updated.
  See the security boundary below; the former heuristic is retired.

**Paramiko backend**

- **Same resolution and dialogs:** the same resolution, the same retry text
  and attempt count, and at most 3 prompts.
- **Nothing saved by the connector:** after a login with a typed password,
  `Connector.add_password_verified_callback` hands it to the tab, which asks
  the same question.
- **Removed:** the "Remember password for this host" checkbox, the
  "Remember passwords by default" preference and
  `UIHostConfig.remember_password_default`. The `remember_password_default`
  setting is still read and written for old settings files, but nothing uses
  it.

## Why the app uses LocalCommand

A started `ssh` process proves nothing: it is still alive while the server
asks for the password again. To know that authentication **succeeded**, each
spawn adds

```
-o PermitLocalCommand=yes -o LocalCommand=touch -- '<marker>'
```

OpenSSH runs `LocalCommand` on this machine right after a successful login,
so the marker file appearing means "authenticated".

- **The marker:** `$XDG_RUNTIME_DIR/ophion/<uuid>.ok`, in a 0700
  directory. It is deleted when the attempt ends. The path is shell-quoted,
  with `%` doubled, because `LocalCommand` expands `%` tokens.
- **A host's own `LocalCommand`** still runs, after the marker
  (`touch …; <your command>`).
- **Fallback:** a host with `PermitLocalCommand no` gets no sentinel. The app
  then uses a heuristic instead: alive for 3 s, new output after the
  password, no failure text and no trailing `password:` prompt.
- **The log** says which method confirmed the login ("verified" or
  "probable").

The password itself goes to `sshpass` via the `SSHPASS` environment variable.
It is never on the command line, in logs, notifications or tooltips.


## SSH password changes: current security boundary (2026-12-13)

**Automatic detection and verified synchronization remain unsupported. A bounded
manual synchronization fallback is available for eligible native SSH sessions.**
OpenSSH runs inside VTE. The interface exposes terminal output, login and exit,
not a trusted account-password-change request/result. Debian may run forced PAM
`passwd` after the banner and MOTD. The login sentinel proves login only; even
`passwd: password updated successfully` followed by disconnect is spoofable
terminal text. Paramiko's existing bridge has no structured change-result boundary
either. Ophion does not infer remote success from these signals.

After independently verifying that the remote change succeeded:

1. In the disconnected SSH session, choose **Update saved credential…**.
2. Check the captured Credential, effective username and remote host. Confirm that
   you independently verified the remote change; enter the accepted password twice.
3. Choose **Update credential**. **Keep unchanged** is the default. Escape,
   dismissal and application closure never approve a write.

This action is available only when the original native SSH attempt resolved a
saved password in the existing unlocked encrypted Credential provider. It does not
appear for an unsaved manually entered password, unsupported provider, missing
identity, or a Credential username that differs from the actual attempt's username.
Split/Paramiko-specific password-change flows are not implemented. Use existing
Credentials Management for unsupported cases. No Credential is created implicitly.
The original connection must still exist to open the action. Once opened, the
application-owned dialog can survive removal of that disconnected session; a new
connection generation invalidates it. Application shutdown or five minutes without
completion clears the dialog. Reconnect is never automatic.

Duplicate expiration warnings, banner/MOTD and ordered current/new/retype/success
text can provide an **untrusted advisory tooltip**, including final output arriving
after child exit. They never open the secret dialog or authorize synchronization.
A missing/truncated transcript does not prevent the explicit manual action. The
new password is obtained only by re-entry in the dialog, never from terminal input
or scrollback. Remote retries, policy rejection and ambiguous results require
independent verification; Ophion does not manage the remote `passwd` conversation.

The dialog uses masked SecretEntry fields, blocks copy/cut, never feeds VTE, and
never sends these entries to Broadcast, Macro input observers or clipboard storage.
GTK PRIMARY selection can contain masked bullets, never the password. Entries are
cleared before persistence and on dismissal/error/timeout/destruction. Immutable
Python strings cannot be guaranteed zeroized. Ordinary terminal entry remains
ordinary terminal entry: **disable Broadcast and stop Macro recording before
manually changing a remote password in VTE**. The fallback isolates its local
re-entry, not the preceding unmanaged remote conversation.

Approval replaces only the original Credential's encrypted password, once. Its ID,
name, username, metadata and Host references are preserved. All hosts sharing that
record resolve the new local secret on future connections; their remote passwords
are not changed. Shared usage does not establish LDAP/AD/FreeIPA or any common
remote authority. An associated-host count is omitted because it is not reliably
available from all Inventory scopes.

A non-secret snapshot binds the original store/provider, account metadata,
registry/bindings and a random-key HMAC of the original secret. Before mutation,
identity/deletion/provider/metadata and original-secret guards are rechecked. The
existing encrypted provider performs compare-and-replace inside its exclusive
file lock; failure to acquire that lock fails closed. Competing secret updates
cannot silently overwrite each other. Registry metadata has no cross-process
transaction with the secret file: observed metadata changes are rejected, but
cross-file serializability is not claimed. No new persistence format is introduced.
Locked/unavailable stores are not bypassed: review/unlock through existing
Credentials Management and start a fresh operation. Write errors report uncertain
local synchronization, never a remote rollback or a successful local save.

Successful updates invalidate matching native/split retry overrides, tunnel retry
caches and the factory used for future File Transfer connections. In-flight File Transfer completion
revalidates its original binding/provider and cannot restore the previous secret
or create a stale save offer. Existing live sessions, transfer pools and already-authenticated idle connections
retain their identity. New backend authentication through an existing pool uses
the updated password; a connection already being established retains its captured
argument. No reconnect or remote credential probing occurs. Cache-refresh
failure is reported separately after persistence. Ordinary verified-login
host-private save consent remains a separate, unchanged policy.

Validation uses synthetic encrypted stores and a real VTE/PTY child reproducing
fragmented Debian prompts and immediate termination through production spawn/exit
handlers. Remote SSH/PAM is simulated; real OpenSSH/PAM end-to-end behavior and
owner acceptance remain unverified. The earlier blocked implementation and its
retired unsafe heuristic remain historical evidence in development-state records.
