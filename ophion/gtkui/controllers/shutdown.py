"""Non-mutating quit preflight; existing destroy handlers own resource teardown."""
from __future__ import annotations

from typing import TYPE_CHECKING, Callable

from ..i18n import _, ngettext
from ..session_close import CloseSnapshot, active_terminal, pending_connection
from .base import ControllerBase

if TYPE_CHECKING:
    from ..gtk_app import SSHManagerWindow


def _tunnel_state(status) -> tuple:
    return status.state, status.started_at, status.attempt


def _resources(win, retained: list[object]) -> tuple:
    tunnels = getattr(win, "tunnels", None)
    manager = getattr(tunnels, "manager", None)
    retained.extend((tunnels, manager))
    statuses = manager.statuses() if manager is not None else {}
    forwards = tuple(sorted((key, _tunnel_state(value)) for key, value in statuses.items() if value.running))
    transfers = []
    for page in win.terminal_tabs.tabs():
        queue = getattr(page, "queue", None)
        jobs = tuple(queue.running()) if queue is not None else ()
        retained.extend((page, queue, *jobs))
        retained.extend(getattr(job, "cancel", None) for job in jobs)
        transfers.append((id(page), id(queue), tuple((id(job), id(getattr(job, "cancel", None)),
                                                    getattr(job, "started", None)) for job in jobs),
                          getattr(page, "running_transfers", lambda: 0)()))
    return id(tunnels), id(manager), forwards, tuple(transfers)


def _questions(pages, tunnels):
    pending_desktops = sum(getattr(tab, "kind", "") == "rdp" and pending_connection(tab)
                           for tab in pages)
    desktops = sum(bool(getattr(tab, "rdp_connected", lambda: False)())
                   or (getattr(tab, "kind", "") == "rdp" and pending_connection(tab))
                   for tab in pages)
    busy = sum(bool(getattr(tab, "foreground_job_running", lambda: False)()) for tab in pages)
    forwards = tunnels.running_count() if tunnels is not None else 0
    transfers = sum(getattr(tab, "running_transfers", lambda: 0)() for tab in pages)
    terminals = sum(active_terminal(tab) and not getattr(tab, "foreground_job_running", lambda: False)()
                    for tab in pages)
    pending = sum(pending_connection(tab) and getattr(tab, "kind", "") != "rdp" for tab in pages)
    return (
        (desktops, _("Disconnect the remote desktops?"),
         (_("{n} remote desktop sessions are open or connecting. Close them and quit?") if pending_desktops
          else _("{n} remote desktop sessions are open. Disconnect them and quit?")).format(n=desktops),
         _("Disconnect and _Quit")),
        (busy, _("Quit while programs are running?"),
         ngettext("A process is still running in a local terminal. Quit anyway?",
                  "Processes are still running in {n} local terminals. Quit anyway?", busy).format(n=busy),
         _("_Quit")),
        (forwards, ngettext("{n} tunnel is running. Stop it and quit?", "{n} tunnels are running. Stop them and quit?",
                            forwards).format(n=forwards),
         _("Programs using the forwarded ports lose their connections."), _("Stop and _Quit")),
        (transfers, _("Cancel the transfers?"),
         _("{n} transfers are in progress. Cancel them and quit?").format(n=transfers),
         _("Cancel Transfers and _Quit")),
        (terminals, _("Close the terminal sessions?"),
         ngettext("A terminal session is connected, connecting, or still running. Close it and quit?",
                  "{n} terminal sessions are connected, connecting, or still running. Close them and quit?",
                  terminals).format(n=terminals), _("Close Sessions and _Quit")),
        (pending, _("Cancel the pending connections?"),
         ngettext("A session connection is still being established. Cancel it and quit?",
                  "{n} session connections are still being established. Cancel them and quit?", pending).format(n=pending),
         _("Cancel Connections and _Quit")),
    )


def request_close(win: SSHManagerWindow, ask: Callable[..., bool]) -> bool:
    """GTK delete-event result: True retains the window; False permits destruction."""
    notebook = win.terminal_tabs
    ports = ControllerBase(win)
    if getattr(notebook, "_session_close_pending", False):
        return True
    if win.closing:
        return False
    notebook._session_close_pending = True
    retained: list[object] = []
    tunnels = getattr(win, "tunnels", None)
    manager = getattr(tunnels, "manager", None)
    changed = False
    active = True
    initial_statuses = {}

    def tunnel_changed(host, forward, status):
        nonlocal changed
        previous = initial_statuses.get((host, forward))
        if active and ((previous is not None and previous.running) or status.running):
            if previous is None or _tunnel_state(previous) != _tunnel_state(status):
                changed = True

    try:
        if manager is not None:
            initial_statuses = manager.statuses()
            manager.on_status.append(tunnel_changed)
        pages = tuple(notebook.tabs())
        with CloseSnapshot(pages) as snapshot:
            resources = _resources(win, retained)

            def valid():
                if win.closing:
                    return False
                if changed or not snapshot.valid(notebook.tabs()) or _resources(win, []) != resources:
                    ports.notify_warning(_("Sessions or background work changed while confirming. Review them and quit again."))
                    return False
                return True

            for count, title, detail, label in _questions(pages, tunnels):
                if count:
                    if not ask(title, detail=detail, confirm_label=label):
                        return True
                    if not valid():
                        return True
            if not valid():
                return True
            macros = getattr(win, "macros", None)
            if macros is not None and not macros.prepare_shutdown():
                return True
            if not valid():
                return True
            ports.save_ui_state()
            if not valid():
                return True
            if macros is not None and (macros.recording is not None or macros.pending_recording is not None
                                       or macros.last_save_error):
                ports.notify_warning(_("Macro work changed while quitting. Review it and quit again."))
                return True
            win.closing = True
            return False
    finally:
        active = False
        if manager is not None and tunnel_changed in manager.on_status:
            manager.on_status.remove(tunnel_changed)
        notebook._session_close_pending = False
