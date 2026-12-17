"""Local search over authoritative host fields and the current inventory projection.

Group fields use the parent and slash-separated child keys of the inventory, never
filesystem paths or virtual group labels. Notes, arbitrary metadata, command options
and tooltips are excluded. The effective hostname defaults to the SSH alias when
HostName is absent. This fallback satisfies a hostname selector while ordinary
search retains alias rank for an alias-only entry.
"""
from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass, replace
from typing import Callable, Iterable, Sequence

from ... import protocols
from ...config import HostEntry
from ...environments import Environment
from ..constants import RowKind
from ..i18n import _, ngettext
from ..inventory_view_state import host_identity
from .env_grouping import RowKey, view_key
from .tree_controller import SHARED_PREFIX, TreeRow

_FIELDS = frozenset("ip name hostname alias group env tag user protocol".split())
_GROUPS = {RowKind.PARENT, RowKind.CHILD, RowKind.CHILD_FOLDER}
_LABELS = {"ip": "IP", "hostname": "Hostname", "user": "User", "tag": "Tag",
           "env": "Environment", "jump": "Jump host", "protocol": "Protocol", "address": "Address", "port": "Port", "tag-list": "Tags", "group": "Group"}
_SELECTOR = re.compile(r"([a-zA-Z][a-zA-Z0-9_-]*):")
Ranges = tuple[tuple[int, int], ...]


def _address(value: str) -> str:
    if value.startswith("[") and value.endswith("]"):
        value = value[1:-1]
    if ":" not in value and value.count(".") != 3:
        return ""
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        return ""


@dataclass(frozen=True)
class _Term:
    field: str
    value: str
    exact: bool
    ip: str


def _parse(text: str, exact: bool) -> tuple[list[_Term], str]:
    terms = []
    pos = 0
    while pos < len(text):
        if text[pos].isspace():
            pos += 1
            continue
        field = ""
        selector = _SELECTOR.match(text, pos)
        if selector:
            key = selector[1].lower()
            if key in _FIELDS:
                field, pos = key, selector.end()
            else:
                end = selector.end()
                while end < len(text) and not text[end].isspace():
                    end += 1
                token = text[pos:end]
                if not (_address(token) or token.partition(":")[2].isdecimal()
                        or token.startswith(("ssh://", "sftp://", "ftp://", "ftps://", "rdp://"))):
                    return [], _("Unknown search field.")
        quoted = text[pos:pos + 1] == '"'
        if quoted:
            end = text.find('"', pos + 1)
            if end == -1:
                return [], _("Close the quotation marks.")
            value, pos = text[pos + 1:end].strip(), end + 1
            if pos < len(text) and not text[pos].isspace():
                return [], _("Separate search terms with spaces.")
        else:
            start = pos
            while pos < len(text) and not text[pos].isspace():
                pos += 1
            value = text[start:pos]
            if '"' in value:
                return [], _("Quote the entire search value.")
        if not value:
            return [], _("Enter a search value.")
        terms.append(_Term(field, value.casefold(), exact or quoted, _address(value)))
    return terms, ""


@dataclass(frozen=True)
class Match:
    subtitle: str
    primary_ranges: Ranges
    secondary_ranges: Ranges
    favorite: bool


@dataclass
class Results:
    rows: list[TreeRow]
    count: int
    error: str
    matches: dict[tuple, Match]
    group_matches: frozenset[RowKey]


def _ranges(text: str, needles: list[str]) -> Ranges:
    """Convert offsets in casefolded text back to half-open character offsets."""
    if not needles:
        return ()
    folded = text.casefold()
    positions = range(len(text)) if len(folded) == len(text) else [
        index for index, ch in enumerate(text) for _ in ch.casefold()
    ]
    spans = []
    for needle in set(needles):
        start = folded.find(needle)
        while start >= 0:
            end = start + len(needle)
            spans.append((positions[start], positions[end - 1] + 1))
            start = folded.find(needle, end)
    return _merge_ranges(spans)


def _merge_ranges(spans: list[tuple[int, int]]) -> Ranges:
    merged: list[tuple[int, int]] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = merged[-1][0], max(merged[-1][1], end)
        else:
            merged.append((start, end))
    return tuple(merged)


def _path(parent: str, child: str) -> list[str]:
    return [part for part in [parent, *child.split("/")] if part]


_HOP = re.compile(r"(?:ssh://)?(?:[\w.-]+@)?(?:[\w.-]+|\[[\da-fA-F:.]+(?:%[\w.-]+)?\])(?::\d+)?")


def _jump_fields(raw: str) -> Iterable[str]:
    # Only complete, credential-free OpenSSH jump lists are eligible.
    hops = raw.split(",")
    if all(_HOP.fullmatch(hop.strip()) for hop in hops):
        yield from (hop.strip() for hop in hops)
        if len(hops) > 1:
            yield raw


def _group_values(parent: str, child: str) -> list[str]:
    parts = _path(parent, child)
    return list(dict.fromkeys([*parts, child, "/".join(parts)]))


def _identity_values(host: HostEntry, need_ip: bool, hostname_selector: bool):
    configured = host.option("hostname", "host")
    hostname = configured or (host.alias if protocols.is_ssh(host) else "")
    # Imported address fields may contain userinfo or command text.
    if _UNSAFE_HOST.search(hostname):
        hostname = ""
    fields = [("alias", host.alias)]
    if hostname and (configured or hostname_selector):
        fields.append(("hostname" if configured else "effective-hostname", hostname))
    if need_ip and _address(hostname):
        fields.insert(0, ("ip", hostname))
    return hostname, fields


_UNSAFE_HOST = re.compile(r"[\s@/?]")


def _metadata_values(host, user, resolve, hostname, compound, need_port):
    if user:
        yield "user", user
    protocol = protocols.protocol_of(host)
    yield "protocol", protocol
    tags = host.option("tags") or ""
    if "," in tags:
        yield "tag-list", tags
    for tag in tags.split(","):
        yield "tag", tag.strip()
    raw = str(host.metadata.get("environment") or "").strip()
    if raw:
        env = resolve(raw)
        for value in dict.fromkeys((raw, env.name, *env.aliases) if env else (raw,)):
            yield "env", value
    route = host.option("proxyjump", "proxy_jump", "jump_host")
    if route:
        for jump in _jump_fields(route):
            yield "jump", jump
    port = host.option("port") if need_port else None
    if port and port.isdecimal():
        yield "port", port
    if not compound:
        return
    target = f"[{hostname}]" if ":" in hostname and not hostname.startswith("[") else hostname
    if hostname and port and port.isdecimal():
        yield "address", f"{target}:{port}"
    if hostname and user:
        yield "address", f"{user}@{target}"
        if port and port.isdecimal():
            yield "address", f"{user}@{target}:{port}"
    if hostname:
        authority = (f"{user}@" if user else "") + target
        yield "address", f"{protocol}://{authority}" + (f":{port}" if port and port.isdecimal() else "")


def _priority(term: _Term, field: str, value: str) -> int | None:
    if field == "effective-hostname":
        if term.field != "hostname":
            return None
        field = "hostname"
    if term.field and field != ("alias" if term.field == "name" else term.field):
        return None
    if field == "ip" and term.ip:
        if _address(value) == term.ip:
            return 0
        if term.field:
            return None
    folded = value.casefold()
    equal = folded == term.value
    if (term.exact and not equal) or term.value not in folded:
        return None
    if field in ("ip", "hostname", "alias"):
        if equal:
            return 2 if field == "alias" else 1
        return 3 if folded.startswith(term.value) else 4
    return 6 if field == "group" else 5


def _visible_path(parent: str, child: str) -> tuple[str, list[str]]:
    parts = _path(parent, child)
    return ("… / ", parts[-3:]) if len(parts) > 4 else ("", parts)


def _breadcrumb(parent: str, child: str, group_hits: list[tuple[str, str]]):
    lead, visible = _visible_path(parent, child)
    text = lead + " / ".join(visible)
    spans = []
    for source, needle in group_hits:
        if "/" in source:
            if "/" in needle:
                spans.extend(_ranges(text, [needle.replace("/", " / ")]))
            continue
        offset = len(lead)
        for part in visible:
            if part == source:
                spans.extend((offset + a, offset + b) for a, b in _ranges(part, [needle]))
            offset += len(part) + len(" / ")
    return text, _merge_ranges(spans)


def _match(terms: list[_Term], fields: list[tuple[str, str]], parent: str, child: str):
    scores = []
    hits: list[tuple[str, str, str]] = []
    for term in terms:
        best = None
        for field, value in fields:
            priority = _priority(term, field, value)
            if priority is None:
                continue
            if best is None or priority < best:
                best = priority
            hits.append(("hostname" if field == "effective-hostname" else field, value, term.value))
        if best is None:
            return None
        scores.append(best)

    # Prefer relevant address/metadata when a term cannot be explained by the
    # visible alias or breadcrumb. Highlight only within the matching field.
    primary = [needle for field, _, needle in hits if field == "alias"]
    context = next(((field, value) for field, value, needle in hits
                    if field != "group" and field in _LABELS and needle not in primary), None)
    group_hits = [(value, needle) for field, value, needle in hits if field == "group"]
    path, path_ranges = _breadcrumb(parent, child, group_hits)
    if context is None and group_hits and not path_ranges and not primary:
        context = "group", group_hits[0][0]
    prefix = ""
    secondary: list[tuple[int, int]] = []
    if context:
        field, value = context
        label = _(_LABELS[field]) + ": "
        prefix = label + value + (" · " if path else "")
        needles = [needle for key, text, needle in hits if (key, text) == context]
        if field == "ip" and not any(needle in value.casefold() for needle in needles):
            # Different spellings of the same normalized address match the whole field.
            needles = [value.casefold()]
        secondary.extend((len(label) + a, len(label) + b) for a, b in _ranges(value, needles))
    secondary.extend((len(prefix) + a, len(prefix) + b) for a, b in path_ranges)
    rank = tuple(sorted(scores, reverse=True))
    return rank, prefix + path, primary, tuple(secondary)


def _ordinary_alias_hit(term: _Term, rank: int, fields: list[tuple[str, str]], parent: str, child: str):
    # A literal without a slash or whitespace cannot span two path components.
    # Skip synthetic ellipses. The complete visible path needs just one scan.
    lead, visible = _visible_path(parent, child)
    path = " / ".join(visible)
    ranges = _ranges(path, [term.value]) if term.value in path.casefold() else ()
    if lead:
        ranges = tuple((len(lead) + a, len(lead) + b) for a, b in ranges)
    for field, value in fields:
        if field != "alias":
            other = _priority(term, field, value)
            if other is not None:
                rank = min(rank, other)
    return (rank,), lead + path, [term.value], ranges


class SearchQuery:
    """One search pass. Discard after rebuilding so edits cannot reuse prior matches."""

    def __init__(self, query: str, exact: bool, *, environment: Callable[[str], Environment | None],
                 username: Callable[[HostEntry], str], favorite: Callable[[HostEntry], bool]):
        self._terms, self.error = _parse(query, exact)
        self._need_ip = any(term.ip or term.field == "ip" for term in self._terms)
        self._hostname_selector = any(term.field == "hostname" for term in self._terms)
        self._compound = any(not term.field and any(c in term.value for c in "@:") for term in self._terms)
        self._need_port = self._compound or any(not t.field and t.value.isdecimal() for t in self._terms)
        self._ordinary = None
        if len(self._terms) == 1:
            term = self._terms[0]
            if not term.field and not term.exact and "/" not in term.value:
                self._ordinary = term
        self._environment = environment
        self._username = username
        self._favorite = favorite
        self._matched: dict[tuple, tuple[tuple, Match]] = {}

    def accept_host(self, host: HostEntry, parent: str, child: str, shared: bool, display_user: str) -> bool:
        if self.error:
            return False
        parent = parent.removeprefix(SHARED_PREFIX) if shared else parent
        identity = host_identity(host, shared=shared)
        if identity not in self._matched:
            hostname, fields = _identity_values(host, self._need_ip, self._hostname_selector)
            term = self._ordinary
            alias_rank = _priority(term, "alias", host.alias) if term else None
            if term and alias_rank is not None:
                hit = _ordinary_alias_hit(term, alias_rank, fields, parent, child)
            else:
                if term or not all(_priority(t, "alias", host.alias) is not None for t in self._terms):
                    fields.extend(_metadata_values(host, display_user, self._environment, hostname,
                                                   self._compound, self._need_port))
                fields.extend(("group", value) for value in _group_values(parent, child))
                hit = _match(self._terms, fields, parent, child)
            if hit is None:
                return False
            rank, subtitle, primary, secondary = hit
            self._matched[identity] = (rank, Match(subtitle, _ranges(host.alias, primary), secondary,
                                                   not shared and self._favorite(host)))
        return True

    def accept_group(self, parent: str, child: str) -> bool:
        """Test a real inventory group path; the caller supplies the source parent."""
        if not self._terms or self.error:
            return False
        if self._ordinary:
            needle = self._ordinary.value
            return needle in parent.casefold() or needle in child.casefold()
        values = _group_values(parent, child)
        return all(any(_priority(term, "group", value) is not None for value in values) for term in self._terms)

    def project(self, rows: Sequence[TreeRow], tree_mode: bool) -> Results:
        matches = {}
        ranked = {}
        groups = set()

        def visit(row: TreeRow) -> TreeRow | None:
            if row.kind is RowKind.HOST:
                host = row.host
                if host is None:
                    return None
                identity = host_identity(host, shared=row.shared)
                if identity not in self._matched and not self.accept_host(
                    host, row.parent, row.child, row.shared, self._username(host)
                ):
                    return None
                rank, info = self._matched[identity]
                ranked.setdefault(identity, (rank, row))
                matches[identity] = info
                return row
            children = [part for child in row.children if (part := visit(child)) is not None]
            parent = row.parent.removeprefix(SHARED_PREFIX) if row.shared else row.parent
            direct = row.kind in _GROUPS and self.accept_group(parent, row.child)
            if direct:
                groups.add(view_key(row))
            if tree_mode and (children or direct):
                count = sum(1 if child.kind is RowKind.HOST else child.count for child in children)
                tooltip = ngettext("{n} host", "{n} hosts", count).format(n=count)
                return replace(row, children=children, count=count, tooltip=tooltip)
            return None

        roots = [] if self.error else [part for row in rows if (part := visit(row)) is not None]
        if not tree_mode:
            ordered = sorted(ranked.items(), key=lambda item: (item[1][0], item[1][1].text.casefold(), item[0]))
            roots = [row for _, (_, row) in ordered]
        return Results(roots, len(ranked), self.error, matches, frozenset(groups))


def project(rows: Sequence[TreeRow], query: str, exact: bool, tree_mode: bool, *,
            environment, username, favorite) -> Results:
    """Convenience entry point when scoped rows already exist."""
    return SearchQuery(query, exact, environment=environment, username=username, favorite=favorite).project(rows, tree_mode)
