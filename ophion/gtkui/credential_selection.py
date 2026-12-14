"""Metadata-only selection projection; no credential service or secret access."""
from __future__ import annotations

from collections.abc import Sequence

from .quick_connect import CredentialChoice


class CredentialSelection:
    """One effective ID, independent of search results and native cursor position."""

    def __init__(self) -> None:
        self.choices: tuple[CredentialChoice, ...] = ()
        self.selected_id = ""
        self.query = ""
        self.eligible = True

    @property
    def selected(self) -> CredentialChoice | None:
        return next((choice for choice in self.choices if choice.id == self.selected_id), None)

    def replace(self, choices: Sequence[CredentialChoice]) -> bool:
        rows = tuple(choices)
        ids = [row.id for row in rows]
        if any(not value for value in ids) or len(set(ids)) != len(ids):
            raise ValueError("Credential choices require unique, nonempty IDs")
        self.choices = rows
        invalidated = bool(self.selected_id and self.selected is None)
        if invalidated:
            self.clear()
        return invalidated

    def select(self, credential_id: str) -> bool:
        if not self.eligible or not any(row.id == credential_id for row in self.choices):
            return False
        self.selected_id = credential_id
        return True

    def clear(self) -> None:
        self.selected_id = ""

    def set_eligible(self, eligible: bool) -> bool:
        invalidated = bool(self.selected_id and not eligible)
        self.eligible = eligible
        if not eligible:
            self.clear()
        return invalidated

    def matches(self, name: str, username: str) -> bool:
        needle = self.query.strip().casefold()
        return self.eligible and (not needle or needle in name.casefold() or needle in username.casefold())

    def visible(self) -> tuple[CredentialChoice, ...]:
        return tuple(row for row in self.choices if self.matches(row.name, row.username))
