"""Typed, read-only views of a :class:`~ophion.config.HostEntry` (refactor phase 5; GTK-free, mypy-strict).

``HostEntry`` keeps its free-form ``options`` (SSH options, keys in any case) and ``metadata`` (app data, such as
``metadata["transfer"]``). These frozen dataclasses **read** them with the existing rules and nothing else:

* an option is looked up case-insensitively, and an empty value is ``None`` (``HostEntry.option``);
* the connection target and port follow ``host_utils.host_connection_params`` (the alias when there is no host
  name; the protocol's default port when the port is missing or invalid);
* tags are the comma-separated ``tags`` option (``details_presenter.host_tags``);
* the transfer settings are ``TransferSettings.from_json(metadata["transfer"])``, the same parser and the same
  warnings.

They are an **introduction only**. No existing code uses them, and nothing is stored differently. The plan for a
full typed host model is ``docs/refactor/typed-host-model.md``.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from types import MappingProxyType
from typing import Any, Mapping, Optional, Tuple

from .config import HostEntry
from .protocols import default_port
from .transfer.settings import TransferSettings as _TransferSettings


def _port_number(value: Optional[str], default: int) -> int:
    """``host_utils._port_number``: an integer 1–65535, else ``default``."""

    try:
        port = int(str(value).strip())
    except (TypeError, ValueError):
        return default
    return port if 1 <= port <= 65535 else default


@dataclass(frozen=True)
class SshSettings:
    """The connection options of a host as the app reads them (``None`` = not set or empty)."""

    alias: str
    protocol: str
    hostname: Optional[str]
    port: Optional[str]
    user: Optional[str]
    identity_file: Optional[str]
    proxy_jump: Optional[str]
    proxy_command: Optional[str]

    @classmethod
    def from_entry(cls, entry: HostEntry) -> "SshSettings":
        return cls(
            alias=entry.alias,
            protocol=getattr(entry, "protocol", "ssh") or "ssh",
            hostname=entry.option("hostname", "host"),
            port=entry.option("port"),
            user=entry.option("user"),
            identity_file=entry.option("identityfile"),
            proxy_jump=entry.option("proxyjump"),
            proxy_command=entry.option("proxycommand"),
        )

    @property
    def target(self) -> str:
        """The host to connect to: its host name, else its alias."""

        return self.hostname or self.alias

    @property
    def port_number(self) -> int:
        """The port to connect to: a valid ``port`` option, else the protocol's default."""

        return _port_number(self.port, default_port(self.protocol))


@dataclass(frozen=True)
class TransferSettings:
    """``metadata["transfer"]`` as the file-transfer code reads it, frozen (lists become tuples)."""

    passive: bool
    encoding: str
    tls_mode: str
    tls_verify: str
    ca_file: str
    pinned_sha256: str
    trust_pasv_address: bool
    initial_remote_dir: str
    initial_local_dir: str
    ascii_extensions: Tuple[str, ...]
    transfer_mode: str
    timeout_connect: int
    timeout_read: int
    keepalive_s: int
    max_connections: int
    show_hidden: bool
    preserve_mtime: bool
    upload_atomic: bool
    server_time_offset_min: int
    active_port_range: str
    bandwidth_limit_kbps: int
    follow_symlinks: bool
    list_command: str
    anonymous: bool
    anonymous_password: str
    extra: Mapping[str, Any]
    warnings: Tuple[str, ...]

    @classmethod
    def from_entry(cls, entry: HostEntry) -> "TransferSettings":
        metadata = getattr(entry, "metadata", {}) or {}
        settings, warnings = _TransferSettings.from_json(metadata.get("transfer"))
        values = {item.name: getattr(settings, item.name) for item in fields(settings)}
        values["ascii_extensions"] = tuple(values["ascii_extensions"])
        values["extra"] = MappingProxyType(dict(values["extra"]))
        return cls(warnings=tuple(warnings), **values)


@dataclass(frozen=True)
class HostFacts:
    """Where a host is and what the app shows about it."""

    alias: str
    id: str
    protocol: str
    parent_group: str
    child_group: str
    title: str
    tags: Tuple[str, ...]
    environment: str
    notes: str

    @classmethod
    def from_entry(cls, entry: HostEntry) -> "HostFacts":
        metadata = entry.metadata or {}
        return cls(
            alias=entry.alias,
            id=entry.id,
            protocol=getattr(entry, "protocol", "ssh") or "ssh",
            parent_group=entry.parent_group,
            child_group=entry.child_group,
            title=entry.display_title(),
            tags=tuple(tag.strip() for tag in (entry.option("tags") or "").split(",") if tag.strip()),
            environment=str(metadata.get("environment", "") or ""),
            notes=str(metadata.get("notes", "") or ""),
        )


__all__ = ["HostFacts", "SshSettings", "TransferSettings"]
