"""File-workspace presentation policy only: no GTK, I/O, workers or connections."""
from dataclasses import FrozenInstanceError

import pytest

from ophion.gtkui.constants import Icons
from ophion.gtkui.file_browser.presentation_state import security_presentation, transfer_availability
from ophion.transfer.backend import ServerInfo


@pytest.mark.parametrize("connected", [False, True])
def test_plain_ftp_keeps_warning_independent_of_connection(connected):
    state = security_presentation("ftp", "system", connected, ServerInfo(tls_version="TLSv1.3"))
    assert state.text == "Not encrypted"
    assert state.kind == "plain" and state.icon == Icons.WARNING
    assert "clear text" in state.tooltip


@pytest.mark.parametrize("connected", [False, True])
def test_unverified_ftps_never_looks_verified(connected):
    state = security_presentation("ftps", "insecure", connected, ServerInfo(tls_version="TLSv1.3"))
    assert state.text == "Certificate not verified"
    assert state.kind == "plain" and state.icon == Icons.WARNING
    assert "without certificate verification" in state.tooltip


@pytest.mark.parametrize("protocol,verify", [("sftp", "system"), ("ftps", "system"),
                                           ("ftps", "custom_ca"), ("ftps", "pinned")])
def test_disconnected_encryption_is_a_requirement_not_a_connection_claim(protocol, verify):
    state = security_presentation(protocol, verify, False,
                                  ServerInfo(tls_version="TLSv1.3", host_key="ssh-ed25519 SHA256:fixture"))
    assert state.text == "Encryption required"
    assert state.kind == "pending"
    assert "no connection is established" in state.tooltip
    assert "TLSv1.3" not in state.text and "ssh-ed25519" not in state.text


def test_connected_ftps_reports_tls_without_unrelated_ssh_information():
    info = ServerInfo(tls_version="TLSv1.3", host_key="ssh-ed25519 SHA256:fixture")
    state = security_presentation("ftps", "system", True, info)
    assert state.text == "Encrypted · TLSv1.3"
    assert state.kind == "encrypted" and state.icon == Icons.LOCK
    assert "ssh-ed25519" not in state.text


def test_connected_sftp_badge_uses_algorithm_only_without_mutating_server_metadata():
    original = "ssh-ed25519 SHA256:synthetic-fingerprint-not-for-badge"
    info = ServerInfo(host_key=original, tls_version="TLSv1.3", banner="private-server-detail")
    state = security_presentation("sftp", "system", True, info)
    assert state.text == "Encrypted · ssh-ed25519"
    assert "SHA256" not in state.text + state.tooltip
    assert "private-server-detail" not in state.text + state.tooltip
    assert "TLSv1.3" not in state.text
    assert info.host_key == original


@pytest.mark.parametrize("protocol", ["sftp", "ftps"])
def test_connected_without_optional_server_detail_has_no_invented_algorithm(protocol):
    state = security_presentation(protocol, "system", True)
    assert state.text == "Encrypted" and state.kind == "encrypted"


@pytest.mark.parametrize("protocol", ["", "other", "https"])
@pytest.mark.parametrize("connected", [False, True])
def test_unknown_transport_never_claims_encryption(protocol, connected):
    state = security_presentation(protocol, "system", connected, ServerInfo(tls_version="TLSv1.3"))
    assert state.text == "Security unavailable"
    assert state.kind == "unknown" and state.icon == Icons.INFO
    assert "encrypted" not in state.text.lower()


def test_security_presentation_is_immutable():
    state = security_presentation("ftp", "system", False)
    with pytest.raises(FrozenInstanceError):
        state.kind = "encrypted"


@pytest.mark.parametrize("local,remote", [(False, False), (False, True), (True, False)])
@pytest.mark.parametrize("read_only", [False, True])
def test_disconnected_endpoint_blocks_both_toolbar_directions(local, remote, read_only):
    assert transfer_availability(local, remote, read_only, "/synthetic/local", "/synthetic/remote") == (False, False)


@pytest.mark.parametrize("local_path,remote_path", [(None, "/"), ("/", None), (None, None),
                                                  ("", "/"), ("/", "")])
def test_unresolved_path_blocks_toolbar_transfer(local_path, remote_path):
    assert transfer_availability(True, True, False, local_path, remote_path) == (False, False)


def test_read_only_remote_still_allows_download():
    assert transfer_availability(True, True, True, "/local", "/remote") == (False, True)


def test_writable_connected_roots_allow_both_directions():
    assert transfer_availability(True, True, False, "/", "/") == (True, True)
