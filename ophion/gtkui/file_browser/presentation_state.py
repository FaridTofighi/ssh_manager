"""Truthful file-workspace display state; no widgets, I/O or authentication."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from ...transfer.backend import ServerInfo
from ..constants import Icons
from ..i18n import _


@dataclass(frozen=True)
class SecurityPresentation:
    text: str
    tooltip: str
    icon: str
    kind: str


def security_presentation(protocol: str, tls_verify: str, connected: bool,
                          server: Optional[ServerInfo] = None) -> SecurityPresentation:
    if protocol == "ftp":
        return SecurityPresentation(_("Not encrypted"),
                                    _("Plain FTP: passwords and files travel in clear text."), Icons.WARNING, "plain")
    if protocol == "ftps" and tls_verify == "insecure":
        return SecurityPresentation(_("Certificate not verified"),
                                    _("TLS is configured without certificate verification."), Icons.WARNING, "plain")
    if protocol not in ("sftp", "ftps"):
        return SecurityPresentation(_("Security unavailable"), _("No supported transport information is available."),
                                    Icons.INFO, "unknown")
    if not connected:
        return SecurityPresentation(_("Encryption required"),
                                    _("Encryption is configured; no connection is established."), Icons.LOCK, "pending")
    detail = ""
    if server is not None:
        detail = server.tls_version if protocol == "ftps" else server.host_key.split(" ", 1)[0]
    return SecurityPresentation(_("Encrypted") + (f" · {detail}" if detail else ""),
                                _("The connection is encrypted."), Icons.LOCK, "encrypted")


def transfer_availability(local_connected: bool, remote_connected: bool, remote_read_only: bool,
                          local_path: Optional[str], remote_path: Optional[str]) -> tuple[bool, bool]:
    """Toolbar eligibility only; the existing transfer controller still validates operations."""
    ready = bool(local_connected and remote_connected and local_path and remote_path)
    return ready and not remote_read_only, ready
