"""Pure Favorites and Tags views of already searched, decorated inventory rows.

No manager lookups, persistence, permission changes or search reinterpretation.
Rows are detached display copies; their HostEntry objects and real keys stay intact.
The existing scope encoding distinguishes repeated views, never mutation targets.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Callable, Iterable, Sequence

from ..constants import RowKind
from ..i18n import ngettext
from .details_presenter import host_tags
from .env_grouping import scope_key
from .tree_controller import TreeRow

_FOLDER_KINDS = frozenset((RowKind.PARENT, RowKind.CHILD, RowKind.CHILD_FOLDER))


@dataclass(frozen=True)
class TagDefinition:
    key: str
    label: str
    count: int


def _hosts(rows: Iterable[TreeRow]) -> Iterable[TreeRow]:
    for top in rows:
        for row in top.walk():
            if row.kind is RowKind.HOST and row.host is not None:
                yield row


def _host_identity(row: TreeRow) -> tuple[bool, str, str, str, str]:
    # UUIDs belong to the source inventory; shared and personal inputs are distinct.
    # Folder identity here is a display key, not a claim of durable write identity.
    if row.host is not None and row.host.id:
        return row.shared, "id", row.host.id, "", ""
    return row.shared, "path", row.parent, row.child, row.alias


def host_count(rows: Iterable[TreeRow]) -> int:
    """Count source hosts once, even when several favorites/tags show one host."""

    return len({_host_identity(row) for row in _hosts(rows)})


def _count_text(count: int) -> str:
    return ngettext("{n} host", "{n} hosts", count).format(n=count)


def _copy_branch(row: TreeRow, scope: str) -> TreeRow:
    children = [_copy_branch(child, scope) for child in row.children]
    count = 1 if row.kind is RowKind.HOST else host_count(children)
    return replace(row, children=children, count=count, env_scope=scope)


def favorites_rows(rows: Sequence[TreeRow], keys: Sequence[str],
                   key_for: Callable[[TreeRow], str | None]) -> list[TreeRow]:
    """Resolve personal favorites in persisted order without rewriting that list.

    A favorite folder keeps its nested hierarchy, including existing empty folders.
    A separately starred descendant remains a separate root in its own view scope.
    Missing/search-excluded, shared, virtual and ambiguous keys are never retargeted.
    ``key_for`` is the caller's existing Store UUID / Folder path key resolver.
    """

    if not keys:
        return []
    index: dict[str, TreeRow] = {}
    ambiguous: set[str] = set()
    for top in rows:
        for row in top.walk():
            if row.shared or row.kind not in _FOLDER_KINDS | {RowKind.HOST}:
                continue
            key = key_for(row)
            if key is not None:
                if key in index:
                    ambiguous.add(key)
                else:
                    index[key] = row
    return [_copy_branch(index[key], scope_key("favorite", key)) for key in dict.fromkeys(keys)
            if key in index and key not in ambiguous]


def tag_definitions(rows: Sequence[TreeRow]) -> list[TagDefinition]:
    """Chips from existing comma-separated options, matching authoritative tag search.

    Trim and lowercase for matching, retain the first spelling for display. Do not
    casefold, rewrite metadata or count repeated tag spellings on a host twice.
    """

    labels: dict[str, str] = {}
    members: dict[str, set[tuple[bool, str, str, str, str]]] = {}
    for row in _hosts(rows):
        for label in host_tags(row.host):
            key = label.lower()
            labels.setdefault(key, label)
            members.setdefault(key, set()).add(_host_identity(row))
    return [TagDefinition(key, labels[key], len(members[key])) for key in sorted(labels)]


def tag_counts(rows: Sequence[TreeRow]) -> dict[str, int]:
    """Counts before tag-chip selection; callers supply already search-filtered rows."""

    return {tag.key: tag.count for tag in tag_definitions(rows)}


def tag_rows(rows: Sequence[TreeRow], row_factory: Callable[..., TreeRow], *,
             selected: Sequence[str] = ()) -> list[TreeRow]:
    """Partition real hierarchies under virtual Tags; multiple chip selections are OR.

    With no chip selection all actual tags are shown. A host may occur in several
    tag branches, with distinct view scopes and unchanged authoritative identity.
    Untagged hosts have no invented tag, and selected missing tags yield no rows.
    """

    definitions = tag_definitions(rows)
    chosen = {value.strip().lower() for value in selected if value.strip()}
    allowed = {tag.key for tag in definitions if not chosen or tag.key in chosen}
    scopes = {key: scope_key("tag", key) for key in allowed}

    def partition(row: TreeRow) -> dict[str, TreeRow]:
        if row.kind is RowKind.HOST:
            if row.host is None:
                return {}
            return {key: replace(row, children=[], count=1, env_scope=scopes[key])
                    for key in dict.fromkeys(tag.lower() for tag in host_tags(row.host)) if key in allowed}
        if row.kind not in _FOLDER_KINDS:
            return {}
        buckets: dict[str, list[TreeRow]] = {}
        for child in row.children:
            for key, projected in partition(child).items():
                buckets.setdefault(key, []).append(projected)
        result = {}
        for key, children in buckets.items():
            count = host_count(children)
            result[key] = replace(row, children=children, count=count, tooltip=_count_text(count), env_scope=scopes[key])
        return result

    buckets: dict[str, list[TreeRow]] = {}
    for row in rows:
        for key, projected in partition(row).items():
            buckets.setdefault(key, []).append(projected)
    return [row_factory(RowKind.TAG, tag.label, "", children=buckets[tag.key], count=tag.count,
                        tooltip=tag.label + "\n" + _count_text(tag.count), file_backed=False,
                        env_scope=scopes[tag.key]) for tag in definitions if tag.key in buckets]
