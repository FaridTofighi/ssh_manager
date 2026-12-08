"""Native macro editor orchestration and truthful retained-catalog mutations."""
from __future__ import annotations

from ...macros import Macro, MacroError
from ..i18n import _
from ..theme.tokens import Level


def create_macro(owner, dialogs) -> bool:
    if owner.state != "ready":
        owner._ensure_unlocked(owner.create_macro)
        return False
    macro = Macro(name=owner._suggest_name())
    dialog = dialogs.MacroDialog(owner.win, macro, recording=False, name_error=owner.name_error(macro.id),
                                 conflicts=owner.conflicts(macro.id), verify_master=owner.verify_master)
    dialog.set_title(_("New Macro"))
    _response, values = owner.run_dialog(dialog)
    return values is not None and owner._store_new(values, list(dialog.replace_owners))


def duplicate(owner, macro, errors):
    pending_id = owner._lifecycle.duplicates.get(macro.id)
    copy = owner.store.get(pending_id) if pending_id is not None else None
    if copy is None:
        copy = Macro.from_dict({**macro.to_dict(), "id": Macro().id, "shortcut": []})
        name = _("{name} (copy)").format(name=macro.name)[:80]
        number = 2
        while owner.store.name_taken(name):
            name = _("{name} (copy {n})").format(name=macro.name, n=number)[:80]
            number += 1
        copy.name = name
        try:
            owner.store.add(copy)
        except MacroError as exc:
            owner.notify_error(errors.get(exc.code, _("The macro cannot be saved.")))
            return None
        owner._lifecycle.duplicates[macro.id] = copy.id
    saved = owner._save()
    owner.sync()
    if saved:
        owner._lifecycle.duplicates.pop(macro.id, None)
    return copy if saved else None


def store_new(owner, macro, replace, errors) -> bool:
    current = owner.store.get(macro.id)
    retained = owner._lifecycle.new_drafts.get(macro.id)
    if current is not None and (retained is None or retained[0] is not current
                                or retained[1] != current.modified):
        owner.notify_error(_("The macro changed. Review it in Manage Macros before saving again."))
        return False
    try:
        owner.store.validate(macro)
        if replace and macro.shortcut:
            owner._take_shortcut_from(replace, macro.shortcut[0])
        if owner.store.get(macro.id) is None:
            owner.store.add(macro)
        else:
            owner.store.update(macro)
    except MacroError as exc:
        owner.notify_error(errors.get(exc.code, _("The macro cannot be saved.")))
        return False
    owner._lifecycle.new_drafts[macro.id] = (macro, macro.modified)
    saved = owner._save()  # retained by ID on failure, so retries never duplicate it
    owner.sync()
    if not saved:
        return False
    owner._lifecycle.new_drafts.pop(macro.id, None)
    owner._notify(_("Macro “{name}” saved.").format(name=macro.name), Level.SUCCESS)
    return True
