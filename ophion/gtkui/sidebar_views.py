"""Sidebar destinations; tool pages are deliberately not inventory projections."""
from __future__ import annotations

from enum import Enum


class SidebarViewId(str, Enum):
    FOLDERS = "folders"
    ENVIRONMENTS = "environment"
    FAVORITES = "favorites"
    TAGS = "tags"
    MACROS = "macros"

    def __str__(self) -> str:
        return self.value
