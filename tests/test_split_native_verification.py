"""An independent split trust decision must leave its authenticated parent shell usable."""
from types import SimpleNamespace

import pytest

from ophion.gtkui.controllers import linked_session
from tests import test_linked_saved_transport as transport


saved_route = transport.saved_route
shell_requests = transport.shell_requests
trust_views = transport.trust_views


@pytest.mark.parametrize("saved_route", ["default"], indirect=True)
@pytest.mark.parametrize("decisions", [(False,), (True, False), (True, True)],
                         ids=["reject-jump", "reject-destination", "accept-both"])
def test_split_verifies_its_own_route_with_parent_shell_open(saved_route, trust_views, decisions):
    case = saved_route
    parent = case.tab
    case.terminal.await_shell(keep_open=True)
    parent_attempt = parent._linked_attempt
    generation = parent._connection_generation
    target = case.servers[-1]
    assert case.shells == [target] and not trust_views.shown
    original_events = [event for index, cred in enumerate(case.credentials)
                       for event in (("read", cred.id), ("submit", index, True))]
    assert case.events == original_events
    case.route.keys([0, 1])

    # This file belongs to the disposable route. Its absence makes both keys
    # new to the split while the established parent continues on its own PTY.
    case.route.known.unlink()
    child = case.split()
    split_case = SimpleNamespace(route=case.route, terminal=child._terminal)
    expected = original_events.copy()
    for leg, accept in enumerate(decisions):
        view = trust_views.next(split_case, leg)
        assert view.parent is parent._parent_window() is child._parent_window()
        assert view.display_name == case.route.nodes[leg][0]
        assert child._linked_attempt is not parent_attempt
        assert child._password_provider is not parent._password_provider
        assert child._terminal.pid != case.terminal.pid
        assert child._terminal.config != case.terminal.config
        assert case.terminal.status is None and case.events == expected
        case.route.keys(range(leg))
        view.respond(accept)
        if accept:
            expected += [("read", case.credentials[leg].id), ("submit", leg, True)]

    if all(decisions):
        child._terminal.await_shell()
        child._terminal.await_exit()
        assert child._terminal.status == 0 and child._marker.is_file()
        assert case.shells == [target, target]
    else:
        child._terminal.await_exit()
        assert child._terminal.status == 255 and not child._marker.exists()
        assert child._connection_failure.kind == "trust" and not child._connection_failure.retry_allowed
        assert child._connection_failure.trust_scope == ("destination" if len(decisions) == 2 else "ProxyJump 1")
        assert case.shells == [target]
        # A late acceptance from the dismissed split view cannot change trust.
        view.respond(True)
    case.route.keys(range(sum(decisions)))
    assert case.events == expected and len(trust_views.shown) == len(decisions)

    linked_session.release(child)
    assert not child._terminal.config.exists() and case.terminal.config.is_file()
    assert parent._linked_attempt is parent_attempt and parent._connection_generation is generation
    assert parent._connection_failure is None and case.terminal.status is None
    case.terminal.finish_shell()
    case.terminal.await_exit()
    assert case.terminal.status == 0 and b"SESSION CHECK OK" in case.terminal.output
