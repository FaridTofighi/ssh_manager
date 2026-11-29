"""Starting and ending a terminal tab's processes (moved from ``TerminalTab``).

The ``ssh`` command line and environment, the spawn into the VTE terminal (and the second pane's), ending the
child, and a session attached over Paramiko (the VTE bridge). Passwords reach ``sshpass`` only through the
environment (R8).

See the package docstring for how moved code reads its owner (``self._tab``) and ``gtk_terminal``'s names
(``self._g``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, List, Optional, Protocol, Tuple

from . import Component

if TYPE_CHECKING:  # annotations only (moved signatures are unchanged)
    from gi.repository import Vte  # type: ignore


class SpawnHost(Protocol):
    """What ``TabSpawn`` uses of its owner (``TerminalTab``), read at call time."""

    _attempt_password: Any
    _auth_method: Any
    _bridge: Any
    _child_pid: Any
    _flow: Any
    _host: Any
    _log: Any
    _marker: Any
    _on_paramiko_remote_closed: Any
    _password_for_attempt: Any
    _password_source: Any
    _preflight_then_start: Any
    _profile: Any
    _reconnect_button: Any
    _reset_attempt_state: Any
    _reveal_banner: Any
    _session_active: Any
    _session_client: Any
    _set_status: Any
    _spawn_command: Any
    _ssh_arguments: Any
    _start_child: Any
    _start_stats_updates: Any
    _stop_paramiko_bridge: Any
    _terminal: Any
    _watch_authentication: Any
    emit: Any
    focus_terminal: Any


class TabSpawn(Component):
    """The spawn part of ``TerminalTab``."""

    def _ssh_arguments(self) -> list[str]:
        return self._g.build_ssh_command(self._tab._host)

    def _spawn(self, override_password: Optional[str] = None, *, password_origin: str = "prompt") -> None:
        """Start (or restart) the SSH child process for this session."""

        self._tab._reset_attempt_state()
        proceed, password = self._tab._password_for_attempt(override_password, password_origin)
        if not proceed:
            return
        self._tab._attempt_password = password
        self._tab._flow.attempt(self._tab._password_source, password)
        argv, envv = self._tab._spawn_command(password)
        if password:
            self._tab._preflight_then_start(argv, envv)
        else:
            self._tab._start_child(argv, envv)  # plain ssh asks about an unknown key itself (the host-key bar)

    def _spawn_command(self, password: Optional[str]) -> Tuple[List[str], List[str]]:
        argv = self._tab._ssh_arguments()
        envv = [f"{key}={value}" for key, value in self._g.terminal_env(self._g.os.environ).items()]
        if self._tab._profile and self._tab._profile.env_vars:
            envv.extend(f"{k}={v}" for k, v in self._tab._profile.env_vars.items())
        self._tab._marker = None
        try:
            marker = self._g.new_marker_path()
            extra, method = self._g.sentinel_options(self._tab._host.options, marker)
        except OSError as exc:
            self._g.LOGGER.warning("no private marker directory (%s); using the fallback heuristic", type(exc).__name__)
            extra, method = [], "heuristic"
        if extra:
            self._tab._marker = marker
            argv = self._g.with_sentinel(argv, extra)
        self._tab._auth_method = method
        if password:
            envv.append(f"SSHPASS={password}")  # the password never goes into argv
            argv = ["sshpass", "-e", *argv]
        return argv, envv

    def _start_child(self, argv: List[str], envv: List[str]) -> None:
        term = self._tab._terminal
        term.reset(True, True)
        self._tab._session_active = False
        self._tab._set_status("Connecting…", False)
        alias = self._tab._host.alias

        def _on_spawn_finish(_term: self._g.Vte.Terminal, pid: int, error: self._g.Optional[self._g.GLib.Error], _user_data) -> None:
            if error:
                self._tab._log(self._g._("Failed to open SSH session for {alias}: {error}").format(alias=alias, error=error.message), self._g.Level.ERROR)
                self._tab._set_status("Connection failed", False)
                self._g.GLib.idle_add(self._tab.emit, "session-closed", alias, False)
                return
            if pid == 0:
                self._tab._log(self._g._("SSH session exited immediately for {alias}").format(alias=alias), self._g.Level.WARNING)
                self._tab._set_status("Connection closed", False)
                self._g.GLib.idle_add(self._tab.emit, "session-closed", alias, False)
                return
            self._tab._child_pid = pid
            self._tab._set_status("Connected", True)
            self._tab._watch_authentication()
            self._tab.focus_terminal()

        self._tab._reveal_banner(False)
        self._tab._reconnect_button.set_sensitive(False)
        term.spawn_async(
            self._g.Vte.PtyFlags.DEFAULT, None, argv, envv, self._g._SSH_SPAWN_FLAGS,  # argv names "ssh" / "sshpass"
            None, None, -1, None, _on_spawn_finish, None,
        )

    def _spawn_secondary(self, term: Vte.Terminal) -> None:
        argv = self._tab._ssh_arguments()
        envv = [f"{key}={value}" for key, value in self._g.terminal_env(self._g.os.environ).items()]
        if self._tab._profile and self._tab._profile.env_vars:
            for k, v in self._tab._profile.env_vars.items():
                envv.append(f"{k}={v}")
        term.reset(True, True)
        def _on_finish(t: self._g.Vte.Terminal, pid: int, error: self._g.Optional[self._g.GLib.Error], _ud) -> None:
            if error:
                self._tab._log(self._g._("Failed to open secondary session for {alias}: {error}").format(alias=self._tab._host.alias, error=error.message), self._g.Level.ERROR)
        term.spawn_async(
            self._g.Vte.PtyFlags.DEFAULT,
            None,
            argv,
            envv,
            self._g._SSH_SPAWN_FLAGS,
            None,
            None,
            -1,
            None,
            _on_finish,
            None,
        )

    def _terminate_current_child(self) -> None:
        if not self._tab._child_pid:
            return
        try:
            self._g.os.kill(self._tab._child_pid, self._g.signal.SIGTERM)
        except OSError:
            pass

    def attach_session(self, session) -> None:
        try:
            if self._tab._bridge:
                self._tab._bridge.stop()
            self._tab._session_client = session
            self._tab._bridge = self._g.VTEBridge(
                self._tab._terminal,
                session,
                self._g.LOGGER,
                on_remote_closed=self._tab._on_paramiko_remote_closed,
            )
            self._tab._bridge.start()
            self._tab._set_status("Connected", True)
            self._tab._start_stats_updates()
            self._tab.focus_terminal()
        except Exception as exc:
            self._tab._log(self._g._("Failed to attach terminal session."), self._g.Level.ERROR)
            self._g.LOGGER.warning("attach_session failed: %s", exc)
            if self._tab._bridge:
                try:
                    self._tab._bridge.stop()
                except Exception:
                    pass
                self._tab._bridge = None
            if self._tab._session_client:
                try:
                    self._tab._session_client.close()
                except Exception:
                    pass
                self._tab._session_client = None

    def _stop_paramiko_bridge(self) -> None:
        if self._tab._bridge:
            try:
                self._tab._bridge.stop()
            except Exception:
                pass
            self._tab._bridge = None
        if self._tab._session_client:
            try:
                self._tab._session_client.close()
            except Exception:
                pass
            self._tab._session_client = None

    def _on_paramiko_remote_closed(self) -> None:
        self._tab._stop_paramiko_bridge()
        self._tab._set_status("Disconnected", False)
        self._tab._log(self._g._("{alias}: Session ended.").format(alias=self._tab._host.alias), self._g.Level.INFO)
        self._tab.emit("session-closed", self._tab._host.alias, True)
