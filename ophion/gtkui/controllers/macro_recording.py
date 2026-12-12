"""Recording draft ownership and native-dialog orchestration, without GTK imports."""
from __future__ import annotations

from ...macros import Macro
from ..i18n import _
from ..theme.tokens import Level


def stop(owner, scheduler) -> None:
    recording = owner._end_recording()
    if recording is None:
        return
    if not recording.recorder.steps():
        recording.recorder.clear()
        owner._notify(_("Nothing was recorded, so no macro was saved."))
        owner._lifecycle.notify("recording")
        return
    owner._lifecycle.pending = recording
    if recording.draft is not None:
        recording.draft = recording.draft.copy()
        recording.draft.steps = recording.recorder.steps()
    owner._lifecycle.notify("recording")

    def offer() -> bool:
        if owner.pending_recording is recording and not getattr(owner.win, "closing", False):
            owner._offer_save(recording)
        return False

    scheduler.idle_add(offer)


def _release(owner, recording) -> None:
    if owner.pending_recording is not recording:
        return
    owner._lifecycle.pending = None
    recording.recorder.clear()
    recording.draft = None
    owner._lifecycle.notify("recording")


def offer_save(owner, recording, dialogs, delete_response) -> None:
    state = owner._lifecycle
    if state.pending is not recording or state.offering or getattr(owner.win, "closing", False):
        return
    if owner.state != "ready":
        owner._ensure_unlocked(lambda: owner._offer_save(recording))
        return  # declining unlock retains the original draft for explicit review
    state.offering = True
    try:
        macro = recording.draft or Macro(name=owner._suggest_name(), steps=recording.recorder.steps())
        recording.draft = macro
        dialog = dialogs.MacroDialog(owner.win, macro, recording=True, name_error=owner.name_error(macro.id),
                                     conflicts=owner.conflicts(macro.id), verify_master=owner.verify_master)
        response, values = owner.run_dialog(dialog)
        if state.pending is not recording:
            return  # another explicit save resolved this draft during the native dialog
        if response == dialogs.RESPONSE_KEEP_RECORDING:
            if not recording.target.valid():
                owner._notify(_("The session is gone, so recording cannot go on."), Level.WARNING)
                return
            state.pending = None
            if not owner.start_recording(tab=recording.tab, term=recording.term, recorder=recording.recorder):
                state.pending = recording
            elif recording.draft is not None:
                owner.recording.draft = recording.draft.copy()
            return
        if values is not None:
            recording.draft = values
            if owner._store_new(values, list(dialog.replace_owners)):
                _release(owner, recording)
            return
        if response == delete_response and not owner.confirm(
                owner.win, _("Discard the recording?"), _("The recorded steps are deleted."),
                confirm_label=_("_Discard"), destructive=True):
            return
        if recording.draft is not None and recording.draft.id in state.new_drafts:
            retained, version = state.new_drafts[recording.draft.id]
            current = owner.store.get(recording.draft.id)
            if current is not None and (current is not retained or current.modified != version):
                owner._notify(_("The macro changed. Review it in Manage Macros before discarding."), Level.WARNING)
                return
            if current is not None:
                owner.store.delete(current.id)
            state.new_drafts.pop(recording.draft.id, None)
            owner.sync()
        _release(owner, recording)
    finally:
        state.offering = False
        state.notify("recording")


def prepare_shutdown(owner) -> bool:
    if owner._lifecycle.offering:
        return False
    if owner.recording is not None:
        if not owner.confirm(owner.win, _("Finish the recording before quitting?"),
                             _("Stop recording and review it before closing Ophion."),
                             confirm_label=_("_Review Recording")):
            return False
        owner.stop_recording()
    if owner.pending_recording is not None and not owner.save_pending_recording():
        return False
    if owner.last_save_error and not owner._save():
        return False
    return owner.recording is None and owner.pending_recording is None


def saved(owner) -> None:
    """A successful catalog save also flushes earlier retained new drafts."""
    state = owner._lifecycle
    pending = state.pending
    if pending is not None and pending.draft is not None:
        retained = state.new_drafts.get(pending.draft.id)
        current = owner.store.get(pending.draft.id)
        if retained is not None and current is retained[0] and current.modified == retained[1]:
            _release(owner, pending)
    state.new_drafts.clear()
    state.duplicates.clear()


def dispose(owner) -> None:
    pending = owner.pending_recording
    if pending is not None:
        _release(owner, pending)
    owner._lifecycle.new_drafts.clear()
    owner._lifecycle.duplicates.clear()
    owner._lifecycle.listeners.clear()
