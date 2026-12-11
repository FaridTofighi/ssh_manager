"""Pure metadata projections for key and tunnel management surfaces."""

from __future__ import annotations

from collections import Counter
from typing import Iterable, Sequence

from .i18n import _, ngettext


def key_matches(row: Sequence[str], query: str) -> bool:
    """Search only the ten-column public metadata row, never a key object."""
    needle = query.strip().casefold()
    return not needle or needle in " ".join(row[1:]).casefold()


def key_fields(row: Sequence[str]) -> tuple[tuple[str, str], ...]:
    return tuple((label, row[index] or "—") for label, index in (
        (_("Name"), 1), (_("Type"), 2), (_("SHA256 fingerprint"), 3),
        (_("Comment"), 4), (_("Passphrase"), 5), (_("Public key file"), 6),
        (_("Used by"), 7), (_("File"), 8), (_("Details"), 9)))


def tunnel_matches(fields: Sequence[str], query: str, state: str, state_filter: str = "") -> bool:
    """Filter configured metadata and actual runtime state without touching an engine."""
    needle = query.strip().casefold()
    return (not state_filter or state == state_filter) and (not needle or needle in " ".join(fields).casefold())


def tunnel_summary(states: Iterable[str], shown: int) -> str:
    counts = Counter(states)
    total = sum(counts.values())
    parts = [ngettext("{n} forward", "{n} forwards", total).format(n=total)]
    if shown != total:
        parts.append(_("{n} shown").format(n=shown))
    labels = (("active", _("Active")), ("starting", _("Starting")),
              ("reconnecting", _("Reconnecting")), ("failed", _("Failed")), ("stopped", _("Stopped")))
    for state, label in labels:
        if counts[state]:
            parts.append(_("{state}: {n}").format(state=label, n=counts[state]))
    unknown = total - sum(counts[state] for state, _label in labels)
    if unknown:
        parts.append(_("Other states: {n}").format(n=unknown))
    return " · ".join(parts)
