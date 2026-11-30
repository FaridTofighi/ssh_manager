"""The terminal notebook's pages (moved from ``TerminalNotebook``): opening, adding, closing, duplicating and
renaming tabs, the terminal actions and where the status bar is docked.

See the package docstring for how moved code reads its owner (``self._tab``) and ``gtk_terminal``'s names
(``self._g``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Optional, Protocol

from . import Component

if TYPE_CHECKING:  # annotations only (moved signatures are unchanged)
    from ophion.config import HostEntry
    from ophion.gtk_terminal import PasswordProvider  # defined there; for annotations only
    from ophion.gtk_terminal import PasswordService  # defined there; for annotations only
    from ophion.gtk_terminal import TerminalTab  # defined there; for annotations only
    from ophion.profiles import SessionProfile


class PagesHost(Protocol):
    """What ``NotebookPages`` uses of its owner (``TerminalNotebook``), read at call time."""

    _appearance: Any
    _default_font_scale: Any
    _log: Any
    _password_update_handler: Any
    _secure_store: Any
    add_page: Any


class NotebookPages(Component):
    """The pages part of ``TerminalNotebook``."""

    def new_terminal(self, host: HostEntry, *, autostart: bool = True, profile: Optional["SessionProfile"] = None,
                     password_provider: Optional[PasswordProvider] = None,
                     password_service: Optional[PasswordService] = None) -> TerminalTab:
        tab = self._g.TerminalTab(
            host,
            self._tab._log,
            self._tab._default_font_scale,
            password_store=self._tab._secure_store,
            password_update_handler=self._tab._password_update_handler,
            autostart=autostart,
            profile=profile,
            appearance=self._tab._appearance,
            password_provider=password_provider,
            password_service=password_service,
        )
        self._tab.add_page(tab)
        return tab
