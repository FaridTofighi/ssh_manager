"""Writing hosts' environments through the inventory backend, on the main thread.

The plans are computed from a snapshot in a worker (``ophion.environment_hosts``); :func:`apply_changes` runs on
the main thread. On the app store every write goes in one transaction with one refresh; on a folder inventory
each host is written with ``update_host``. Read-only and shared hosts are skipped and counted.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, Sequence, Tuple

from ...environment_hosts import Change, HostKey
from ...inventory.backend import has_store
from ...inventory.environment_mutation import MutationResult, Status, apply_folder, apply_store
from ..i18n import _
from ..theme.tokens import Level
from ...inventory.store import InventoryError as InventoryError
from ...inventory.openssh import iter_hosts

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class WriteResult:
    written: int = 0
    skipped_read_only: int = 0
    failed: int = 0
    missing: int = 0


@dataclass(frozen=True)
class _StoreWriteResult(WriteResult):
    detail: MutationResult = field(default_factory=MutationResult)


def finish_store(owner: Any, result: WriteResult) -> bool:
    """Existing notifications only; Folder callers retain their original feedback."""
    if not isinstance(result, _StoreWriteResult):
        return False
    detail = result.detail
    owner.win.tree.rebuild(refresh=False)  # core already published, or explicitly reported that it could not
    counts = {status: detail.count(status) for status in Status}
    rejected = sum(counts[s] for s in (Status.STALE, Status.IDENTITY, Status.MISSING, Status.READ_ONLY,
                                      Status.BUSY, Status.FAILED, Status.UNCERTAIN))
    if rejected:
        owner.notify(_("Environment changes: {written} written, {stale} stale, {identity} identity conflicts, "
                       "{missing} missing, {readonly} read-only, {busy} busy, {failed} failed, {uncertain} uncertain.")
                     .format(written=result.written, stale=counts[Status.STALE], identity=counts[Status.IDENTITY],
                             missing=result.missing, readonly=result.skipped_read_only, busy=counts[Status.BUSY],
                             failed=result.failed, uncertain=counts[Status.UNCERTAIN]), Level.WARNING)
    if counts[Status.SATISFIED] or counts[Status.UNCHANGED]:
        owner.notify(_("Environment changes: {satisfied} already satisfied, {unchanged} unchanged; no new writes "
                       "for these hosts.").format(satisfied=counts[Status.SATISFIED], unchanged=counts[Status.UNCHANGED]),
                     Level.INFO)
    if detail.publication_failed:
        owner.notify(_("Environment changes were committed, but the inventory view could not be refreshed."), Level.ERROR)
    if detail.reopen_required:
        owner.notify(_("Reopen this inventory before making further Environment changes."), Level.ERROR)
    return True


def _hosts_by_key(manager: Any) -> Dict[HostKey, Any]:
    return {(h.parent_group, h.child_group, h.alias): h for h in iter_hosts(manager.tree)}


def _metadata(host: Any, new: str) -> Dict[str, Any]:
    metadata = dict(host.metadata or {})
    if new:
        metadata["environment"] = new
    else:
        metadata.pop("environment", None)
    return metadata


def apply_changes(win: Any, changes: Sequence[Change]) -> WriteResult:
    """Write ``changes`` (call on the main thread; the caller rebuilds the tree)."""

    manager = win.manager
    read_only = getattr(getattr(win, "creds", None), "host_is_read_only", lambda _h: False)
    detail = (apply_store if has_store(manager) else apply_folder)(manager, changes, read_only)
    return _StoreWriteResult(detail.count(Status.WRITTEN), detail.count(Status.READ_ONLY),
                             detail.count(Status.FAILED), detail.count(Status.MISSING), detail)


def _key(host: Any) -> Tuple[str, str, str]:
    return host.parent_group, host.child_group, host.alias


__all__ = ["WriteResult", "apply_changes"]
