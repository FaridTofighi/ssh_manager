"""Direct host verification followed by native key, account or legacy password authentication."""
from contextlib import ExitStack
from functools import partial
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import get_ident
from types import SimpleNamespace
from unittest.mock import Mock, patch

import paramiko
import pytest

from ophion.auth_flow import PasswordFlow
from ophion.credential_sync import unchanged
from ophion.gtkui.controllers import linked_session
from ophion.gtkui.controllers.credentials_controller import CredentialController
from ophion.gtkui.controllers.session_controller import SessionController
from ophion.gtkui.controllers.ssh_keys_controller import SERVICE, SshKeysController, passphrase_key
from ophion.gtkui.controllers.tree import TreeController
from ophion.gtkui.terminal import password_sync
from ophion.gtkui.terminal.spawn import TabSpawn
from ophion.inventory.manager import StoreConfigManager
from ophion.inventory.route_validation import host_entry
from ophion.inventory.store import InventoryStore, NewHost
from ophion.linked_ssh import prepare_direct
from tests import test_credential_sync as encrypted
from tests import test_linked_saved_transport as transport
from tests.test_proxyjump_route import Route

saved = encrypted.saved
shell_requests = transport.shell_requests
trust_views = transport.trust_views


class TabPort(SimpleNamespace):
    """A weak-referenceable page for the real credential-sync context."""


@pytest.fixture
def direct(request, saved, shell_requests, monkeypatch):
    mode = request.param
    registry, _, _ = saved
    secure = registry._secure_store
    with ExitStack() as stack:
        root = Path(stack.enter_context(TemporaryDirectory(prefix="ophion-direct-")))
        stack.enter_context(patch.dict(os.environ, {"HOME": str(root), "XDG_RUNTIME_DIR": str(root),
                                                   "PATH": os.defpath, "LC_ALL": "C"}, clear=True))
        route = Route(root, stack, hops=0, aliases=True)
        route.config.chmod(0o600)
        name, server, user, password, alias = route.nodes[0]
        store = InventoryStore(root / "inventory.db")
        stack.callback(store.close)
        group = store.create_group(None, "Direct trust")
        win = SimpleNamespace(_credential_store=registry, _secure_store=secure, closing=False,
                              _settings=SimpleNamespace(use_paramiko_vte=False), _notify=Mock(), connect=Mock())
        win.ssh_keys = SshKeysController(win, root)
        options = {"hostkeyalias": alias}
        identity = root / "encrypted identity"
        passphrase = "synthetic encrypted identity passphrase"
        if mode == "key":
            signing_key = paramiko.ECDSAKey.generate()
            identity.touch(mode=0o600)
            signing_key.write_private_key_file(str(identity), password=passphrase)
            with pytest.raises(paramiko.PasswordRequiredException):
                paramiko.ECDSAKey.from_private_key_file(str(identity))
            server.authorized_key = signing_key
            assert win.ssh_keys.remember_passphrase(identity, passphrase)
            options.update(identityfile=str(identity), identitiesonly="yes", pubkeyauthentication="yes",
                           preferredauthentications="publickey", passwordauthentication="no")
        row = store.add_host(NewHost(group.id, name, hostname="127.0.0.1", user=user,
                                     port=server.port, options=options))
        endpoint = ("127.0.0.1", server.port, user)
        if mode == "legacy":
            secure.set(*endpoint, password)
        elif mode == "credential":
            registry.bind_host(row.id, registry.add("Direct account", user, password).id)
        elif mode == "host":
            registry.create_private(row.id, user, password)
        binding = registry.binding_for_host(row.id)
        assert bool(binding) == (mode in ("credential", "host"))

        # Observe only lookup keys. The encrypted provider still resolves the value.
        reads = []
        owner = get_ident()
        read = secure.backend.get_password

        def observe(service, key):
            assert get_ident() == owner
            reads.append((service, key))
            return read(service, key)

        monkeypatch.setattr(secure.backend, "get_password", observe)
        monkeypatch.setattr(linked_session, "prepare_direct", partial(prepare_direct, user_config=route.config,
                                                                      system_config=root / "unused-system"))
        monkeypatch.setattr(password_sync, "Gtk", Mock())
        win.manager = StoreConfigManager(store)
        win.creds = CredentialController(win)
        win.sessions = SessionController(win)
        win.tree = SimpleNamespace(selected_hosts=lambda: [host_entry(row)], current_item_is_read_only=lambda: False,
                                   coerce_host=partial(TreeController.coerce_host, None))
        terminal = transport.TerminalPort([password, passphrase])
        pages = []

        def new_terminal(host, *, password_provider, password_service, profile, autostart):
            assert not autostart and password_service is win.creds
            tab = TabPort(_host=host, _profile=profile, _password_provider=password_provider,
                          _password_service=password_service, _flow=PasswordFlow(host.alias), _destroyed=False,
                          _session_password=None, _preflight_generation=0, _reset_attempt_state=Mock(),
                          _set_status=Mock(), _banner=Mock(), _parent_window=lambda: win, connect=Mock(),
                          disconnect=Mock())
            transport.attach_terminal(tab, TabSpawn(tab, transport.gtk_terminal), terminal)
            tab._credential_sync_state = password_sync.SessionSync(tab)
            stack.callback(linked_session.release, tab)
            stack.callback(terminal.close)
            pages.append(tab)
            return tab

        win.terminal_tabs = SimpleNamespace(new_terminal=new_terminal)
        win.sessions.connect_selected()
        tab, = pages
        yield SimpleNamespace(route=route, terminal=terminal, tab=tab, reads=reads, mode=mode, binding=binding,
                              endpoint=endpoint, identity=identity, secure=secure, registry=registry,
                              server=server, shells=shell_requests)


@pytest.mark.parametrize("direct", ["key", "legacy", "credential", "host"], indirect=True)
def test_direct_trust_precedes_only_the_selected_auth_source(direct, trust_views):
    case = direct
    view = trust_views.next(case, 0)
    assert view.display_name == case.tab.host.alias
    assert not case.reads and not case.server.password_attempts and not case.shells
    assert not case.route.known.exists() and case.tab._credential_sync_state.context is None
    view.respond(True)
    case.terminal.await_shell()
    case.terminal.await_exit()
    assert case.terminal.status == 0 and case.tab._marker.is_file()
    assert case.shells == [case.server] and case.server.pty_requests == 1
    case.route.keys([0])
    assert len(trust_views.shown) == 1
    context = case.tab._credential_sync_state.context
    if case.mode == "key":
        assert case.reads == [(SERVICE, passphrase_key(case.identity))]
        assert case.server.password_attempts == 0 and context is None
        return

    assert case.server.password_attempts == 1
    assert case.tab._password_source == case.tab._resolution.source == case.mode
    assert case.tab._resolution.credential_id == case.binding and case.tab._resolution.password is None
    if case.mode == "legacy":
        assert case.reads == [(case.secure.service_name, case.secure.key(*case.endpoint))]
        assert context is None
    else:
        assert case.reads == [(case.secure.service_name, f"credential:{case.binding}")]
        assert context.snapshot.credential_id == case.binding and context.service is case.tab._password_service
        assert unchanged(case.registry, context.snapshot)
