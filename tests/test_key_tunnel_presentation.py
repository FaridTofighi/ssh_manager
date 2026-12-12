"""Pure key/tunnel metadata presentation; no GTK import, operations or network."""

import pytest

from ophion.gtkui.key_tunnel_presentation import key_fields, key_matches, tunnel_matches, tunnel_summary


ROW = ("dialog-password-symbolic", "Straße <team>", "ed25519", "SHA256:AbCdEF", "R&D",
       "unknown", "missing", "2 hosts", "/synthetic/keys/team", "/synthetic/keys/team")


@pytest.mark.parametrize("query", ["STRASSE", "<team>", "SHA256:abcdef", "r&d", "/keys/team", "  "])
def test_key_search_matches_public_metadata_unicode_and_literal_markup(query):
    assert key_matches(ROW, query)


@pytest.mark.parametrize("query", ["dialog-password-symbolic", "private-key-body-sentinel", "other-key"])
def test_key_search_does_not_include_icon_or_unprovided_secret(query):
    assert not key_matches(ROW, query)


def test_key_details_preserve_exact_fingerprint_path_and_plain_markup():
    fields = dict(key_fields(ROW))
    assert fields["Name"] == "Straße <team>"
    assert fields["SHA256 fingerprint"] == "SHA256:AbCdEF"
    assert fields["Comment"] == "R&D"
    assert fields["File"] == "/synthetic/keys/team"
    assert fields["Passphrase"] == "unknown"
    assert fields["Public key file"] == "missing"
    assert ROW[1] == "Straße <team>"


def test_missing_key_reference_retains_warning_without_fake_available_key_path():
    row = ("dialog-warning-symbolic", "gone", "missing", "", "", "", "", "1 host", "",
           "/synthetic/gone does not exist, but hosts still use it as their identity file.")
    assert key_matches(row, "/synthetic/gone")
    fields = dict(key_fields(row))
    assert fields["File"] == "—"
    assert fields["SHA256 fingerprint"] == "—"
    assert fields["Details"] == row[9]


@pytest.mark.parametrize("state", ["active", "starting", "reconnecting", "failed", "stopped", "future"])
def test_tunnel_state_filter_uses_exact_runtime_state(state):
    fields = ("host-a", "Database", "127.0.0.1:15432", "database.invalid:5432", "Local")
    assert tunnel_matches(fields, "DATABASE", state, state)
    assert tunnel_matches(fields, "", state)
    assert not tunnel_matches(fields, "unrelated", state, state)
    assert not tunnel_matches(fields, "", state, "other")


def test_tunnel_metadata_search_handles_unicode_and_ipv6():
    fields = ("Straße", "service", "[::1]:8080", "<endpoint>", "Local")
    assert tunnel_matches(fields, "STRASSE", "active")
    assert tunnel_matches(fields, "[::1]:8080", "active")
    assert tunnel_matches(fields, "<endpoint>", "active")
    assert not tunnel_matches(fields, "private-password", "active")


def test_summary_does_not_call_starting_or_reconnecting_active():
    result = tunnel_summary(["starting", "reconnecting", "failed", "stopped"], 4)
    assert result.startswith("4 forwards")
    assert "Starting: 1" in result
    assert "Reconnecting: 1" in result
    assert "Failed: 1" in result
    assert "Stopped: 1" in result
    assert "Active:" not in result


def test_summary_reports_total_separately_from_filtered_rows():
    result = tunnel_summary(["active", "active", "failed", "stopped"], 1)
    assert result.startswith("4 forwards · 1 shown")
    assert "Active: 2" in result
    assert "Failed: 1" in result
    assert "Stopped: 1" in result


def test_summary_unknown_runtime_states_are_not_falsely_reported_stopped():
    result = tunnel_summary(["future", "<unexpected>"], 2)
    assert "Other states: 2" in result
    assert "Stopped" not in result
    assert "<unexpected>" not in result


def test_empty_collection_and_empty_filter_have_distinct_summary():
    assert tunnel_summary([], 0) == "0 forwards"
    assert tunnel_summary(["active"], 0) == "1 forward · 0 shown · Active: 1"
