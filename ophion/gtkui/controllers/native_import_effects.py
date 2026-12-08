"""Apply native-import settings only after the inventory has committed."""
from __future__ import annotations

import logging
from dataclasses import replace

from ...importers.native import ImportStatus
from ...settings import save_settings_checked
from ..i18n import _
from ..widgets.environment_combo import registry_of

LOGGER = logging.getLogger(__name__)


def apply_environments(controller, report) -> list[str]:
    if report.status is not ImportStatus.SUCCESS or not (report.environments_to_add or report.environments_to_update):
        return []
    registry = registry_of(controller.win)
    settings = controller.settings
    current = tuple(settings.environments.items)
    final = report.environment_plan.final
    if current == final and tuple(registry.items) == final:
        return []
    if current != report.environment_original or tuple(registry.items) != report.environment_original:
        return [_("The hosts were imported, but the environment list changed during import. "
                  "Review it in Settings before importing definitions again.")]
    candidate = replace(settings, environments=replace(settings.environments, items=list(final)))
    try:
        save_settings_checked(candidate)
    except OSError as exc:
        LOGGER.warning("Import environment settings save failed (%s)", type(exc).__name__)
        return [_("The hosts were imported, but their environments could not be saved.")]
    report.environments_added = len(report.environments_to_add)
    if report.environments_added:
        report.message += " " + _("Environments added: {n}.").format(n=report.environments_added)
    settings.environments = candidate.environments
    try:
        registry.set(candidate.environments)
    except Exception as exc:
        LOGGER.warning("Import environment publication failed (%s)", type(exc).__name__)
        return [_("The environments were saved, but an open view could not be refreshed. Reopen the window.")]
    return []


def apply_other_settings(controller, report) -> list[str]:
    """Existing colour/smart-group effects, with failures retained as result warnings."""
    warnings = []
    if report.group_colors or report.host_colors:
        controller.win.colors.apply_imported(report.group_colors, report.host_colors)
        try:
            controller.save_ui_state()
        except Exception as exc:
            LOGGER.warning("Ophion import: the colours could not be saved (%s)", type(exc).__name__)
            warnings.append(_("The hosts were imported, but their colours could not be saved."))
    if report.smart_groups:
        from ...importers.native import merge_smart_groups
        from ...smart_groups import load_smart_groups, save_smart_groups

        merged, added = merge_smart_groups(load_smart_groups(), report.smart_groups)
        if added and not save_smart_groups(merged):
            warnings.append(_("The smart groups could not be saved."))
    return warnings + apply_environments(controller, report)


def import_message(report) -> str:
    from ..i18n import ngettext

    message = ngettext("Imported {n} host from the Ophion export.",
                       "Imported {n} hosts from the Ophion export.", report.hosts).format(n=report.hosts)
    added = getattr(report, "environments_added", 0)
    if added:
        message += " " + ngettext("{n} environment added.", "{n} environments added.",
                                  added).format(n=added)
    return message
