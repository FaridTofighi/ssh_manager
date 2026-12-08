"""Additive Environment export fields and document decoration, without GTK.

Keyword-only base fields preserve the positional constructors and size contracts
of the existing export option/report dataclasses.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Callable, Iterator, Optional, Sequence

from ..environments import Environment, EnvironmentRegistry, EnvironmentSettings
from ..i18n import _
from ..native_format import integrity_hash

if TYPE_CHECKING:
    from .native import ExportOptions, ExportReport


@dataclass(frozen=True, kw_only=True)
class EnvironmentExportOptions:
    environments: bool = True


@dataclass(kw_only=True)
class EnvironmentExportReport:
    environments: int = 0
    hosts_unlisted_environment: int = 0
    hosts_environment_omitted: int = 0


def _hosts(groups: Sequence[dict[str, Any]]) -> Iterator[dict[str, Any]]:
    for group in groups:
        yield from group.get("hosts", ())
        yield from _hosts(group.get("children", ()))


def attach_environments(document: dict[str, Any], report: ExportReport, options: ExportOptions,
                        environments: Optional[Sequence[Environment]],
                        normalize_color: Callable[[Any], Optional[str]]) -> dict[str, Any]:
    """Decorate an already audited document; no definitions means legacy bytes.

    Definition fields are names/styles, not host option keys. The existing host
    secret audit has already run and is not applied to definition names.
    """
    if environments is None and options.environments:
        return document

    if not options.environments:
        for host in _hosts(document["groups"]):
            metadata = host.get("metadata", {})
            if "environment" in metadata:
                metadata.pop("environment")
                report.hosts_environment_omitted += 1
                if not metadata:
                    host.pop("metadata", None)
    if environments is not None:
        registry = EnvironmentRegistry(EnvironmentSettings(items=list(environments)))
        used = set()
        report.hosts_unlisted_environment = 0
        for host in _hosts(document["groups"]):
            value = host.get("metadata", {}).get("environment", "")
            resolved = registry.resolve(value)
            if resolved is not None:
                used.add(resolved.name)
            elif value:
                report.hosts_unlisted_environment += 1
        definitions = []
        if options.environments:
            for env in registry.items:
                if document["scope"] != "all" and env.name not in used:
                    continue
                color = normalize_color(env.color) if env.color else None
                if color:
                    report.colors += 1
                elif env.color:
                    report.colors_invalid += 1
                definitions.append({"name": env.name, "color": color or "", "badge": env.badge,
                                    "protected": env.protected, "aliases": list(env.aliases)})
        report.environments = len(definitions)
        document["options"]["environments"] = options.environments
        # Keep the specified insertion order without moving any legacy keys.
        document = {key: value for key, value in document.items() if key != "environments"}
        if options.environments:
            ordered = {}
            for key, value in document.items():
                ordered[key] = value
                if key == "credentials":
                    ordered["environments"] = definitions
            document = ordered
    document["integrity"] = {"sha256": integrity_hash(document)}
    return document


def report_lines(report: ExportReport) -> list[str]:
    lines = [_("Environments: {n}").format(n=report.environments)]
    if report.hosts_unlisted_environment:
        lines.append(_("Hosts whose environment is not in the list: {n} (their text is exported as it is)")
                     .format(n=report.hosts_unlisted_environment))
    if report.hosts_environment_omitted:
        lines.append(_("Host environment assignments omitted: {n}").format(n=report.hosts_environment_omitted))
    return lines
