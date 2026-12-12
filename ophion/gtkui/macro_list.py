"""GTK-free macro display metadata; command contents never enter this projection."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class MacroListRow:
    """The complete, deliberately restricted management-list representation."""

    id: str
    name: str
    shortcut_label: str = ""
    step_count: int = 0


def project_rows(rows: Iterable[MacroListRow], query: str = "") -> tuple[MacroListRow, ...]:
    """Validate before filtering; retain the store's creation-order tie breaking.

    Callers supply ``MacroStore.list_sorted()`` metadata. Stable case-insensitive
    sorting preserves that order for equal names without retaining timestamps or
    any command-bearing objects. Only names participate in search.
    """
    materialized = tuple(rows)
    ids: set[str] = set()
    for row in materialized:
        if not isinstance(row.id, str) or not row.id or row.id in ids:
            raise ValueError("Macro display IDs must be nonempty and unique")
        if not isinstance(row.name, str) or not isinstance(row.shortcut_label, str):
            raise ValueError("Macro display labels must be text")
        if type(row.step_count) is not int or row.step_count < 0:
            raise ValueError("Macro step counts must be nonnegative integers")
        ids.add(row.id)
    needle = query.strip().casefold()
    return tuple(row for row in sorted(materialized, key=lambda row: row.name.casefold())
                 if needle in row.name.casefold())
