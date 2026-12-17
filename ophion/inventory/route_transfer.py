"""Portable references for linked routes. Database IDs never cross inventories."""
from __future__ import annotations

import re
import uuid
from contextlib import contextmanager
from itertools import chain

from ..native_format import NativeFormatError

from .route_fields import FIELD as IDS, MAX_HOPS, REFS as REFS, guarded as guarded, valid_ids

FEATURE = "linked-proxy-jumps"
LINKED_VERSION = 2


def has_route_fields(mapping):
    return IDS in mapping or REFS in mapping


def export_refs(ids, lookup, report):
    if not valid_ids(ids):
        raise ValueError("Invalid linked jump route. Review the host before exporting.")
    refs = [lookup(key) for key in ids]
    if None in refs:
        report.warnings.append("A linked jump host is outside the export. The imported route will require repair.")
    return refs


def validate_document(document, version):
    """Check references before import filters, malformed-item skipping or name reconciliation."""
    refs = set()
    duplicate = set()
    used = set()
    linked = False
    pending = list(document.get("groups") or []) if isinstance(document.get("groups"), list) else []
    while pending:
        group = pending.pop()
        if not isinstance(group, dict):
            continue
        if isinstance(group.get("children"), list):
            pending.extend(group["children"])
        for host in group.get("hosts", []) if isinstance(group.get("hosts"), list) else ():
            if not isinstance(host, dict):
                continue
            ref = host.get("ref")
            if isinstance(ref, str):
                if ref in refs:
                    duplicate.add(ref)
                refs.add(ref)
            metadata = host.get("metadata")
            options = host.get("options")
            if isinstance(options, dict) and has_route_fields(options):
                raise NativeFormatError("damaged", "Linked route fields belong in host metadata.")
            if not isinstance(metadata, dict):
                continue
            if IDS in metadata:
                raise NativeFormatError("damaged", "An export cannot refer to another inventory's database IDs.")
            if REFS not in metadata:
                continue
            route = metadata[REFS]
            linked = True
            if (version != LINKED_VERSION or not isinstance(route, list) or not 0 < len(route) <= MAX_HOPS
                    or not isinstance(options, dict) or not guarded(host.get("protocol", "ssh"), options)
                    or any(key is not None and (not isinstance(key, str) or not re.fullmatch(r"h[1-9][0-9]*", key))
                           for key in route)):
                raise NativeFormatError("damaged", "The linked route or its connection guard is invalid.")
            used.update(key for key in route if key is not None)
    if duplicate & used:
        raise NativeFormatError("damaged", "A linked route refers to an ambiguous file host.")
    if version == LINKED_VERSION and not linked:
        raise NativeFormatError("damaged", "The linked export has no route references.")


def reconcile(job, ids_by_ref):
    unresolved = set()
    omitted = {}
    for entry, planned in chain(((e, h) for _, e, h in job.inserts), job.updates):
        refs = planned.file.metadata.get(REFS)
        if refs is None:
            continue
        ids = []
        for ref in refs:
            target = ids_by_ref.get(ref)
            if target is None:
                # A fresh unallocated identity retains the blocked hop/position.
                # Never adopt an existing local UUID, address, or matching alias.
                target = omitted.get(ref)
                if target is None:
                    target = uuid.uuid4().hex
                    if ref is not None:
                        omitted[ref] = target
                unresolved.add(target)
            ids.append(target)
        entry.metadata.pop(REFS, None)
        entry.metadata[IDS] = ids
    return unresolved


@contextmanager
def pending_targets(store, ids):
    """Forward references and unavailable leaves are checked before the import transaction commits."""
    previous = getattr(store, "_import_link_targets", None)
    store._import_link_targets = ids
    try:
        yield
    finally:
        store._import_link_targets = previous


def check_overwrites(store, job):
    """An explicit file-to-local mapping must still name the same editable host."""
    seen = set()
    existing = job.plan.existing
    for entry, planned in job.updates:
        current = store.get_host(entry.id)
        group_id = existing.group_id(planned.group)
        previous = existing._original_rows.get(entry.id)
        if (existing._source_connection is not store.conn or entry.id in seen or current is None
                or previous != current or current.group_id != group_id
                or store.find_group(planned.group) != store.get_group(group_id)):
            raise ValueError("The linked import target changed or is ambiguous. Review the import again.")
        permissions = current.metadata.get("permissions")
        if isinstance(permissions, dict) and not permissions.get("can_edit", True):
            raise ValueError("Inventory permissions prevent updating this host.")
        seen.add(entry.id)
