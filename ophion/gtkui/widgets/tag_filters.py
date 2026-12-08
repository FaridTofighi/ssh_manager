"""Tag chips reuse the Environment chip interaction, without registry business rules."""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from ..i18n import _
from .environment_filters import EnvironmentFilters
from .icon_button import set_accessible_name


class TagFilters(EnvironmentFilters):
    def __init__(self) -> None:
        super().__init__()
        self.reset.set_tooltip_text(_("Clear tag filters"))
        set_accessible_name(self.reset, _("Clear tag filters"))

    def update(self, counts: Mapping[str, int], selected: Sequence[str]) -> None:
        self._updating = True
        try:
            # Tags overlap: summing counts would falsely count multi-tag hosts
            # more than once. The coordinator supplies the distinct header count.
            entries = [(None, _("All tags"), None, "")]
            entries.extend((name, name, counts.get(name, 0), "")
                           for name in sorted(set(counts) | set(selected), key=lambda name: (name.casefold(), name)))
            self._render_entries(entries, selected)
        finally:
            self._updating = False
