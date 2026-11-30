"""The colours of the user's environments as CSS: one provider for the screen, rebuilt when they change.

Each environment with a colour of its own gets the classes ``env-i<position>`` (badge background and text, dot,
strip), derived by :func:`~ophion.gtkui.theme.tokens.environment_style` for the current theme. An environment that
uses one of the seeded colours keeps the existing ``env-production`` / ``env-staging`` / ``env-development``
classes of the stylesheet. Unlisted values use ``env-neutral``.
"""

from __future__ import annotations

import logging
import weakref
from typing import Optional, Sequence

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk  # type: ignore  # noqa: E402

from ...environments import DEFAULT_ENVIRONMENTS, Environment, EnvironmentRegistry  # noqa: E402
from .tokens import environment_style  # noqa: E402

LOGGER = logging.getLogger(__name__)
_LEGACY = {env.color: env.name.lower() for env in DEFAULT_ENVIRONMENTS}


def environment_class(registry: EnvironmentRegistry, value: object) -> str:
    """The CSS class of the badge for a stored value: a seeded colour's class, ``env-i<n>``, or ``env-neutral``."""

    env = registry.resolve(value)
    if env is None:
        return "env-neutral"
    color = registry.color_of(env)
    legacy = _LEGACY.get(color.upper())
    return f"env-{legacy}" if legacy else f"env-i{registry.position(env)}"


def css_for(environments: Sequence[Environment], colors: Sequence[str], dark: bool) -> str:
    rules = []
    for index, (env, color) in enumerate(zip(environments, colors)):
        if color.upper() in _LEGACY:
            continue
        style = environment_style(color, dark)
        rules.append(f".env-badge.env-i{index} {{ background-color: {style.badge_bg}; color: {style.badge_fg}; }}")
        rules.append(f".env-dot.env-i{index} {{ color: {style.dot}; }}")
        rules.append(f".env-strip.env-i{index} {{ background-color: {style.strip}; }}")
    return "\n".join(rules) + "\n"


class EnvironmentCss:
    """One ``Gtk.CssProvider`` for the screen, whose rules :meth:`attach` replaces (never a provider per window).

    The theme listener is installed once and keeps only a weak reference to the last registry, so windows that
    close leave nothing behind."""

    def __init__(self) -> None:
        self.provider: Optional[Gtk.CssProvider] = None
        self.text = ""
        self._registry: Optional["weakref.ReferenceType[EnvironmentRegistry]"] = None
        self._listening = False

    def attach(self, registry: EnvironmentRegistry) -> None:
        self._registry = weakref.ref(registry)
        self._listen()
        self._apply(self._dark())

    def _listen(self) -> None:
        if self._listening:
            return
        try:
            from .loader import get_theme_manager

            get_theme_manager().add_listener(self._apply)
            self._listening = True
        except Exception:  # no theme manager (tests without a display)
            pass

    @staticmethod
    def _dark() -> bool:
        try:
            from .loader import get_theme_manager

            return bool(get_theme_manager().is_dark())
        except Exception:
            return False

    def _apply(self, dark: bool) -> None:
        registry = self._registry() if self._registry is not None else None
        if registry is None:
            return
        items = list(registry.items)
        self.text = css_for(items, [registry.color_of(env) for env in items], bool(dark))
        screen = Gdk.Screen.get_default()
        if screen is None:
            return
        if self.provider is None:
            self.provider = Gtk.CssProvider()
            Gtk.StyleContext.add_provider_for_screen(screen, self.provider,
                                                     Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
        try:
            self.provider.load_from_data(self.text.encode("utf-8"))
        except Exception:  # a broken rule must never stop the window
            LOGGER.warning("environment colours could not be applied", exc_info=True)


SHARED = EnvironmentCss()


__all__ = ["SHARED", "EnvironmentCss", "css_for", "environment_class"]
