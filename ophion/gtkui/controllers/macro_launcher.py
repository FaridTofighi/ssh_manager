"""Session-owned Macro launcher lifetime; the existing Macro engine executes IDs."""

from __future__ import annotations

from typing import TYPE_CHECKING

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")
from gi.repository import GObject, Vte  # noqa: E402

from ..dialogs.shortcuts_page import accel_text  # noqa: E402
from ..i18n import _  # noqa: E402
from ..terminal import input_targets  # noqa: E402
from ..theme.tokens import Level  # noqa: E402
from ..widgets.macro_launcher import MacroLauncher, MacroLauncherRow  # noqa: E402
from .macro_invocation import capture  # noqa: E402

if TYPE_CHECKING:
    from .macro_controller import MacroController
    from .macro_invocation import InvocationContext


def _rows(owner: MacroController) -> list[MacroLauncherRow]:
    return [MacroLauncherRow(macro.id, macro.name, accel_text(macro.shortcut))
            for macro in owner.store.list_sorted()]


class _OpenLauncher:
    """One open popover, one original session context, no timers or global state."""

    def __init__(self, owner: MacroController, context: InvocationContext) -> None:
        self.owner = owner
        self.context = context
        self.invalid = False
        self.invoked = False
        self.active = True
        self.connections: list[tuple[GObject.Object, int]] = []
        self.widget = MacroLauncher(context.term, _rows(owner), context.scope, self.activate, self.closed)
        self.unsubscribe = input_targets.subscribe(owner.win.terminal_tabs, self.policy_changed)
        for obj, signal, callback in (
            (context.tab, "destroy", self.target_gone),
            (context.term, "destroy", self.target_gone),
            (context.tab, "status-changed", self.policy_changed),
            (owner.win, "destroy", self.target_gone),
            (owner.win, "set-focus", self.focus_changed),
        ):
            self.connections.append((obj, obj.connect(signal, callback)))

    def show(self) -> None:
        self.widget.popup()

    def policy_changed(self, *_args) -> None:
        if self.active and not self.context.valid():
            self.dismiss(restore=False)
            if not getattr(self.owner.win, "closing", False):
                self.owner.notify(_("The session scope changed. Open Run macro again."), Level.INFO)

    def target_gone(self, *_args) -> None:
        self.dismiss(restore=False)

    def focus_changed(self, _window, focus) -> None:
        if not self.active or focus is None or focus is self.context.term:
            return
        if focus is self.widget or focus.is_ancestor(self.widget):
            return
        self.dismiss(restore=False)

    def refresh(self) -> None:
        if not self.active:
            return
        if self.owner.state != "ready" or not self.context.valid():
            self.dismiss(restore=False)
            return
        # Only the macro catalog is refreshed. A changed session policy cannot
        # be recaptured and silently broaden the scope of an existing launcher.
        context = capture(self.owner, tab=self.context.tab, term=self.context.term)
        if context is None:
            self.dismiss(restore=False)
            return
        self.context = context
        self.widget.set_items(_rows(self.owner))
        self.widget.set_scope(context.scope)

    def activate(self, macro_id: str) -> None:
        if self.invalid or self.invoked:
            return
        self.invoked = True
        # The widget already closed and released its grab. Confirmation belongs
        # to the shared engine, which validates again after its nested GTK loop.
        self.context.execute(macro_id)

    def dismiss(self, *, restore: bool = True) -> None:
        if not self.active:
            return
        self.invalid = True
        self.restore_focus = restore
        self.widget.close()

    def closed(self) -> None:
        if not self.active:
            return
        self.active = False
        self.unsubscribe()
        for obj, handler in self.connections:
            if obj.handler_is_connected(handler):
                obj.disconnect(handler)
        self.connections.clear()
        if getattr(self.owner, "_quick_launcher", None) is self:
            self.owner._quick_launcher = None
        focus = self.owner.win.get_focus()
        inside = focus is None or focus is self.context.term or focus is self.widget or focus.is_ancestor(self.widget)
        restore = (getattr(self, "restore_focus", True) and inside
                   and self.context.valid() and self.context.term.get_mapped())
        self.widget.destroy()
        if restore:
            self.context.term.grab_focus()


def open_launcher(owner: MacroController, *, from_shortcut: bool = False) -> None:
    """Open from the configured action or existing session menu, never inject input."""
    current = getattr(owner, "_quick_launcher", None)
    if current is not None and current.active:
        current.widget.list.entry.grab_focus()
        return
    focus = owner.win.get_focus()
    if from_shortcut and not isinstance(focus, Vte.Terminal):
        return
    if owner.state != "ready":
        owner._ensure_unlocked(lambda: None)
        return
    if owner.recording is not None:
        owner.notify(_("Stop the recording before running a macro."), Level.WARNING)
        return
    tab, term = owner._current_terminal()
    if tab is not None and owner._busy(tab):
        owner.notify(_("A macro is already running in this session."), Level.WARNING)
        return
    if isinstance(focus, Vte.Terminal) and tab is not None and focus in tab._terminals():
        term = focus
    context = capture(owner, tab=tab, term=term)
    if context is None:
        owner.notify(_("Open a connected session first."), Level.WARNING)
        return
    launcher = _OpenLauncher(owner, context)
    owner._quick_launcher = launcher
    launcher.show()


def refresh(owner: MacroController) -> None:
    launcher = getattr(owner, "_quick_launcher", None)
    if launcher is not None:
        launcher.refresh()


def close(owner: MacroController) -> None:
    launcher = getattr(owner, "_quick_launcher", None)
    if launcher is not None:
        launcher.dismiss(restore=False)
