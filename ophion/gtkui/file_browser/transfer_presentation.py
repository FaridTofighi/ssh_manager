"""Pure transfer presentation and dialog-result lifetime guards; no backend calls."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, TypeVar

from ...transfer.backend import CancelToken
from ...transfer.engine import FINISHED, Conflict, ConflictInfo, State, TransferJob

T = TypeVar("T")


@dataclass(frozen=True)
class JobPresentation:
    fraction: float
    pulse: bool
    pause: bool
    resume: bool
    cancel: bool
    retry: bool
    reveal: bool
    remove: bool


def job_presentation(job: TransferJob) -> JobPresentation:
    total = job.total
    fraction = job.done_bytes / total if total else (1.0 if job.state is State.DONE else 0.0)
    finished = job.state in FINISHED
    return JobPresentation(min(1.0, max(0.0, fraction)), job.state is State.PLANNING,
                           not finished, job.state is State.PAUSED, not finished,
                           job.state is State.FAILED and bool(job.failures()),
                           job.state is State.DONE and job.target.local, finished)


def conflict_choices(info: ConflictInfo) -> tuple[tuple[Conflict, ...], Conflict]:
    """Keep the existing policy order, eligibility and default decision exactly."""
    choices = (Conflict.OVERWRITE, Conflict.OVERWRITE_NEWER, Conflict.SKIP, Conflict.RENAME)
    return (choices + (Conflict.RESUME,), Conflict.RESUME) if info.can_resume else (choices, Conflict.OVERWRITE)


def while_open(token: CancelToken, callback: Callable[[T], object]) -> Callable[[T], None]:
    """A pane's worker can outlive a properties dialog; do not touch its closed UI."""
    def deliver(value: T) -> None:
        if not token.cancelled:
            callback(value)
    return deliver


def permissions_applied(token: CancelToken, refresh: Callable[[], object], close: Callable[[], object]) -> None:
    """A completed chmod still refreshes its live pane if the dialog was closed."""
    refresh()
    if not token.cancelled:
        close()
