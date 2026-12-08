"""Background tasks in the GTK app: :class:`ophion.tasks.TaskRunner` delivering on the GTK main loop.

:class:`GlibDispatcher` hands each callback to the main loop exactly as the app always has,
``GLib.idle_add(lambda: (callback(), False)[1])`` (default idle priority unless given; the idle source runs once).
:func:`run_task` submits to the app's shared runner.
"""

from __future__ import annotations

from typing import Any, Callable, Optional

import gi

gi.require_version("GLib", "2.0")
from gi.repository import GLib  # type: ignore  # noqa: E402

from ..tasks import TaskHandle, TaskRunner  # noqa: E402


class GlibDispatcher:
    """Runs callbacks on the GTK main loop (one idle source each, removed after it ran)."""

    def __init__(self, priority: Optional[int] = None) -> None:
        self.priority = priority

    def __call__(self, callback: Callable[[], None]) -> None:
        if self.priority is None:
            GLib.idle_add(lambda: (callback(), False)[1])
        else:
            GLib.idle_add(lambda: (callback(), False)[1], priority=self.priority)


RUNNER = TaskRunner(GlibDispatcher())


def run_task(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> TaskHandle:
    """:meth:`TaskRunner.submit` on the app's runner (callbacks on the main loop)."""

    return RUNNER.submit(fn, *args, **kwargs)


__all__ = ["GlibDispatcher", "RUNNER", "run_task"]
