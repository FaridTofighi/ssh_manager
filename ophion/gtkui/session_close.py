"""Short-lived close intent shared by notebook and application shutdown.

Dialogs run a nested GTK loop. A successful response is not permission to close
sessions which changed while that loop was running. No resource is stopped here.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Iterable

from .dialogs.confirm import confirm
from .i18n import _, ngettext
from .theme.tokens import ConnectionStatus, Level

if TYPE_CHECKING:
    from .session_page import SessionPage


def active_terminal(page: SessionPage) -> bool:
    """Include connection attempts and a surviving split child, not just a green tab."""
    return bool(page.is_terminal and not getattr(page, "_destroyed", False) and (
        page.is_session_active() or page.status is ConnectionStatus.CONNECTING
        or getattr(page, "_child_pid", None) or getattr(page, "_secondary_pid", None)
        or getattr(page, "_secondary_active", False)
        or getattr(page, "_bridge", None)))


def pending_connection(page: SessionPage) -> bool:
    """Nonterminal connection attempts also need consent before cancellation."""
    return (not page.is_terminal and not getattr(page, "_destroyed", False)
            and page.status is ConnectionStatus.CONNECTING)


def _state(page: SessionPage) -> tuple:
    queue = getattr(page, "queue", None)
    jobs = tuple(queue.running()) if queue is not None else ()
    return (page.status, getattr(page, "_destroyed", False),
            getattr(page, "_input_revision", 0), active_terminal(page),
            getattr(page, "_child_pid", None), getattr(page, "_secondary_pid", None),
            getattr(page, "_secondary_active", False),
            id(getattr(page, "_bridge", None)), id(getattr(page, "process", None)),
            id(getattr(page, "_secondary_terminal", None)),
            id(getattr(page, "_primary_spawn_token", None)), id(getattr(page, "_secondary_spawn_token", None)),
            tuple((id(job), id(getattr(job, "cancel", None))) for job in jobs),
            getattr(page, "rdp_connected", lambda: False)(),
            getattr(page, "foreground_job_running", lambda: False)(),
            getattr(page, "running_transfers", lambda: 0)())


class CloseSnapshot:
    """Observe lifecycle changes until all confirmations have completed."""

    def __init__(self, pages: Iterable[SessionPage]) -> None:
        self.pages = tuple(pages)
        self.states = tuple(_state(page) for page in self.pages)
        # Retain resource identity through the modal loop; Python IDs may otherwise
        # be recycled after a replaced bridge/process/transfer is released.
        self._resources: list[object] = []
        for page in self.pages:
            self._resources.extend(getattr(page, name, None) for name in
                                   ("_bridge", "process", "_secondary_terminal",
                                    "_primary_spawn_token", "_secondary_spawn_token"))
            queue = getattr(page, "queue", None)
            jobs = tuple(queue.running()) if queue is not None else ()
            self._resources.extend(jobs)
            self._resources.extend(getattr(job, "cancel", None) for job in jobs)
        self.changed = False
        self._changed_pages: set[int] = set()
        self._handlers: list[tuple[SessionPage, int]] = []

    def __enter__(self) -> CloseSnapshot:
        for page in self.pages:
            for signal in ("status-changed", "session-closed", "destroy"):
                self._handlers.append((page, page.connect(signal, self._changed)))
        return self

    def _changed(self, page, *_args) -> None:
        self.changed = True
        self._changed_pages.add(id(page))

    def valid_page(self, page: SessionPage) -> bool:
        """A previous close's callbacks must not authorize a replacement session."""
        return (id(page) not in self._changed_pages and not getattr(page, "_destroyed", False)
                and any(original is page and _state(page) == state
                        for original, state in zip(self.pages, self.states)))

    def valid(self, pages: Iterable[SessionPage]) -> bool:
        current = tuple(pages)
        return (not self.changed and len(current) == len(self.pages)
                and all(a is b for a, b in zip(current, self.pages))
                and tuple(_state(page) for page in current) == self.states)

    def __exit__(self, *_args) -> None:
        for page, handler in self._handlers:
            if page.handler_is_connected(handler):
                page.handler_disconnect(handler)
        self._handlers.clear()
        self._resources.clear()


def confirm_terminals(parent, pages: Iterable[SessionPage]) -> bool:
    """One additional warning for live terminals without a specialized job warning."""
    count = sum((active_terminal(page) or pending_connection(page))
                and not getattr(page, "foreground_job_running", lambda: False)()
                for page in pages)
    if not count:
        return True
    return confirm(
        parent, _("Close active sessions?"),
        ngettext("An active terminal session or connection attempt will be closed. Running commands may be interrupted.",
                 "{n} active terminal sessions or connection attempts will be closed. Running commands may be interrupted.",
                 count).format(n=count),
        confirm_label=_("_Close Sessions"), destructive=True,
    )


def close_split(tab) -> None:
    """User close only: automatic ended-pane cleanup bypasses this preflight."""
    from .terminal.input_targets import owner
    notebook = owner(tab)
    guard = notebook if notebook is not None else tab
    if getattr(guard, "_session_close_pending", False) or getattr(tab, "_destroyed", False):
        return
    term = tab._secondary_terminal
    if term is None:
        return
    guard._session_close_pending = True
    pages = notebook.tabs if notebook is not None else lambda: [tab]
    try:
        with CloseSnapshot(pages()) as snapshot:
            running = getattr(tab, "_secondary_active", False) or getattr(tab, "_secondary_pid", None)
            if running and not confirm(tab.get_toplevel(), _("Close the split session?"),
                                       _("The secondary session will close. Running commands may be interrupted."),
                                       confirm_label=_("_Close Session"), destructive=True):
                return
            if snapshot.valid(pages()) and tab._secondary_terminal is term:
                tab._close_duplicate_pane()
            else:
                tab._log(_("Sessions changed while confirming. The split session was kept open; try again."),
                         Level.WARNING)
    finally:
        guard._session_close_pending = False
