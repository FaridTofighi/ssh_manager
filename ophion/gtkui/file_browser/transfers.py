"""The Transfers panel of a file-browser tab, and the "file already exists" dialog.

Each job is a row:
- **Shows:** direction arrow, name, progress bar, done / total, speed, ETA,
  status and the error of a failure.
- **Actions:** pause / resume, cancel, retry (the failed files), reveal the
  destination, remove.
- **Toolbar:** pause all, resume all, clear finished and a speed limit.

Rows are updated on the GTK thread only (the tab posts the engine's
snapshots); a finished row announces itself to assistive technology.
"""

from __future__ import annotations

from typing import Callable, Dict, Optional, Tuple

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Pango as Pango  # type: ignore  # noqa: E402

from ...transfer.browse import format_mtime as format_mtime, human_size  # noqa: E402
from ...transfer.engine import FINISHED, Conflict, ConflictInfo, Direction, State, TransferJob  # noqa: E402
from ..constants import Icons as Icons  # noqa: E402
from ..dialogs.base import BaseDialog, DialogSize  # noqa: E402
from ..i18n import _, ngettext  # noqa: E402
from ..theme.tokens import Space as Space  # noqa: E402
from ..widgets.icon_button import IconButton as IconButton, set_accessible_name  # noqa: E402
from .transfer_presentation import job_presentation  # noqa: E402
from .transfer_widgets import action_visible, conflict_widgets, job_state_style, job_widgets, panel_widgets  # noqa: E402

_ARROWS = {Direction.UPLOAD: "↑", Direction.DOWNLOAD: "↓", Direction.REMOTE_COPY: "⇄",
           Direction.LOCAL_COPY: "⇉", Direction.REMOTE_MOVE: "→"}
_STATES = {State.QUEUED: _("Queued"), State.PLANNING: _("Scanning…"), State.RUNNING: _("Transferring"),
           State.PAUSED: _("Paused"), State.DONE: _("Done"), State.FAILED: _("Failed"),
           State.CANCELLED: _("Cancelled"), State.SKIPPED: _("Skipped")}


def format_eta(seconds: Optional[float]) -> str:
    if seconds is None:
        return ""
    seconds = int(seconds)
    if seconds < 60:
        return _("{n} s left").format(n=seconds)
    if seconds < 3600:
        return _("{m} min left").format(m=seconds // 60)
    return _("{h} h {m} min left").format(h=seconds // 3600, m=(seconds % 3600) // 60)


def job_detail(job: TransferJob) -> str:
    """``12.4 MB of 48 MB · 3.1 MB/s · 11 s left`` / ``Scanning… 340 files`` / the error."""

    if job.state is State.PLANNING:
        return _("Scanning… {n} files").format(n=job.planned)
    if job.state is State.FAILED:
        failures = job.failures()
        reason = failures[0].error if failures else job.error
        return ngettext("{n} file failed: {reason}", "{n} files failed: {reason}", max(1, len(failures))).format(
            n=max(1, len(failures)), reason=reason)
    parts = []
    total = job.total
    if total:
        parts.append(_("{done} of {total}").format(done=human_size(job.done_bytes) or "0 B", total=human_size(total)))
    if job.state is State.RUNNING and job.rate:
        parts.append(f"{human_size(int(job.rate))}/s")
        eta = format_eta(job.eta)
        if eta:
            parts.append(eta)
    skipped = job.counts().get(State.SKIPPED, 0)
    if skipped:
        parts.append(ngettext("{n} skipped", "{n} skipped", skipped).format(n=skipped))
    parts.append(_STATES.get(job.state, job.state.value))
    return " · ".join(parts)


class JobRow(Gtk.ListBoxRow):
    def __init__(self, job: TransferJob, panel: "TransferPanel") -> None:
        Gtk.ListBoxRow.__init__(self)
        self.job = job
        (self.title, self.bar, self.detail, self.pause_button, self.cancel_button, self.retry_button,
         self.reveal_button, self.remove_button) = job_widgets(self, job, panel, _ARROWS.get(job.direction, "→"))
        self._announced = False
        self.update()

    def update(self) -> None:
        job = self.job
        state = job_presentation(job)
        self.bar.set_fraction(state.fraction)
        if state.pulse:
            self.bar.pulse()
        self.detail.set_text(job_detail(job))
        job_state_style(self, job.state)
        finished = job.state in FINISHED
        action_visible(self.pause_button, state.pause)
        self.pause_button.set_icon("media-playback-start-symbolic" if state.resume else "media-playback-pause-symbolic")
        self.pause_button.set_tooltip_text(_("Resume") if state.resume else _("Pause"))
        set_accessible_name(self.pause_button, _("Resume") if state.resume else _("Pause"))
        for button, visible in ((self.cancel_button, state.cancel), (self.retry_button, state.retry),
                                (self.reveal_button, state.reveal), (self.remove_button, state.remove)):
            action_visible(button, visible)
        set_accessible_name(self, f"{job.title}: {self.detail.get_text()}")
        if finished and not self._announced:
            self._announced = True
            accessible = self.get_accessible()
            if accessible is not None:  # completion is announced, not only shown
                accessible.set_description(_STATES.get(job.state, ""))


class TransferPanel(Gtk.Revealer):
    """Collapsible list of jobs at the bottom of the tab."""

    def __init__(self) -> None:
        Gtk.Revealer.__init__(self)
        self.set_transition_type(Gtk.RevealerTransitionType.SLIDE_UP)
        self.rows: Dict[int, JobRow] = {}
        self.on_pause: Callable[[TransferJob], None] = lambda _j: None
        self.on_resume: Callable[[TransferJob], None] = lambda _j: None
        self.on_cancel: Callable[[TransferJob], None] = lambda _j: None
        self.on_retry: Callable[[TransferJob], None] = lambda _j: None
        self.on_reveal: Callable[[TransferJob], None] = lambda _j: None
        self.on_clear: Callable[[], None] = lambda: None
        self.on_limit: Callable[[int], None] = lambda _k: None
        self.summary, self.limit, self.list = panel_widgets(self)
        self._destroyed = False
        self.connect("destroy", lambda *_: setattr(self, "_destroyed", True))

    def update(self, job: TransferJob) -> None:
        if self._destroyed:
            return
        row = self.rows.get(job.id)
        if row is None:
            row = JobRow(job, self)
            self.rows[job.id] = row
            self.list.insert(row, 0)
            row.show_all()
            self.set_reveal_child(True)
        row.update()
        self._summary()

    def _summary(self) -> None:
        running = [row.job for row in self.rows.values() if row.job.state not in FINISHED]
        rate = sum(job.rate for job in running if job.state is State.RUNNING)
        text = ngettext("{n} transfer", "{n} transfers", len(running)).format(n=len(running))
        if rate:
            text += f" · {human_size(int(rate))}/s"
        self.summary.set_text(text if running else _("All transfers finished"))

    def summary_text(self) -> str:
        return self.summary.get_text()

    def toggle_pause(self, job: TransferJob) -> None:
        (self.on_resume if job.state is State.PAUSED else self.on_pause)(job)

    def pause_all(self) -> None:
        for row in list(self.rows.values()):
            if row.job.state not in FINISHED:
                self.on_pause(row.job)

    def resume_all(self) -> None:
        for row in list(self.rows.values()):
            if row.job.state is State.PAUSED:
                self.on_resume(row.job)

    def remove(self, job: TransferJob) -> None:
        row = self.rows.pop(job.id, None)
        if row is not None:
            self.list.remove(row)
        self._summary()

    def _clear(self) -> None:
        for job_id, row in list(self.rows.items()):
            if row.job.state in FINISHED:
                self.list.remove(row)
                del self.rows[job_id]
        self.on_clear()
        self._summary()


class ConflictDialog(BaseDialog):
    """"“report.pdf” already exists": both sides' size and date; a choice; "Apply to all"."""

    def __init__(self, parent: Optional[Gtk.Window], info: ConflictInfo) -> None:
        name = info.item.name
        BaseDialog.__init__(self, parent, _("“{name}” already exists").format(name=name), size=DialogSize.SMALL,
                            resizable=False)
        self.choice, self.apply_all = conflict_widgets(self, info)
        self.add_cancel(_("Cancel the _Transfer"))
        self.add_primary(_("C_ontinue"))
        self.show_all()

    def ask(self) -> Tuple[Optional[Conflict], bool]:
        """``(decision or None for "cancel the transfer", apply to all)``."""

        response = self.run()
        decision = Conflict(self.choice.get_active_id()) if response == Gtk.ResponseType.OK else None
        apply_all = self.apply_all.get_active()
        self.destroy()
        return decision, apply_all

