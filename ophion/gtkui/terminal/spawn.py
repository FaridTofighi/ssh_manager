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
    pass


class SpawnHost(Protocol):
    """What ``TabSpawn`` uses of its owner (``TerminalTab``), read at call time."""

    _attempt_password: Any
    _auth_method: Any
    _flow: Any
    _host: Any
    _marker: Any
    _password_for_attempt: Any
    _password_source: Any
    _preflight_then_start: Any
    _profile: Any
    _reset_attempt_state: Any
    _spawn_command: Any
    _ssh_arguments: Any
    _start_child: Any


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
