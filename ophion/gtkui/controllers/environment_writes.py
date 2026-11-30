"""Writing hosts' environments through the inventory backend, on the main thread.

The plans are computed from a snapshot in a worker (``ophion.environment_hosts``); :func:`apply_changes` runs on
the main thread. On the app store every write goes in one transaction with one refresh; on a folder inventory
each host is written with ``update_host``. Read-only and shared hosts are skipped and counted.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Dict, Sequence, Tuple

from ...environment_hosts import Change, HostKey
from ...inventory.backend import has_store
from ...inventory.store import InventoryError
from ...inventory.openssh import iter_hosts

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class WriteResult:
    written: int = 0
    skipped_read_only: int = 0
    failed: int = 0
    missing: int = 0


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
    hosts = _hosts_by_key(manager)
    read_only = getattr(getattr(win, "creds", None), "host_is_read_only", lambda _h: False)
    todo: list = []
    skipped = missing = 0
    for change in changes:
        host = hosts.get(change.key)
        if host is None:
            missing += 1
        elif read_only(host):
            skipped += 1
        else:
            todo.append((host, _metadata(host, change.new)))
    written = failed = 0
    if has_store(manager):
        try:
            with manager.transaction() as store:  # one transaction, one refresh
                for host, metadata in todo:
                    host_id = host.id or manager.host_id(*_key(host))
                    if not host_id:
                        failed += 1
                        continue
                    store.update_host(host_id, metadata=metadata)
                    written += 1
        except InventoryError:
            LOGGER.warning("environments: the hosts could not be updated", exc_info=True)
            written, failed = 0, len(todo)  # rolled back
    else:
        for host, metadata in todo:
            host.metadata = metadata
            ok, _message = manager.update_host(host.parent_group, host.child_group, host.alias, host)
            written, failed = (written + 1, failed) if ok else (written, failed + 1)
    return WriteResult(written, skipped, failed, missing)


def _key(host: Any) -> Tuple[str, str, str]:
    return host.parent_group, host.child_group, host.alias


__all__ = ["WriteResult", "apply_changes"]
