"""Concurrent OpenSSH trust decisions on separate VTE PTYs owned by one window."""
from unittest.mock import Mock

import pytest

from ophion.config import HostEntry
from ophion.gtkui import gtk_terminal
from ophion.gtkui.controllers import connection_errors
from ophion.gtkui.terminal.auth import TabAuth
from ophion.inventory.linked_routes import with_links
from ophion.inventory.route_save import capture, save
from tests import test_linked_saved_transport as transport
from tests.test_proxyjump_route import fingerprint

saved_route = transport.saved_route
shell_requests = transport.shell_requests
trust_views = transport.trust_views


@pytest.fixture
def concurrent(saved_route, trust_views, monkeypatch):
    """Route A uses both fixture jumps. Route B starts at the second jump."""
    case = saved_route
    win = case.tab._parent_window()
    monkeypatch.setattr(connection_errors, "present", Mock())
    first = trust_views.next(case, 0)
    group, = win.manager.store.list_groups()
    middle = win.manager.store.find_host(group.id, case.route.nodes[1][0])
    target = case.route.nodes[-1]
    other = with_links(HostEntry("second-route", options={
        "hostname": "127.0.0.1", "port": str(target[1].port), "hostkeyalias": target[4],
    }), [middle.id])
    ok, message = save(win.manager, capture(win.manager, group.name, ""), other)
    assert ok, message
    win._credential_store.bind_host(other.id, case.credentials[-1].id)
    assert win.sessions.open_ssh_host(other) == other.alias
    queue = win._ssh_trust_queue
    transport._pump_until(lambda: len(queue.pending) == 2, "Second OpenSSH trust request did not queue")
    active, waiting = queue.pending
    second = waiting.tab
    assert active.tab is case.tab and second.host.id == other.id
    assert active.shown and not waiting.shown and trust_views.shown == [first]
    assert active.challenge.fingerprint == fingerprint(case.servers[0].host_key)
    assert waiting.challenge.fingerprint == fingerprint(case.servers[1].host_key)
    assert active.challenge.fingerprint != waiting.challenge.fingerprint
    assert case.terminal.pid != second._terminal.pid
    assert case.tab._linked_attempt is not second._linked_attempt
    assert not case.events and not case.route.known.exists()
    return case, first, second


def check_view(views, index, case, leg, route_indices):
    transport._pump_until(lambda: len(views.shown) > index, "No view for the expected SSH challenge")
    view = views.shown[index]
    assert view.route == tuple(("127.0.0.1", case.servers[i].port, case.route.nodes[i][2]) for i in route_indices)
    assert view.leg == route_indices.index(leg)
    assert view.challenge.fingerprint == fingerprint(case.servers[leg].host_key)
    assert view.challenge.identity == case.route.nodes[leg][4]
    return view


@pytest.mark.parametrize("saved_route", ["unknown-multi"], indirect=True)
def test_closing_pending_tab_leaves_only_other_route_authorized(concurrent, trust_views):
    case, first, second = concurrent
    case.tab._save_dialog = None
    TabAuth(case.tab, gtk_terminal)._on_tab_destroyed()
    current = check_view(trust_views, 1, case, 1, (1, 2))
    first.respond(True)  # Delayed response from the withdrawn, different key.
    case.terminal.await_exit()
    assert case.terminal.status != 0 and not case.events and not case.route.known.exists()
    assert second._pending_ssh_trust.challenge == current.challenge
    current.respond(True)
    destination = check_view(trust_views, 2, case, 2, (1, 2))
    case.route.keys([1])
    destination.respond(True)
    second._terminal.await_shell()
    second._terminal.await_exit()
    assert second._terminal.status == 0 and second._marker.is_file()
    assert not case.tab._marker.exists() and case.shells == [case.servers[2]]
    assert [s.password_attempts for s in case.servers] == [0, 1, 1]
    assert not case.servers[0].forwards
    assert set(case.servers[1].forwards.values()) == {("127.0.0.1", case.servers[2].port)}
    case.route.keys([1, 2])


@pytest.mark.parametrize("saved_route", ["unknown-multi"], indirect=True)
def test_reconnect_waits_for_its_own_fresh_decision_after_reject(concurrent, trust_views):
    case, first, second = concurrent
    generation = case.tab._connection_generation
    first.respond(False)
    current = check_view(trust_views, 1, case, 1, (1, 2))
    case.terminal.await_exit()
    assert case.terminal.status == 255 and not case.route.known.exists()
    # The real child watch has reaped this process. Supply VTE's exit bookkeeping.
    case.tab._session_active = False
    case.tab._child_pid = 0
    gtk_terminal.TerminalTab.reconnect(case.tab)
    queue = case.tab._parent_window()._ssh_trust_queue
    transport._pump_until(lambda: len(queue.pending) == 2, "Reconnect did not queue its fresh SSH challenge")
    assert case.tab._connection_generation is not generation
    assert queue.pending[0].tab is second and queue.pending[1].tab is case.tab
    first.respond(True)
    current.respond(False)
    second._terminal.await_exit()
    assert second._terminal.status == 255
    fresh = check_view(trust_views, 2, case, 0, (0, 1, 2))
    first.respond(True)
    current.respond(True)
    assert case.tab._pending_ssh_trust.challenge == fresh.challenge
    fresh.respond(False)
    case.terminal.await_exit()
    assert case.terminal.status == 255 and not queue.pending
    assert not case.events and not case.route.known.exists()
    assert not case.servers[0].forwards and not case.servers[1].forwards
    assert not case.servers[2]._transports and not case.shells
    assert not case.tab._marker.exists() and not second._marker.exists()


@pytest.mark.parametrize("saved_route", ["unknown-multi"], indirect=True)
def test_window_destroy_rejects_visible_and_waiting_processes(concurrent, trust_views):
    case, first, second = concurrent
    window = case.tab._parent_window()
    # Emit through the callback actually registered on the headless window port.
    destroy, = (args[1] for args, _ in window.connect.call_args_list if args and args[0] == "destroy")
    window.closing = True
    destroy(window)
    first.respond(True)
    for page in (case.tab, second):
        page._terminal.await_exit()
        assert page._terminal.status == 255
        assert page._pending_ssh_trust is None and not page._marker.exists()
    assert trust_views.shown == [first] and not window._ssh_trust_queue.pending
    assert not case.events and not case.route.known.exists()
    assert not case.servers[0].forwards and not case.servers[1].forwards
    assert not case.servers[2]._transports and not case.shells
