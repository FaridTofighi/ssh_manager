"""Pure presentation values for the shared host chooser and command results."""

from __future__ import annotations

from typing import Iterable, Optional

from ..multirun import engine as R
from .i18n import _


def folder_paths(children: Iterable[str]) -> tuple[tuple[str, str, str], ...]:
    """Full path, parent path and display name, with shared ancestors created once.

    Inventory paths are already validated by their backend. Keep spelling and
    case exact; two leaves with the same name under different paths stay distinct.
    """
    folders: dict[str, tuple[str, str, str]] = {}
    for child in sorted(children, key=str.casefold):
        if not child:
            continue
        parts = child.split("/")
        for depth, label in enumerate(parts, start=1):
            path = "/".join(parts[:depth])
            folders.setdefault(path, (path, "/".join(parts[:depth - 1]), label))
    return tuple(folders.values())


def host_matches(search_text: str, tags: str, protocol: str, query: str,
                 tag: str, ssh_only: bool) -> bool:
    """Match the chooser's existing normalized metadata, never credentials."""
    needle = query.strip().lower()
    wanted_tag = tag.strip().lower()
    if needle and needle not in search_text:
        return False
    if wanted_tag and f",{wanted_tag}," not in tags:
        return False
    return not (ssh_only and protocol != "ssh")


def result_fields(result: Optional[R.HostResult]) -> tuple[tuple[str, str], ...]:
    """Explicit identity/status only; output, errors and transport objects stay out."""
    if result is None:
        return ()
    duration = f"{result.duration:.1f} s" if result.finished and result.status != R.SKIPPED else ""
    exit_code = "" if result.exit_code is None else str(result.exit_code)
    return ((_("Host"), result.alias), (_("Group"), result.group),
            (_("Status"), R.status_label(result)), (_("Exit"), exit_code), (_("Time"), duration))


def result_summary(results: Iterable[R.HostResult]) -> str:
    """Count actual engine states without conflating cancellation with failure."""
    counts: dict[str, int] = {}
    for result in results:
        counts[result.status] = counts.get(result.status, 0) + 1
    failed = sum(counts.get(status, 0) for status in R.FAILURES)
    states = ((_("Queued"), counts.get(R.QUEUED, 0)),
              (_("Running"), counts.get(R.RUNNING, 0)),
              (_("Succeeded"), counts.get(R.SUCCESS, 0)), (_("Failed"), failed),
              (_("Cancelled"), counts.get(R.CANCELLED, 0)), (_("Skipped"), counts.get(R.SKIPPED, 0)))
    return " · ".join(f"{label}: {count}" for label, count in states if count)
