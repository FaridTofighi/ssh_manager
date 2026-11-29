"""Authentication of a terminal tab (moved from ``TerminalTab``): connecting, the password
flow (``PasswordFlow`` / ``auth_flow``), detecting a changed password, and offering to save a password.

The order of dialogs and log lines is unchanged (the auth goldens record it), and dialog classes are read from
``gtk_terminal`` at call time (``self._g``), where the tests patch them.

See the package docstring for how moved code reads its owner (``self._tab``) and ``gtk_terminal``'s names
(``self._g``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Optional, Protocol, Tuple

from . import Component

if TYPE_CHECKING:  # annotations only (moved signatures are unchanged)
    from gi.repository import Gtk  # type: ignore
    from gi.repository import Vte  # type: ignore


class AuthHost(Protocol):
    """What ``TabAuth`` uses of its owner (``TerminalTab``), read at call time."""

    _PASSWORD_SOURCES: Any
    _ask_password: Any
    _attempts: Any
    _auth_retry_pending: Any
    _close_password_dialog: Any
    _destroyed: Any
    _flow: Any
    _host: Any
    _log: Any
    _on_password_answer: Any
    _parent_window: Any
    _password_dialog: Any
    _password_service: Any
    _password_source: Any
    _prompt_retry_after_failure: Any
    _rejected_phrase: Any
    _resolution: Any
    _retry_timeout_id: Any
    _save_dialog: Any
    _schedule_retry_prompt: Any
    _session_password: Any
    _set_status: Any
    _spawn: Any
    _stop_auth_sources: Any
    _terminal_tail: Any
    _terminate_current_child: Any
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
