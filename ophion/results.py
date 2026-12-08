"""``Result``: an ``(ok, message)`` pair with an optional ``code`` (refactor phase 5; for new code only).

The inventory managers return plain ``(ok, message)`` tuples, and callers unpack, compare and index them.
``Result`` **is** such a tuple (a ``tuple`` subclass of exactly two items), so all of that keeps working:

    ok, message = result        result == (True, "Created.")        result[0]

``code`` is an optional machine-readable reason (``""`` by default). It is not part of the tuple, so it does
not change equality, hashing or unpacking. Existing return values are unchanged; a ``Result`` is only ever made
by new code.
"""

from __future__ import annotations

from typing import Any, Tuple


class Result(Tuple[bool, str]):
    """``(ok, message)`` plus ``code``; equal to the plain tuple with the same two items."""

    code: str

    def __new__(cls, ok: bool, message: str = "", code: str = "") -> "Result":
        result = super().__new__(cls, (bool(ok), message))
        result.code = code
        return result

    @property
    def ok(self) -> bool:
        return self[0]

    @property
    def message(self) -> str:
        return self[1]

    def __getnewargs__(self) -> Tuple[Any, ...]:  # copy / pickle keep the code
        return (self[0], self[1], self.code)

    def __repr__(self) -> str:
        code = f", code={self.code!r}" if self.code else ""
        return f"Result({self[0]!r}, {self[1]!r}{code})"

    @classmethod
    def success(cls, message: str = "", code: str = "") -> "Result":
        return cls(True, message, code)

    @classmethod
    def failure(cls, message: str, code: str = "") -> "Result":
        return cls(False, message, code)


__all__ = ["Result"]
