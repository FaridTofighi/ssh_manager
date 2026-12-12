"""Pure non-secret metadata projections; never initialize or construct GTK."""

from types import SimpleNamespace

import pytest

from ophion.credentials import Credential
from ophion.gtkui.management_metadata import credential_rows, known_host_fields, provider_fields
from ophion.secure_store import (
    DisabledSecureStore,
    EncryptedFileKeyring,
    FileKeyring,
    InMemoryKeyring,
    SecureStore,
)


def test_search_only_explicit_shared_metadata_and_preserve_order():
    rows = [Credential("id-secretlike", "A name", "first"),
            Credential("b", "Other", "A NAME"),
            Credential("private", "A name", "private-user", private=True)]
    assert credential_rows(rows, " a NAME ") == [
        ("id-secretlike", "A name", "first"), ("b", "Other", "A NAME")]
    assert credential_rows(rows, "id-secretlike") == []
    assert credential_rows(rows, "private-user") == []
    assert credential_rows(rows, "missing") == []
    assert credential_rows(rows) == [("id-secretlike", "A name", "first"), ("b", "Other", "A NAME")]


@pytest.mark.parametrize("query", ["STRASSE", "straße", "  STRASSE "])
def test_metadata_casefold(query):
    assert credential_rows([Credential("a", "Straße", "sample")], query) == [("a", "Straße", "sample")]


def test_projection_keeps_full_plain_values_and_does_not_change_input():
    credential = Credential("a", '<b>& "account"', "نام " * 80)
    assert credential_rows([credential]) == [("a", credential.name, credential.username)]
    assert credential.name == '<b>& "account"'


def test_disabled_provider_does_not_probe_backend():
    store = DisabledSecureStore()
    fields = dict(provider_fields(store))
    assert fields["Password provider"] == "Password saving disabled"
    assert fields["Provider state"] == "Unavailable for saving"


@pytest.mark.parametrize("locked", [False, True])
def test_encrypted_provider_reports_existing_lock_metadata_only(locked):
    # Allocate only metadata; no constructor, path, file, data key or secret cache.
    backend = object.__new__(EncryptedFileKeyring)
    backend.error = "synthetic unavailable" if locked else ""
    fields = dict(provider_fields(SecureStore(backend)))
    assert fields["Password provider"] == "Encrypted password file"
    assert fields["Provider state"] == ("Locked or unavailable" if locked else "Unlocked")


@pytest.mark.parametrize("encrypted", [False, True])
@pytest.mark.parametrize("locked", [False, True])
def test_legacy_provider_never_claims_unencrypted_store_is_encrypted(encrypted, locked):
    backend = object.__new__(FileKeyring)
    backend._master_password = "synthetic" if encrypted else None
    backend._locked = locked
    fields = dict(provider_fields(SecureStore(backend)))
    assert fields["Password provider"] == ("Encrypted legacy password file" if encrypted else "Legacy password file")
    assert fields["Provider state"] == ("Locked or unavailable" if locked else "Unlocked")


def test_inmemory_state_is_not_claimed_persistent_or_unlocked():
    fields = dict(provider_fields(SecureStore(InMemoryKeyring())))
    assert fields == {"Password provider": "In-memory password store",
                      "Provider state": "Availability checked when used"}


@pytest.mark.parametrize("locked, expected", [
    (None, "Availability checked when used"), ("yes", "Availability checked when used"),
    (False, "Unlocked"), (True, "Locked or unavailable"),
])
def test_unknown_provider_uses_real_type_and_only_boolean_lock_state(locked, expected):
    class ExternalProvider:
        def get_password(self, *_args):
            raise AssertionError("presentation must never read a password")

        def set_password(self, *_args):
            raise AssertionError("presentation must never modify the provider")

        def __repr__(self):
            raise AssertionError("presentation must not serialize backend state")

    backend = ExternalProvider()
    backend.locked = locked
    fields = dict(provider_fields(SecureStore(backend)))
    assert fields == {"Password provider": "ExternalProvider", "Provider state": expected}


def test_absent_lock_metadata_has_truthful_unknown_fallback():
    fields = dict(provider_fields(SecureStore(SimpleNamespace())))
    assert fields["Provider state"] == "Availability checked when used"


def test_known_host_details_keep_all_columns_full_values_and_exclude_identity():
    fingerprint = "SHA256:" + "A" * 64
    values = ("<host>", "[example.invalid]:2222", "ED25519", fingerprint, 12, "@revoked", "<b>comment</b>",
              True, 8, "internal-inventory-id", fingerprint + "\nMD5:11:22\n256 bits")
    fields = dict(known_host_fields(values))
    assert fields == {"Host": "<host>", "Address": "[example.invalid]:2222", "Key type": "ED25519",
                      "SHA256 fingerprint": fingerprint, "Line": "12", "Marker": "@revoked",
                      "Comment": "<b>comment</b>", "Fingerprint details": fingerprint + "\nMD5:11:22\n256 bits"}
    assert "internal-inventory-id" not in str(fields)


@pytest.mark.parametrize("values", [
    ("missing", "example.invalid", "", "", 0, "", "never connected", True, -1, "host-id", ""),
    ("(not an entry)", "", "", "", 3, "", "malformed", False, -1, "", "malformed"),
    ("(hashed)", "hashed", "RSA", "SHA256:public", 5, "", "", True, 0, "", "SHA256:public"),
])
def test_known_host_special_rows_do_not_invent_trust_or_key(values):
    fields = dict(known_host_fields(values))
    assert fields["SHA256 fingerprint"] == values[3]
    assert fields["Comment"] == values[6]
    assert "Trust" not in fields
