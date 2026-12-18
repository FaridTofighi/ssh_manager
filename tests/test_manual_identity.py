"""Destination-only manual -J credential authority, using disposable local files."""
import os
from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from ophion.config import ConfigManager, HostEntry
from ophion.credential_sync import CredentialConflictError
from ophion.credentials import CredentialStore
from ophion.gtkui.controllers import linked_session, manual_identity, temporary_connection as temporary
from ophion.gtkui.controllers.credentials_controller import CredentialController
from ophion.inventory.linked_routes import RouteError
from ophion.secure_store import InMemoryKeyring, SecureStore


@pytest.fixture
def context(tmp_path):
    base = tmp_path / "inventory"
    base.mkdir()
    path = base / "hosts.conf"
    path.write_text("Host target\n HostName target.invalid\n User entered\n ProxyJump jump.invalid\n")
    manager = ConfigManager(base)
    host = manager.tree[base.name][path.name].hosts[0]
    secure = SecureStore(InMemoryKeyring())
    registry_file = tmp_path / "credentials.json"
    registry = CredentialStore(secure, registry_file)
    credential = registry.add("Synthetic", "selected", "test-only")
    win = SimpleNamespace(manager=manager, _secure_store=secure, _credential_store=registry, _profiles={})
    win.creds = CredentialController(win)
    registry.bind_host(win.creds.credential_key(host), credential.id)
    return SimpleNamespace(win=win, host=host, credential=credential, path=path, registry=registry,
                           registry_file=registry_file, group=manager.tree[base.name][path.name])


def target(context, kind):
    win, host = context.win, context.host
    if kind == "temporary":
        host = temporary.temporary_host(win.creds, host, context.credential.id)
        provider = temporary.connection_provider(win.creds, host)
    else:
        provider = Mock(side_effect=AssertionError("general password provider used"))
    return host, provider


def bind(context, host, provider):
    return manual_identity.bind(context, host, provider, linked_session._credential_route)


@pytest.mark.parametrize("kind", ["folder", "temporary"])
def test_destination_only_current_explicit_credential(context, kind, monkeypatch):
    host, provider = target(context, kind)
    read = Mock(wraps=context.registry.get_password)
    monkeypatch.setattr(context.registry, "get_password", read)
    authority = bind(context, host, provider)
    assert isinstance(authority, manual_identity.Authority)
    route = authority.snapshot(deepcopy(host))
    assert route.hops == () and route.bindings == (context.credential.id,)
    assert route.destination.option("user") == "selected"
    assert authority.snapshot(deepcopy(route.destination)) == route
    for leg in (HostEntry("jump.invalid"), replace(route.destination, alias="jump.invalid")):
        with pytest.raises(RouteError):
            authority.read_password(leg, context.credential.id)
    with pytest.raises(RouteError):
        authority.read_password(route.destination, "another-credential")
    read.assert_not_called()
    assert authority.read_password(route.destination, context.credential.id) == "test-only"
    context.registry.set_password(context.credential.id, "test-only-update")
    assert authority.read_password(route.destination, context.credential.id) == "test-only-update"
    assert read.call_args_list == [((context.credential.id,),)] * 2
    if kind == "temporary":
        assert context.registry.binding_for_host(context.win.creds.credential_key(host)) is None
    else:
        provider.assert_not_called()


@pytest.mark.parametrize("change", [
    "manager", "base", "credentials", "registry", "missing-file", "replace-file", "in-place-edit",
    "rename-record", "replace-record", "ambiguous", "shared-collision", "credential-object", "username", "rebind",
])
def test_folder_replacement_or_ambiguity_prevents_secret_read(context, change, monkeypatch):
    c = context
    host, provider = target(c, "folder")
    authority = bind(c, host, provider)
    route = authority.snapshot(host)
    if change == "manager":
        c.win.manager = ConfigManager(c.win.manager.base_dir)
    elif change == "base":
        c.win.manager.base_dir = c.path.parent.parent
    elif change == "credentials":
        c.win.creds = CredentialController(c.win)
    elif change == "registry":
        c.win._credential_store = CredentialStore(c.win._secure_store, c.registry_file)
    elif change == "missing-file":
        c.path.unlink()
    elif change == "replace-file":
        sibling = c.path.with_suffix(".new")
        sibling.write_bytes(c.path.read_bytes())
        sibling.replace(c.path)
    elif change == "in-place-edit":
        c.path.write_text(c.path.read_text().replace("jump.invalid", "other.invalid"))
    elif change == "rename-record":
        host.alias = "renamed"
    elif change == "replace-record":
        c.group.hosts[:] = [deepcopy(host)]
    elif change == "ambiguous":
        c.group.hosts.append(deepcopy(host))
    elif change == "shared-collision":
        c.win.inventory = SimpleNamespace(shared_manager=ConfigManager(c.win.manager.base_dir))
    elif change == "credential-object":
        monkeypatch.setattr(c.registry, "get", lambda cid: deepcopy(c.credential))
    elif change == "username":
        c.credential.username = "other"
    elif change == "rebind":
        c.registry.bind_host(c.win.creds.credential_key(host), None)
    read = Mock(side_effect=AssertionError("stale lookup"))
    monkeypatch.setattr(c.registry, "get_password", read)
    with pytest.raises(RouteError):
        authority.read_password(route.destination, c.credential.id)
    read.assert_not_called()


def test_unverified_folder_copy_uses_tty_and_verified_split_reuses_authority(context):
    c = context
    host, provider = target(c, "folder")
    assert bind(c, deepcopy(host), provider) is None
    authority = bind(c, host, provider)
    assert authority.snapshot(deepcopy(host)) == authority.snapshot(host)
    c.win.manager.refresh()
    with pytest.raises(RouteError):
        authority.snapshot(deepcopy(host))
    assert bind(c, host, provider) is None


@pytest.mark.parametrize("change", ["unbound", "missing-selected-id", "stale-manager-cache", "duplicate-on-disk"])
def test_unavailable_folder_origin_stays_manual(context, change):
    host, provider = target(context, "folder")
    if change == "unbound":
        context.registry.bind_host(context.win.creds.credential_key(host), None)
    elif change == "missing-selected-id":
        host.id = "store-owned"
    elif change == "stale-manager-cache":
        context.path.write_text(context.path.read_text().replace("target.invalid", "changed.invalid"))
    else:
        context.path.write_text(context.path.read_text() * 2)
    assert bind(context, host, provider) is None
    provider.assert_not_called()


def test_single_file_with_includes_keeps_native_tty_without_expanding_on_bind(context, monkeypatch):
    c = context
    root = c.path.parent / "single"
    root.write_text(c.path.read_text() + "Include extras*.conf\n")
    c.win.manager = ConfigManager(root)
    host = c.win.manager.tree[root.parent.name][root.name].hosts[0]
    c.registry.bind_host(c.win.creds.credential_key(host), c.credential.id)
    parser = Mock(side_effect=AssertionError("unbounded include evaluation"))
    monkeypatch.setattr(manual_identity, "parse_ssh_config_file", parser)
    assert bind(c, host, Mock()) is None
    parser.assert_not_called()


@pytest.mark.parametrize("change", ["oversize", "fifo"])
def test_folder_refuses_unsupported_sources_before_parse(context, change, monkeypatch):
    c = context
    if change == "oversize":
        with c.path.open("ab") as out:
            out.truncate(manual_identity._MAX_SOURCE + 1)
    else:
        c.path.unlink()
        os.mkfifo(c.path)
    parser = Mock(side_effect=AssertionError("unbounded read"))
    monkeypatch.setattr(manual_identity, "parse_ssh_config_file", parser)
    assert bind(c, c.host, Mock()) is None
    parser.assert_not_called()


def test_single_file_without_include_parses_once(context, monkeypatch):
    c = context
    c.win.manager = ConfigManager(c.path)
    host = c.win.manager.tree[c.path.parent.name][c.path.name].hosts[0]
    parser = Mock(wraps=manual_identity.parse_ssh_config_file)
    monkeypatch.setattr(manual_identity, "parse_ssh_config_file", parser)
    authority = bind(c, host, Mock())
    route = authority.snapshot(host)
    assert authority.read_password(route.destination, c.credential.id) == "test-only"
    parser.assert_called_once()
    assert parser.call_args.kwargs == {"follow_includes": False}


@pytest.mark.parametrize("change", ["new-id", "detached-request", "private", "username", "deleted", "new-controller"])
def test_temporary_stale_selection_reads_nothing(context, change, monkeypatch):
    c = context
    host, provider = target(c, "temporary")
    authority = bind(c, host, provider)
    leg = authority.snapshot(host).destination
    if change == "new-id":
        host.credential_reference = "different"
    elif change == "detached-request":
        leg.temporary_identity = "other-request"
    elif change == "private":
        c.credential.private = True
    elif change == "username":
        c.credential.username = "changed"
    elif change == "deleted":
        c.registry.delete(c.credential.id)
    else:
        c.win.creds = CredentialController(c.win)
    read = Mock(side_effect=AssertionError("stale temporary lookup"))
    monkeypatch.setattr(c.registry, "get_password", read)
    with pytest.raises(RouteError):
        authority.read_password(leg, c.credential.id)
    read.assert_not_called()


def test_temporary_unselected_or_mismatched_provider_uses_tty(context):
    c = context
    host, provider = target(c, "temporary")
    manual = temporary.temporary_host(c.win.creds, c.host)
    other, other_provider = target(c, "temporary")
    assert bind(c, manual, temporary.connection_provider(c.win.creds, manual)) is None
    assert bind(c, host, other_provider) is None
    assert bind(c, other, provider) is None
    assert bind(c, host, Mock()) is None


@pytest.mark.parametrize("kind", ["folder", "temporary"])
def test_external_registry_change_vetoes_stale_in_memory_identity(context, kind, monkeypatch):
    c = context
    host, provider = target(c, kind)
    authority = bind(c, host, provider)
    route = authority.snapshot(host)
    external = CredentialStore(c.win._secure_store, c.registry_file)
    external.update(c.credential.id, "Changed", "new-account")
    read = Mock(side_effect=AssertionError("unverified registry read"))
    monkeypatch.setattr(c.registry, "get_password", read)
    with pytest.raises((RouteError, CredentialConflictError)):
        authority.read_password(route.destination, c.credential.id)
    read.assert_not_called()


@pytest.mark.parametrize("kind", ["folder", "temporary"])
def test_current_source_revalidated_after_reentrant_read(context, kind, monkeypatch):
    c = context
    host, provider = target(c, kind)
    authority = bind(c, host, provider)
    route = authority.snapshot(host)

    def replaced(cid):
        assert cid == c.credential.id
        c.win.manager = ConfigManager(c.path.parent)
        return "discard-this-synthetic-value"

    monkeypatch.setattr(c.registry, "get_password", replaced)
    with pytest.raises(RouteError) as failure:
        authority.read_password(route.destination, c.credential.id)
    assert "discard-this" not in str(failure.value)


@pytest.mark.parametrize("kind", ["folder", "temporary"])
@pytest.mark.parametrize("cancel", ["before", "during"])
def test_actual_attempt_vetoes_intermediary_and_cancelled_requests(context, kind, cancel, monkeypatch, tmp_path):
    host, provider = target(context, kind)
    linked_session.bind(context, host, provider)
    assert isinstance(provider.manual_route, manual_identity.Authority)
    tab = SimpleNamespace(_host=context.win.creds.host_with_resolved_identity(host), _password_provider=provider,
                          _destroyed=False, _connection_generation=object(), _terminal=object(), _set_status=Mock(),
                          _marker=tmp_path / "absent")
    lease = SimpleNamespace(password_prompts=(None, "destination"), proxy_commands=(("ssh",),),
                            sentinel_allowed=True, argv=[], close=Mock())
    monkeypatch.setattr(linked_session, "prepare_manual", lambda *args, **kwargs: lease)
    monkeypatch.setattr(linked_session, "run_task", lambda fn, **kw: kw["on_result"](fn()))
    monkeypatch.setattr(linked_session, "launch", Mock())
    channel = Mock()
    monkeypatch.setattr(linked_session, "PasswordRequests", channel)
    assert linked_session.start(tab)
    _, prompts, request_password, _ = channel.call_args.args
    assert prompts == (None, "destination")

    def resolve(credential_id):
        assert credential_id == context.credential.id
        linked_session.release(tab)
        return "synthetic-discard"

    read = Mock(side_effect=resolve)
    monkeypatch.setattr(context.registry, "get_password", read)
    with pytest.raises(RouteError):
        request_password(0)
    read.assert_not_called()
    if cancel == "before":
        linked_session.release(tab)
    with pytest.raises(RouteError):
        request_password(1)
    assert read.call_count == (1 if cancel == "during" else 0)
    lease.close.assert_called_once_with()


@pytest.mark.parametrize("change", ["store", "backend", "service"])
def test_temporary_secure_storage_swap_during_read_discards_value(context, change, monkeypatch):
    c = context
    host, provider = target(c, "temporary")
    authority = bind(c, host, provider)
    route = authority.snapshot(host)
    secure = c.registry._secure_store

    def swap(cid):
        assert cid == c.credential.id
        if change == "store":
            c.registry._secure_store = SecureStore(secure.backend, secure.service_name)
        elif change == "backend":
            secure.backend = InMemoryKeyring()
        else:
            secure.service_name = "other-synthetic-service"
        return "discard-this-synthetic-value"

    monkeypatch.setattr(c.registry, "get_password", swap)
    with pytest.raises(RouteError):
        authority.read_password(route.destination, c.credential.id)
