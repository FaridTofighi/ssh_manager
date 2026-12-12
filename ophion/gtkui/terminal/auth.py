"""Authentication of a terminal tab (moved from ``TerminalTab``): connecting, the password
flow (``PasswordFlow`` / ``auth_flow``), detecting a changed password, and offering to save a password.

The order of dialogs and log lines is unchanged (the auth goldens record it), and dialog classes are read from
``gtk_terminal`` at call time (``self._g``), where the tests patch them.

See the package docstring for how moved code reads its owner (``self._tab``) and ``gtk_terminal``'s names
(``self._g``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, List, Optional, Protocol, Tuple

from . import Component
from ..controllers.temporary_connection import TemporaryConnectionUnavailable, TemporaryPasswordProvider

if TYPE_CHECKING:  # annotations only (moved signatures are unchanged)
    from gi.repository import Gtk  # type: ignore
    from gi.repository import Vte  # type: ignore
    from ophion.auth_flow import AuthOutcome
    from ophion.auth_flow import Decision
    from ophion.auth_flow import PasswordResolution
    from ophion.auth_flow import SaveOffer


class AuthHost(Protocol):
    """What ``TabAuth`` uses of its owner (``TerminalTab``), read at call time."""

    _PASSWORD_SOURCES: Any
    _ask_password: Any
    _attempt_password: Any
    _attempts: Any
    _auth_failure_output: Any
    _auth_method: Any
    _auth_retry_pending: Any
    _auth_watch_source_id: Any
    _authenticated: Any
    _check_host_key_changed: Any
    _check_marker_now: Any
    _child_pid: Any
    _clear_detected_password_change: Any
    _close_password_dialog: Any
    _credential_components: Any
    _destroyed: Any
    _ever_connected: Any
    _failure_message: Any
    _finalize_detected_password_change: Any
    _flow: Any
    _focused_terminal: Any
    _handle_auth_failure_retry: Any
    _hide_host_key_bar: Any
    _host: Any
    _host_key_prompt: Any
    _input_commit_handlers: Any
    _last_key_input: Any
    _log: Any
    _marker: Any
    _observe_terminal_input: Any
    _offer_save: Any
    _on_authenticated: Any
    _on_password_answer: Any
    _on_preflight: Any
    _on_save_decision: Any
    _output_events: Any
    _parent_window: Any
    _passphrase_fill: Any
    _password_change_source_id: Any
    _password_change_terminal: Any
    _password_change_tracker: Any
    _password_dialog: Any
    _password_prompt_poll_deadline: Any
    _password_prompt_poll_source_id: Any
    _password_provider: Any
    _password_service: Any
    _password_source: Any
    _password_update_handler: Any
    _pending_detected_password_change: Any
    _persist_detected_password_change: Any
    _poll_heuristic: Any
    _poll_marker: Any
    _poll_password_change_output: Any
    _preflight_generation: Any
    _prompt_retry_after_failure: Any
    _rejected_phrase: Any
    _resolution: Any
    _resolve_password: Any
    _retry_timeout_id: Any
    _save_dialog: Any
    _save_password_secret: Any
    _schedule_retry_prompt: Any
    _secure_store: Any
    _session_password: Any
    _set_status: Any
    _show_host_key_bar: Any
    _show_save_dialog: Any
    _spawn: Any
    _spawned_at: Any
    _ssh_arguments: Any
    _stage_detected_password_change: Any
    _start_child: Any
    _stop_auth_sources: Any
    _stop_password_prompt_poll: Any
    _terminal: Any
    _terminal_tail: Any
    _terminate_current_child: Any
    confirm_host_key: Any
    emit: Any
    get_toplevel: Any


class TabAuth(Component):
    """The auth part of ``TerminalTab``."""

    def _credential_components(self) -> Optional[Tuple[str, int, str]]:
        hostname, port, username = self._g.host_connection_params(self._tab._host)
        if not hostname:
            return None
        return hostname, port, username

    def _parent_window(self) -> Optional[Gtk.Window]:
        parent = self._tab.get_toplevel()
        return parent if isinstance(parent, self._g.Gtk.Window) else None

    def _ask_password(self, rejected: str = "") -> None:
        """Open the (non-blocking) password dialog; its answer starts the next attempt.

        ``rejected`` names the password the server refused ("" = first prompt).
        """

        hostname, port, username = self._g.host_connection_params(self._tab._host)
        request = self._tab._flow.next_request(f"{username}@{hostname}:{port}", rejected)
        self._tab._close_password_dialog()
        self._tab._password_dialog = self._g.PasswordRequestDialog(
            self._tab._parent_window(), request, self._g.functools.partial(self._tab._on_password_answer, retry=bool(rejected)))

    def _on_password_answer(self, password: Optional[str], *, retry: bool) -> None:
        self._tab._password_dialog = None
        alias = self._tab._host.alias
        if not password:  # Cancel, Escape or nothing typed: stop (the banner keeps Reconnect)
            self._tab._log(self._g._("Password entry cancelled for {alias}.").format(alias=alias), self._g.Level.INFO)
            self._tab._set_status("Authentication failed" if retry else "Connection cancelled", False)
            return
        if retry:
            self._tab._log(self._g._("Retrying {alias} with the entered password…").format(alias=alias), self._g.Level.INFO)
        self._tab._spawn(password, password_origin="retry" if retry else "prompt")  # not saved yet

    def _rejected_phrase(self) -> str:
        """How the retry dialog names the password that was just refused."""

        source = self._tab._password_source
        if source == self._tab._resolution.source and self._tab._password_service is not None:
            try:
                return self._tab._password_service.describe_password_source(self._tab._resolution)
            except Exception as exc:  # naming is cosmetic; never block the retry
                self._g.LOGGER.warning("password source description failed: %s", type(exc).__name__)
        return self._g.source_phrase(source) or self._g.source_phrase("stored")

    def _close_password_dialog(self) -> None:
        dialog, self._tab._password_dialog = self._tab._password_dialog, None
        if dialog is not None:
            dialog.dismiss()

    def _on_tab_destroyed(self) -> None:
        """Tab closed: dismiss open password dialogs (doing nothing) and remove every GLib source."""

        self._tab._destroyed = True  # a pre-flight still running starts nothing
        self._tab._close_password_dialog()
        dialog, self._tab._save_dialog = self._tab._save_dialog, None
        if dialog is not None:
            dialog.dismiss()
        self._tab._stop_auth_sources()

    def _schedule_retry_prompt(self) -> None:
        """Ask again after ≥ 1 s (no lock-out bursts), unless the attempts are used up."""

        if self._tab._retry_timeout_id:
            self._g.GLib.source_remove(self._tab._retry_timeout_id)
            self._tab._retry_timeout_id = 0
        if self._tab._attempts >= self._g.MAX_ATTEMPTS:
            self._tab._log(self._g._("Authentication failed for {alias} after {n} attempts. Use Reconnect to try again.").format(
                alias=self._tab._host.alias, n=self._g.MAX_ATTEMPTS), self._g.Level.ERROR)
            return
        self._tab._retry_timeout_id = self._g.GLib.timeout_add_seconds(self._g.RETRY_DELAY_S, self._tab._prompt_retry_after_failure)

    def _prompt_retry_after_failure(self) -> bool:
        self._tab._retry_timeout_id = 0
        if self._g.shutil.which("sshpass") is None:
            self._tab._log(self._g._("Automatic password retry unavailable because sshpass is not installed."), self._g.Level.WARNING)
            return self._g.GLib.SOURCE_REMOVE
        self._tab._ask_password(self._tab._rejected_phrase())
        return self._g.GLib.SOURCE_REMOVE

    def _terminal_tail(self, term: Vte.Terminal, limit: int = 4096) -> str:
        try:
            column, row = term.get_cursor_position()
            columns = max(80, int(term.get_column_count() or 80))
            rows = max(4, min(80, (limit // columns) + 2))
            start_row = max(0, int(row) - rows)
            end_col = max(columns, int(column) + 1)
            result = term.get_text_range_format(
                self._g.Vte.Format.TEXT,
                start_row,
                0,
                int(row),
                end_col,
            )
            return self._g._terminal_text_result(result)[-limit:]
        except AttributeError:
            contents = self._g._terminal_contents(term)  # VTE < 0.72: no warnings, unlike get_text_range
            if contents is not None:
                return contents.rstrip("\n")[-limit:]
            try:
                column, row = term.get_cursor_position()
                columns = max(80, int(term.get_column_count() or 80))
                rows = max(4, min(80, (limit // columns) + 2))
                start_row = max(0, int(row) - rows)
                end_col = max(columns, int(column) + 1)
                result = term.get_text_range(
                    start_row,
                    0,
                    int(row),
                    end_col,
                    self._g._select_all_terminal_text,
                    None,
                )
                return self._g._terminal_text_result(result)[-limit:]
            except Exception:
                return ""
        except Exception:
            return ""

    def _auth_failure_output(self, term: Vte.Terminal) -> str:
        tail = self._tab._terminal_tail(term)
        if self._g.auth_failure_output_detected(tail):
            return tail
        try:
            text = self._g.terminal_text(term)
        except Exception:
            return tail
        return text or tail

    def _handle_auth_failure_retry(self) -> bool:
        """The password was rejected: stop the child and ask again. Stored secrets are never touched."""

        if self._tab._auth_retry_pending:
            return True
        if self._tab._password_source not in self._tab._PASSWORD_SOURCES:
            return False
        self._tab._auth_retry_pending = True
        if self._tab._password_source == "session":
            self._tab._session_password = None  # it no longer works
        self._tab._terminate_current_child()
        self._tab._set_status("Authentication failed", False)
        self._tab._log(self._g._("Authentication failed for {alias}. Enter a new password.").format(alias=self._tab._host.alias), self._g.Level.ERROR)
        self._tab._schedule_retry_prompt()
        return True

    def _observe_terminal_input(self, term: Vte.Terminal, text: str) -> None:
        connection = getattr(self._tab, "_secondary_connection", None)
        if connection is not None and term is connection._terminal:
            connection._observe_terminal_input(term, text)
            return
        if not text:
            return
        password = self._tab._password_change_tracker.observe_input(
            self._tab._terminal_tail(term),
            text,
        )
        if password:
            self._tab._stage_detected_password_change(password, term)

    def _on_terminal_commit(self, term: Vte.Terminal, text: str, _length: int) -> None:
        if getattr(self._tab, "_macro_feeding", False):
            return  # a macro, not the user: never fed to the password-change heuristics
        if self._tab._last_key_input:
            last_term, last_text, last_time = self._tab._last_key_input
            if last_term is term and last_text == text and self._g.time.monotonic() - last_time < 0.25:
                return
        self._tab._observe_terminal_input(term, text)

    def _start_password_prompt_poll(self) -> None:
        self._tab._password_prompt_poll_deadline = self._g.time.monotonic() + 120.0
        if self._tab._password_prompt_poll_source_id:
            return
        self._tab._password_prompt_poll_source_id = self._g.GLib.timeout_add(
            250,
            self._tab._poll_password_change_output,
        )

    def _stop_password_prompt_poll(self) -> None:
        if self._tab._password_prompt_poll_source_id:
            self._g.GLib.source_remove(self._tab._password_prompt_poll_source_id)
            self._tab._password_prompt_poll_source_id = 0
        self._tab._password_prompt_poll_deadline = 0.0

    def _poll_password_change_output(self) -> bool:
        term = self._tab._password_change_terminal or self._tab._focused_terminal or self._tab._terminal
        connection = getattr(self._tab, "_secondary_connection", None)
        if connection is not None and term is connection._terminal:
            term = self._tab._terminal  # The secondary owner polls its own authentication output.
        tail = self._tab._terminal_tail(term)
        if not self._tab._authenticated and self._g.auth_failure_output_detected(tail):  # later text is the remote shell's
            if self._tab._handle_auth_failure_retry():
                self._tab._password_prompt_poll_source_id = 0
                return self._g.GLib.SOURCE_REMOVE

        password = self._tab._password_change_tracker.observe_output(tail)
        if password:
            self._tab._persist_detected_password_change(password)
            self._tab._password_prompt_poll_source_id = 0
            return self._g.GLib.SOURCE_REMOVE

        if (
            self._g.time.monotonic() >= self._tab._password_prompt_poll_deadline
            and not self._tab._password_change_tracker.watching_output
            and not self._tab._pending_detected_password_change
        ):
            self._tab._password_prompt_poll_source_id = 0
            return self._g.GLib.SOURCE_REMOVE
        return True

    def _disconnect_input_commit_handler(self, term: Vte.Terminal) -> None:
        handler_id = self._tab._input_commit_handlers.pop(term, None)
        # A destroyed terminal has dropped its handlers already; disconnecting again is a GLib warning.
        if handler_id is not None and self._g.GObject.signal_handler_is_connected(term, handler_id):
            term.disconnect(handler_id)

    def _stage_detected_password_change(self, password: str, term: Vte.Terminal) -> None:
        self._tab._pending_detected_password_change = password
        self._tab._password_change_terminal = term
        if self._tab._password_change_source_id:
            self._g.GLib.source_remove(self._tab._password_change_source_id)
        self._tab._password_change_source_id = self._g.GLib.timeout_add_seconds(
            3,
            self._tab._finalize_detected_password_change,
        )

    def _finalize_detected_password_change(self) -> bool:
        self._tab._password_change_source_id = 0
        term = self._tab._password_change_terminal or self._tab._terminal
        password = self._tab._password_change_tracker.observe_output(self._tab._terminal_tail(term))
        if password:
            self._tab._persist_detected_password_change(password)
            return self._g.GLib.SOURCE_REMOVE

        password = self._tab._password_change_tracker.pending_candidate
        if password:
            self._tab._persist_detected_password_change(password)
            return self._g.GLib.SOURCE_REMOVE

        self._tab._clear_detected_password_change()
        return self._g.GLib.SOURCE_REMOVE

    def _clear_detected_password_change(self) -> None:
        if self._tab._password_change_source_id:
            self._g.GLib.source_remove(self._tab._password_change_source_id)
            self._tab._password_change_source_id = 0
        self._tab._pending_detected_password_change = None
        self._tab._password_change_terminal = None

    def _save_password_secret(self, password: str) -> bool:
        if not self._tab._secure_store:
            return False
        key = self._tab._credential_components()
        if not key:
            return False
        host, port, username = key
        self._tab._secure_store.set(host, port, username, password)
        return True

    def _persist_detected_password_change(self, password: str) -> None:
        saved = False
        try:
            if self._tab._password_update_handler:
                saved = bool(self._tab._password_update_handler(self._tab._host, password))
            else:
                saved = self._tab._save_password_secret(password)
        except self._g.SecureStoreError as exc:
            self._g.LOGGER.warning("password change save failed: %s", exc)
            saved = False
        except Exception as exc:
            self._g.LOGGER.warning("password change save failed: %s", exc)
            saved = False

        self._tab._password_change_tracker.reset()
        self._tab._clear_detected_password_change()
        if saved:
            self._tab._log(self._g._("Saved updated password for {alias}.").format(alias=self._tab._host.alias), self._g.Level.SUCCESS)
        else:
            self._tab._log(self._g._("Could not save updated password for {alias}.").format(alias=self._tab._host.alias), self._g.Level.WARNING)

    def _begin_connect(self) -> None:
        """A user-initiated connect / reconnect: fresh attempt budget."""

        self._tab._flow.begin_connect()
        self._tab._close_password_dialog()  # a reconnect replaces an open retry prompt
        if self._tab._retry_timeout_id:
            self._g.GLib.source_remove(self._tab._retry_timeout_id)
            self._tab._retry_timeout_id = 0
        self._tab._spawn()

    def confirm_host_key(self, alias: str, key_type: str, fingerprint: str) -> bool:
        """The first-connection trust dialog; ``True`` = trust the key and connect."""

        from ophion.gtkui.dialogs.trust import trust_host_key

        return trust_host_key(self._tab._parent_window(), alias, key_type, fingerprint)

    def _preflight_then_start(self, argv: List[str], envv: List[str]) -> None:
        """sshpass cannot answer ssh's "Are you sure…" (it exits 6): check the key first, off the main thread."""

        self._tab._preflight_generation += 1
        generation = self._tab._preflight_generation
        self._tab._terminal.reset(True, True)
        self._tab._set_status("Connecting…", False)
        ssh_argv = self._tab._ssh_arguments()

        def work() -> None:
            try:
                result = self._g.host_key_preflight.check(ssh_argv)
            except Exception as exc:  # never block a connect on the check itself: ssh still verifies the key
                self._g.LOGGER.warning("host-key pre-flight failed: %s", type(exc).__name__)
                result = self._g.host_key_preflight.Preflight(self._g.host_key_preflight.SKIP)
            self._g.GLib.idle_add(self._tab._on_preflight, generation, result, argv, envv)

        self._g.threading.Thread(target=work, name="host-key-preflight", daemon=True).start()

    def _on_preflight(self, generation: int, result, argv: List[str], envv: List[str]) -> bool:
        if generation != self._tab._preflight_generation or self._tab._destroyed:
            return self._g.GLib.SOURCE_REMOVE  # reconnected or closed meanwhile
        alias = self._tab._host.alias
        if result.state == self._g.host_key_preflight.UNREADABLE:
            self._tab._log(self._g._("Could not read the server's key for {alias} ({error}); nothing was sent.").format(
                alias=alias, error=result.error), self._g.Level.ERROR)
            self._tab._set_status("Connection failed", False)
            self._tab.emit("session-closed", alias, False)
            return self._g.GLib.SOURCE_REMOVE
        if result.state == self._g.host_key_preflight.UNKNOWN:
            if not self._tab.confirm_host_key(alias, result.key_type, result.fingerprint):
                self._tab._log(self._g._("Connection to {alias} cancelled; its host key was not trusted.").format(alias=alias),
                          self._g.Level.INFO)
                self._tab._set_status("Connection cancelled", False)
                self._tab.emit("session-closed", alias, False)
                return self._g.GLib.SOURCE_REMOVE
            if generation != self._tab._preflight_generation or self._tab._destroyed:
                return self._g.GLib.SOURCE_REMOVE
            try:
                path = self._g.host_key_preflight.trust(result)
            except Exception as exc:  # the key file could not be written: do not connect as if it were
                self._tab._log(self._g._("Could not save the host key for {alias}: {error}").format(alias=alias, error=exc),
                          self._g.Level.ERROR)
                self._tab._set_status("Connection failed", False)
                self._tab.emit("session-closed", alias, False)
                return self._g.GLib.SOURCE_REMOVE
            self._tab._log(self._g._("Trusted the {type} host key of {alias} ({file}).").format(
                type=result.key_type, alias=alias, file=path), self._g.Level.SUCCESS)
        self._tab._start_child(argv, envv)
        return self._g.GLib.SOURCE_REMOVE

    def _resolve_password(self) -> PasswordResolution:
        if self._tab._password_provider is not None:
            try:
                return self._tab._password_provider()
            except TemporaryConnectionUnavailable:
                raise
            except Exception as exc:  # storage problems never block a connect
                self._g.LOGGER.warning("password resolution failed: %s", type(exc).__name__)
                return self._g.NO_PASSWORD
        credentials = self._tab._credential_components()
        if not self._tab._secure_store or not credentials:
            return self._g.NO_PASSWORD
        try:
            stored = self._tab._secure_store.get(*credentials)
        except self._g.SecureStoreError as exc:
            self._g.LOGGER.warning("stored password unavailable: %s", type(exc).__name__)
            return self._g.NO_PASSWORD
        return self._g.PasswordResolution(stored, "legacy", None) if stored else self._g.NO_PASSWORD

    def _reset_attempt_state(self) -> None:
        self._tab._stop_auth_sources(keep_retry=True)
        self._tab._passphrase_fill = self._g.PassphraseFill(self._g.host_option(self._tab._host, "identityfile") or "")
        if hasattr(self._tab, "_host_key_bar"):
            self._tab._hide_host_key_bar()
        self._tab._ever_connected = False
        self._tab._authenticated = False
        self._tab._auth_method = "none"
        self._tab._password_source = "none"
        self._tab._attempt_password = None
        self._tab._password_change_tracker.reset()
        self._tab._pending_detected_password_change = None
        self._tab._password_change_terminal = None
        self._tab._last_key_input = None
        self._tab._auth_retry_pending = False
        self._tab._child_pid = None
        self._tab._stop_password_prompt_poll()

    def _password_for_attempt(self, override_password: Optional[str], password_origin: str) -> Tuple[bool, Optional[str]]:
        """Decide which password (if any) sshpass should send. Returns ``(proceed, password)``.

        Order: an explicit override (the retry prompt) → a typed password that already
        worked in this tab → the resolution (credential → legacy). Nothing is saved.
        """

        if not _temporary_attempt_allowed(self):
            return False, None
        helper_available = self._g.shutil.which("sshpass") is not None
        alias = self._tab._host.alias
        if override_password is not None:
            if not helper_available:
                self._tab._log(self._g._("Cannot perform automatic password entry because sshpass is not installed."), self._g.Level.WARNING)
                self._tab._password_source = "manual"
                return False, None
            self._tab._password_source = password_origin
            return True, override_password
        if self._tab._session_password and helper_available:
            self._tab._password_source = "session"
            return True, self._tab._session_password
        resolution = _resolve_attempt_password(self)
        if resolution is None:
            return False, None
        self._tab._resolution = resolution
        self._tab._flow.stored = resolution.password  # a typed password equal to it is never offered again
        stored_password = resolution.password
        if stored_password:
            if helper_available:
                self._tab._password_source = resolution.source
                return True, stored_password
            self._tab._log(self._g._("Stored password available for {alias} but sshpass is missing. Falling back to manual entry.").format(alias=alias), self._g.Level.WARNING)
            self._tab._password_source = "manual"
            return True, None
        if not helper_available:
            self._tab._log(self._g._("Automatic password entry unavailable for {alias} (sshpass not installed).").format(alias=alias), self._g.Level.WARNING)
            self._tab._password_source = "manual"
            return True, None
        if not self._tab._flow.can_prompt():
            return False, None
        self._tab._ask_password()  # non-blocking: its answer spawns with password_origin="prompt"
        return False, None

    def _on_child_exited(self, _term: Vte.Terminal, status: int) -> None:
        exited_normally = bool(self._g.os.WIFEXITED(status))
        exit_code = self._g.os.WEXITSTATUS(status) if exited_normally else -1
        self._tab._child_pid = None
        self._tab._check_marker_now()  # a short session may end before the next poll
        self._tab._stop_auth_sources(keep_retry=True)
        if self._tab._auth_retry_pending:  # handled while the child was still running
            self._tab._set_status("Authentication failed", False)
            self._g.GLib.idle_add(self._tab.emit, "session-closed", self._tab._host.alias, False)
            return
        if not self._tab._authenticated and hasattr(self._tab, "_host_key_bar") and self._tab._check_host_key_changed(_term):
            self._tab._set_status("Host key changed", False)
            self._g.GLib.idle_add(self._tab.emit, "session-closed", self._tab._host.alias, exited_normally)
            return
        if not self._tab._authenticated:
            outcome = self._g.classify_exit(exit_code, self._tab._auth_failure_output(_term))
            if outcome is self._g.AuthOutcome.AUTH_FAILED and self._tab._handle_auth_failure_retry():
                return
            if outcome is self._g.AuthOutcome.HOSTKEY_UNKNOWN and hasattr(self._tab, "_host_key_bar"):
                self._tab._show_host_key_bar("untrusted", self._g.GLib.markup_escape_text(self._tab._failure_message(outcome)))
            message = self._tab._failure_message(outcome)
            if message:
                self._tab._log(message, self._g.Level.ERROR)
        self._tab._set_status("Disconnected", False)
        self._g.GLib.idle_add(self._tab.emit, "session-closed", self._tab._host.alias, exited_normally)

    def _failure_message(self, outcome: AuthOutcome) -> str:
        alias = self._tab._host.alias
        return {
            self._g.AuthOutcome.AUTH_FAILED: self._g._("Authentication failed for {alias}.").format(alias=alias),
            self._g.AuthOutcome.NO_PASSWORD_METHOD: self._g._(self._g.NO_PASSWORD_METHOD_MESSAGE) + f" ({alias}).",
            self._g.AuthOutcome.HOSTKEY: self._g._("Host key verification failed for {alias}; check the server's key.").format(alias=alias),
            self._g.AuthOutcome.HOSTKEY_UNKNOWN: self._g._("Host key for {alias} is not trusted yet. Click to review it.").format(
                alias=alias),
            self._g.AuthOutcome.NETWORK: self._g._("Could not reach {alias}.").format(alias=alias),
            self._g.AuthOutcome.OTP_REQUIRED: self._g._("{alias} asks for a one-time code; type it in the terminal.").format(alias=alias),
        }.get(outcome, "")

    def _on_auth_output(self, *_args) -> None:
        self._tab._output_events += 1

    def _watch_authentication(self) -> None:
        """Poll for the LocalCommand marker (≤ 250 ms), or apply the fallback heuristic."""

        self._tab._spawned_at = self._g.time.monotonic()
        self._tab._output_events = 0
        if self._tab._auth_watch_source_id:
            self._g.GLib.source_remove(self._tab._auth_watch_source_id)
        if self._tab._marker is not None:
            self._tab._auth_watch_source_id = self._g.GLib.timeout_add(250, self._tab._poll_marker)
        else:
            self._tab._auth_watch_source_id = self._g.GLib.timeout_add_seconds(self._g.HEURISTIC_DELAY_S, self._tab._poll_heuristic)

    def _check_marker_now(self) -> bool:
        marker = self._tab._marker
        if marker is None or self._tab._authenticated or not marker.exists():
            return False
        try:
            marker.unlink()
        except OSError:
            pass
        self._tab._marker = None
        self._tab._on_authenticated("sentinel")
        return True

    def _poll_marker(self) -> bool:
        if self._tab._check_marker_now() or self._tab._child_pid is None:
            self._tab._auth_watch_source_id = 0
            return self._g.GLib.SOURCE_REMOVE
        return self._g.GLib.SOURCE_CONTINUE

    def _poll_heuristic(self) -> bool:
        if self._tab._child_pid is None or self._tab._authenticated:
            self._tab._auth_watch_source_id = 0
            return self._g.GLib.SOURCE_REMOVE
        tail = self._tab._terminal_tail(self._tab._terminal)
        if self._g.probably_authenticated(tail, alive_s=self._g.time.monotonic() - self._tab._spawned_at,
                                  output_after_password=self._tab._output_events > 0):
            self._tab._auth_watch_source_id = 0
            self._tab._on_authenticated("heuristic")
            return self._g.GLib.SOURCE_REMOVE
        return self._g.GLib.SOURCE_CONTINUE  # check again (every HEURISTIC_DELAY_S) while the child runs

    def _on_authenticated(self, method: str) -> None:
        self._tab._authenticated = True
        if self._tab._host_key_prompt is not None:
            self._tab._hide_host_key_bar()
        self._tab._ever_connected = True
        self._tab._auth_method = method
        self._tab._attempts = 0
        self._g.LOGGER.info("%s authenticated (%s)", self._tab._host.alias, "verified" if method == "sentinel" else "probable")
        if self._tab._password_source in self._g.SOURCE_PROMPTED and self._tab._attempt_password:
            self._tab._session_password = self._tab._attempt_password  # this tab; written only if the user says Save
        self._tab._offer_save(method)

    def offer_save_password(self, password: str, *, verified: bool = True) -> None:
        """A backend that authenticated by itself (Paramiko) with a typed ``password``: maybe ask to save it."""

        self._tab._password_source = "retry"
        self._tab._attempt_password = password
        self._tab._session_password = password
        self._tab._flow.attempt("retry", password)
        self._tab._offer_save("sentinel" if verified else "heuristic")

    def _offer_save(self, method: str) -> None:
        """After a verified login with a typed password: "Save this password for ‘alias’?" (once per tab)."""

        service = self._tab._password_service
        if service is None:
            return
        try:
            context = service.password_save_context(self._tab._host)
        except Exception as exc:  # storage problems never break the session
            self._g.LOGGER.warning("password save context unavailable: %s", type(exc).__name__)
            context = self._g.SaveContext(can_save=False, reason=self._g._("Saved passwords are unavailable right now."))
        offer, notice = self._tab._flow.on_authenticated(method, context)
        if notice:
            self._tab._log(self._g._(notice), self._g.Level.INFO)
        if offer is not None and self._tab._attempt_password:
            self._tab._show_save_dialog(offer, self._tab._attempt_password)

    def _show_save_dialog(self, offer: SaveOffer, password: str) -> None:
        if self._tab._save_dialog is not None:
            self._tab._save_dialog.dismiss()
        self._tab._save_dialog = self._g.SavePasswordDialog(
            self._tab._parent_window(), offer, self._g.functools.partial(self._tab._on_save_decision, password=password))

    def _on_save_decision(self, decision: Decision, *, password: str) -> Optional[str]:
        """Apply the user's answer; an error message keeps the dialog open (Retry Save)."""

        self._tab._flow.decide(decision)
        if decision is not self._g.Decision.SAVE or self._tab._password_service is None:
            self._tab._save_dialog = None
            return None
        try:
            status, message = self._tab._password_service.save_host_password(self._tab._host, password)
        except Exception as exc:  # the session stays connected whatever happens here
            self._g.LOGGER.warning("saving the host password failed: %s", type(exc).__name__)
            status, message = "error", self._g._("Could not save the password. The session stays connected.")
        if status == "error":
            self._tab._log(message, self._g.Level.WARNING)
            return message
        self._tab._save_dialog = None
        self._tab._log(message, self._g.Level.SUCCESS if status == "saved" else self._g.Level.WARNING)
        return None

    def _stop_auth_sources(self, keep_retry: bool = False) -> None:
        """Remove every auth-related GLib source (also on destroy) and the marker file."""

        names = ["_auth_watch_source_id"] + ([] if keep_retry else ["_retry_timeout_id"])
        for name in names:
            source_id = getattr(self._tab, name, 0)
            if source_id:
                self._g.GLib.source_remove(source_id)
                setattr(self._tab, name, 0)
        marker = getattr(self._tab, "_marker", None)
        if marker is not None and not keep_retry:
            try:
                marker.unlink()
            except OSError:
                pass


def _temporary_attempt_allowed(auth: TabAuth) -> bool:
    """Do not send a cached password after a temporary saved reference changes."""

    tab = auth._tab
    provider = tab._password_provider
    if not isinstance(provider, TemporaryPasswordProvider):
        return True
    tab._session_password = None
    try:
        provider.validate()
    except TemporaryConnectionUnavailable:
        tab._set_status("Connection failed", False)
        tab._log(auth._g._("The selected credential changed or is unavailable. Open Quick Connect again."),
                 auth._g.Level.WARNING)
        return False
    return True


def _resolve_attempt_password(auth: TabAuth) -> Optional[PasswordResolution]:
    try:
        return auth._tab._resolve_password()
    except TemporaryConnectionUnavailable:
        auth._tab._set_status("Connection failed", False)
        auth._tab._log(auth._g._("The selected credential is locked or unavailable. Open Quick Connect again."),
                       auth._g.Level.WARNING)
        return None
