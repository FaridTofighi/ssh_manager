"""Bounded OpenSSH configuration lexing, without shell interpretation or I/O.

Argument semantics follow portable OpenSSH misc.c argv_split and readconf.c
line processing (V_10_0_P2). This is not a directive/policy validator. In
particular, command directives must never be executed based on these tokens.
"""
from __future__ import annotations

from dataclasses import dataclass


_MAX_LINE = 1024 * 1024
_ERROR = "Invalid SSH configuration syntax."


class ConfigSyntaxError(ValueError):
    """Fixed public message with optional syntactically validated keyword."""

    def __init__(self, keyword: str | None = None) -> None:
        super().__init__(_ERROR)
        self.keyword = keyword


@dataclass(frozen=True, repr=False)
class Directive:
    keyword: str
    tokens: tuple[str, ...]
    raw_arguments: str


def _arguments(source: str) -> tuple[str, ...]:
    """Decode native arguments, stopping at a token-boundary comment."""
    end = len(source.rstrip(" \t"))
    index = 0
    tokens = []
    while index < end:
        if source[index] in " \t":
            index += 1
            continue
        if source[index] == "#":
            break
        quote = ""
        token = []
        while index < end:
            char = source[index]
            if char == "\\":
                following = source[index + 1] if index + 1 < end else ""
                if following and (following in "'\"\\" or (not quote and following == " ")):
                    index += 1
                    char = following
                token.append(char)
            elif not quote and char in " \t":
                break
            elif not quote and char in "'\"":
                quote = char
            elif char == quote:
                quote = ""
            else:
                token.append(char)
            index += 1
        if quote:
            raise ConfigSyntaxError()
        tokens.append("".join(token))
    return tuple(tokens)


def parse_line(line: str) -> Directive | None:
    """Parse one physical line without its newline; reject ambiguous boundaries.

    ``tokens`` reflect native trailing-whitespace trimming and comment parsing.
    ``raw_arguments`` also retains comments: native command and ProxyJump
    directives interpret the original remainder rather than decoded tokens.
    Keyword separators accept one optional equals sign. Missing values remain
    empty tokens for the caller's directive-specific validation. Keywords use
    the ordinary ASCII alphabet; quoted or otherwise unusual keywords reject.
    """
    if len(line) > _MAX_LINE or any((ord(char) < 32 and char != "\t") or 127 <= ord(char) <= 159
                                    or 0xD800 <= ord(char) <= 0xDFFF for char in line):
        raise ConfigSyntaxError()
    if len(line.encode('utf-8')) > _MAX_LINE:
        raise ConfigSyntaxError()
    start = len(line) - len(line.lstrip(" \t"))
    if start == len(line) or line[start] == "#":
        return None
    end = start
    while end < len(line) and line[end] not in " \t=":
        end += 1
    keyword = line[start:end]
    if not keyword or any(char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
                          for char in keyword):
        raise ConfigSyntaxError()
    index = end
    while index < len(line) and line[index] in " \t":
        index += 1
    if index < len(line) and line[index] == "=":
        index += 1
        while index < len(line) and line[index] in " \t":
            index += 1
    source = line[index:]
    try:
        tokens = _arguments(source)
    except ConfigSyntaxError:
        raise ConfigSyntaxError(keyword.lower()) from None
    return Directive(keyword.lower(), tokens, source)
