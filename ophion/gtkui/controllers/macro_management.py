"""Macros tool coordination; the existing controller owns all domain operations."""
from __future__ import annotations

from typing import TYPE_CHECKING

from ..dialogs.shortcuts_page import accel_text
from ..i18n import _
from ..macro_list import MacroListRow
from ..sidebar_views import SidebarViewId
from ..terminal import input_targets
from ..views.macro_management import MacroManagementView

if TYPE_CHECKING:
    from .macro_controller import MacroController


def actions_available(owner: MacroController) -> tuple[bool, bool]:
    """Affordances only; recording and invocation revalidate their own context."""
    if getattr(owner.win, "closing", False):
        return False, False
    tab, term = owner._current_terminal()
    eligible = bool(tab is not None and term is not None and input_targets.allowed(tab)
                    and term in tab._terminals() and not owner._busy(tab))
    pending = owner.pending_recording is not None
    recording = owner.recording is not None
    return (eligible and owner.state == "ready" and not recording and not pending,
            eligible and owner.state != "disabled" and not recording and not pending)


class MacroManagement:
    """One retained view per window; no independent registry, recorder or executor."""

    def __init__(self, owner: MacroController, sidebar) -> None:
        self.owner = owner
        self.sidebar = sidebar
        self.view = MacroManagementView()
        self.active = True
        self.busy = False
        self.view.on_new = lambda: self._perform(owner.create_macro)
        self.view.on_edit = lambda mid: self._perform(lambda: owner.edit_macro(mid))
        self.view.on_delete = lambda mid: self._perform(lambda: owner.delete_macro(mid))
        self.view.on_duplicate = lambda mid: self._perform(lambda: owner.duplicate_macro(mid))
        self.view.on_run = lambda mid: self._perform(lambda: owner.run_macro(mid))
        self.view.on_record = lambda: self._perform(self._record)
        self.view.on_unlock = lambda: self._perform(lambda: owner._ensure_unlocked(self.catalog))
        self.view.on_confirm_changed = owner.set_confirm_multi_session
        sidebar.install_tool(SidebarViewId.MACROS, self.view)
        sidebar.on_tool_selected = self.select
        owner.management_open = self.open
        self.unsubscribe = owner.subscribe(self.changed)
        self.unsubscribe_policy = input_targets.subscribe(owner.win.terminal_tabs, self.context)
        self.view.connect("destroy", self.close)
        self.catalog()

    def _perform(self, operation) -> None:
        if not self.active or self.busy or getattr(self.owner.win, "closing", False):
            return
        self.busy = True
        try:
            operation()
        finally:
            self.busy = False
            if self.active:
                self.context()

    def _record(self) -> None:
        if self.owner.pending_recording is not None:
            self.owner.save_pending_recording()
        else:
            self.owner.toggle_recording()

    def open(self) -> None:
        if self.active:
            self.sidebar.on_reopen_content()
            self.select(SidebarViewId.MACROS)
            self.view.focus_search()

    def select(self, view_id: SidebarViewId) -> None:
        if self.active and view_id == SidebarViewId.MACROS:
            self.sidebar.show_tool(view_id)
            self.context()

    def changed(self, kind: str) -> None:
        if kind in ("catalog", "state"):
            self.catalog()
        else:
            self.context()

    def catalog(self) -> None:
        if not self.active:
            return
        owner = self.owner
        registry = getattr(owner.win, "shortcut_registry", None)
        macros = owner.store.list_sorted() if owner.state == "ready" else ()
        rows = [MacroListRow(m.id, m.name,
                            accel_text(registry.effective_accels("macro:" + m.id) if registry else m.shortcut),
                            len(m.steps)) for m in macros]
        self.view.set_items(rows)
        status = {"ready": "ready", "unlocking": "loading", "disabled": "error"}.get(owner.state, "locked")
        self.view.set_state(status, getattr(owner, "last_save_error", ""))
        self.view.set_confirm_multi_session(owner.settings.macros.confirm_multi_session)
        self.context()

    def context(self) -> None:
        if not self.active:
            return
        owner = self.owner
        can_run, can_record = actions_available(owner)
        recording, pending = owner.recording, owner.pending_recording
        text = ""
        if recording is not None:
            text = _("Recording in {session} · {status}").format(
                session=owner._label(recording.tab), status=owner._status_text())
        elif pending is not None:
            text = _("Unsaved recording — review it before quitting.")
        self.view.set_recording(recording is not None, text, can_record, pending=pending is not None)
        self.sidebar.rail.set_recording(recording is not None, text, pending=pending is not None)
        self.view.set_can_run(can_run)
        self.view.set_scope(_("Uses the active session and its current Broadcast policy.") if can_run
                            else _("Run requires an eligible session with no recording or macro in progress."))

    def close(self, *_args) -> None:
        if not self.active:
            return
        self.active = False
        self.unsubscribe()
        self.unsubscribe_policy()
        if self.owner.management_open == self.open:
            self.owner.management_open = None
        self.sidebar.on_tool_selected = lambda _view: None


def bind(owner: MacroController, sidebar) -> None:
    if getattr(getattr(owner, "management", None), "active", False):
        return
    owner.management = MacroManagement(owner, sidebar)


def context_changed(owner: MacroController) -> None:
    management = getattr(owner, "management", None)
    if management is not None:
        management.context()


def catalog_changed(owner: MacroController) -> None:
    management = getattr(owner, "management", None)
    if management is not None:
        management.catalog()
