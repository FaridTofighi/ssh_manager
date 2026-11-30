"""``ControllerBase``: a controller's access to the main window, forwarded **at call time** (phase 4).

Each helper looks the window's attribute up when it is called (``self.notify(…)`` runs ``self.win._notify(…)``
as it is at that moment), so a test that patches ``win._notify`` intercepts every call, exactly as before the
controllers used the helpers. Nothing is cached and nothing on the window is renamed. Controllers keep their own
``__init__`` (which sets ``self.win``); ``ControllerBase(win)`` is for new code.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # pragma: no cover
    from .ports import AppContext


class ControllerBase:
    """Forwarders to ``self.win`` (an :class:`~ophion.gtkui.controllers.ports.AppContext`)."""

    win: "AppContext"

    def __init__(self, win: "AppContext") -> None:
        self.win = win

    # notifications and the event log
    def notify(self, *args: Any, **kwargs: Any) -> Any:
        return self.win._notify(*args, **kwargs)

    def notify_error(self, *args: Any, **kwargs: Any) -> Any:
        return self.win._notify_error(*args, **kwargs)

    def notify_info(self, *args: Any, **kwargs: Any) -> Any:
        return self.win._notify_info(*args, **kwargs)

    def notify_warning(self, *args: Any, **kwargs: Any) -> Any:
        return self.win._notify_warning(*args, **kwargs)

    def log_event(self, *args: Any, **kwargs: Any) -> Any:
        return self.win._log_event(*args, **kwargs)

    # settings, credentials and the UI state (the window's current objects)
    @property
    def settings(self) -> Any:
        return self.win._settings

    @property
    def credential_store(self) -> Any:
        return self.win._credential_store

    @property
    def secure_store(self) -> Any:
        return self.win._secure_store

    @property
    def ui(self) -> Any:
        return self.win._ui

    def save_ui_state(self) -> Any:
        return self.win._save_ui_state()


__all__ = ["ControllerBase"]
