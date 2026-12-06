"""Settings → Environments, from the application's side: add the page, then apply what it returns."""

from __future__ import annotations

from typing import Any, Optional

from ...environment_hosts import snapshot as snapshot
from ...inventory.environment_mutation import capture
from ...inventory.openssh import iter_hosts
from ..i18n import ngettext
from ..theme.tokens import Level


def attach_page(win: Any, dialog: Any) -> Optional[Any]:
    """Add the Environments page to the Settings dialog (``None`` when the window has no registry)."""

    controller = getattr(win, "environments", None)
    if controller is None:
        return None
    from ..dialogs.environments_page import EnvironmentsPage

    read_only = getattr(getattr(win, "creds", None), "host_is_read_only", lambda _h: False)
    return EnvironmentsPage(dialog.layout, controller.registry,
                            hosts=capture(win.manager, iter_hosts(win.manager.tree), read_only),
                            parent=dialog)


def apply(owner: Any, values: Any, page: Optional[Any]) -> None:
    """After the settings were saved: the registry follows them (every subscriber refreshes), then the host
    rewrites the page asked for (rename "Also update hosts now", remove "Move those hosts to")."""

    win = owner.win
    controller = getattr(win, "environments", None)
    if controller is None:
        return
    if values.environments is not None:
        controller.registry.set(values.environments)
    changes = page.host_changes() if page is not None else []
    guard = getattr(win, "ensure_editable_inventory", None)
    if not changes or (guard is not None and not guard()):  # the UI guard is the only protection (found bug #3)
        return
    from .environment_writes import apply_changes, finish_store

    result = apply_changes(win, changes)
    if finish_store(owner, result):
        return
    win.tree.rebuild(refresh=True)
    if result.skipped_read_only:
        owner.notify(ngettext("{n} read-only host kept its environment.", "{n} read-only hosts kept their environment.",
                              result.skipped_read_only).format(n=result.skipped_read_only), Level.WARNING)


__all__ = ["apply", "attach_page"]
