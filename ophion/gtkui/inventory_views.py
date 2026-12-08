"""Inventory presentation modes, independent of widgets and persisted inventory data."""

from __future__ import annotations

from enum import Enum


class InventoryView(str, Enum):
    """String enum compatible with the supported Python 3.10 runtime."""

    FOLDERS = "folders"
    ENVIRONMENTS = "environment"
    FAVORITES = "favorites"
    TAGS = "tags"

    def __str__(self) -> str:
        return self.value

    @classmethod
    def coerce(cls, value: object) -> InventoryView:
        """Unknown persisted modes safely retain the ordinary folder view."""

        raw = value.value if isinstance(value, Enum) else value
        try:
            return cls(raw)
        except (TypeError, ValueError):
            return cls.FOLDERS
