"""Starting and ending a terminal tab's processes (moved from ``TerminalTab``).

The ``ssh`` command line and environment, the spawn into the VTE terminal (and the second pane's), ending the
child, and a session attached over Paramiko (the VTE bridge). Passwords reach ``sshpass`` only through the
environment (R8).

See the package docstring for how moved code reads its owner (``self._tab``) and ``gtk_terminal``'s names
(``self._g``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Callable, List, Optional, Protocol, Tuple

from . import Component

if TYPE_CHECKING:  # annotations only (moved signatures are unchanged)
    from gi.repository import Vte  # type: ignore


class SpawnHost(Protocol):
    """What ``TabSpawn`` uses of its owner (``TerminalTab``), read at call time."""

    _apply_terminal_theme: Any
    _attempt_password: Any
    _auth_method: Any
    _bridge: Any
    _center_divider: Any
    _child_pid: Any
    _close_duplicate_pane: Any
    _create_terminal: Any
    _disconnect_input_commit_handler: Any
    _flow: Any
    _frame_for: Any
    _host: Any
    _log: Any
    _marker: Any
    _on_paned_press: Any
    _on_paramiko_remote_closed: Any
    _on_secondary_child_exited: Any
    _on_terminal_focus: Any
    _on_terminal_key_press: Any
    _pane_container: Any
    _pane_footers: Any
    _pane_frames: Any
    _pane_holder: Any
    _paned: Any
    _panes: Any
    _password_for_attempt: Any
    _password_source: Any
    _preflight_then_start: Any
    _profile: Any
    _reconnect_button: Any
    _reset_attempt_state: Any
    _reveal_banner: Any
    _secondary_terminal: Any
    _secondary_pid: Any
    _secondary_active: Any
    _session_active: Any
    _session_client: Any
    _set_status: Any
    _spawn_command: Any
    _spawn_secondary: Any
    _ssh_arguments: Any
    _start_child: Any
    _start_stats_updates: Any
    _stop_paramiko_bridge: Any
    _sync_pane_frames: Any
    _terminal: Any
    _watch_activity: Any
    _watch_authentication: Any
    _zoomed_pane: Any
    activate_pane: Any
    emit: Any
    focus_terminal: Any


def _guard_spawn(component: Component, term: Vte.Terminal, callback: Callable, *, secondary: bool) -> Callable:
    """Accept one completion for this terminal/attempt; retire an abandoned returned child."""
    tab, g = component._tab, component._g
    slot = "_secondary_spawn_token" if secondary else "_primary_spawn_token"
    token = object()
    setattr(tab, slot, token)
    completed = destroyed = exited = False

    def on_destroy(*_args):
        nonlocal destroyed
        destroyed = True

    def on_exit(*_args):
        nonlocal exited
        exited = True

    handlers = (term.connect("destroy", on_destroy), term.connect("child-exited", on_exit))

    def finished(widget, pid, error, data):
        nonlocal completed
        if completed:
            return
        completed = True
        if not destroyed:
            for handler in handlers:
                term.disconnect(handler)
        current = tab._secondary_terminal if secondary else tab._terminal
        if destroyed or exited or getattr(tab, "_destroyed", False) or current is not term or getattr(tab, slot) is not token:
            if pid > 0 and not exited:
                try:
                    g.os.kill(pid, g.signal.SIGTERM)
                except ProcessLookupError:
                    pass  # VTE may already have reaped the abandoned child.
                except OSError:
                    g.LOGGER.warning("Could not stop an abandoned terminal child", exc_info=True)
            return
        callback(widget, pid, error, data)

    return finished


def _defer_closed(component: Component, alias: str) -> None:
    tab, g = component._tab, component._g
    token, terminal = tab._primary_spawn_token, tab._terminal

    def closed():
        if (not getattr(tab, "_destroyed", False) and tab._primary_spawn_token is token
                and tab._terminal is terminal):
            tab.emit("session-closed", alias, False)
        return g.GLib.SOURCE_REMOVE

    g.GLib.idle_add(closed)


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
                _defer_closed(self, alias)
                return
            if pid <= 0:
                self._tab._log(self._g._("SSH session exited immediately for {alias}").format(alias=alias), self._g.Level.WARNING)
                self._tab._set_status("Connection closed", False)
                _defer_closed(self, alias)
                return
            self._tab._child_pid = pid
            self._tab._set_status("Connected", True)
            self._tab._watch_authentication()
            self._tab.focus_terminal()

        self._tab._reveal_banner(False)
        self._tab._reconnect_button.set_sensitive(False)
        term.spawn_async(
            self._g.Vte.PtyFlags.DEFAULT, None, argv, envv, self._g._SSH_SPAWN_FLAGS,  # argv names "ssh" / "sshpass"
            None, None, -1, None, _guard_spawn(self, term, _on_spawn_finish, secondary=False), None,
        )

    def _spawn_secondary(self, term: Vte.Terminal) -> None:
        argv = self._tab._ssh_arguments()
        envv = [f"{key}={value}" for key, value in self._g.terminal_env(self._g.os.environ).items()]
        if self._tab._profile and self._tab._profile.env_vars:
            for k, v in self._tab._profile.env_vars.items():
                envv.append(f"{k}={v}")
        term.reset(True, True)
        self._tab._secondary_pid = None
        self._tab._secondary_active = True  # includes the pending spawn, before VTE returns its pid
        def _on_finish(t: self._g.Vte.Terminal, pid: int, error: self._g.Optional[self._g.GLib.Error], _ud) -> None:
            self._tab._secondary_pid = pid if pid > 0 and not error else None
            self._tab._secondary_active = self._tab._secondary_pid is not None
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
            _guard_spawn(self, term, _on_finish, secondary=True),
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

    def _duplicate_pane_once(self) -> None:
        if self._tab._secondary_terminal is not None:
            return
        self._tab._secondary_terminal = self._tab._create_terminal()
        self._tab._apply_terminal_theme()
        self._tab._secondary_terminal.connect("key-press-event", self._tab._on_terminal_key_press)
        self._tab._secondary_terminal.connect("focus-in-event", self._tab._on_terminal_focus)
        self._tab._secondary_terminal.connect("child-exited", self._tab._on_secondary_child_exited)
        self._tab._panes.add(self._tab._secondary_terminal, activate=False)  # activated once it is shown
        self._tab._watch_activity(self._tab._secondary_terminal)
        self._tab._spawn_secondary(self._tab._secondary_terminal)

        self._tab._paned = self._g.Gtk.Paned(orientation=self._g.Gtk.Orientation.HORIZONTAL)
        self._tab._paned.get_style_context().add_class("pane-split")
        self._tab._paned.set_wide_handle(True)
        self._tab._paned.set_hexpand(True)
        self._tab._paned.set_vexpand(True)
        self._tab._paned.connect("button-press-event", self._tab._on_paned_press)
        self._tab._pane_holder.remove(self._tab._pane_container)
        first = self._tab._frame_for(self._tab._terminal, self._tab._pane_container, closable=False)
        second_container = self._g.TerminalPaneContainer(self._tab._secondary_terminal)
        second = self._tab._frame_for(self._tab._secondary_terminal, second_container, closable=True)
        # shrink=False: the frames' minimum size (Size.PANE_MIN) keeps both panes visible.
        self._tab._paned.pack1(first, resize=True, shrink=False)
        self._tab._paned.pack2(second, resize=True, shrink=False)
        self._tab._pane_holder.get_style_context().add_class("split")
        self._tab._pane_holder.pack_start(self._tab._paned, True, True, 0)
        self._tab._pane_holder.show_all()
        self._tab._sync_pane_frames()
        self._tab.activate_pane(self._tab._secondary_terminal)  # the new pane is the active one
        self._g.GLib.idle_add(self._tab._center_divider)

    def _close_duplicate_pane(self) -> None:
        if self._tab._secondary_terminal is None:
            return
        self._tab._secondary_pid = None
        self._tab._secondary_active = False
        self._tab._panes.remove(self._tab._secondary_terminal)  # its neighbor becomes active
        try:
            self._tab._secondary_terminal.disconnect_by_func(self._tab._on_secondary_child_exited)
        except Exception:
            pass
        try:
            self._tab._secondary_terminal.disconnect_by_func(self._tab._on_terminal_key_press)
        except Exception:
            pass
        self._tab._disconnect_input_commit_handler(self._tab._secondary_terminal)
        try:
            self._tab._secondary_terminal.disconnect_by_func(self._tab._on_terminal_focus)
        except Exception:
            pass
        try:
            self._tab._secondary_terminal.destroy()
        except Exception:
            pass
        self._tab._secondary_terminal = None
        if self._tab._paned:
            first = self._tab._pane_frames.get(self._tab._terminal)
            if first is not None:
                first.release_body()  # the main terminal's container goes back to the holder
            self._tab._pane_holder.remove(self._tab._paned)
            self._tab._paned.destroy()
            self._tab._paned = None
        self._tab._pane_frames.clear()
        self._tab._pane_footers.clear()
        self._tab._zoomed_pane = None
        self._tab._pane_holder.get_style_context().remove_class("split")
        self._tab._pane_holder.pack_start(self._tab._pane_container, True, True, 0)
        self._tab._pane_holder.show_all()
        self._tab.activate_pane(self._tab._terminal)  # the remaining pane gets the space and the focus

    def _on_secondary_child_exited(self, term: Vte.Terminal, _status: int) -> None:
        if term is not self._tab._secondary_terminal or getattr(self._tab, "_destroyed", False):
            return
        self._tab._secondary_pid = None
        self._tab._secondary_active = False
        self._tab._log(self._g._("{alias}: Secondary session ended.").format(alias=self._tab._host.alias), self._g.Level.INFO)

        def close_ended():
            if (not getattr(self._tab, "_destroyed", False) and term is self._tab._secondary_terminal
                    and not self._tab._secondary_active):
                self._tab._close_duplicate_pane()
            return self._g.GLib.SOURCE_REMOVE

        self._g.GLib.idle_add(close_ended)

    def _center_divider(self) -> bool:
        if self._tab._paned is not None:
            alloc = self._tab._paned.get_allocation()
            if alloc.width > 1:
                self._tab._paned.set_position(alloc.width // 2)
        return self._g.GLib.SOURCE_REMOVE
