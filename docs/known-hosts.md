# Known hosts and SSH host keys

The native SSH terminal asks you to verify new host keys. Its changed-key
warning and the Known Hosts manager help you investigate a mismatch.
The file browser and tunnels have their own verification dialogs.

The manager uses the shared [management presentation](management-design-system.md):
search, compact All/Missing key/Multiple keys/Unmatched hashes filters, the existing
seven-column table and a selection inspector with complete fingerprints. Selected
record actions remain separate from Import and Backup Folder. Filter labels have
full accessible descriptions; multiple keys and unmatched hashes are not warnings
of compromise. Verification still compares keys without silently changing trust.

## What a host key is

Every SSH server has a key pair of its own, its **host key**. When you connect,
the server proves it holds the private half; your computer compares the public
half with the one it stored the first time (`~/.ssh/known_hosts`). A matching
key means you reached the same server as before, not an impostor in between.

The first time you connect, nothing is stored yet. ssh shows the key's
**fingerprint** (`SHA256:…`) and asks whether to trust it. Compare it with the
fingerprint your administrator or hosting provider publishes. When you choose
**Accept & Connect**, OpenSSH checks the answer and attempts to record the key
according to its effective Known Hosts policy.

## "REMOTE HOST IDENTIFICATION HAS CHANGED"

The server presented a key different from the stored one. ssh refuses to
connect. There are two kinds of reason:

- **Harmless:** the server was reinstalled, its keys were regenerated, or its
  address now points to another machine.
- **An attack:** someone is intercepting the connection (man in the middle).

From the client alone you cannot tell which. Find out before you accept the
new key: ask the server's owner, compare the new fingerprint with a trusted
source, or check from another network.

## In the terminal

- **Changed key:** when ssh stops with this warning, the tab shows a warning
  bar: "The server's host key has changed…".
  - **Details…** shows:
    - the stored key (type and fingerprint, read from the `known_hosts` line ssh
      named, after checking that this line belongs to the host);
    - the new fingerprint, the file's date, how to verify, and **Open Known
      Hosts…**.
  - **Remove Old Key and Reconnect…** asks first (*Cancel* is the default):
    - **Removes exactly that one line**, after a backup. If the line is
      something else now, the host's entries are searched again. With more than
      one candidate nothing is removed, and the manager is the place to decide.
    - **Then reconnects.** Each newly presented key needs its own verification.
- **Unknown key:** the native terminal opens **Verify SSH host identity** for a
  supported first-use request, whether the server uses keys or a password.
  Compare the full fingerprint with a trusted independent source. **Copy
  fingerprint** copies only the fingerprint. **Reject** is the default.
  **Accept & Connect** answers the requesting OpenSSH client. Closing the
  dialog or pressing Escape rejects the request.
- Each connection attempt owns its question. One window presents its pending
  questions in order. A question expires after five minutes. A reconnect or
  closed tab withdraws the old question.

**Background commands never accept a key.** Remote stats, Run Command on
Hosts and port forwards never ask about an unknown key on their own and
never trust one. They say "Host key not trusted yet — open the session once
to accept it." (Run Command's **Details…** and starting a tunnel yourself
still offer the same dialog.)

## Connecting through a jump host in the OpenSSH terminal

The dialog shows the requesting host's position, effective endpoint and the
identity OpenSSH used for the key check, which may be a HostKeyAlias. The
destination and each jump host have separate decisions. An accepted first hop
may already have a saved entry when you reject the next one.

OpenSSH owns the write to its configured Known Hosts file. A write failure can
leave the current connection usable and cause another prompt on reconnect.
The dialog cannot confirm that an entry was written.

The verified private launcher supports the reviewed system OpenSSH 10.0p2 on
Linux with procfs and peer pidfds. Other clients can use keys already trusted
by their configured policy. Unsupported verification questions and routes that
cannot preserve process identity stop before new trust can be granted.

A route-wide verification error can occur before the destination is reached.
For an ambiguous changed-key warning, open **Known Hosts…** and verify the
affected identity independently. The route warning offers no one-click removal.
A destination mismatch reported by the Paramiko destination handshake can be
identified separately.

Interactive first-use approval is available on the native OpenSSH terminal
path. Paramiko forwarding and background consumers that open an SSH proxy pipe
still require the jump key to satisfy their existing batch policy. A trusted
jump can still lead to a destination that needs its own verification.

## File browser, SSH tunnels, Test Connection, remote stats

- **File browser and RDP SSH tunnel:** the same dialog — **Details…**,
  **Remove Old Key and Retry…**, **Close**.
- **Run Command on Hosts:** the result names the host name and port that
  were checked, the key presented and the stored fingerprints. **Details…**
  opens the same dialog, then offers **Re-run this host**.
- **Test Connection:** shows both fingerprints in its result.
- **Remote stats:** a background check never opens a dialog. The status bar shows
  "Host key changed" (or "Host key not trusted" for a key not in `known_hosts`
  yet), and the log gets one warning per host per session.

**Settings → SSH Security → Auto-add new hosts:**
- **For:** the file browser, tunnels and the Paramiko backend.
- **Unknown keys:** accepted for that connection only, and nothing is saved.
- **Changed keys:** still refused.
- **Terminals:** follow ssh's own configuration (`StrictHostKeyChecking`).

**How a key is matched (as OpenSSH does).** The connection offers the key
types stored for the host first, so a server with several keys presents one
you already trust. Plain, `[host]:port`, wildcard and hashed lines all count.
A key is accepted when **any** matching line of its type holds it; stale or
duplicate lines do not matter. It counts as **changed** only when lines of
its type exist and none matches. A host known **only with other key types**
(the server no longer offers the trusted type) gets the first-connection
question, naming the type trusted before. If accepted, the new key is added
beside the old one. Strict checking still refuses it without asking.
`@cert-authority` lines are ignored, and a key on an `@revoked` line is
always refused.

## The Known Hosts manager

App menu → **Known Hosts…**, a host's menu → **Forget Host Key…** (opens on that
host's keys), or the `known-hosts` shortcut action (no key by default; set one
in Settings → Keyboard Shortcuts).

- **Views:**
  - **All entries** (malformed lines greyed, never rewritten);
  - **Inventory hosts without a known key** (never connected; information only);
  - **Several keys per host**;
  - **Unmatched hashed entries**.
- **Columns:** the inventory alias (when an entry belongs to a host), the
  address or pattern, key type, SHA256 fingerprint (MD5 and size in the
  tooltip), line, marker (`@cert-authority`, `@revoked`), comment.
- **Delete Selected…** lists what goes, keeps a backup, and offers **Undo** for
  30 seconds.
- **Import…** merges another known_hosts file. It shows how many entries are
  new and how many are duplicates first.
- **Export Selected…**, **Copy Fingerprint**, **Backup Folder**.
- **Verify Host Key Now…** (a selected inventory host):
  - **How:** a key exchange without logging in. The presented key is compared
    with the stored ones, and nothing is written.
  - **Results:** *matches*, *different* (both fingerprints shown), or *not
    stored*.
  - **Limit:** it connects directly; jump hosts are not used for this check.

**What it cannot do:** say *why* a key changed, or trust a key for you. Trusting
stays ssh's question, or the file browser's own first-connection dialog.

### Hashed entries

With `HashKnownHosts yes`, ssh stores `|1|salt|hash` instead of the host name.
That is HMAC-SHA1 of the name, so a stolen file does not list your servers. The
name cannot be read back. To show an alias, the manager hashes every inventory
host name, with each entry's salt.

- **Speed:** with many hosts and many hashed entries this takes a moment. It runs
  in the background with progress shown, and the result is cached until the file
  changes.
- **Leftovers:** hashed entries that no inventory host matches are listed
  separately.

### How edits are made

- **Safely:**
  - a lock on the file (`flock`);
  - a check that it did not change since it was read (otherwise "Reload and try
    again", nothing written);
  - a timestamped backup next to it (`known_hosts.bak-YYYYmmdd-HHMMSS`, the 5
    newest kept);
  - an atomic replace (temporary file, `fsync`, rename, mode 0600).
- **Untouched lines:** comments, blank lines, markers, CRLF and odd spacing keep
  their exact bytes.
