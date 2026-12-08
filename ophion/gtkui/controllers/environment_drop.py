"""Environment drag/drop uses the original selection's guarded write path."""
from __future__ import annotations

import copy
import json

from ..constants import RowKind
from ..i18n import _
from .environment_actions import capture_selection, write


def begin(controller, *_args):
    controller._environment_payload = copy.deepcopy(controller.serialize_payload())
    controller._environment_selection = capture_selection(controller.win)


def clear(controller, *_args):
    controller._environment_payload = None
    controller._environment_selection = None


def target_for(view, path):
    lookup = getattr(view, "environment_row", None)
    row = lookup(path) if lookup is not None else None
    if row is None or row.kind is not RowKind.ENVIRONMENT:
        return None
    kind, _value = json.loads(row.env_scope)
    return {"type": RowKind.ENVIRONMENT.value, "environment": row.env_name,
            "assignable": "yes" if kind in ("listed", "none") else "no"}


def allowed(controller, destination):
    if not destination:
        return True
    target = target_for(controller.win.tree_view, destination[0])
    if target is None:
        lookup = getattr(controller.win.tree_view, "environment_row", None)
        row = lookup(destination[0]) if lookup is not None else None
        if row is not None and row.kind is RowKind.TAG:
            return False
        return True
    payload = getattr(controller, "_environment_payload", None)
    return target["assignable"] == "yes" and isinstance(payload, dict) and payload.get("kind") == RowKind.HOST.value


def apply(controller, payload, target):
    owner = controller.win.environments
    selection = getattr(controller, "_environment_selection", None)
    original = getattr(controller, "_environment_payload", None)
    try:
        if (target.get("assignable") != "yes" or payload.get("kind") != RowKind.HOST.value
                or not selection or payload != original):
            owner.notify_info(_("Drag hosts from this inventory onto a defined environment or No environment."))
            return False
        name = target.get("environment", "")
        env = owner.registry.resolve(name)
        if name and (env is None or env.name != name):
            owner.notify_warning(_("The environment list changed. Choose the destination again."))
            return False
        if not controller.win.ensure_editable_inventory():
            return False
        return write(owner, selection, name) > 0
    finally:
        clear(controller)
