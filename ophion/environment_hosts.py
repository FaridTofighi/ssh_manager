"""Hosts and their environments: counts, unlisted values and rewrite plans (pure, GTK-free).

Everything here works on a *snapshot* — ``(host key, stored value)`` pairs taken on the main thread — so it can
run in a worker (``run_task``) without touching ``manager.tree``. The writes are applied on the main thread by
``ophion.gtkui.controllers.environment_writes``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, Iterator, List, Optional, Sequence, Tuple

from .environments import EnvironmentRegistry, fold

HostKey = Tuple[str, str, str]  # (parent, child, alias)
NONE_KEY = ""  # the count of hosts without an environment


@dataclass(frozen=True)
class HostValue:
    key: HostKey
    value: str  # metadata["environment"] as stored ("" when absent)


@dataclass(frozen=True)
class Change:
    key: HostKey
    old: str
    new: str  # "" removes the environment


@dataclass(frozen=True)
class _GuardedValue(HostValue):
    guard: object  # opaque immutable provenance; pure workers never dereference it


@dataclass(frozen=True)
class _GuardedChange(Change):
    guard: object


def _change(item: HostValue, new: str) -> Change:
    if isinstance(item, _GuardedValue):
        return _GuardedChange(item.key, item.value, new, item.guard)
    return Change(item.key, item.value, new)


def value_of(host: object) -> str:
    metadata = getattr(host, "metadata", None)
    value = metadata.get("environment", "") if isinstance(metadata, dict) else ""
    return str(value or "").strip()


def _snapshot_pairs(hosts: Iterable[object]) -> Iterator[Tuple[HostKey, str]]:
    """Extract the same immutable values for plain and guarded snapshots."""
    for host in hosts:
        yield ((str(getattr(host, "parent_group", "")), str(getattr(host, "child_group", "")),
                str(getattr(host, "alias", ""))), value_of(host))


def snapshot(hosts: Iterable[object]) -> List[HostValue]:
    """The pairs to hand to a worker (call on the main thread)."""

    return [HostValue(key, value) for key, value in _snapshot_pairs(hosts)]


def counts(values: Sequence[HostValue], registry: EnvironmentRegistry) -> Dict[str, int]:
    """Hosts per environment name (``NONE_KEY`` for no environment; unlisted values are not counted)."""

    result: Dict[str, int] = {}
    for item in values:
        if not item.value:
            result[NONE_KEY] = result.get(NONE_KEY, 0) + 1
            continue
        env = registry.resolve(item.value)
        if env is not None:
            result[env.name] = result.get(env.name, 0) + 1
    return result


def unlisted(values: Sequence[HostValue], registry: EnvironmentRegistry) -> List[Tuple[str, int]]:
    """Distinct values that match no environment, with their host counts (most used first).

    Spellings that differ only in case or spaces are one value (shown as the first spelling seen)."""

    seen: Dict[str, Tuple[str, int]] = {}
    for item in values:
        if item.value and registry.resolve(item.value) is None:
            text, count = seen.get(fold(item.value), (item.value, 0))
            seen[fold(item.value)] = (text, count + 1)
    return sorted(seen.values(), key=lambda pair: (-pair[1], fold(pair[0])))


def resolving_to(values: Sequence[HostValue], registry: EnvironmentRegistry, name: str) -> List[HostValue]:
    """The hosts whose value resolves to the environment called ``name``."""

    return [item for item in values if item.value and (env := registry.resolve(item.value)) is not None
            and fold(env.name) == fold(name)]


def rewrite(values: Sequence[HostValue], registry: EnvironmentRegistry, name: str, new: str) -> List[Change]:
    """Changes that set ``new`` on every host of environment ``name`` (as ``registry`` resolves it)."""

    return [_change(item, new) for item in resolving_to(values, registry, name) if item.value != new]


def canonical(values: Sequence[HostValue], registry: EnvironmentRegistry) -> List[Change]:
    """"Match environments to the list": hosts whose value resolves (by case, spaces or alias) but is not
    the environment's exact name."""

    changes = []
    for item in values:
        env = registry.resolve(item.value) if item.value else None
        if env is not None and item.value != env.name:
            changes.append(_change(item, env.name))
    return changes


def set_all(values: Sequence[HostValue], new: str, only: Optional[Iterable[HostKey]] = None) -> List[Change]:
    """Changes that set ``new`` on the given hosts (all when ``only`` is ``None``)."""

    keys = None if only is None else set(only)
    return [_change(item, new) for item in values
            if (keys is None or item.key in keys) and item.value != new]


__all__ = ["Change", "HostKey", "HostValue", "NONE_KEY", "canonical", "counts", "resolving_to", "rewrite",
           "set_all", "snapshot", "unlisted", "value_of"]
