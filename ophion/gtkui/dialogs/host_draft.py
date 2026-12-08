"""Detached Host drafts; no GTK, persistence or credential operations."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Dict, Optional

from ...config import HostEntry


# Absence means an explicit clear for fields owned by the Host editor. Unknown
# metadata belongs to its producer and must survive an ordinary Host edit.
_EDITED_METADATA = frozenset({
    "environment", "owner", "service", "notes", "default_session_profile_id",
    "permissions", "transfer", "rdp", "forwards",
})


def validate_notes(text: str) -> Optional[str]:
    """Match both backends' existing string-metadata newline restriction.

    Translation belongs to the presenting form. Do not strip or replace input:
    wrapping text is supported; embedded CR/LF is not a supported persisted value.
    """

    if "\n" in text or "\r" in text:
        return "Notes must not contain line breaks."
    return None


def build_draft(
    original: Optional[HostEntry], *, alias: str, options: Dict[str, str],
    metadata: Dict[str, object], parent: str, child: str, protocol: str,
    for_copy: bool = False,
) -> HostEntry:
    """Merge edited fields without mutating source data or copying Store identity.

    The caller collects and validates the editor-owned metadata, including
    protocol-switch removals. Omitted owned fields are cleared; supplied values
    (including empty, null and whitespace) are preserved exactly. In particular,
    notes are user text rather than a token to normalize. This is a detached
    draft, not a concurrency check or an inventory transaction.
    """

    merged = {
        key: copy.deepcopy(value)
        for key, value in (original.metadata.items() if original else ())
        if key not in _EDITED_METADATA
    }
    merged.update(copy.deepcopy(metadata))
    old_permissions = original.metadata.get("permissions") if original else None
    edited_permissions = metadata.get("permissions", {})
    if isinstance(old_permissions, dict) and isinstance(edited_permissions, dict):
        permissions = {
            key: copy.deepcopy(value) for key, value in old_permissions.items()
            if key not in {"can_view", "can_connect", "can_edit"}
        }
        permissions.update(copy.deepcopy(edited_permissions))
        if permissions:
            merged["permissions"] = permissions
    editing = original is not None and not for_copy
    return HostEntry(
        alias=alias, options=copy.deepcopy(options), metadata=merged,
        source_file=original.source_file if editing else Path(""),
        parent_group=parent, child_group=child,
        id=original.id if editing else "", protocol=protocol,
    )
