"""Internal Settings state boundaries; previews never write preference files."""

from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
from dataclasses import fields
from typing import TYPE_CHECKING, Callable, Iterator, Optional

from ..i18n import _
from ..theme.tokens import Level

if TYPE_CHECKING:
    from .app_dialogs import AppDialogs
    from .colors import ColorController
    from ..dialogs.preferences import PreferencesValues


def bind_preferences(owner: AppDialogs, persist_ui: Callable[[], bool]) -> AppDialogs:
    """Composition-root port for the existing UI-state writer's actual result."""
    owner.persist_ui = persist_ui
    return owner


def preview_tree_colors(colors: Optional[ColorController], *, group: Optional[str] = None,
                        host: Optional[str] = None) -> None:
    """Preview controller colors without changing saved UiState or writing it."""
    if colors is None:
        return
    from ..theme.accent import normalize_color

    if group is not None:
        colors.default_group_color = normalize_color(group) or ""
    if host is not None:
        colors.default_host_color = normalize_color(host) or ""
    colors.win.tree.recolor()


def publish_settings(owner: AppDialogs, values: PreferencesValues) -> bool:
    """Publish exactly the checked candidate fields before any fallible live effects.

    Terminal input and local-shell objects are shared with existing tabs and keep
    their identity. The returned flag preserves the RDP refresh condition.
    """
    settings = owner.settings
    rdp_changed = values.remote_desktop is not None and values.remote_desktop != settings.remote_desktop
    for field in fields(values):
        value = getattr(values, field.name)
        if value is None or not hasattr(settings, field.name):
            continue
        if field.name in ("terminal_input", "local_shell"):
            vars(getattr(settings, field.name)).update(deepcopy(vars(value)))
        else:
            setattr(settings, field.name, deepcopy(value))
    return rdp_changed


@contextmanager
def publication(owner: AppDialogs) -> Iterator[None]:
    """A failed live effect after checked persistence is not a failed save/retry."""
    try:
        yield
    except Exception:
        owner._environment_feedback.append((_("Some live preferences could not be applied. "
                                             "Reopen the window before making further changes."), Level.ERROR))


def persist_ui_preferences(owner: AppDialogs) -> None:
    """Report the second persistence domain separately; never claim atomicity."""
    colors = getattr(owner, "_preferences_tree_colors", None)
    if colors is not None:
        owner.ui.default_group_color, owner.ui.default_host_color = colors
    try:
        saved = owner.persist_ui()
    except Exception:
        saved = False
    if not saved:
        owner._environment_feedback.append((_("Appearance and interface preferences could not be saved. "
                                             "They may be lost when this window closes."), Level.ERROR))
