"""Fail-closed compatibility ports for the retired terminal password heuristic.

Terminal output cannot prove an account-password change. The legacy patterns
remain import-compatible; they never authorize secret capture or persistence.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional


_CURRENT_PASSWORD_RE = re.compile(
    r"(?:\bcurrent\b|\bold\b|\bexisting\b|\(current\)).*\b(?:unix\s+)?password\s*[:：]?\s*$",
    re.IGNORECASE,
)
_NEW_PASSWORD_RE = re.compile(
    r"(?:\benter\s+)?\bnew\b(?:\s+\S+){0,3}\s+\bpassword\b|"
    r"\bnew\s+unix\s+password\b|"
    r"\bchoose\s+a\s+new\s+password\b",
    re.IGNORECASE,
)
_RETYPE_PASSWORD_RE = re.compile(
    r"(?:\bretype\b|\bre-enter\b|\breenter\b|\brepeat\b|\bconfirm\b|\bverify\b)"
    r".*\b(?:new\s+)?(?:unix\s+)?password\b",
    re.IGNORECASE,
)
_SUCCESS_RE = re.compile(
    r"password\s+(?:updated|changed)(?:\s+successfully)?|"
    r"password\s+change(?:d)?\s+(?:complete|successful)|"
    r"all\s+authentication\s+tokens\s+updated\s+successfully|"
    r"authentication\s+tokens\s+updated\s+successfully|"
    r"the\s+password\s+has\s+been\s+changed",
    re.IGNORECASE,
)
_FAILURE_RE = re.compile(
    r"password\s+unchanged|"
    r"passwords?\s+do\s+not\s+match|"
    r"mismatch|"
    r"bad\s+password|"
    r"authentication\s+token\s+manipulation\s+error|"
    r"try\s+again",
    re.IGNORECASE,
)
_EXPIRATION_RE = re.compile(
    r"password\s+(?:has\s+)?expired|"
    r"password\s+change\s+required|"
    r"must\s+change\s+(?:your\s+)?password|"
    r"required\s+to\s+change\s+(?:your\s+)?password|"
    r"you\s+are\s+required\s+to\s+change\s+your\s+password|"
    r"changing\s+password\s+for\b",
    re.IGNORECASE,
)


@dataclass(repr=False)
class PasswordChangeTracker:
    """Retain no terminal input; structured, verified change events are unavailable."""

    state: str = "idle"
    _buffer: str = ""
    _pending_new: Optional[str] = None
    _candidate: Optional[str] = None
    _inferred_entries: list[str] | None = None

    @property
    def pending_candidate(self) -> Optional[str]:
        return None

    @property
    def watching_output(self) -> bool:
        return False

    def reset(self) -> None:
        self.state = "idle"
        self._buffer = ""
        self._pending_new = None
        self._candidate = None
        self._inferred_entries = None

    def observe_output(self, output: str) -> Optional[str]:
        """Untrusted terminal text never establishes remote change success."""
        self.reset()
        return None

    def observe_input(self, output: str, data: str) -> Optional[str]:
        """Do not capture input, including matching new/retype conversations."""
        self.reset()
        return None

    def _finish_entry(self) -> Optional[str]:
        self.reset()
        return None

    def _prompt_kind(self, output: str) -> Optional[str]:
        return None
