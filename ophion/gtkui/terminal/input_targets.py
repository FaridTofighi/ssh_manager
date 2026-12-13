"""Effective terminal input targets, including temporary tile isolation.

All state belongs to the existing notebook. Clipboard requests freeze targets and a
policy revision before GTK retrieves text; delivery can narrow, never broaden them.
"""
from __future__ import annotations

import weakref
import logging
from types import ModuleType
from typing import TYPE_CHECKING, Callable

from . import connection_input

if TYPE_CHECKING:
    from gi.repository import Vte
    from ophion.gtkui.gtk_terminal import TerminalNotebook, TerminalTab
    from ophion.gtkui.session_page import SessionPage


def owner(tab: SessionPage) -> TerminalNotebook | None:
    ref = getattr(tab, "_input_owner", None)
    return ref() if ref is not None else None


def bind(notebook: TerminalNotebook, tab: SessionPage) -> None:
    tab._input_owner = weakref.ref(notebook)
    tab.set_input_observer(notebook._on_tab_input)


def invalidate(notebook: TerminalNotebook | TerminalTab) -> None:
    notebook._input_revision = getattr(notebook, "_input_revision", 0) + 1
    for callback in tuple(getattr(notebook, "_input_policy_listeners", ())):
        try:
            callback()
        except Exception:
            logging.getLogger(__name__).exception("Terminal input policy observer failed")


def subscribe(notebook: TerminalNotebook, callback: Callable[[], None]) -> Callable[[], None]:
    """Observe invalidation while a transient input UI is open; caller owns cleanup."""
    listeners = getattr(notebook, "_input_policy_listeners", None)
    if listeners is None:
        listeners = notebook._input_policy_listeners = []
    def listener() -> None:
        callback()

    listeners.append(listener)

    def unsubscribe() -> None:
        if listener in listeners:
            listeners.remove(listener)

    return unsubscribe


def isolated(notebook: TerminalNotebook) -> SessionPage | None:
    return getattr(notebook, "_zoomed_tile", None) if getattr(notebook, "_tile_mode", False) else None


def allowed(tab: TerminalTab) -> bool:
    notebook = owner(tab)
    if notebook is None:
        return bool(getattr(tab, "_session_active", False)) and not getattr(tab, "_destroyed", False)
    return (tab in notebook._tabs and notebook._tab_status.get(tab, False) and tab._session_active
            and not getattr(tab, "_destroyed", False)
            and (isolated(notebook) is None or isolated(notebook) is tab))


def effective(notebook: TerminalNotebook, source: TerminalTab, module: ModuleType) -> list[TerminalTab]:
    if (source not in notebook._tabs or not getattr(source, "is_terminal", False)
            or not notebook._tab_status.get(source, False)):
        return []
    zoomed = isolated(notebook)
    if zoomed is not None:
        return [source] if source is zoomed else []
    if not notebook._broadcast_mode:
        return [source]
    others = module.broadcast_target_tabs(notebook._terminal_tabs(), source,
                                         notebook._broadcast_included, notebook._tab_status)
    return [source] + notebook._in_tab_order(others, source)


def request_paste(tab: TerminalTab, term: Vte.Terminal | None, selection, module: ModuleType) -> None:
    if connection_input.paste(tab, term, selection, module):
        return
    notebook = owner(tab)
    if term is None or not allowed(tab):
        return
    targets = tuple((target, term if target is tab else target.active_terminal)
                    for target in (notebook.macro_targets(tab) if notebook is not None else [tab]))
    state = notebook if notebook is not None else tab
    revision = getattr(state, "_input_revision", 0)

    def received(_clipboard, text, _data):
        if not text or revision != getattr(state, "_input_revision", 0) or not allowed(tab):
            return
        current = notebook.macro_targets(tab) if notebook is not None else [tab]
        for target, terminal in targets:
            if (target in current and allowed(target) and terminal in target._terminals()
                    and terminal is not None and connection_input.ready(target, terminal)):
                # VTE performs bracketed paste and control-character filtering independently
                # for each child. Do not replay the source's already-encoded commit bytes.
                terminal.paste_text(text)

    module.Gtk.Clipboard.get(selection).request_text(received, None)


def connect_actions(tab: TerminalTab, term: Vte.Terminal, module: ModuleType) -> None:
    def paste(terminal, signal, selection):
        module.GObject.signal_stop_emission_by_name(terminal, signal)
        request_paste(tab, terminal, selection, module)

    term.connect("paste-clipboard", paste, "paste-clipboard", module.Gdk.SELECTION_CLIPBOARD)
    if not getattr(tab, "_input_status_hook", False):
        tab._input_status_hook = True
        tab.connect("status-changed", lambda *_args: invalidate(tab))


def interrupt(tab: TerminalTab) -> None:
    if connection_input.control(tab, tab.active_terminal, b"\x03"):
        return
    notebook = owner(tab)
    targets = notebook.macro_targets(tab) if notebook is not None else [tab]
    for target in targets:
        terminal = target.active_terminal
        if terminal is not None and allowed(target) and connection_input.ready(target, terminal):
            terminal.feed_child(b"\x03")


def key_disposition(tab: TerminalTab, modifiers: int, module: ModuleType) -> bool | None:
    if not allowed(tab):
        return True
    if modifiers & module.Gdk.ModifierType.CONTROL_MASK and modifiers & module.Gdk.ModifierType.SHIFT_MASK:
        return False
    return None


def restore_zoom(notebook: TerminalNotebook) -> None:
    zoomed = isolated(notebook)
    for tab, frame in notebook._tile_wrappers.items():
        frame.set_visible(zoomed is None or tab is zoomed)
        frame.set_zoomed(zoomed is not None)


def sync_frames(notebook: TerminalNotebook) -> None:
    current = notebook._current_tab()
    for tab, frame in notebook._tile_wrappers.items():
        frame.set_focused(tab is current, dim_others=len(notebook._tile_wrappers) > 1)
        broadcasting = notebook._broadcast_mode and isolated(notebook) is None
        frame.set_broadcast(broadcasting and notebook._broadcast_included.get(tab, True))
        ctx = frame.style()
        (ctx.add_class if broadcasting else ctx.remove_class)("broadcasting")


def control(notebook: TerminalNotebook, terminal: Vte.Terminal, data: bytes) -> None:
    """A terminal control sequence consumed by a window accelerator, never the app action."""
    source = next((tab for tab in notebook._terminal_tabs() if terminal in tab._terminals()), None)
    if source is None:
        return
    if connection_input.control(source, terminal, data):
        return
    for target in notebook.macro_targets(source):
        destination = terminal if target is source else target.active_terminal
        if destination is not None and allowed(target) and connection_input.ready(target, destination):
            destination.feed_child(data)
