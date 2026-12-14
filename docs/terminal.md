# Terminals: mouse, clipboard, shortcuts and the local shell

Every terminal in Ophion (SSH tabs, both panes of a split, tiles and the
local shell tab) behaves like gnome-terminal. Code: `ophion/terminal_input.py`
(mouse rules), `gtk_terminal.py` (`TerminalTab`), `gtkui/controllers/shortcut_registry.py`
(shortcuts), `local_shell.py` and `gtkui/local_terminal.py` (the local shell).

## Mouse

| Click | What it does |
|---|---|
| Shift + right-click | Opens the terminal menu, always, also in programs that use the mouse (vim, tmux, mc, htop) |
| Right-click | The menu (setting: paste the clipboard, paste the selection, or nothing). Goes to the program when it reads the mouse |
| Middle-click (wheel press) | Pastes the selection (PRIMARY), like every X11 terminal (setting: the clipboard, or nothing). Goes to the program when it reads the mouse |
| Shift + middle-click | The middle-click setting, also while the program reads the mouse |
| Left button, wheel | Unchanged: select text, scroll the scrollback |

Settings → Terminal → *Mouse and selection* (`settings.json`: `terminal_input`).

**Mouse reporting.** When a program turns on mouse reporting (`\e[?1000h` and
friends), unshifted clicks go to it. Right-click is handled *after* VTE's own
handler, as gnome-terminal does: VTE consumes every press it reports, so the
menu appears only when nothing in the terminal reads the mouse. VTE has no
public getter for this. Middle-click uses VTE's pointer to preserve mouse reporting:
VTE shows an arrow instead of its text pointer while a program reads the mouse.
When the click is a Paste action, it uses the same effective input targets as the
keyboard and menu, retaining PRIMARY versus clipboard selection semantics.

**The menu** acts on the pane under the pointer: Copy, Copy as Plain Text, Paste,
Paste Selection, Select All · Clear Scrollback, Reset Terminal · Zoom In / Out /
Normal Size · Split Pane / Close Split, Reconnect (when disconnected; Restart in
a local tab), Save Transcript… · Preferences… (opens Settings → Terminal). Each
item shows its current shortcut.

**Copy as Plain Text** (this menu, and the session toolbar's button) copies the
selection, or with nothing selected everything the session shows (scrollback
and screen), without colours or other escape sequences and without trailing
blanks; a message says how many lines were copied. Copy (Ctrl+Shift+C) copies
the selection.

## Selection

* Selecting text with the mouse puts it into the PRIMARY selection (VTE does
  this itself); *Select All* does too. It can be pasted at once with a
  middle-click or Shift+Insert.
* *Selecting text also copies it to the clipboard* (off by default) copies every
  non-empty selection to the clipboard too, as plain text. An empty selection
  never replaces the clipboard.
* Where there is no PRIMARY selection (some Wayland compositors), these
  actions do nothing; they never fail.

## Keyboard shortcuts

Every window action can be changed in Settings → *Keyboard Shortcuts* (or
*Customize…* in the shortcuts window, Ctrl+?). Click a row, or use its buttons:

* **Change…** — press the new shortcut (Esc cancels, Backspace removes it).
* **Add…** — an additional shortcut for the same action.
* **Clear** — no shortcut (the action stays in its menus).
* **Reset** / **Reset All** — back to the defaults (Reset All asks first).

A shortcut that another action uses is reported with the other action's name;
*Replace* moves it. A plain key, or Ctrl+letter without Shift or Alt, asks
first: programs in the terminal would no longer receive it. Return, Delete,
Alt+1…9 and Shift+F10 are handled by the focused widget and are shown as fixed.
Changes apply at once (menus, tooltips and the shortcuts window included) and
are stored in `settings.json` (`shortcuts`, only what differs from the
defaults; `[]` = disabled). An unknown action or an invalid key in the file is
ignored with a warning.

Terminal defaults:

| Action | Default |
|---|---|
| Copy | Ctrl+Shift+C, Ctrl+Insert |
| Paste | Ctrl+Shift+V |
| Paste selection | Shift+Insert |
| Open terminal context menu, Select all, Clear scrollback, Reset terminal | none (Ctrl+Shift+A is "Show all sessions") |
| New local terminal | Ctrl+Shift+T |
| Quick connect | Ctrl+Alt+T (was Ctrl+Shift+T) |
| Connect to the selected host | Ctrl+T |

Window actions without a key by default (set one if you use them often):
`known-hosts` (Known Hosts), `tunnels.open` (Tunnels), `multirun.open` (Run
Command on Hosts, see `docs/multi-run.md`), `ssh-keys.open` (SSH Keys, see
`docs/ssh-keys.md`).

Terminal actions originate from the focused terminal; input actions follow the
Broadcast and isolation rules below. Copy, Select All, Zoom and other management
actions are not broadcast. In a text field (the
search box, a dialog) they do the field's own copy / paste / select all —
Shift+Insert in the search box pastes there, never into a terminal behind it —
and anywhere else nothing.

## Broadcast input and single-session isolation

Typing, Paste (Ctrl+Shift+V), Paste Selection (Shift+Insert), terminal menu Paste,
configured mouse Paste and terminal control input share one effective target policy.
The originating pane receives input once, and eligible included connected sessions
receive it once each. Each destination VTE applies its own bracketed-paste handling;
clipboard text is not logged. Existing macro confirmation and control-sequence
behavior remain. Desktop/compositor-reserved shortcuts may never reach Ophion.

Maximizing one tile with its session maximize action temporarily routes terminal
input only to that session. The strip reads **Broadcast paused — Single session mode**.
Membership stays unchanged. Restoring the tiled layout resumes Broadcast only if
it remains enabled; explicitly stopping Broadcast while isolated stays stopped.
Maximizing the entire application window does not isolate input.

Asynchronous clipboard requests freeze their recipients and input-policy revision.
Eligibility is checked again before delivery. A transition in Broadcast, connection
or isolation state cancels the pending request; it never adds recipients or silently
retries. Paste again after the transition if needed. Closed or disconnected targets
and hidden isolated peers cannot receive routed input. Authentication and credential
delivery remain separate existing mechanisms, not Broadcast clipboard content.

## The local shell ("New tab")

`+` after the last tab, Ctrl+Shift+T or *New Local Terminal* (empty state,
sidebar Add-host menu) opens the user's shell in a tab. The chevron next to
`+` (or a right-click on `+`) also offers Quick Connect.

* **Not a host:** no tree entry, history, credentials, password prompts,
  sshpass or remote statistics. Nothing typed into it is watched for passwords.
* **Title:** the shell's title (`user@host: ~/dir` with most shells), else
  *Local*.
* **Split, zoom, copy / paste, search, transcripts, appearance:** as in SSH tabs.
  Broadcast leaves local tabs out unless you include them.
* **Duplicate and split:** another shell in the same folder.
* **When the shell exits** (Ctrl+D, `exit`): the tab closes. With *Keep the tab
  open* it stays, with "The shell exited with status N" and **Restart** /
  **Close**.
* **Closing** a live local tab, or quitting, asks for confirmation even when the
  shell is idle. A foreground program retains its specific warning (compared
  with `tcgetpgrp` on the terminal).
  Closing the tab hangs up the shell (SIGHUP), as in gnome-terminal.

Settings → Terminal → *Local terminal* (`settings.json`: `local_shell`):

| Setting | Values | Default |
|---|---|---|
| Shell (`command`) | a path or a name on PATH; empty = automatic | automatic |
| Login shell (`login_shell`) | starts it with `-l` | off |
| Start in (`start_in`) | `current` (the current local tab's folder), `home` | `current` |
| When the shell exits (`on_exit`) | `close`, `hold`, `hold_on_error` | `close` |

**Which shell:** the setting, else `$SHELL`, else the account's shell
(`/etc/passwd`), else `/bin/bash`, else `/bin/sh` — always an absolute path to
an executable file. If it cannot be started, the tab says why and offers
*Choose Another Shell…*.

**Its environment** is the app's, minus `SSHPASS` and every `OPHION_*`, `SSH_MANAGER_*` /
`SSHM_*` variable and the outer `TMUX`, `TMUX_PANE`, `STY` and `WINDOW`. `TERM`
is `xterm-256color` and `COLORTERM=truecolor`, whatever terminal the app was
started from (SSH tabs too; see *TERM* below). `HOME`,
`USER`, `LANG`, `LC_*`, `DISPLAY`, `WAYLAND_DISPLAY`, `SSH_AUTH_SOCK` and
`DBUS_SESSION_BUS_ADDRESS` are kept. The shell gets exactly this list: VTE's
`SPAWN_NO_PARENT_ENVV` stops VTE from adding the app's environment back.

**AppImage:** when Ophion runs from its AppImage (`OPHION_APPDIR`, formerly `SSH_MANAGER_APPDIR`, is
set), the bundled folders are removed from `PATH`, `LD_LIBRARY_PATH`,
`XDG_DATA_DIRS`, `GI_TYPELIB_PATH`, `GSETTINGS_SCHEMA_DIR`, `GTK_PATH`,
`GIO_MODULE_DIR`, `PYTHONHOME`, `PYTHONPATH` and the launcher's other paths, and
its own variables are dropped (`APPIMAGE`, `APPDIR`, `PYTHONNOUSERSITE`, the GTK
module caches …). So `git`, `python`, `ssh` and every other program started
from the shell are the host's, not the bundled ones.

## Closing sessions safely

Close buttons and Ctrl+W ask before closing a live terminal or cancelling a
connection attempt. Ended sessions need no additional confirmation. Close Others
and Close to the Right collect all required confirmations before removing any
selected tab; cancelling keeps the original tabs, Broadcast membership and layout.
If sessions reconnect, are replaced or new work appears during a confirmation,
the request is cancelled and must be reviewed again.

Closing a running split pane also asks before ending its secondary session.
Automatic cleanup after a secondary session exits remains unprompted.

Quitting checks active sessions, pending connections, foreground local programs,
remote desktops, tunnels and transfers. Cancelling a later warning does not stop
earlier resources. Confirmed shutdown uses the existing resource cleanup paths.

## TERM

Every terminal child (the local shell and `ssh` in SSH tabs) gets
`TERM=xterm-256color` and `COLORTERM=truecolor`, like gnome-terminal: that is
what VTE emulates. The `TERM` of the terminal the app was started from
(`tmux-256color` inside tmux, `xterm-kitty` …) is not passed on, nor are tmux's
and screen's own variables. `ssh` sends `TERM` to the server, and a server
without that terminfo entry fails with "'tmux-256color': unknown terminal type"
in `clear`, `less`, `top` …. A profile's own `TERM` (profile environment
variables) still wins. Code: `local_shell.terminal_env`.


## SSH connection failures and close protection

A failed SSH attempt stays in its Session Tab. The foreground failure opens a
modeless **Connection timed out**, authentication, network, trust or transport
error dialog with the available host/address/port/account metadata. Configured
timeout duration is shown only when supplied by the actual connector. Suggested
network/service checks are guidance, not a confirmed cause. With an ambiguous
proxy route, the dialog does not attribute the failure to a particular hop.

**Dismiss** (also Escape/window close) retains the tab and its terminal output.
**Retry connection** starts one new attempt for that session, using existing
credential and trust rules. A host-verification failure has no generic Retry:
resolve it through the existing trust workflow. **Close session** closes an ended
pane/tab; if the requested scope includes another live pane or operation, normal
close protection still applies. The dialog never reconnects automatically.

Each attempt has one failure notification with a **Details** action. Background
and bulk failures remain available there without opening many dialogs. At most
one connection-error dialog is open per application window. Technical details
and their Copy action contain only a classified outcome and available exit status,
not raw SSH output, command arguments or authentication conversations.

Session status, status-bar spinner, pane/tab indicators and Inventory use the
completed lifecycle state. A native child PID alone is not proof of authentication;
it remains a protected connecting resource until login succeeds or exit completes.
The host header's independent TCP latency measurement is still a separate fact:
its **Timeout** value is not evidence of an SSH login failure or success. Another
live connection to the same Inventory identity remains connected when one fails.
Last Connected changes only on the existing successful-connection path.

Internal failure cleanup does not ask to close active sessions. Explicitly closing
a live connection or pending attempt still does. Native child and Paramiko callback
generation guards reject old results after reconnect. A Paramiko network call
already in progress may finish at its configured timeout after cancellation;
its result is retired and any returned client is closed, never adopted by a new
attempt. A password dialog returning after cancellation cannot begin authentication.
Failed authenticated split panes retain their failure controls; ordinary clean
remote exits preserve the existing automatic split-close behavior.


Native authentication input is separate from authenticated session status. Typing
and explicit paste into a still-running SSH authentication conversation stay with
that exact terminal; they do not become Broadcast or Macro input. Asynchronous
paste delivery revalidates the owning connection and generation. A connecting
secondary pane is not a destination for peer Broadcast or Macro playback. Existing
connected-session routing and membership remain unchanged.
