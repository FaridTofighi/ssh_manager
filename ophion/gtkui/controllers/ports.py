"""What controllers use of the main window, as Protocols (phase 4 of the refactor).

``AppContext`` is the window as a controller sees it: the members ``ControllerBase`` forwards to. The window
(``SSHManagerWindow``) satisfies it; so does a small fake, which lets new controller tests run without a window.
The names are the window's own (``_notify`` …): nothing on the window was renamed.
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class Notifier(Protocol):
    def _notify(self, *args: Any, **kwargs: Any) -> Any: ...

    def _notify_error(self, *args: Any, **kwargs: Any) -> Any: ...

    def _notify_info(self, *args: Any, **kwargs: Any) -> Any: ...

    def _notify_warning(self, *args: Any, **kwargs: Any) -> Any: ...


@runtime_checkable
class SettingsAccess(Protocol):
    _settings: Any


@runtime_checkable
class CredentialAccess(Protocol):
    _credential_store: Any
    _secure_store: Any


@runtime_checkable
class UiStateAccess(Protocol):
    _ui: Any

    def _save_ui_state(self) -> None: ...


@runtime_checkable
class EventLog(Protocol):
    def _log_event(self, *args: Any, **kwargs: Any) -> Any: ...


@runtime_checkable
class AppContext(Notifier, SettingsAccess, CredentialAccess, UiStateAccess, EventLog, Protocol):
    """The window as controllers use it through :class:`~ophion.gtkui.controllers.base.ControllerBase`."""


__all__ = ["AppContext", "CredentialAccess", "EventLog", "Notifier", "SettingsAccess", "UiStateAccess"]
