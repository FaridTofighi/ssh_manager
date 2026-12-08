"""Transient Environment chip filtering and default-omitting UI preferences (no GTK)."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Sequence

from ...environments import EnvironmentRegistry
from ..constants import RowKind
from ..i18n import ngettext

if TYPE_CHECKING:
    from .tree_controller import TreeRow


@dataclass(kw_only=True)
class EnvironmentUiFields:
    group_by: str = "folders"
    env_filter: list[str] = field(default_factory=list)


def read_environment_ui(data: dict) -> dict:
    values = data.get("env_filter")
    names = list(dict.fromkeys(v for v in values if isinstance(v, str)))[:25] if isinstance(values, list) else []
    return {"group_by": "environment" if data.get("group_by") == "environment" else "folders", "env_filter": names}


def write_environment_ui(ui: EnvironmentUiFields, payload: dict) -> None:
    if ui.group_by == "environment":
        payload["group_by"] = "environment"
    if ui.env_filter:
        payload["env_filter"] = list(ui.env_filter)


def current_filters(values: Sequence[str], registry: EnvironmentRegistry) -> list[str]:
    if not registry.items:
        return []
    result = []
    for value in values:
        env = registry.resolve(value)
        name = env.name if env else "" if value == "" else None
        if name is not None and name not in result:
            result.append(name)
    return result


def toggle_filter(selected: Sequence[str], name: str | None, multiple: bool = False) -> list[str]:
    if name is None:
        return []
    if not multiple:
        return [] if name in selected else [name]
    return [value for value in selected if value != name] if name in selected else [*selected, name]


def filter_rows(rows: Sequence[TreeRow], registry: EnvironmentRegistry,
                selected: Sequence[str]) -> tuple[list[TreeRow], dict[str | None, int]]:
    """Counts respect the caller's search/smart query and ignore the chip itself."""
    counts: dict[str | None, int] = {}
    cache: dict[str, str | None] = {}

    def visit(row: TreeRow) -> TreeRow | None:
        if row.kind is RowKind.HOST:
            raw = (row.host.metadata or {}).get("environment", "") if row.host else ""
            value = "" if raw is None else str(raw)
            if value not in cache:
                env = registry.resolve(value)
                cache[value] = env.name if env else "" if not value else None
            name = cache[value]
            counts[name] = counts.get(name, 0) + 1
            return row if not selected or name in selected else None
        children = [part for child in row.children if (part := visit(child)) is not None]
        if not selected:
            return row
        if not children:
            return None
        count = sum(1 if child.kind is RowKind.HOST else child.count for child in children)
        return replace(row, children=children, count=count,
                       tooltip=ngettext("{n} host", "{n} hosts", count).format(n=count))

    result = [part for row in rows if (part := visit(row)) is not None]
    return result, counts


def reveal_all(rows: Sequence[TreeRow]) -> set[tuple[str, str, str]]:
    from .env_grouping import view_key

    return {view_key(row) for top in rows for row in top.walk() if row.children}
