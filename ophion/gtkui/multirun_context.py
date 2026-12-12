"""Captured target/source guards for command and SSH-key deployment jobs.

These checks do not connect, resolve credentials, or replace either job engine.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable, Iterable, Optional, Sequence

from ..host_utils import host_connection_params
from ..config import HostEntry
from ..inventory.store import InventoryError
from ..multirun.engine import Target
from .i18n import _

if TYPE_CHECKING:
    from .controllers.multirun import MultiRunController
    from .dialogs.multirun import MultiRunDialog


class TargetsChanged(LookupError):
    """The targets or inventory no longer match the reviewed operation."""

    def __init__(self) -> None:
        super().__init__(_("The selected hosts changed. Review the targets and run again."))


def confirmed_targets(keys: Sequence[str], command: str,
                      resolve: Callable[[Iterable[str]], list[Target]],
                      approve: Callable[[list[Target], str], bool],
                      current: Callable[[], bool]) -> Optional[list[Target]]:
    """Retain an exact key snapshot across a possibly nested confirmation loop."""
    requested = tuple(keys)
    targets = tuple(resolve(requested))
    if not targets or not approve(list(targets), command):
        return None
    if not current() or tuple(resolve(requested)) != targets or not current():
        raise TargetsChanged()
    return list(targets)


def ensure_target_unchanged(target: Target, resolved: HostEntry) -> HostEntry:
    """Fail before reading a password or constructing a backend for another endpoint."""
    hostname, port, user = host_connection_params(resolved)
    protocol = getattr(resolved, "protocol", "ssh") or "ssh"
    if (hostname, port, user, protocol) != (target.hostname, target.port, target.user, target.protocol):
        raise TargetsChanged()
    return resolved


class PreparedConnection:
    """Strong inventory identity references, without retaining any credentials."""

    def __init__(self, controller: MultiRunController) -> None:
        self.controller = controller
        self.manager = controller.win.manager
        self.store = getattr(self.manager, "store", None)
        self.base_dir = self.manager.base_dir
        try:
            self.connection = getattr(self.store, "conn", None)
        except InventoryError:
            self.connection = None
            self._unavailable = True
        else:
            self._unavailable = False

    def current(self) -> bool:
        manager = self.controller.win.manager
        try:
            connection = getattr(self.store, "conn", None)
        except InventoryError:
            return False
        return (not getattr(self.controller.win, "closing", False)
                and not self._unavailable and connection is self.connection
                and manager is self.manager and getattr(manager, "store", None) is self.store
                and manager.base_dir == self.base_dir)

    def __call__(self, target: Target, timeout: float):
        if not self.current():
            raise TargetsChanged()
        return self.controller.connect(target, timeout)


def guarded_connection(controller: MultiRunController) -> PreparedConnection:
    """Prepare one job's source identity; each worker invocation revalidates it."""
    return PreparedConnection(controller)


def close_run_dialog(dialog: MultiRunDialog) -> None:
    """Mark destruction before stopping observation of the existing job."""
    dialog._closed = True
    dialog._stop_drain()
