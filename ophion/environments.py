"""Environments (Production, Staging, …): defined once in Settings, referenced by hosts (GTK-free).

A host's environment is the **name** of an environment, stored as plain text in ``host.metadata["environment"]``
(both inventory backends, OpenSSH ``# meta`` lines, ``.ophion`` exports and the ``environment:`` filter already
carry that text). The list of environments, with their colour, badge, aliases and ``protected`` flag, lives in
``settings.json``:

* ``"environments"``: the list. Written only when it differs from the three seeded defaults, so a settings
  file that never changed them round-trips byte for byte. ``[]`` means "none, on purpose" and is never
  re-seeded.
* ``"environment_safety"``: the safety toggles (``docs/environments.md``). Written only when one of them
  differs from its default.

A stored value that matches no environment (old free text, an import, a deleted environment) is *unlisted*. It is
never rewritten or lost, and it is never protected. :class:`EnvironmentRegistry` holds the current settings,
answers :meth:`~EnvironmentRegistry.resolve` and notifies subscribers when the settings change.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass, field, fields, replace
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

LOGGER = logging.getLogger(__name__)

MAX_ENVIRONMENTS = 24
MAX_NAME = 32
MAX_BADGE = 4
MAX_ALIASES = 8
SETTINGS_KEY = "environments"
SAFETY_KEY = "environment_safety"
_COLOR_WITH_ALPHA = re.compile(r"^#[0-9A-Fa-f]{6}([0-9A-Fa-f]{2})?$")
# Automatic colours, in definition order (an environment with no colour of its own gets the one at its position).
PALETTE = ("#C62828", "#E0A100", "#2E7D32", "#1565C0", "#6A1B9A", "#00838F", "#AD1457", "#5D4037")


def fold(text: object) -> str:
    """The comparison key of a name or alias: NFC, trimmed, case-folded (works for Persian and other scripts)."""

    return unicodedata.normalize("NFC", str(text or "")).strip().casefold()


def _clean(text: object) -> str:
    return unicodedata.normalize("NFC", str(text or "")).strip()


def _has_control(text: str) -> bool:
    return any(unicodedata.category(ch) in ("Cc", "Cf") and ch != "‌" for ch in text)  # ZWNJ is a letter joiner


def normalize_color(value: object) -> str:
    """``#RRGGBB`` upper-case (an ``#RRGGBBAA`` value loses its alpha), else ``""``."""

    text = str(value or "").strip()
    if not _COLOR_WITH_ALPHA.match(text):
        return ""
    return text[:7].upper()


@dataclass(frozen=True)
class Environment:
    name: str  # the display name AND the value stored in host.metadata["environment"]
    color: str = ""  # "#RRGGBB", or "" for the automatic colour of its position
    badge: str = ""  # <= 4 characters, upper-case; "" = derived from the name
    protected: bool = False  # production-like: safety cues and confirmations
    aliases: Tuple[str, ...] = ()  # other spellings that resolve here

    def keys(self) -> Tuple[str, ...]:
        return (fold(self.name),) + tuple(fold(alias) for alias in self.aliases)

    def to_dict(self) -> Dict[str, Any]:
        return {"name": self.name, "color": self.color, "badge": self.badge, "protected": self.protected,
                "aliases": list(self.aliases)}


def badge_text(env: Environment) -> str:
    """The badge: its own, else the first letters of the name (at most 4), upper-case."""

    return (env.badge or "".join(ch for ch in env.name if not ch.isspace())).upper()[:MAX_BADGE]


DEFAULT_ENVIRONMENTS: Tuple[Environment, ...] = (
    Environment("Production", "#C62828", "PROD", True, ("prod", "prd", "live")),
    Environment("Staging", "#E0A100", "STG", False, ("stage", "stg", "uat", "preprod")),
    Environment("Development", "#2E7D32", "DEV", False, ("dev", "develop", "test", "qa", "local")),
)


def name_error(name: str) -> Optional[str]:
    """Why ``name`` cannot be an environment name (``None`` when it can)."""

    text = _clean(name)
    if not text:
        return "The name is required."
    if len(text) > MAX_NAME:
        return f"The name can have at most {MAX_NAME} characters."
    if _has_control(text):
        return "The name must not contain control characters."
    return None


def parse_environment(data: object, where: str = "an environment") -> Optional[Environment]:
    """An :class:`Environment` from JSON-like data, or ``None`` (with a warning) when it is unusable."""

    if not isinstance(data, Mapping):
        LOGGER.warning("environments: %s is not an object; it is left out", where)
        return None
    name = data.get("name")
    if not isinstance(name, str) or name_error(name):
        LOGGER.warning("environments: %s has no valid name; it is left out", where)
        return None
    name = _clean(name)
    color = normalize_color(data.get("color")) if isinstance(data.get("color"), str) else ""
    badge = data.get("badge")
    badge = _clean(badge).upper()[:MAX_BADGE] if isinstance(badge, str) and not _has_control(badge) else ""
    protected = data.get("protected") is True
    aliases: List[str] = []
    raw = data.get("aliases")
    seen = {fold(name)}
    for alias in raw if isinstance(raw, list) else []:
        if not isinstance(alias, str) or name_error(alias) or fold(alias) in seen:
            continue
        seen.add(fold(alias))
        aliases.append(_clean(alias))
        if len(aliases) == MAX_ALIASES:
            break
    return Environment(name, color, badge, protected, tuple(aliases))


def clean_list(items: Iterable[Optional[Environment]]) -> List[Environment]:
    """Drop entries whose name or alias is already taken (case-insensitively), and cut at the limit."""

    result: List[Environment] = []
    taken: Dict[str, str] = {}
    for env in items:
        if env is None:
            continue
        if fold(env.name) in taken:
            LOGGER.warning("environments: %r duplicates %r; it is left out", env.name, taken[fold(env.name)])
            continue
        aliases = tuple(a for a in env.aliases if fold(a) not in taken)
        if len(result) == MAX_ENVIRONMENTS:
            LOGGER.warning("environments: more than %d; the rest are left out", MAX_ENVIRONMENTS)
            break
        env = replace(env, aliases=aliases)
        for key in env.keys():
            taken[key] = env.name
        result.append(env)
    return result


@dataclass
class EnvironmentSettings:
    """The environments and the safety toggles (nested in ``AppSettings``, like ``MacroSettings``)."""

    items: List[Environment] = field(default_factory=lambda: list(DEFAULT_ENVIRONMENTS))
    mark_tabs: bool = True  # coloured bar + badge on session tabs of protected environments
    header_chip: bool = True  # environment chip in the session header (all listed environments)
    terminal_strip: bool = True  # coloured strip on top of protected terminals
    confirm_broadcast: bool = True  # before broadcasting to sessions that include protected hosts
    confirm_multirun: bool = True  # before Run Command when the targets include protected hosts
    confirm_connect: bool = False  # before connecting to a protected host

    # ---------------------------------------------------------------- json
    @classmethod
    def toggle_names(cls) -> Tuple[str, ...]:
        return tuple(f.name for f in fields(cls) if f.name != "items")

    @classmethod
    def from_dict(cls, items: object, safety: object = None) -> "EnvironmentSettings":
        """Validated settings (never raises): ``items`` is the ``environments`` list, ``safety`` the toggles."""

        settings = cls()
        if isinstance(items, list):
            settings.items = clean_list(parse_environment(entry, f"entry {index + 1}")
                                        for index, entry in enumerate(items))
        elif items is not None:
            LOGGER.warning("settings: environments must be a list; the defaults are used")
        if isinstance(safety, Mapping):
            for name in cls.toggle_names():
                value = safety.get(name)
                if isinstance(value, bool):
                    setattr(settings, name, value)
                elif value is not None:
                    LOGGER.warning("settings: environment_safety.%s must be true or false; the default is used", name)
        elif safety is not None:
            LOGGER.warning("settings: environment_safety must be a mapping; the defaults are used")
        return settings

    @classmethod
    def from_settings(cls, data: Mapping[str, Any]) -> "EnvironmentSettings":
        """From a whole settings file: no ``environments`` key → the seeded defaults."""

        return cls.from_dict(data.get(SETTINGS_KEY), data.get(SAFETY_KEY))

    def items_to_list(self) -> List[Dict[str, Any]]:
        return [env.to_dict() for env in self.items]

    def safety_to_dict(self) -> Dict[str, bool]:
        return {name: getattr(self, name) for name in self.toggle_names()}

    def write_into(self, payload: Dict[str, Any]) -> None:
        """Add the keys that differ from the defaults (a file that never changed them stays byte-identical)."""

        defaults = EnvironmentSettings()
        if self.items != defaults.items:
            payload[SETTINGS_KEY] = self.items_to_list()
        if self.safety_to_dict() != defaults.safety_to_dict():
            payload[SAFETY_KEY] = self.safety_to_dict()

    def copy(self) -> "EnvironmentSettings":
        return replace(self, items=list(self.items))


# ------------------------------------------------------------------ editing (pure; the Settings page uses them)
def rename(settings: EnvironmentSettings, old: str, new: str) -> EnvironmentSettings:
    """Rename ``old`` to ``new``; the old name becomes an alias, so no host is orphaned."""

    result = settings.copy()
    for index, env in enumerate(result.items):
        if fold(env.name) == fold(old):
            aliases = [a for a in env.aliases if fold(a) != fold(new)]
            if fold(old) != fold(new) and fold(old) not in {fold(a) for a in aliases}:
                aliases.insert(0, env.name)
            candidate = replace(env, name=_clean(new), aliases=tuple(aliases))
            problem = edit_error(settings, candidate, env)
            if problem:
                raise ValueError(problem)
            result.items[index] = candidate
    result.items = clean_list(result.items)
    return result


def edit_error(settings: EnvironmentSettings, env: Environment, original: Optional[Environment] = None) -> Optional[str]:
    """Validate explicit edits without the lossy recovery used when loading malformed files."""
    problem = name_error(env.name)
    if problem:
        return problem
    if original is None and len(settings.items) >= MAX_ENVIRONMENTS:
        return f"At most {MAX_ENVIRONMENTS} environments can be defined."
    aliases = {fold(alias): alias for alias in env.aliases if fold(alias) != fold(env.name)}
    if original is not None and fold(original.name) != fold(env.name):
        aliases[fold(original.name)] = original.name
    if len(aliases) > MAX_ALIASES:
        return "At most 8 aliases are allowed, including the previous name when renaming. Remove an alias explicitly first."
    if any(name_error(alias) for alias in aliases.values()):
        return "Aliases must be valid Environment names (1–32 characters, without control characters)."
    keys = {fold(env.name), *aliases}
    if any(keys.intersection(other.keys()) for other in settings.items if other is not original):
        return "The name or an alias is already used by another environment."
    return None


def remove(settings: EnvironmentSettings, name: str) -> EnvironmentSettings:
    result = settings.copy()
    result.items = [env for env in result.items if fold(env.name) != fold(name)]
    return result


def move(settings: EnvironmentSettings, name: str, offset: int) -> EnvironmentSettings:
    result = settings.copy()
    index = next((i for i, env in enumerate(result.items) if fold(env.name) == fold(name)), None)
    if index is None:
        return result
    target = max(0, min(len(result.items) - 1, index + offset))
    result.items.insert(target, result.items.pop(index))
    return result


# ------------------------------------------------------------------ the registry
class EnvironmentRegistry:
    """The current environments, :meth:`resolve`, and change notification (one per window; no globals)."""

    def __init__(self, settings: Optional[EnvironmentSettings] = None) -> None:
        self._settings = settings if settings is not None else EnvironmentSettings()
        self._subscribers: List[Callable[["EnvironmentRegistry"], None]] = []
        self._index: Dict[str, Environment] = {}
        self._rebuild()

    @property
    def settings(self) -> EnvironmentSettings:
        return self._settings

    @property
    def items(self) -> Sequence[Environment]:
        return tuple(self._settings.items)

    def _rebuild(self) -> None:
        index: Dict[str, Environment] = {}
        for env in self._settings.items:
            for key in env.keys():
                index.setdefault(key, env)
        self._index = index

    def set(self, settings: EnvironmentSettings) -> None:
        """Replace the settings and notify every subscriber once."""

        self._settings = settings
        self._rebuild()
        failures = []
        for callback in list(self._subscribers):
            try:
                callback(self)
            except Exception as exc:
                LOGGER.exception("An Environment registry subscriber could not refresh")
                failures.append(exc)
        if failures:
            raise failures[0]

    def subscribe(self, callback: Callable[["EnvironmentRegistry"], None]) -> Callable[[], None]:
        """Call ``callback(registry)`` after each change; returns the function that unsubscribes it."""

        self._subscribers.append(callback)

        def unsubscribe() -> None:
            if callback in self._subscribers:
                self._subscribers.remove(callback)

        return unsubscribe

    def resolve(self, value: object) -> Optional[Environment]:
        """The environment a stored value means (its name or one of its aliases, any case), else ``None``."""

        key = fold(value)
        return self._index.get(key) if key else None

    def is_protected(self, value: object) -> bool:
        env = self.resolve(value)
        return bool(env and env.protected)

    def position(self, env: Environment) -> int:
        return next((i for i, item in enumerate(self._settings.items) if item.name == env.name), 0)

    def color_of(self, env: Environment) -> str:
        """Its own colour, else the palette colour of its position."""

        return env.color or PALETTE[self.position(env) % len(PALETTE)]


__all__ = ["DEFAULT_ENVIRONMENTS", "Environment", "EnvironmentRegistry", "EnvironmentSettings", "MAX_ENVIRONMENTS",
           "PALETTE", "badge_text", "clean_list", "fold", "move", "name_error", "normalize_color",
           "parse_environment", "remove", "rename"]
