"""Settings → Environments, from the application's side: add the page, then apply what it returns."""

from __future__ import annotations

from typing import Any, Optional
from copy import deepcopy
from dataclasses import fields
from types import SimpleNamespace

from ...environment_hosts import snapshot as snapshot
from ...inventory.environment_mutation import capture
from ...inventory.openssh import iter_hosts
from ..i18n import _, ngettext as ngettext
from ..theme.tokens import Level


def attach_page(win: Any, dialog: Any) -> Optional[Any]:
    """Add the Environments page to the Settings dialog (``None`` when the window has no registry)."""

    controller = getattr(win, "environments", None)
    if controller is None:
        return None
    from ..dialogs.environments_page import EnvironmentsPage
    from ..dialogs.settings_layout import let_shrink

    read_only = getattr(getattr(win, "creds", None), "host_is_read_only", lambda _h: False)
    page = EnvironmentsPage(dialog.layout, controller.registry,
                            hosts=capture(win.manager, iter_hosts(win.manager.tree), read_only), parent=dialog)
    let_shrink(page.page)
    # Preferences already called show_all before this dynamically attached page existed.
    dialog.layout.show_all()
    return page


def persist_preferences(owner: Any, values: Any) -> bool:
    """Save a detached candidate before publishing settings or applying host rewrites."""
    from ...settings import save_settings_checked

    owner._environment_feedback = []
    owner._preferences_saved = False
    owner._preferences_error = ""
    page = getattr(owner, "_environments_page", None)
    if values.environments is not None and page is not None and page._initial != owner.settings.environments:
        owner._preferences_error = _("Environments changed in another window. Reopen Settings before applying your changes.")
        owner.notify(owner._preferences_error, Level.WARNING)
        return False
    candidate = deepcopy(owner.settings)
    for field in fields(values):
        value = getattr(values, field.name)
        if value is not None and hasattr(candidate, field.name):
            setattr(candidate, field.name, deepcopy(value))
    try:
        save_settings_checked(candidate)
    except (OSError, ValueError):
        owner._preferences_error = _("Settings could not be saved. Environment definitions and hosts were not changed.")
        owner.notify(owner._preferences_error, Level.ERROR)
        return False
    owner._preferences_saved = True
    return True


def notify_saved(owner: Any) -> None:
    """One final result; a partial application must not be followed by a success toast."""
    messages = getattr(owner, "_environment_feedback", [])
    if messages:
        level = Level.ERROR if any(level == Level.ERROR for _text, level in messages) else Level.WARNING
        owner.notify(_("Settings were saved. ") + " ".join(text for text, _level in messages), level)
    else:
        owner.notify(_("Settings saved."), Level.SUCCESS)


def apply(owner: Any, values: Any, page: Optional[Any]) -> None:
    """After the settings were saved: the registry follows them (every subscriber refreshes), then the host
    rewrites the page asked for (rename "Also update hosts now", remove "Move those hosts to")."""

    if not hasattr(owner, "_environment_feedback"):
        owner._environment_feedback = []
    win = owner.win
    controller = getattr(win, "environments", None)
    if controller is None:
        return
    if values.environments is not None:
        try:
            controller.registry.set(values.environments)
        except Exception:
            owner._environment_feedback.append((_("An open Environment view could not refresh. "
                                                 "Reopen the window. Requested host rewrites were not applied."),
                                                Level.ERROR))
            return
    changes = page.host_changes() if page is not None else []
    guard = getattr(win, "ensure_editable_inventory", None)
    if not changes:
        return
    if guard is not None and not guard():  # the UI guard is the only protection (found bug #3)
        owner._environment_feedback.append((_("Host Environment changes were not applied: the inventory is read-only."),
                                            Level.WARNING))
        return
    from .environment_writes import apply_changes, finish_store

    result = apply_changes(win, changes)
    feedback = SimpleNamespace(win=win, notify=lambda text, level: owner._environment_feedback.append((text, level)))
    if finish_store(feedback, result):
        return
    try:
        win.tree.rebuild(refresh=True)
    except Exception:
        owner._environment_feedback.append((_("The inventory view could not refresh. Reopen the window before retrying."),
                                            Level.ERROR))
    if result.failed or result.missing or result.skipped_read_only:
        owner._environment_feedback.append((_("Host Environment changes: {written} written, {failed} failed, "
                                               "{missing} missing, {readonly} read-only.").format(
            written=result.written, failed=result.failed, missing=result.missing, readonly=result.skipped_read_only),
            Level.WARNING))


__all__ = ["apply", "attach_page"]
