"""Pure Quick Connect presentation contracts: no GTK initialization or objects."""

import dataclasses

import pytest

from ophion.gtkui.quick_connect import CredentialChoice, QuickConnectRequest, form_request


def test_saved_source_excludes_all_manual_values():
    request = form_request(target="example.invalid", auth_source="saved", credential_id="credential-a",
                           username="different-user", password="synthetic-only", identity_file="/synthetic/key")
    assert request.credential_id == "credential-a"
    assert (request.username, request.password, request.identity_file) == ("", "", "")


def test_manual_source_excludes_stale_saved_id_and_preserves_password_exactly():
    request = form_request(target=" example.invalid ", credential_id="credential-a", username=" user ",
                           password=" synthetic-only\t ", identity_file=" /synthetic/key ")
    assert request.credential_id == ""
    assert request.target == "example.invalid"
    assert request.username == "user"
    assert request.password == " synthetic-only\t "
    assert request.identity_file == "/synthetic/key"


@pytest.mark.parametrize("target", [
    "saved alias", "user@example.invalid:2222", "[2001:db8::1]:2222", "example.invalid:3389",
    "sftp://user@example.invalid/path", "ftp://example.invalid", "ftps://example.invalid",
    "rdp://example.invalid?gateway=gate.invalid", "ssh://example.invalid:2222", "例示.invalid",
])
def test_target_semantics_remain_owned_by_controller_parser(target):
    request = form_request(target=target)
    assert request.target == target
    assert request.protocol == "auto"
    assert request.port == ""


def test_explicit_protocol_and_port_remain_distinct_without_default_rewriting():
    request = form_request(target="ssh://example.invalid:2222", protocol="sftp", port=" 2200 ")
    assert request.target == "ssh://example.invalid:2222"
    assert (request.protocol, request.port) == ("sftp", "2200")


def test_repr_never_includes_password_or_potentially_secret_bearing_url():
    request = QuickConnectRequest("ssh://user:synthetic-url-secret@example.invalid", password="synthetic-form-secret")
    assert "synthetic-url-secret" not in repr(request)
    assert "synthetic-form-secret" not in repr(request)
    assert "example.invalid" not in repr(request)


def test_choice_exposes_only_nonsecret_metadata_and_stable_id():
    assert [f.name for f in dataclasses.fields(CredentialChoice)] == ["id", "name", "username"]
    first = CredentialChoice("first", "Same name", "same-user")
    second = CredentialChoice("second", "Same name", "same-user")
    assert first != second


def test_request_is_immutable_and_not_a_host_record():
    request = form_request(target="example.invalid")
    with pytest.raises(dataclasses.FrozenInstanceError):
        request.password = "change"
    assert not hasattr(request, "metadata")
    assert not hasattr(request, "host_id")


@pytest.mark.parametrize("source", ["", "agent", "credential-name", "SAVED"])
def test_unknown_authentication_source_is_not_silently_downgraded(source):
    with pytest.raises(ValueError, match="Unknown authentication source"):
        form_request(target="example.invalid", auth_source=source)
