"""GTK-free values exchanged by the Quick Connect form and its controller."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class CredentialChoice:
    """Non-secret metadata; the stable ID is the only selection identity."""

    id: str
    name: str
    username: str


@dataclass(frozen=True)
class QuickConnectRequest:
    """A temporary form submission, never Host metadata or a stored credential.

    The controller owns parsing, protocol compatibility and secure resolution.
    Neither passwords nor potentially secret-bearing legacy URLs enter repr.
    """

    target: str = field(repr=False)
    protocol: str = "auto"
    port: str = ""
    auth_source: str = "manual"
    credential_id: str = ""
    username: str = ""
    password: str = field(default="", repr=False)
    identity_file: str = ""


def form_request(
    *, target: str, protocol: str = "auto", port: str = "", auth_source: str = "manual",
    credential_id: str = "", username: str = "", password: str = "", identity_file: str = "",
) -> QuickConnectRequest:
    """Exclude the inactive authentication branch without normalizing secrets."""

    if auth_source not in {"manual", "saved"}:
        raise ValueError("Unknown authentication source")
    saved = auth_source == "saved"
    return QuickConnectRequest(
        target=target.strip(), protocol=protocol, port=port.strip(), auth_source=auth_source,
        credential_id=credential_id if saved else "", username="" if saved else username.strip(),
        password="" if saved else password, identity_file="" if saved else identity_file.strip(),
    )
