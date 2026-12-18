"""Eligibility, fresh credential reads and the lifetime of native linked password requests."""
import os
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

import paramiko
import pytest

from ophion.credential_sync import CredentialConflictError, read_bound_password
from ophion.credentials import CredentialStore
from ophion.gtkui.controllers import connection_errors
from ophion.gtkui.terminal.auth import TabAuth
from ophion.gtkui.terminal.linked_password import PasswordRequests
from ophion.gtkui.terminal.spawn import TabSpawn
from ophion.linked_password_policy import password_prompt
from ophion.secure_store import InMemoryKeyring
from tests import test_credential_sync as encrypted
from tests import test_linked_saved_transport as transport
from tests.test_credentials import make_store
from tests.test_ssh_agent import private_agent

saved = encrypted.saved
saved_route = transport.saved_route
shell_requests = transport.shell_requests
trust_views = transport.trust_views


def test_launcher_overwrites_helper_and_shell_environment():
    attempt = SimpleNamespace(wrapper='/private/helper', socket_path='/private/socket')
    env = PasswordRequests.environment(attempt, [
        'SSH_AUTH_SOCK=/private/agent', 'SSH_ASKPASS=/old/helper', 'SSH_ASKPASS_PROMPT=confirm',
        'OPHION_LINKED_OWNER=old', 'SSH_ASKPASS_REQUIRE=never', 'SSHPASS=obsolete',
        'SHELL=/old/shell', 'PATH=/old/bin', 'BASH_ENV=/old/env', 'LD_LIBRARY_PATH=/old/lib',
    ])
    values = dict(item.split('=', 1) for item in env)
    assert len(values) == len(env)
    assert values['SSH_AUTH_SOCK'] == '/private/agent'
    assert values['SSH_ASKPASS'] == '/private/helper' and values['SSH_ASKPASS_REQUIRE'] == 'force'
    assert values['OPHION_LINKED_OWNER'].startswith(f'{os.getpid()}:')
    assert values['PATH'] == os.defpath and values['SHELL'] == '/bin/sh'
    assert not {'SSHPASS', 'SSH_ASKPASS_PROMPT', 'BASH_ENV', 'LD_LIBRARY_PATH'} & values.keys()


@pytest.mark.parametrize(("overrides", "endpoint"), [
    ({}, "fixture.invalid"),
    ({"stricthostkeychecking": "yes", "hostkeyalias": "alias-2"}, "alias-2"),
    ({"stricthostkeychecking": "true", "hostname": "::1"}, "::1"),
    ({"preferredauthentications": "publickey,keyboard-interactive,password"}, "fixture.invalid"),
    ({"preferredauthentications": "keyboard-interactive"}, None),
    ({"preferredauthentications": "publickey"}, None),
    ({"batchmode": "yes"}, None),
    ({"passwordauthentication": "no"}, None),
    ({"stricthostkeychecking": "accept-new"}, None),
    ({"stricthostkeychecking": "no"}, None),
    ({"hostkeyalias": "unsafe alias"}, None),
    ({"hostkeyalias": "prefix@alias"}, None),
    ({"user": "fixture\nuser"}, None),
])
def test_password_prompt_uses_effective_ssh_options(overrides, endpoint):
    values = dict(user="operator", hostname="fixture.invalid", passwordauthentication="yes",
                  stricthostkeychecking="ask", batchmode="no")
    values.update(overrides)
    options = {name: [value] for name, value in values.items()}
    expected = f"operator@{endpoint}'s password: " if endpoint is not None else None
    assert password_prompt(options) == expected


@pytest.fixture
def bindings(tmp_path):
    store = make_store(tmp_path)
    primary = store.add("Primary", "operator", "synthetic-primary")
    other = store.add("Other", "second", "synthetic-other")
    store.bind_host("one", primary.id)
    store.bind_host("two", other.id)
    peer = CredentialStore(store._secure_store, path=tmp_path / "credentials.json")
    return SimpleNamespace(store=store, peer=peer, primary=primary, other=other)


def test_current_password_is_read_only_from_the_requested_binding(bindings, monkeypatch):
    case = bindings
    case.store.set_password(case.primary.id, "synthetic-replacement")
    read = Mock(wraps=case.store.get_password)
    monkeypatch.setattr(case.store, "get_password", read)
    current = read_bound_password(case.store, "one", case.primary.id)
    assert current == "synthetic-replacement"
    read.assert_called_once_with(case.primary.id)


@pytest.mark.parametrize("change", ["wrong-host", "unbound", "external-binding", "external-metadata"])
def test_obsolete_binding_fails_before_read(bindings, monkeypatch, change):
    case = bindings
    host = "two" if change == "wrong-host" else "one"
    if change == "unbound":
        case.store.bind_host(host, None)
    elif change == "external-binding":
        case.peer.bind_host(host, case.other.id)
    elif change == "external-metadata":
        assert case.peer.update(case.primary.id, "Renamed", "new-user")
    read = Mock(side_effect=AssertionError("Credential lookup preceded the binding check"))
    monkeypatch.setattr(case.store, "get_password", read)
    with pytest.raises(CredentialConflictError):
        read_bound_password(case.store, host, case.primary.id)
    read.assert_not_called()


@pytest.mark.parametrize("change", ["external-rebind", "local-rename", "replace-backend", "service-name"])
def test_change_during_secret_read_discards_the_result(bindings, monkeypatch, change):
    case = bindings
    get_password = case.store.get_password

    def changed(cred_id):
        result = get_password(cred_id)
        if change == "external-rebind":
            case.peer.bind_host("one", case.other.id)
        elif change == "local-rename":
            assert case.store.update(cred_id, "Changed", "new-user")
        elif change == "replace-backend":
            case.store._secure_store.backend = InMemoryKeyring()
        else:
            case.store._secure_store.service_name = "different-service"
        return result

    read = Mock(side_effect=changed)
    monkeypatch.setattr(case.store, "get_password", read)
    with pytest.raises(CredentialConflictError) as caught:
        read_bound_password(case.store, "one", case.primary.id)
    read.assert_called_once_with(case.primary.id)
    assert "synthetic-primary" not in str(caught.value)


def test_shared_bound_read_observes_external_encrypted_password_update(saved):
    store, credential, box = saved
    peer = encrypted._reopen(store, box)
    assert read_bound_password(store, "host-one", credential.id) == "synthetic original"
    peer.set_password(credential.id, "synthetic externally rotated")
    assert read_bound_password(store, "host-two", credential.id) == "synthetic externally rotated"
    assert read_bound_password(store, "host-one", credential.id) == "synthetic externally rotated"


def test_empty_bound_secret_never_uses_another_password(bindings, monkeypatch):
    case = bindings
    case.store.delete_password(case.primary.id)
    read = Mock(wraps=case.store.get_password)
    monkeypatch.setattr(case.store, "get_password", read)
    assert read_bound_password(case.store, "one", case.primary.id) is None
    read.assert_called_once_with(case.primary.id)


@pytest.mark.parametrize("saved_route", ["distinct"], indirect=True)
@pytest.mark.parametrize("manual_leg", [0, 1], ids=["jump", "destination"])
def test_missing_secret_leaves_only_its_own_password_prompt_manual(saved_route, manual_leg):
    case = saved_route
    credential = case.credentials[manual_leg]
    registry = case.tab._password_provider.inventory_route.registry
    registry.delete_password(credential.id)
    case.tab._begin_connect()
    _, _, user, password, host_alias = case.route.nodes[manual_leg]
    case.terminal.expect(f"{user}@{host_alias}'s password: ".encode())
    assert case.tab._linked_attempt.auth_notice
    case.terminal.output.clear()
    os.write(case.terminal.pty.get_fd(), password.encode() + b"\n")
    case.terminal.await_shell()
    case.terminal.await_exit()
    assert case.terminal.status == 0 and case.shells == [case.servers[-1]]
    assert case.events == [("read", case.credentials[0].id), ("submit", 0, True),
                           ("read", case.credentials[1].id), ("submit", 1, True)]


@pytest.mark.parametrize("saved_route", ["distinct"], indirect=True)
def test_pending_trust_expires_before_a_password_is_read(saved_route, monkeypatch, trust_views):
    case = saved_route
    case.route.known.unlink()
    tab = case.tab
    tab._terminate_current_child = TabSpawn(tab, transport.gtk_terminal)._terminate_current_child
    presenter = Mock()
    monkeypatch.setattr(connection_errors, "present", presenter)
    tab._begin_connect()
    pending = trust_views.next(case, 0)
    attempt = tab._linked_attempt
    requests = attempt.password_requests
    context = transport.GLib.MainContext.default()
    watch, timeout = requests.watch, requests.timeout
    timer = context.find_source_by_id(timeout)
    assert requests.socket_path.is_socket() and context.find_source_by_id(watch)
    # Dispatch the existing timeout now, while OpenSSH still awaits trust.
    timer.set_ready_time(0)
    case.terminal.await_exit()
    assert case.terminal.status != 0 and not case.events
    assert not case.route.known.exists() and not case.shells and not case.servers[1]._transports
    assert tab._connection_failure.kind == "trust"
    pending.dismiss.assert_called_once()
    pending.respond(True)
    assert not case.route.known.exists() and not case.events
    presenter.assert_called_once()
    assert attempt.closed and tab._linked_attempt is None and requests.channel is None
    assert not requests.socket_path.exists() and not case.terminal.config.exists()
    assert context.find_source_by_id(watch) is context.find_source_by_id(timeout) is None


@pytest.mark.parametrize("saved_route", ["distinct"], indirect=True)
def test_verified_marker_closes_password_channel_while_shell_remains_live(saved_route):
    case = saved_route
    tab = case.tab
    tab._begin_connect()
    case.terminal.await_shell(keep_open=True)
    attempt = tab._linked_attempt
    requests = attempt.password_requests
    watch, timeout = requests.watch, requests.timeout
    auth = TabAuth(tab, transport.gtk_terminal)
    tab._host_key_prompt = None
    tab._authenticated = False
    tab._on_authenticated = auth._on_authenticated
    tab._offer_save = Mock()
    marker = tab._marker
    assert marker.is_file() and requests.socket_path.is_socket()
    assert auth._check_marker_now()
    assert tab._authenticated and tab._marker is None and not marker.exists()
    assert tab._linked_attempt is attempt and not attempt.closed and case.terminal.config.exists()
    assert attempt.password_requests is None and requests.channel is None and not requests.socket_path.exists()
    context = transport.GLib.MainContext.default()
    assert context.find_source_by_id(watch) is context.find_source_by_id(timeout) is None
    case.terminal.finish_shell()
    case.terminal.await_exit()
    assert case.terminal.status == 0


@pytest.mark.parametrize("saved_route", ["distinct"], indirect=True)
@pytest.mark.parametrize("key_leg", [0, 1], ids=["jump-key", "target-key"])
@pytest.mark.parametrize("agent", [False, True], ids=["file", "agent"])
def test_key_login_and_saved_password_on_opposite_legs(saved_route, key_leg, agent, request):
    case = saved_route
    # Inventory options precede the user's Host stanza on this leg only.
    key = paramiko.ECDSAKey.generate()
    case.servers[key_leg].authorized_key = key
    identity = case.route.root / "synthetic-identity"
    identity.touch(mode=0o600)
    key.write_private_key_file(str(identity))
    options = {"identitiesonly": "yes", "pubkeyauthentication": "yes",
               "preferredauthentications": "publickey,password"}
    if agent:
        cleanup = unittest.TestCase()
        request.addfinalizer(cleanup.doCleanups)
        sock = private_agent(cleanup)
        subprocess.run(["ssh-add", str(identity)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, check=True, timeout=5,
                       env=dict(os.environ, SSH_AUTH_SOCK=sock))
        identity.unlink()
        identity = case.route.root / "identity.pub"
        identity.write_text(f"{key.get_name()} {key.get_base64()}\n")
        options["identityagent"] = sock
    options["identityfile"] = str(identity)
    target = case.tab._host
    host_id = target.metadata["proxy_jump_ids"][0] if key_leg == 0 else target.id
    store = case.tab._password_provider.inventory_route.store
    row = store.get_host(host_id)
    store.update_host(row.id, options={**row.options, **options})

    case.tab._begin_connect()
    case.terminal.await_shell()
    case.terminal.await_exit()
    password_leg = 1 - key_leg
    assert case.events == [("read", case.credentials[password_leg].id), ("submit", password_leg, True)]
    assert case.servers[key_leg].password_attempts == 0 and case.servers[password_leg].password_attempts == 1
    jump, target_server = case.servers
    assert set(jump.forwards.values()) == {("127.0.0.1", target_server.port)}
    assert case.shells == [target_server] and case.terminal.status == 0 and case.tab._marker.is_file()
