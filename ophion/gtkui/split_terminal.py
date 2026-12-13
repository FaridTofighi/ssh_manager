"""Independent SSH authentication owner for the existing secondary VTE pane.

The containing tab still owns layout, keyboard input, Broadcast and mouse actions.
This owner reuses TerminalTab's normal authentication engine and security dialogs;
it never reads the containing session's attempted or remembered password.
"""
from __future__ import annotations

from copy import deepcopy
from typing import TYPE_CHECKING, Callable

from gi.repository import GLib

from .i18n import _
from .session_close import close_split
from .terminal import input_targets
from .theme.tokens import ConnectionStatus, Level


if TYPE_CHECKING:
    from gi.repository import Vte
    from .gtk_terminal import TerminalTab


class SplitConnection:
    """Pane ownership mixin; the composition root supplies the TerminalTab engine.

    Keeping the base at the composition root avoids a runtime import cycle with
    terminal components, which receive that module through their existing port.
    """

    def __init__(self, owner: TerminalTab, terminal: Vte.Terminal) -> None:
        self._owner = owner
        self._existing_terminal = terminal
        self._start_source = 0
        self._closed_source = 0
        super().__init__(deepcopy(owner.host), owner._log, font_scale=owner.get_font_scale(),
                         password_store=owner._secure_store,
                         autostart=False, profile=deepcopy(owner.profile), appearance=owner._appearance,
                         password_provider=owner._password_provider)
        self._paramiko_mode = False  # Split panes already use the native SSH transport.
        self._stats_enabled = False
        self._statusbar.set_no_show_all(True)
        self._statusbar.hide()
        # The existing VTE was created by the containing tab. Its input/mouse
        # handlers remain authoritative; only authentication output belongs here.
        terminal.disconnect_by_func(self._on_terminal_key_press)
        terminal.disconnect_by_func(self._on_terminal_focus)
        terminal.connect("destroy", self._terminal_destroyed)
        self.connect("session-closed", self._connection_ended)
        self.passphrase_provider = owner.passphrase_provider

    def _create_terminal(self) -> Vte.Terminal:
        return self._existing_terminal

    def _observe_terminal_input(self, term: Vte.Terminal, text: str) -> None:
        # Auxiliary panes resolve credentials but retain their existing no-save
        # policy. Never infer a primary-session password change from split input.
        return

    def _build_terminal_area(self) -> None:
        self._terminal = self._create_terminal()
        self._pane_container = self._terminal
        self.pack_start(self._pane_container, True, True, 0)

    def start(self) -> None:
        self._owner._secondary_active = True  # Includes unlock/password/preflight.
        self._owner._secondary_spawn_token = object()
        self._start_source = GLib.idle_add(self._start_mounted)

    def _start_mounted(self) -> bool:
        self._start_source = 0
        if self._current():
            self._begin_connect()
        return GLib.SOURCE_REMOVE

    def _current(self) -> bool:
        return (not getattr(self, "_destroyed", False)
                and not getattr(self._owner, "_destroyed", False)
                and self._owner._secondary_terminal is self._terminal)

    def _begin_connect(self) -> None:
        if not self._current():
            return
        if self._closed_source:
            GLib.source_remove(self._closed_source)
            self._closed_source = 0
        self._owner._secondary_spawn_token = object()
        self._owner._secondary_active = True
        prepare = getattr(self._owner, "_prepare_split_connection", None)
        if prepare is not None:
            try:
                prepared = prepare()
            except ValueError as error:
                if not self._current():
                    return
                if getattr(error, "cancelled", False):
                    self._set_status("Connection cancelled", False)
                    self._log(_("Split connection cancelled."), Level.INFO)
                    return
                self._set_status(_("Host configuration unavailable. Reopen the host before splitting."), False)
                self._log(_("Cannot start the split connection: its host configuration is no longer available."),
                          Level.WARNING)
                return
            if not self._current():  # A permission confirmation may run a nested GTK loop.
                return
            self._host, self._password_provider, self._profile = prepared
        self._owner._secondary_spawn_token = object()
        self._owner._secondary_active = True
        super()._begin_connect()

    def _spawn(self, override_password: str | None = None, *, password_origin: str = "prompt") -> None:
        if self._current():
            self._invalidate_input()
            super()._spawn(override_password, password_origin=password_origin)

    def _invalidate_input(self) -> None:
        input_targets.invalidate(self._owner)
        notebook = input_targets.owner(self._owner)
        if notebook is not None:
            input_targets.invalidate(notebook)

    def _start_child(self, argv: list[str], envv: list[str]) -> None:
        if not self._current():
            return
        super()._start_child(argv, envv)
        self._owner._secondary_spawn_token = self._primary_spawn_token

    def _schedule_retry_prompt(self) -> None:
        super()._schedule_retry_prompt()
        if self._current():
            self._owner._secondary_active = True
            self._owner._secondary_spawn_token = object()

    def _set_status(self, message: str, connected: bool) -> None:
        super()._set_status(message, connected)
        if self._owner._secondary_terminal is self._terminal:
            self._invalidate_input()
            self._owner._secondary_pid = self._child_pid
            self._owner._secondary_active = (connected or self.status is ConnectionStatus.CONNECTING
                                             or bool(self._retry_timeout_id))
            self._owner._sync_pane_frames()

    def _request_reconnect(self) -> None:
        self.reconnect()

    def _request_close_ended(self) -> None:
        close_split(self._owner)

    def focus_terminal(self) -> None:
        if self._current():
            self._owner.focus_pane(self._terminal)

    def _connection_ended(self, _tab, _alias: str, _normal: bool) -> None:
        # Keep failed authentication/host-key review and retry controls available.
        # An authenticated remote exit retains the existing automatic pane close.
        if self._current() and self._authenticated and not self._closed_source:
            self._closed_source = GLib.idle_add(self._close_ended)

    def _close_ended(self) -> bool:
        self._closed_source = 0
        if (self._current() and not self._session_active and self._authenticated
                and self.status not in (ConnectionStatus.CONNECTING, ConnectionStatus.FAILED) and self._password_dialog is None):
            self._owner._close_duplicate_pane()
        return GLib.SOURCE_REMOVE

    def _terminal_destroyed(self, _terminal: Vte.Terminal) -> None:
        self._on_tab_destroyed()

    def _on_tab_destroyed(self) -> None:
        if getattr(self, "_destroyed", False):
            return
        self._invalidate_input()
        super()._on_tab_destroyed()
        self._stop_password_prompt_poll()
        self._clear_detected_password_change()
        for name in ("_start_source", "_closed_source", "_host_key_check_id", "_passphrase_check_id"):
            source = getattr(self, name, 0)
            if source:
                GLib.source_remove(source)
                setattr(self, name, 0)
        self._attempt_password = self._session_password = None
        if getattr(self._owner, "_secondary_connection", None) is self:
            self._owner._secondary_connection = None


def start_split(owner: TerminalTab, terminal: Vte.Terminal,
                factory: Callable[[TerminalTab, Vte.Terminal], TerminalTab]) -> None:
    """Adopt the existing terminal, leaving the parent's input registration intact."""
    terminal.disconnect_by_func(owner._on_secondary_child_exited)
    connection = factory(owner, terminal)
    owner._secondary_connection = connection
    from .controllers.session_status import bind_secondary
    bind_secondary(owner, connection)
    connection._connection_failure_presenter = getattr(owner, "_connection_failure_presenter", None)
    connection.start()
