"""The window's environments: the registry, their CSS, and applying new settings (docs/environments.md)."""

from __future__ import annotations

from typing import TYPE_CHECKING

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
        self.registry = EnvironmentRegistry(settings if isinstance(settings, EnvironmentSettings) else None)
        SHARED.attach(self.registry)
        self.registry.subscribe(SHARED.attach)

    def badge_class(self, value: object) -> str:
        """The CSS class of a stored environment value's badge."""

        return environment_class(self.registry, value)

    def attach_sidebar(self, sidebar):
        from .environment_sidebar import EnvironmentSidebarController

        self.sidebar = EnvironmentSidebarController(self.win, sidebar, self.registry)
        return sidebar

    def apply(self, settings: EnvironmentSettings) -> None:
        """New environment settings (Settings → Environments, an import): saved, then every subscriber refreshes."""

        self.settings.environments = settings
        self.settings.save()
        self.registry.set(settings)


__all__ = ["EnvironmentController"]
