"""Source-independent connection orchestration using fake ports, without GTK initialization."""
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from ophion.auth_flow import NO_PASSWORD, PasswordResolution
from ophion.config import HostEntry
from ophion.gtkui.controllers.quick_connect import requested_host, run
from ophion.gtkui.controllers.session_controller import quick_connect_host
from ophion.gtkui.controllers.session_initialization import seed_manual, first_paramiko_password
from ophion.gtkui.controllers.temporary_connection import temporary_host
from ophion.gtkui.quick_connect import QuickConnectRequest
from ophion.gtkui.session_auth import rdp_password, resolve, validate_reference
from ophion.gtkui.session_identity import same_host


def parse(request, saved=None):
    return requested_host(request, quick_connect_host, lambda _text: saved)


@pytest.mark.parametrize("target,protocol,hostname,port", [
    ("person@example.invalid:2222", "ssh", "example.invalid", "2222"),
    ("[2001:db8::1]:2222", "ssh", "2001:db8::1", "2222"),
    ("sftp://person@example.invalid/home/path", "sftp", "example.invalid", None),
    ("ftps://example.invalid:990", "ftps", "example.invalid", "990"),
    ("ftp://example.invalid", "ftp", "example.invalid", None),
    ("rdp://person@example.invalid", "rdp", "example.invalid", None),
    ("example.invalid:3389", "rdp", "example.invalid", None),
])
def test_existing_target_formats(target, protocol, hostname, port):
    host, existing = parse(QuickConnectRequest(target))
    assert not existing
    assert host.protocol == protocol
    assert host.option("hostname") == hostname
    assert host.option("port") == port


def test_saved_alias_only_without_auth_or_connection_overrides():
    saved = HostEntry("example.invalid", {"hostname": "original.invalid"}, id="inventory-id")
    assert parse(QuickConnectRequest("example.invalid"), saved) == (saved, True)
    for request in [QuickConnectRequest("example.invalid", username="different"),
                    QuickConnectRequest("example.invalid", auth_source="saved", credential_id="chosen"),
                    QuickConnectRequest("example.invalid", protocol="ssh")]:
        host, existing = parse(request, saved)
        assert not existing and not host.id
        assert host.option("hostname") == "example.invalid"
    assert saved.option("hostname") == "original.invalid"


def test_explicit_port_and_protocol_no_silent_rewrite():
    host, _ = parse(QuickConnectRequest("example.invalid:2222", protocol="sftp", port="2200"))
    assert host.protocol == "sftp" and host.option("port") == "2200"
    with pytest.raises(ValueError):
        parse(QuickConnectRequest("ftp://example.invalid:21", protocol="sftp"))


def test_remote_path_and_tls_options_preserved():
    host, _ = parse(QuickConnectRequest("ftps://example.invalid:990/path"))
    assert host.metadata["transfer"]["initial_remote_dir"] == "/path"
    assert host.metadata["transfer"]["tls_mode"] == "implicit"


@pytest.mark.parametrize("submission", [
    QuickConnectRequest("example.invalid", auth_source="saved"),
    QuickConnectRequest("example.invalid", auth_source="other"),
    QuickConnectRequest("example.invalid", port="65536"),
    QuickConnectRequest("example.invalid", port="invalid"),
    QuickConnectRequest("ftp://example.invalid", identity_file="/synthetic/key"),
    QuickConnectRequest("example.invalid", username="bad\nname"),
    QuickConnectRequest("example.invalid", identity_file="bad\npath"),
    QuickConnectRequest("ftp://person:synthetic-placeholder@example.invalid"),
])
def test_invalid_submission_never_builds_host(submission):
    with pytest.raises(ValueError):
        parse(submission)


def test_auth_sources_never_put_secrets_in_host():
    manual, _ = parse(QuickConnectRequest("example.invalid", username="manual-user",
                                        password="synthetic-placeholder", identity_file="/synthetic/key"))
    assert manual.options["user"] == "manual-user"
    assert manual.options["identityfile"] == "/synthetic/key"
    assert "synthetic-placeholder" not in repr(manual)
    saved, _ = parse(QuickConnectRequest("old@example.invalid", auth_source="saved", credential_id="chosen"))
    assert saved.option("user") is None


def fake_controller():
    store = SimpleNamespace(list=lambda: [], get=lambda _id: None)
    creds = SimpleNamespace(credential_store=store)
    win = SimpleNamespace(closing=False, manager=object(), creds=creds,
                          tree=SimpleNamespace(find_host_by_alias=lambda _text: None),
                          app_dialogs=SimpleNamespace(open_credentials=Mock()),
                          connect=Mock(return_value=1), handler_disconnect=Mock())
    return SimpleNamespace(win=win, credential_store=store, notify_warning=Mock(),
                           open_hosts=Mock(), open_unsaved=Mock())


def test_modal_cancellation_does_not_open_and_releases_guard():
    controller = fake_controller()
    factory = Mock(return_value=SimpleNamespace(ask=lambda: None))
    run(controller, quick_connect_host, factory)
    controller.open_unsaved.assert_not_called()
    controller.open_hosts.assert_not_called()
    controller.win.handler_disconnect.assert_called_once_with(1)
    assert not controller._quick_connect_open


def test_one_submission_once_and_transient_handoff_cleared():
    controller = fake_controller()
    request = QuickConnectRequest("example.invalid", password="synthetic-placeholder")
    seen = []
    def opened(host):
        seen.append(controller._quick_connect_submission)
        run(controller, quick_connect_host, Mock(side_effect=AssertionError("reentrant dialog")))
    controller.open_unsaved.side_effect = opened
    run(controller, quick_connect_host, lambda *_a, **_kw: SimpleNamespace(ask=lambda: request))
    assert len(seen) == 1 and seen[0][1] is request
    assert controller._quick_connect_submission is None
    assert not seen[0][0].id and seen[0][0].temporary_identity
    assert "synthetic-placeholder" not in repr(seen[0][0])


@pytest.mark.parametrize("change", ["close", "store", "inventory", "destroy"])
def test_nested_context_change_prevents_open(change):
    controller = fake_controller()
    def ask():
        if change == "close":
            controller.win.closing = True
        elif change == "store":
            controller.credential_store = object()
        elif change == "inventory":
            controller.win.manager = object()
        else:
            controller.win.connect.call_args[0][1]()
        return QuickConnectRequest("example.invalid")
    run(controller, quick_connect_host, lambda *_a, **_kw: SimpleNamespace(ask=ask))
    controller.open_unsaved.assert_not_called()
    controller.open_hosts.assert_not_called()


def test_manual_handoff_only_to_its_new_session_and_paramiko_consumes_once():
    controller = fake_controller()
    host = temporary_host(controller.win.creds, HostEntry("example.invalid", {}))
    controller._quick_connect_submission = (host, QuickConnectRequest("example.invalid", password="synthetic-placeholder"))
    other = replace(host, temporary_identity="different")
    tab = SimpleNamespace(is_terminal=True, _session_password=None)
    seed_manual(controller, tab, other)
    assert tab._session_password is None
    seed_manual(controller, tab, host)
    provider = Mock(return_value=NO_PASSWORD)
    assert first_paramiko_password(tab, provider).source == "prompt"
    assert tab._session_password is None
    assert first_paramiko_password(tab, provider) is NO_PASSWORD
    provider.assert_called_once()


def test_saved_reference_bypasses_typed_cache_and_fails_closed():
    provider = Mock(return_value=PasswordResolution("synthetic-current", "credential", "selected"))
    tab = SimpleNamespace(_host=HostEntry("temporary.invalid"), _password_provider=provider,
                          _typed_password="synthetic-obsolete")
    fail = Mock()
    assert validate_reference(tab, fail) and resolve(tab, fail)
    assert tab._typed_password is None
    assert tab._resolution.credential_id == "selected"
    provider.side_effect = ValueError("unavailable")
    assert not resolve(tab, fail)
    assert tab._resolution is NO_PASSWORD
    fail.assert_called_once()


def test_changed_identity_stops_even_explicit_retry():
    provider = SimpleNamespace(validate=Mock(side_effect=ValueError("changed")))
    fail = Mock()
    tab = SimpleNamespace(_host=HostEntry("temporary.invalid"), _password_provider=provider)
    assert not validate_reference(tab, fail)
    fail.assert_called_once()


def test_temporary_lookup_never_matches_inventory_or_another_temporary_session():
    controller = fake_controller()
    original = HostEntry("same", {}, parent_group="", child_group="")
    first = temporary_host(controller.win.creds, original)
    second = temporary_host(controller.win.creds, original)
    assert not same_host(original, first) and not same_host(first, original)
    assert not same_host(first, second)
    assert same_host(first, replace(first))
    assert same_host(original, replace(original))


@pytest.mark.parametrize("temporary", [True, False])
def test_page_publication_sets_broadcast_membership_before_callbacks(temporary):
    from ophion.gtkui.terminal.pages import NotebookPages

    controller = fake_controller()
    host = HostEntry("example.invalid", {})
    if temporary:
        host = temporary_host(controller.win.creds, host)
    page = Mock(is_terminal=False, host=host)
    notebook = Mock(_tabs=[], _open_order=[], _tab_status={}, _broadcast_included={}, _tile_mode=False)
    membership = []
    notebook._emit_sessions_changed.side_effect = lambda: membership.append(notebook._broadcast_included[page])
    NotebookPages(notebook, SimpleNamespace(GLib=SimpleNamespace(idle_add=Mock()))).add_page(page)
    assert membership == [not temporary]
    assert notebook._tabs == [page]


def test_rdp_prompt_and_manual_retry_keep_existing_semantics():
    tab = SimpleNamespace(settings=SimpleNamespace(prompt_for_credentials=True), _typed_password=None,
                          _ask_password=Mock(), _password_provider=Mock(), _fail=Mock())
    assert rdp_password(tab, None, "stored") is None
    tab._ask_password.assert_called_once()
    tab._password_provider.assert_not_called()
    assert rdp_password(tab, "synthetic-retry", "retry") == ("synthetic-retry", "retry")
