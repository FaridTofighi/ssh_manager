"""The window's environments: the registry, their CSS, and applying new settings (docs/environments.md)."""

from __future__ import annotations

from typing import TYPE_CHECKING
from pathlib import Path
from weakref import WeakValueDictionary

from ...environments import EnvironmentRegistry, EnvironmentSettings
from ..theme.environment_css import SHARED, environment_class
from .base import ControllerBase

if TYPE_CHECKING:  # pragma: no cover
    from ..gtk_app import SSHManagerWindow


class EnvironmentController(ControllerBase):
    """Owns the window's :class:`EnvironmentRegistry` (no globals); controllers read it as ``win.environments``."""

    def __init__(self, win: "SSHManagerWindow") -> None:
        self.win = win
        settings = getattr(self.settings, "environments", None)
        app = win.get_application()
        registries = getattr(app, "environment_registries", None)
        if registries is None:
            registries = app.environment_registries = WeakValueDictionary()
        key = Path(self.settings.config_path).resolve()
        self.registry = registries.get(key)
        if self.registry is None:
            self.registry = EnvironmentRegistry(settings if isinstance(settings, EnvironmentSettings) else None)
            registries[key] = self.registry
        self.settings.environments = self.registry.settings
        unsubscribe = self.registry.subscribe(self._settings_changed)
        win.connect("destroy", lambda *_args: unsubscribe())
        SHARED.attach(self.registry)
        detach_css = self.registry.subscribe(SHARED.attach)
        win.connect("destroy", lambda *_args: detach_css())

    def _settings_changed(self, registry: EnvironmentRegistry) -> None:
        self.settings.environments = registry.settings

    def badge_class(self, value: object) -> str:
        """The CSS class of a stored environment value's badge."""

        return environment_class(self.registry, value)

    def attach_sidebar(self, sidebar):
        from .environment_sidebar import EnvironmentSidebarController

        self.sidebar = EnvironmentSidebarController(self.win, sidebar, self.registry)
        return sidebar

    def apply(self, settings: EnvironmentSettings) -> None:
        """New environment settings (Settings → Environments, an import): saved, then every subscriber refreshes."""

        from copy import copy
        from ...settings import save_settings_checked

        candidate = copy(self.settings)
        candidate.environments = settings
        save_settings_checked(candidate)
        self.registry.set(settings)


__all__ = ["EnvironmentController"]
