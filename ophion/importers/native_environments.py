"""Validated, pure Environment reconciliation for native imports.

Definitions live in settings, never in the inventory transaction. These values
describe the proposed after-commit change; creating a plan changes no registry.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import Enum
from typing import TYPE_CHECKING, Callable, Sequence

from ..environments import (
    MAX_ALIASES, MAX_ENVIRONMENTS, Environment, EnvironmentRegistry, EnvironmentSettings,
    fold, normalize_color, parse_environment,
)
from ..i18n import _

if TYPE_CHECKING:
    from .native import NativeJob


@dataclass(frozen=True)
class FileEnvironment(Environment):
    """A validated definition supplied by an export, without application safety preferences."""


class EnvironmentPolicy(str, Enum):
    ADD_MISSING = "add_missing"
    UPDATE_EXISTING = "update_existing"
    SKIP = "skip"


@dataclass
class EnvPlan:
    add: list[Environment] = field(default_factory=list)
    update: list[Environment] = field(default_factory=list)
    keep: list[Environment] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    host_value_map: dict[str, str] = field(default_factory=dict)
    final: tuple[Environment, ...] = ()


@dataclass(kw_only=True)
class EnvironmentDocument:
    environments: list[FileEnvironment] = field(default_factory=list)


@dataclass(frozen=True, kw_only=True)
class EnvironmentImportOptions:
    import_environments: bool = True
    environment_policy: EnvironmentPolicy = EnvironmentPolicy.ADD_MISSING


@dataclass(kw_only=True)
class EnvironmentImportPlan:
    local_environments: tuple[Environment, ...] = ()


@dataclass(kw_only=True)
class EnvironmentImportChanges:
    environments_to_add: list[Environment] = field(default_factory=list)
    environments_to_update: list[Environment] = field(default_factory=list)
    environment_hosts_mapped: int = 0
    environment_hosts_unlisted: int = 0
    environment_plan: EnvPlan = field(default_factory=EnvPlan)
    environment_original: tuple[Environment, ...] = ()


def read_environments(value: object, warn: Callable[[str], None]) -> list[FileEnvironment]:
    """Use the settings validator, with bounded diagnostics containing positions only."""
    if value is None:
        return []
    if not isinstance(value, list):
        warn(_("Environment definitions are not a list; left out."))
        return []
    result = []
    taken: set[str] = set()
    for index, raw in enumerate(value[:MAX_ENVIRONMENTS]):
        env = parse_environment(raw, f"import entry {index + 1}")
        if env is None or fold(env.name) in taken:
            warn(_("Environment entry {n} is invalid or duplicated; left out.").format(n=index + 1))
            continue
        aliases = tuple(a for a in env.aliases if fold(a) not in taken)
        # The shared validator repairs malformed optional fields; make that repair visible.
        expected = env.to_dict()
        raw_aliases = raw.get("aliases", [])
        repaired = (not isinstance(raw.get("protected", False), bool)
                    or bool(raw.get("color")) and not normalize_color(raw.get("color"))
                    or not isinstance(raw_aliases, list)
                    or len(aliases) != len(raw_aliases)
                    or raw.get("badge", "") != expected["badge"])
        if repaired:
            warn(_("Environment entry {n} has invalid or duplicate optional fields; cleaned.").format(n=index + 1))
        env = FileEnvironment(env.name, env.color, env.badge, env.protected, aliases)
        result.append(env)
        taken.update(env.keys())
    if len(value) > MAX_ENVIRONMENTS:
        warn(_("Too many environment definitions; only the first {n} entries were read.").format(n=MAX_ENVIRONMENTS))
    return result


def plan_environments(file_envs: Sequence[Environment], local_envs: Sequence[Environment],
                      policy: EnvironmentPolicy) -> EnvPlan:
    """Local names stay canonical; protection can only increase through a file.

    An incoming definition matching several local identities is ambiguous and
    is left out. Existing aliases always survive; excess incoming aliases are
    reported instead of silently displacing local ones.
    """
    plan = EnvPlan()
    final = list(local_envs)
    original = {env.name: env for env in local_envs}
    mapped: dict[str, str] = {}
    matched: set[str] = set()
    for incoming in file_envs:
        keys = set(incoming.keys())
        matches = [i for i, env in enumerate(final) if keys.intersection(env.keys())]
        if len(matches) > 1:
            plan.conflicts.append(_("Environment “{name}” matches several local definitions; kept local definitions.")
                                  .format(name=incoming.name))
            continue
        if matches:
            index = matches[0]
            local = final[index]
            matched.add(local.name)
            if policy is EnvironmentPolicy.UPDATE_EXISTING:
                aliases = list(local.aliases)
                taken = {key for i, env in enumerate(final) if i != index for key in env.keys()}
                seen = set(local.keys())
                for alias in (incoming.name, *incoming.aliases):
                    key = fold(alias)
                    if key in seen:
                        continue
                    if key in taken or len(aliases) >= MAX_ALIASES:
                        plan.conflicts.append(_("Environment “{name}”: an incoming alias could not be added.")
                                              .format(name=local.name))
                        continue
                    aliases.append(alias)
                    seen.add(key)
                final[index] = replace(local, color=incoming.color, badge=incoming.badge,
                                       protected=local.protected or incoming.protected, aliases=tuple(aliases))
            for key in keys:
                mapped.setdefault(key, local.name)
        elif policy is not EnvironmentPolicy.SKIP:
            if len(final) >= MAX_ENVIRONMENTS:
                plan.conflicts.append(_("Environment “{name}” skipped: the list is limited to {n} (TOO_MANY).")
                                      .format(name=incoming.name, n=MAX_ENVIRONMENTS))
                continue
            final.append(Environment(incoming.name, incoming.color, incoming.badge,
                                     incoming.protected, incoming.aliases))
            for key in keys:
                mapped.setdefault(key, incoming.name)
    plan.final = tuple(final)
    plan.add = [env for env in final if env.name not in original]
    plan.update = [env for env in final if env.name in original and env != original[env.name]]
    plan.keep = [env for env in final if env.name in matched and env.name in original and env == original[env.name]]
    plan.host_value_map = mapped
    # Direct final names/aliases take precedence over ambiguous spellings from the file.
    for env in final:
        for key in env.keys():
            plan.host_value_map[key] = env.name
    return plan


def prepare_job(job: NativeJob) -> NativeJob:
    """Decorate only the hosts that will actually be written, after conflict mapping."""
    options = job.plan.options
    policy = options.environment_policy if options.import_environments else EnvironmentPolicy.SKIP
    plan = plan_environments(job.plan.document.environments, job.plan.local_environments, policy)
    job.environment_plan = plan
    job.environment_original = job.plan.local_environments
    job.environments_to_add = plan.add
    job.environments_to_update = plan.update
    registry = EnvironmentRegistry(EnvironmentSettings(items=list(plan.final)))
    entries = [entry for _path, entry, _host in job.inserts] + [entry for entry, _host in job.updates]
    for entry in entries:
        if not options.import_environments:
            entry.metadata.pop("environment", None)
            continue
        value = entry.metadata.get("environment", "")
        canonical = plan.host_value_map.get(fold(value))
        if canonical:
            entry.metadata["environment"] = canonical
            job.environment_hosts_mapped += 1
        elif value and registry.resolve(value) is None:
            job.environment_hosts_unlisted += 1
    return job


def transfer_fields(job: NativeJob) -> dict:
    return {name: getattr(job, name) for name in EnvironmentImportChanges.__dataclass_fields__}


def review_lines(job: NativeJob) -> list[str]:
    plan = job.environment_plan
    lines = []
    for label, definitions in ((_("Will be added"), plan.add), (_("Will be updated"), plan.update),
                               (_("Kept locally"), plan.keep)):
        for env in definitions:
            lines.append(_("{action}: {name} · {color} · {protection}").format(
                action=label, name=env.name, color=env.color or _("Automatic colour"),
                protection=_("Protected") if env.protected else _("Not protected")))
    lines.extend(plan.conflicts)
    if job.environment_hosts_unlisted:
        lines.append(_("{n} hosts use an environment that is not in any list; kept as text. "
                       "Use Settings → Environments → Add environments found in hosts…")
                     .format(n=job.environment_hosts_unlisted))
    return lines
