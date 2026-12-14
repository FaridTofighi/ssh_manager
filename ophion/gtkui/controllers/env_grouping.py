"""Pure Environment partitioning and view keys; inventory identities stay unchanged."""
from __future__ import annotations

import json
from copy import copy
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Callable, Sequence

from ...environments import EnvironmentRegistry, badge_text
from ..constants import RowKind
from ..favorites import group_path
from ..i18n import _, ngettext

if TYPE_CHECKING:
    from .tree_controller import TreeRow

RowKey = tuple[str, str, str]
_PREFIX = "\0environment:"


@dataclass(kw_only=True)
class EnvironmentRowFields:
    env_name: str = ""
    env_color: str = ""
    env_badge: str = ""
    env_scope: str = ""  # view namespace only; never a folder/host identity


def scope_key(kind: str, value: str = "") -> str:
    return json.dumps([kind, value], ensure_ascii=False, separators=(",", ":"))


def view_key(row: TreeRow) -> RowKey:
    parent = (_PREFIX + str(len(row.env_scope)) + ":" + row.env_scope + row.parent
              if row.env_scope else row.parent)
    return row.kind.value, parent, row.child


def inventory_key(key: RowKey) -> RowKey:
    kind, parent, child = key
    parts = _scoped_parent(parent)
    if parts is not None:
        parent = parts[1]
    return kind, parent, child


def _scoped_parent(parent: str) -> tuple[str, str] | None:
    if parent.startswith(_PREFIX):
        length, separator, value = parent[len(_PREFIX):].partition(":")
        if separator and length.isdecimal() and len(length) < 8:
            size = int(length)
            if 0 < size <= len(value):
                return value[:size], value[size:]
    return None


def remap_view_key(key: RowKey, old_parent: str, new_parent: str,
                   old_child: str = "", new_child: str = "") -> RowKey:
    kind, parent, child = inventory_key(key)
    if kind in (RowKind.ENVIRONMENT.value, RowKind.TAG.value) or parent != old_parent:
        return key
    if old_child and child != old_child and not child.startswith(old_child + "/"):
        return key
    target_child = new_child + child[len(old_child):] if old_child else child
    target_parent = new_parent
    if key[1] != parent:
        scope = _scoped_parent(key[1])[0]
        favorite = _favorite_key(scope)
        if favorite is not None:
            favorite_kind, separator, path = favorite.partition(":")
            old_prefix = group_path(old_parent, old_child)
            if separator and path.startswith(old_prefix):
                scope = scope_key("favorite", favorite_kind + ":" + group_path(new_parent, new_child)
                                  + path[len(old_prefix):])
        target_parent = _PREFIX + str(len(scope)) + ":" + scope + new_parent
    return kind, target_parent, target_child


def _favorite_key(scope: str) -> str | None:
    try:
        value = json.loads(scope)
    except (ValueError, TypeError):
        return None
    return value[1] if (isinstance(value, list) and len(value) == 2 and value[0] == "favorite"
                        and isinstance(value[1], str)) else None


def remap_favorite_view_key(key: RowKey, old: str, new: str) -> RowKey:
    """Rename one Folder favorite's scope without changing another occurrence."""
    parts = _scoped_parent(key[1])
    if parts is None or _favorite_key(parts[0]) != old:
        return key
    scope = scope_key("favorite", new)
    parent, child = parts[1], key[2]
    path = new.removeprefix("host:").split("::", 2)
    if key[0] == RowKind.HOST.value and new.startswith("host:") and len(path) == 3:
        parent, child = path[:2]
    return key[0], _PREFIX + str(len(scope)) + ":" + scope + parent, child


def _count(count: int) -> str:
    return ngettext("{n} host", "{n} hosts", count).format(n=count)


def environment_rows(rows: Sequence[TreeRow], registry: EnvironmentRegistry,
                     row_factory: Callable[..., TreeRow], *, grouped: bool = False,
                     filtered: bool = False) -> list[TreeRow]:
    """Decorate Folders unchanged, or partition its already-filtered hierarchy.

    Resolve each host once. Partition each ancestor once per nonempty bucket;
    folder keys, colors, permissions and host objects retain inventory meaning.
    The caller retains ownership of the original rows (no mutation).
    """
    values = {}
    resolved = {}
    styles = {env.name: (registry.color_of(env), badge_text(env)) for env in registry.items}
    unknown: set[str] = set()

    def resolve(row):
        raw = (row.host.metadata or {}).get("environment", "") if row.host else ""
        value = "" if raw is None else str(raw)
        if value not in resolved:
            resolved[value] = registry.resolve(value)
        return value, resolved[value]

    if grouped:
        for top in rows:
            for row in top.walk():
                if row.kind is not RowKind.HOST:
                    continue
                value, env = values[id(row)] = resolve(row)
                if value and env is None:
                    unknown.add(value)

    def decorated(row: TreeRow, scope: str = "") -> TreeRow:
        value, env = values[id(row)] if grouped else resolve(row)
        color, badge = styles[env.name] if env else ("", "")
        result = copy(row)
        result.env_name, result.env_color = env.name if env else "", color
        result.env_badge, result.env_scope, result.children = badge, scope, []
        result.tooltip = row.tooltip + ("\n" + _("Environment: {name}").format(name=env.name) if env else "")
        return result

    def folders(row: TreeRow) -> TreeRow:
        if row.kind is RowKind.HOST:
            return decorated(row)
        result = copy(row)
        result.children = [folders(child) for child in row.children]
        result.env_scope = ""
        return result

    if not grouped:
        return [folders(row) for row in rows]

    scopes = {value: (scope_key("listed", env.name) if env else scope_key("none") if not value else
                     scope_key("other") if len(unknown) > 5 else scope_key("unlisted", value))
              for value, env in resolved.items()}

    def partition(row: TreeRow) -> dict[str, TreeRow]:
        if row.kind is RowKind.HOST:
            value, env = values[id(row)]
            scope = scopes[value]
            return {scope: decorated(row, scope)}
        buckets: dict[str, list[TreeRow]] = {}
        for child in row.children:
            for scope, part in partition(child).items():
                buckets.setdefault(scope, []).append(part)
        result = {}
        for scope, children in buckets.items():
            count = sum(1 if child.kind is RowKind.HOST else child.count for child in children)
            result[scope] = replace(row, children=children, count=count, tooltip=_count(count), env_scope=scope)
        return result

    buckets: dict[str, list[TreeRow]] = {}
    for row in rows:
        for scope, part in partition(row).items():
            buckets.setdefault(scope, []).append(part)
    definitions = [(scope_key("listed", env.name), env.name, env) for env in registry.items]
    definitions.append((scope_key("none"), _("No environment"), None))
    definitions.extend([(scope_key("other"), _("Other"), None)] if len(unknown) > 5 else
                       [(scope_key("unlisted", value), value, None) for value in sorted(unknown, key=str.casefold)])
    result = []
    for scope, label, env in definitions:
        children = buckets.get(scope, [])
        if not children and (filtered or env is None):
            continue
        count = sum(child.count for child in children)
        result.append(row_factory(RowKind.ENVIRONMENT, label, "", children=children, count=count,
                                  tooltip=label + "\n" + _count(count), env_scope=scope, env_name=env.name if env else "",
                                  env_color=registry.color_of(env) if env else "",
                                  env_badge=badge_text(env) if env else "", file_backed=False))
    return result
