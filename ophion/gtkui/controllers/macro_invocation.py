"""Captured macro intent; all invocation paths use the controller's existing players."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from ..i18n import _, ngettext
from ..terminal.input_targets import allowed, isolated
from ..theme.tokens import Level

if TYPE_CHECKING:
    from gi.repository import Vte
    from ...macros import Macro, MacroStore
    from ..gtk_terminal import TerminalNotebook, TerminalTab
    from .macro_controller import MacroController


@dataclass(frozen=True, repr=False)
class InvocationContext:
    _owner: MacroController
    _notebook: TerminalNotebook
    _store: MacroStore
    tab: TerminalTab
    term: Vte.Terminal
    targets: tuple[tuple[TerminalTab, Vte.Terminal], ...]
    _revision: int
    _lifetimes: tuple[int, ...]
    _busy: tuple[bool, ...]
    _versions: dict[str, tuple[Macro, float]] = field(repr=False)
    _require_current: bool = True

    @property
    def scope(self) -> str:
        count = sum(not busy for busy in self._busy)
        if isolated(self._notebook) is self.tab and self._notebook.broadcast_active:
            text = _("Single session · Broadcast paused")
        elif len(self.targets) > 1:
            text = ngettext("Broadcast · {n} session ready", "Broadcast · {n} sessions ready", count).format(n=count)
        else:
            text = _("Current session")
        busy = sum(self._busy)
        return text + (_(" · {n} busy").format(n=busy) if busy else "")

    def valid(self) -> bool:
        owner, notebook = self._owner, self._notebook
        if (owner.win.terminal_tabs is not notebook or owner.store is not self._store
                or owner.state != "ready" or owner.recording is not None
                or getattr(owner.win, "closing", False) or getattr(notebook, "_destroyed", False)
                or getattr(notebook, "_input_revision", 0) != self._revision):
            return False
        if self._require_current and notebook.current_tab() is not self.tab:
            return False
        if tuple(notebook.macro_targets(self.tab)) != tuple(tab for tab, _term in self.targets):
            return False
        for (tab, term), lifetime, busy in zip(self.targets, self._lifetimes, self._busy):
            if (not allowed(tab) or not tab.is_session_active() or term not in tab._terminals()
                    or getattr(tab, "_input_revision", 0) != lifetime or owner._busy(tab) != busy
                    or (tab is not self.tab and tab.active_terminal is not term)
                    or (self._require_current and tab is self.tab and tab.active_terminal is not term)):
                return False
        return True

    def execute(self, macro_id: str) -> bool:
        owner = self._owner
        if not self.valid():
            owner.notify(_("The session targets changed. Open Run macro again."), Level.WARNING)
            return False
        version = self._versions.get(macro_id)
        macro = self._store.get(macro_id)
        if version is None or macro is not version[0] or macro.modified != version[1]:
            owner.notify(_("The macro changed or was removed. Open Run macro again."), Level.WARNING)
            return False
        # Only the selected macro is copied, once invocation is requested. No
        # bodies, parameters or secret steps are inspected for launcher display.
        snapshot = macro.copy()
        runnable = tuple(pair for pair, busy in zip(self.targets, self._busy) if not busy)
        unreachable = tuple(self._notebook.macro_unreachable(self.tab))
        if not owner._confirm_run(snapshot, [tab for tab, _term in runnable]):
            return False
        if (not self.valid() or self._store.get(macro_id) is not macro
                or macro.modified != version[1] or macro.to_dict() != snapshot.to_dict()):
            owner.notify(_("The macro or session targets changed while confirming. Nothing was run."), Level.WARNING)
            return False
        return owner._run_prepared(snapshot, self.tab, self.targets, runnable,
                                   [tab for (tab, _term), busy in zip(self.targets, self._busy) if busy], unreachable)


def _capture(owner: MacroController, tab, term, *, require_current: bool) -> InvocationContext | None:
    if tab is None:
        tab, term = owner._current_terminal()
    if (tab is None or term is None or owner.state != "ready" or owner.recording is not None
            or not allowed(tab) or not tab.is_session_active() or owner._busy(tab)):
        return None
    notebook = owner.win.terminal_tabs
    targets = tuple((target, term if target is tab else target.active_terminal)
                    for target in notebook.macro_targets(tab))
    if not targets or targets[0][0] is not tab or any(terminal is None for _, terminal in targets):
        return None
    context = InvocationContext(owner, notebook, owner.store, tab, term, targets,
                                getattr(notebook, "_input_revision", 0),
                                tuple(getattr(target, "_input_revision", 0) for target, _term in targets),
                                tuple(owner._busy(target) for target, _term in targets),
                                {macro.id: (macro, macro.modified) for macro in owner.store.list_sorted()},
                                require_current)
    return context if context.valid() else None


def capture(owner: MacroController, *, tab=None, term=None) -> InvocationContext | None:
    """Capture launcher intent before focus moves to its search entry."""
    return _capture(owner, tab, term, require_current=True)


def invoke(owner: MacroController, macro_id: str, *, tab=None, term=None) -> bool:
    """Immediate menu/shortcut path, preserving the public controller signature."""
    if owner.state != "ready":
        owner._ensure_unlocked(lambda: None)
        return False
    if owner.store.get(macro_id) is None:
        return False
    if owner.recording is not None:
        owner.notify(_("Stop the recording before running a macro."), Level.WARNING)
        return False
    if tab is None:
        tab, term = owner._current_terminal()
    if tab is not None and owner._busy(tab):
        owner.notify(_("A macro is already running in this session."), Level.WARNING)
        return False
    context = _capture(owner, tab, term, require_current=False)
    if context is None:
        owner.notify(_("Open a connected session first."), Level.WARNING)
        return False
    return context.execute(macro_id)
