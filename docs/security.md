# Security

How Ophion protects saved passwords and macros, what it does not protect
against, and how data of older versions is moved. Code:
`ophion/keybox.py`, `ophion/aead.py`, `ophion/secure_store.py`
(`EncryptedFileKeyring`), `ophion/macros.py`, `ophion/unlock.py`,
`ophion/migration.py`; the dialogs are in `gtkui/unlock_flow.py`,
`gtkui/migration_flow.py` and `gtkui/dialogs/security_page.py`.

## One key, protected by the master password

A random 32-byte **data key** encrypts everything secret. It is never stored
in clear: `keybox.json` holds it **wrapped** (encrypted) with a key derived
from the master password, and optionally a second time with a key derived from
the recovery key. Each store uses its own subkey,
`HKDF-SHA256(data key, salt = keybox id, info = "ssh-manager/<store>/v1")`,
for `secrets` (`passwords.json`), `macros` (`macros.enc`) and `export`.

- **Changing the master password** re-wraps the data key in one atomic
  rewrite of `keybox.json`; the stores are not touched. A failed write leaves
  the old password valid.
- **A wrong password** fails the AES-GCM tag of the wrapped key. That is the
  check: no password hash is stored.
- **In memory:** the master password is not kept after unlocking (an
  interrupted migration keeps it only until the move has run). The data key
  lives in a `bytearray` that is zeroed when the app closes (best effort:
  Python may hold copies).

### Key derivation (measured on the development machine)

| | |
|---|---|
| Algorithm | scrypt, `n = 2^17`, `r = 8`, `p = 1` (128 MiB) |
| Time | about 250 ms to create, 250 ms to unlock |
| Argon2id | used for new key files when the installed `cryptography` has it (time 3, 64 MiB, 4 lanes); it did not on the development machine (cryptography 43) |

Both algorithms are read everywhere. A key file made with Argon2id on a
system without it gives a clear "not supported here" message. Parameters below
the minimums (scrypt `n < 2^15`, PBKDF2 under 600 000 iterations, Argon2
under 32 MiB) are refused as "damaged or unsafe". The unlock runs in a worker
thread with a spinner. After five wrong passwords, each next try waits 1, 2,
4 … at most 30 seconds; there is no permanent lock-out.

### Files

| File (in `~/.config/ophion/` unless noted) | Holds | Protection |
|---|---|---|
| `keybox.json` | the wrapped data key, the KDF parameters, `migrated` counts | AES-256-GCM, 0600 |
| `passwords.json` (version 3) | every saved password (`credential:<id>`, `host:port:user`) | AES-256-GCM with the `secrets` subkey, 0600 |
| `macros.enc` (version 2) | macros, their shortcuts and secret steps | AES-256-GCM with the `macros` subkey, 0600 |
| `credentials.json` | credential names, usernames and host bindings | not secret, not encrypted |
| `settings.json`, `ui_state.json`, `smart_groups.json` | preferences and window state | not secret, not encrypted |
| `~/.local/share/ophion/inventory.db` | hosts, users, groups, notes | **not encrypted** |
| `~/.local/share/ophion/tls-pins.json` | accepted FTPS certificate fingerprints | not secret, not encrypted |

Each encrypted file records the `keybox_id` in its authenticated header: a
file of another key is refused ("This file belongs to a different key") and
never overwritten. A damaged, truncated or changed file is kept as it is and
reported. All writes are atomic: a 0600 temporary file in the same 0700
folder, `fsync`, rename, `fsync` of the folder. The previous version is kept
as `<name>.bak`, encrypted like the file.

The OS keyring (GNOME Keyring, KWallet …) is **no longer a password store**.
It is used only in "Remember on this computer" mode (below), and older
versions' copies are read once by the migration.

## Threat model

**Protects against**

- someone who copies the data files, or reads them offline;
- backups or sync tools that copy the configuration folder;
- a lost or stolen disk when the account is not unlocked;
- edits to `settings.json`: no setting turns protection off. The old
  `master_password_hash` / `master_password_disabled` keys are ignored once
  `keybox.json` exists and are no longer written.

All of this assumes a strong master password: scrypt (or Argon2id) makes each
guess expensive, not impossible.

**Does not protect against**

- malware running as the same user: it can log keystrokes or read the
  app's memory while it is unlocked;
- anyone at an unlocked session;
- in **Remember on this computer** mode, anyone who can open your OS keyring
  (usually: anyone who can sign in to your account);
- copies the file system keeps elsewhere: removing old files overwrites them
  with zeros, then `fsync` and unlink, but SSDs, journaling and snapshots
  may still hold old blocks.

**Forgetting both** the master password and the recovery key means the
saved passwords and macros cannot be recovered. `inventory.db` (hosts,
groups, users) does not depend on the key and is unaffected.

Idle auto-lock is not implemented (a possible later addition).

## At start-up

`ophion/unlock.py` looks at the folder (never at secrets) and decides:

| Situation | What happens |
|---|---|
| no key file and nothing to protect | **Set a master password**, or **Don't Save Passwords** (asks for passwords every time; Preferences → Security can turn saving on later). Cancel quits. |
| a key file | the unlock dialog, or the data key from the OS keyring in remember mode (any failure falls back to the dialog silently) |
| data of an older version | the migration (below) |
| an unfinished migration | unlock, then the migration resumes |
| encrypted stores but **no** `keybox.json` | "The key file keybox.json is missing": quit without changes (the default), or start without them; the old files are kept as `*.orphaned-<time>`. A new key is never created silently. |

### Unlock modes (Preferences → Security → When Ophion Starts)

- **Ask for the master password** (default).
- **Remember on this computer (no prompt):** after confirming the master
  password, the data key goes to the OS keyring (service `ssh-manager`, key
  `keybox:<keybox id>`). Anyone who can sign in to this computer account can
  open Ophion; your saved passwords stay encrypted on disk. Choosing
  *Ask* again deletes the entry. Without a usable keyring the option is
  disabled and says why. The mode is only "is that keyring entry there":
  there is no flag in any JSON file.

### Recovery key

Offered when the master password is set, and in Preferences → Security. It
is 160 random bits shown **once** as 8 groups of 4 Base32 characters; you
type the last two groups to confirm, or skip (then none is kept). It wraps the
same data key with its own unlocker. **Forgot master password?** on the
unlock dialog takes the recovery key and sets a new master password; the
recovery key stays valid until you create a new one, which invalidates it.
Neither the recovery key nor the master password is stored.

### Don't save passwords

With saving off nothing is written: every connection asks for its password,
and macros cannot be saved (they need the key). Turning it on in Preferences
→ Security sets a master password. Turning it off deletes `keybox.json` and
`passwords.json` after a confirmation that names how many passwords will be
deleted, and is refused while macros exist.

## Migration from older versions

Older versions kept passwords in the OS keyring, or in `passwords.json`
(version 1: plain JSON; version 2: encrypted with a key derived from the
master password), macros in `macros.enc` version 1, and a master-password
hash in `settings.json`. At the first start one dialog explains the move,
then:

1. **A master password for the key file.**
   - It was set → type it (checked against the old hash); it stays your
     master password.
   - It was set with "don't ask on startup" → choose one again. With a
     usable OS keyring it is remembered on this computer, so start-up stays
     prompt-free. Without one it must be typed at every start (a key file
     next to the data would protect nothing).
   - None was set → create one. **Don't Save Passwords** is offered only
     when nothing secret was saved; otherwise the choice is *Not Now*.
2. **The key file** is created (and the recovery key offered). Just before
   it, the marker `migration.pre-keybox` is written, so a crash from here on
   is detected and resumed.
3. **Collect** the old secrets, into memory only: `passwords.json` v1/v2 read
   without writing; the OS keyring by every key the app could have used
   (`credential:<id>` of each credential, `host:port:user` of each inventory
   host with each credential's username); whatever an interrupted run already
   wrote (the newest value wins). Missing keyring entries are counted, not
   errors.
4. **Write and verify** `passwords.json.keybox-new` (version 3), comparing
   every value. Copy the old file to `passwords.json.pre-keybox` and verify
   the copy. Swap the new file in, `fsync`, and verify again.
5. **Macros:** `macros.enc` v1 is opened with the old password and written as
   v2. It is verified by reading it back; the v1 file is kept as
   `macros.enc.pre-keybox`.
6. **Record** the counts in `keybox.json` (informational only) and remove the
   marker.
7. **Clean up**, only after checking the new stores again: the
   `*.pre-keybox` copies and the old backups are overwritten with zeros and
   removed. "Moved N saved passwords. Remove the old copies from the system
   keyring?" (default *Remove*) deletes only copies whose secret is in the
   new store. Kept copies can be removed later from Preferences → Security.

Nothing old is deleted or overwritten before its new copy was written,
synced and verified. The legacy reader never writes: the old file class
would have encrypted a plain file in place.

**If it fails or is cancelled** (wrong password, unreadable file, keyring
locked, disk full, *Not Now*), nothing is deleted. The app starts in **safe
mode**: the old data untouched, saved passwords unavailable, and the banner
"Saved passwords could not be moved. Nothing was lost. Try again from
Preferences → Security → Finish migration." Every step can run again: a
rerun finds what is already done and continues.

**If it is interrupted** (crash, power loss), the next start sees the marker
or the `*.pre-keybox` copies. It asks for the master password, runs the
steps again and cleans up.


## Remote password-change synchronization boundary

The 2026-12-13 security correction retires terminal-input password-change
inference. Untrusted text, repeated typed entries, timers and session exit never
authorize credential mutation. Compatibility callbacks reject these requests
without reading a store, invoking unlock, retaining a candidate or logging input.
The tracker representation does not expose its legacy fields. Python immutable
strings cannot be guaranteed zeroized; no such guarantee is made.

Transparent expiration-and-sync remains unsupported because native SSH/VTE has no
trusted remote-change completion boundary. The corrective mission adds only an
explicit manual fallback after independent owner verification: application-owned
masked re-entry, safe default Keep unchanged, exact original Credential/account
binding, generation invalidation and encrypted compare-and-replace. Untrusted text
can supply an advisory tooltip, never authorization or a password candidate.

The new `credential_sync` helper uses the authoritative encrypted store and its
strict exclusive lock. An opaque HMAC guard detects competing secret updates;
identity/provider/registry guards reject observed changes. Registry and secret
files do not share a cross-process transaction, so serializable metadata updates
are not claimed. Lock failure, deletion, provider replacement and uncertain writes
fail closed with sanitized errors. No plaintext format or keylogging is added.
Local re-entry is not routed to VTE, Broadcast, Macro or Clipboard; unmanaged remote
terminal input retains its existing input-routing policy. Existing active jobs are
not reauthenticated. See [passwords](passwords.md#ssh-password-changes-current-security-boundary-2026-12-13)
for eligibility, cache refresh, shutdown, failure and verification limitations.


## Connection-failure presentation

The connection-error coordinator consumes established connector/authentication
outcomes. Untrusted output may select a diagnostic category, never authorize a
credential write, trust exception or automatic retry. Raw exception/terminal text
is not retained in the dialog or its Clipboard payload. Metadata is limited to
connection facts with existing secret masking plus exact short-secret removal;
proxy commands and secret-bearing arguments are omitted. Unknown causes remain
unknown; exit255 alone is not treated as timeout or authentication failure.

Trust failures keep strict blocking and the existing trust-management path.
Ordinary authentication retry limits and password-change consent remain unchanged.
Cancellation is checked after modal password entry and before authentication;
late transports/callbacks cannot adopt a replacement session. Close protection
continues to use actual pending/live resources, including surviving split panes.

A classified failed transport is also an ended session only after its child/bridge
resources are gone. The existing manual Credential-update fallback remains available
then under the same independent-verification and default-deny consent contract.
FAILED state never supplies proof of a successful remote password change or triggers
an automatic synchronization dialog or write.

Connection presentation no longer doubles as permission to enter a login response.
A live native Connecting terminal accepts local keys/paste through its existing VTE;
that path bypasses input observers and never broadens Broadcast/Macro destinations.
Delivery checks exact pane ownership and asynchronous clipboard generation/revision.
A connecting secondary pane cannot receive peer command playback. This adds no
input recorder, password recovery or credential-write authority.

## Manual ProxyJump in the interactive terminal

An explicit Manual ProxyJump opens in the native OpenSSH terminal, including
when the experimental Paramiko terminal is preferred. Each comma-separated
jump uses its own OpenSSH username, port, identity, agent and host-key policy.
A jump can prompt for a password or an interactive challenge. A matching
Inventory alias or address grants it no Credential access.

For a supported explicit route, the launcher prepares the ordered OpenSSH
processes using the same private configuration and process verification as an
Inventory-linked session. Only the final SSH process can request the
destination's assigned account password. Ophion checks its current binding
before retrieval and delivery. Store destinations use their UUID. Folder and
temporary destinations require proof of the exact selected record or explicit
Credential selection. For Folder sources, the selected stanza must match one
unambiguous regular group file of at most 1 MiB. A single-file Inventory that
expands Includes cannot supply that proof. Such sessions retain native manual
authentication. Reconnect prepares a new attempt.

The private launcher accepts up to 16 explicit intermediaries. OpenSSH checks
the supported alias, address, username, port and URI forms locally. Unsafe
Inventory options and invalid jump specifications stop preparation. Features
that cannot be represented in the private process chain, including executable
SSH configuration and custom profile environments, stop the attempt.
The launcher never drops an intermediary to obtain a trust decision.

For a failed native Manual route, Technical details and Copy details use the
same sanitized failure record. Available evidence includes the launch stage,
SSH exit or signal, recognized pre-login error and effective destination
connect timeout. A forwarding denial identifies a server policy on the route.
A refused connection can occur at several points. Neither observation by
itself identifies the failing host. Terminal transcripts and credentials are
excluded from the failure record.

## Authentication on Inventory-linked routes

The personal Inventory Store owns the relationship. OpenSSH verifies the
cryptographic identity of each endpoint, including the destination. An
Inventory UUID authorizes neither a new key nor replacement of an existing
key. Each OpenSSH client uses its own effective hostname, user, port, SSH
identity and trust options. The native launcher presents first-use questions
in **Verify SSH host identity**. Passwords without an authorized saved binding, additional
challenges and manually unlocked keys retain their separate authentication
interaction. A generic route failure does not establish which endpoint failed.

Direct native connections use the same one-process verification channel.
For a personal Store-linked route, the launcher resolves each UUID,
permission, credential binding, user and SSH identity
again on Connect, Reconnect and Split. Each native SSH process uses its own
effective configuration. A key file or local agent may complete a leg without
a password lookup.

On Linux with procfs, peer pidfds and the reviewed system OpenSSH 10.0p2
client, a linked session can use saved account passwords independently.
Local inspection of each leg must report password authentication enabled,
interactive mode, a supported account and host spelling, and strict host-key
checking set to ask or yes. OpenSSH performs the actual key exchange and
verification before requesting the account password. First-use
confirmation shows the native fingerprint and requires an explicit response.
On other clients, or for ineligible legs, OpenSSH can request manual input.

The attempt creates a private Unix sequenced-packet socket and an isolated
askpass helper. The launcher pins the VTE child with a pidfd and checks the
helper's kernel-reported credentials, executable, arguments, immediate
OpenSSH parent and the ordered proxy processes back to that child. Each
proxy must have the expected executable and forwarding arguments. The helper
also checks the listening process's UID, PID and birth time. The socket path
and owner identifier contain no secret and grant no authority on their own.

For first-use verification, the broker holds the requesting helper's socket
and verifies its exact OpenSSH parent and hop. It recognizes the bounded local
first-use question for this client, including the SSH identity, algorithm and
complete SHA256 fingerprint. Terminal contents cannot open a trust dialog.
After explicit acceptance, the owner thread rechecks the attempt, Inventory
authority and request. The broker rechecks the helper and SSH process chain,
then returns the displayed fingerprint to OpenSSH on that socket. Reject,
expiry, cancellation or a replaced connection revokes the request. A saved
password is never fetched to show or answer a trust question.

Each attempt has one outstanding decision. A window queues requests from
concurrent sessions. The decision has its own five-minute budget. Acceptance
resumes the authentication deadline and leaves configured SSH transport
timeouts in force. An unreviewed client uses strict known-key checking.
Prepared routes strengthen permissive first-use settings to require an explicit
decision and retain stricter settings. Certificate and DNS verification remain
with OpenSSH. Unsupported question formats, including DNS or randomart details,
fail closed. Changed or revoked keys have no first-use acceptance action.
See the [OpenSSH verification implementation](https://github.com/openssh/openssh-portable/blob/V_10_0_P2/sshconnect.c).

A saved-password lookup additionally requires the reviewed OpenSSH client's
complete local account-password request for that leg. This client prefixes
keyboard-interactive challenges with a parenthesized account and host.
Passphrases, PINs, trust questions and password changes follow their own native
interactions. Version eligibility depends on the client code that constructs
these requests. See the [OpenSSH 10.0p2 user authentication implementation](https://github.com/openssh/openssh-portable/blob/V_10_0_P2/sshconnect2.c)
and [askpass implementation](https://github.com/openssh/openssh-portable/blob/V_10_0_P2/readpass.c).
Terminal output cannot trigger a lookup. The Credential Store
reads the exact bound ID after the route and generation have been checked.
Binding and process checks run again before delivery. Each leg can consume
one automatic response, including when two legs share one Credential.
Rejected passwords and additional challenges may require manual input.
Use the Credential editor for changes to linked account passwords.

Passwords travel in the private reply and the requesting SSH client's
askpass pipe. The launcher stores no password in its environment, generated
files, process arguments or session state. The destination's login marker,
cancellation, replacement, failure, close or a five-minute authentication
deadline revokes the channel. Route configuration files live until the
attempt is released. This protection assumes trusted application code,
system executables, per-user configuration files and operating system. A debugger with permission to read
Ophion's process memory is outside this boundary. Python and OpenSSH do not
guarantee immediate zeroization of temporary password buffers.

A linked attempt owns short-lived private OpenSSH configuration files.
Ophion checks supported configuration with local `ssh -G` before launching
the connection. OpenSSH then performs authentication and trust verification
on the actual routed connection. The resolver rejects conflicting effective
routes, unsupported dynamic configuration, multiplexing, forwarding and
unsafe executable directives. Explicit `PermitLocalCommand` policies that
prevent Ophion from installing its destination login marker also block the
attempt. The marker keeps input local during authentication. Other sessions
cannot inherit the route's password entry. The configuration files contain
no saved credentials. Closing or replacing an attempt releases its files.

In supported user, system and included configuration files, ordinary SSH
arguments retain their quoted and escaped values. A hash inside a filename
can be literal. A hash starting a new argument outside quotes introduces a
comment. Ophion omits comments from its private copies. For example,
`UserKnownHostsFile "known#hosts" # inventory connections` retains the
filename `known#hosts`. ProxyCommand and ProxyJump have special OpenSSH
parsing rules. Only the literal disabling value `none` is treated as inert.
Ophion rejects an effective conflicting route before the connection starts.

For a configuration error, review the indicated configuration source,
line, directive and hop when available. An error while reading the shared
configuration can occur before any particular hop is evaluated. Diagnostics
omit raw option values and OpenSSH stderr. Correct the configuration before
reopening the host. Conditional Match evaluation and dynamic Include paths
remain outside the supported linked-route configuration.

Linked routes run in the native interactive SSH terminal. File transfers,
the Paramiko terminal, tunnels, Run Command and key deployment have separate
authentication contracts. When given a linked host they stop before opening a
direct connection. Quick Connect retains its temporary-host contract.
