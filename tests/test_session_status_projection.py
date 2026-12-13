"""Inventory projection follows live bound views, never a last-callback winner."""
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from ophion.config import HostEntry
from ophion.gtkui.controllers.session_status import bind, bind_secondary
from ophion.gtkui.controllers.temporary_connection import TemporaryHost
from ophion.gtkui.theme.tokens import ConnectionStatus as Status
from ophion.host_utils import host_config_key


class Page:
    def __init__(self, host, status=Status.UNKNOWN):
        self.host, self.status = host, status
        self._secondary_connection = None
        self.handlers = {}
        self.transport, self.terminal = object(), object()
        self.reconnect = Mock(side_effect=AssertionError("No transport work"))
        self.disconnect = Mock(side_effect=AssertionError("No transport work"))

    def connect(self, name, callback):
        self.handlers.setdefault(name, []).append(callback)
        return sum(map(len, self.handlers.values()))

    def emit(self, name, *args):
        for callback in tuple(self.handlers.get(name, ())):
            callback(self, *args)

    def change(self, status, connected=False):
        self.status = status
        self.emit("status-changed", self.host.alias, connected)


def host(alias="one", *, host_id=None, parent="inventory"):
    return HostEntry(alias, {"hostname": "synthetic.invalid"}, parent_group=parent,
                     child_group="hosts.conf", id=host_id)


def controller(*pages):
    tree = SimpleNamespace(host_status={}, host_lookup={host_config_key(page.host): page.host for page in pages})

    def status(key, value):
        tree.host_status[key] = value

    tree.set_host_status_for_key = Mock(side_effect=status)
    notebook = SimpleNamespace(tabs=Mock(return_value=list(pages)))
    window = SimpleNamespace(tree=tree, terminal_tabs=notebook,
                             creds=SimpleNamespace(host_key=host_config_key), closing=False)
    return SimpleNamespace(win=window, notify_connection_success=Mock(), inventory_host=lambda host_id: next(
        (host for host in tree.host_lookup.values() if host.id == host_id), None,
    ))


@pytest.mark.parametrize("peer_state,expected", [
    (Status.CONNECTED, "connected"), (Status.CONNECTING, "connecting"),
    (Status.FAILED, "failed"), (Status.UNKNOWN, "failed"),
])
@pytest.mark.parametrize("host_id", [None, "stable-id"])
def test_live_peer_wins_failure_and_close(peer_state, expected, host_id):
    original = host(host_id=host_id)
    failed, peer = Page(original), Page(replace(original), peer_state)
    owner = controller(failed, peer)
    for tab in (failed, peer):
        bind(owner, tab, tab.host)
    failed.change(Status.FAILED)
    failed.emit("session-closed", original.alias, False)
    assert owner.win.tree.host_status[host_config_key(original)] == expected
    owner.notify_connection_success.assert_not_called()
    failed.reconnect.assert_not_called()
    peer.disconnect.assert_not_called()


def test_split_only_transitions_reproject_without_changing_primary_state():
    original = host()
    primary, child = Page(original, Status.FAILED), Page(original)
    owner = controller(primary)
    bind(owner, primary, original)
    primary._secondary_connection = child
    bind_secondary(primary, child)
    assert "status-changed" in child.handlers
    transport, terminal = primary.transport, primary.terminal
    child.change(Status.CONNECTING)
    assert owner.win.tree.host_status[host_config_key(original)] == "connecting"
    child.change(Status.CONNECTED, True)
    assert owner.win.tree.host_status[host_config_key(original)] == "connected"
    assert primary.status is Status.FAILED
    child.change(Status.UNKNOWN)
    child.emit("session-closed", original.alias, True)
    assert owner.win.tree.host_status[host_config_key(original)] == "failed"
    assert primary.transport is transport and primary.terminal is terminal
    assert owner.notify_connection_success.call_count == 1


def test_live_split_keeps_inventory_connected_when_primary_ends():
    original = host()
    primary, child = Page(original), Page(original, Status.CONNECTED)
    primary._secondary_connection = child
    owner = controller(primary)
    bind(owner, primary, original)  # An already adopted child is bound as well.
    primary.change(Status.FAILED)
    primary.emit("session-closed", original.alias, False)
    assert owner.win.tree.host_status[host_config_key(original)] == "connected"
    primary.emit("destroy")
    assert owner.win.tree.host_status[host_config_key(original)] == "unknown"


def test_replaced_split_late_signals_do_not_notify_or_override_current_pane():
    original = host()
    primary, old, replacement = Page(original, Status.FAILED), Page(original), Page(original)
    owner = controller(primary)
    bind(owner, primary, original)
    primary._secondary_connection = old
    bind_secondary(primary, old)
    primary._secondary_connection = replacement
    bind_secondary(primary, replacement)
    replacement.change(Status.CONNECTING)
    old.change(Status.CONNECTED, True)
    old.emit("session-closed", original.alias, False)
    old.emit("destroy")
    assert owner.win.tree.host_status[host_config_key(original)] == "connecting"
    owner.notify_connection_success.assert_not_called()


def test_normal_close_cannot_leave_stale_connected_view_winning_next_failure():
    original = host()
    closed, retry = Page(original, Status.CONNECTED), Page(original, Status.CONNECTING)
    owner = controller(closed, retry)
    bind(owner, closed, original)
    bind(owner, retry, original)
    closed.emit("session-closed", original.alias, True)
    retry.change(Status.FAILED)
    assert owner.win.tree.host_status[host_config_key(original)] == "failed"
    closed.change(Status.CONNECTING)  # A deliberate new attempt resets ended bookkeeping.
    assert owner.win.tree.host_status[host_config_key(original)] == "connecting"


def test_status_enum_is_authoritative_and_success_notified_once():
    original = host()
    tab = Page(original)
    owner = controller(tab)
    bind(owner, tab, original)
    tab.change(Status.CONNECTING, True)
    tab.change(Status.FAILED, True)
    tab.change(Status.UNKNOWN, True)
    tab.change("not-a-status", True)
    owner.notify_connection_success.assert_not_called()
    tab.change(Status.CONNECTED, False)
    owner.notify_connection_success.assert_not_called()
    tab.change(Status.CONNECTED, True)
    tab.change(Status.CONNECTED, True)
    owner.notify_connection_success.assert_called_once_with(original)
    assert owner.win.tree.host_status[host_config_key(original)] == "connected"


def test_same_alias_different_uuid_or_folder_is_not_a_live_peer():
    for original, other in ((host(host_id="first"), host(host_id="second")),
                            (host(parent="first"), host(parent="second"))):
        failed, unrelated = Page(original), Page(other, Status.CONNECTED)
        owner = controller(failed, unrelated)
        # Same-path aliases in different UUID generations cannot coexist in one
        # projected row; make the first host the current authoritative row.
        owner.win.tree.host_lookup[host_config_key(original)] = original
        bind(owner, failed, original)
        bind(owner, unrelated, other)
        failed.change(Status.FAILED)
        assert owner.win.tree.host_status[host_config_key(original)] == "failed"


def test_uuid_rename_updates_current_row_not_reused_old_alias():
    original = host(host_id="stable-id")
    tab = Page(original)
    owner = controller(tab)
    bind(owner, tab, original)
    renamed = replace(original, alias="renamed")
    replacement = replace(original, id="different-id")
    owner.win.tree.host_lookup = {host_config_key(renamed): renamed, host_config_key(replacement): replacement}
    tab.change(Status.FAILED)
    assert owner.win.tree.host_status == {host_config_key(renamed): "failed"}


def test_deleted_uuid_never_updates_alias_replacement():
    original = host(host_id="deleted-id")
    tab = Page(original)
    owner = controller(tab)
    bind(owner, tab, original)
    owner.win.tree.host_lookup[host_config_key(original)] = replace(original, id="replacement-id")
    tab.change(Status.FAILED)
    tab.emit("destroy")
    owner.win.tree.set_host_status_for_key.assert_not_called()


def test_filtered_uuid_keeps_status_for_when_inventory_row_becomes_visible_again():
    original = host(host_id="hidden-id")
    tab = Page(original)
    owner = controller(tab)
    owner.inventory_host = Mock(return_value=original)
    bind(owner, tab, original)
    owner.win.tree.host_lookup.clear()  # Search is showing a different subset.
    tab.change(Status.FAILED)
    assert owner.win.tree.host_status[host_config_key(original)] == "failed"
    owner.inventory_host.assert_called_once_with(original.id)


def test_temporary_local_and_intentionally_unbound_file_views_stay_out():
    original = host()
    primary = Page(original)
    temporary = Page(TemporaryHost("adhoc", {"hostname": "synthetic.invalid"}))
    local = Page(original)
    local.is_local = True
    files = Page(original, Status.CONNECTED)
    owner = controller(primary, temporary, local, files)
    bind(owner, primary, original)
    bind(owner, temporary, temporary.host)
    bind(owner, local, original)
    assert not temporary.handlers and not local.handlers
    primary.change(Status.FAILED)
    assert owner.win.tree.host_status == {host_config_key(original): "failed"}
    assert not files.handlers  # open_transfer_host(bind_status=False) remains opt-out.


def test_destroy_preserves_live_peer_and_then_last_failure():
    original = host()
    failed, live = Page(original, Status.FAILED), Page(original, Status.CONNECTED)
    owner = controller(failed, live)
    bind(owner, failed, original)
    bind(owner, live, original)
    failed.emit("destroy")
    assert owner.win.tree.host_status[host_config_key(original)] == "connected"
    live.change(Status.FAILED)
    live.emit("destroy")
    assert owner.win.tree.host_status[host_config_key(original)] == "failed"
    live.change(Status.CONNECTED, True)
    assert owner.win.tree.host_status[host_config_key(original)] == "failed"
    owner.notify_connection_success.assert_not_called()


def test_binding_is_idempotent_and_duplicate_status_writes_are_coalesced():
    original = host()
    tab = Page(original)
    owner = controller(tab)
    bind(owner, tab, original)
    bind(owner, tab, original)
    assert {name: len(callbacks) for name, callbacks in tab.handlers.items()} == {
        "status-changed": 1, "session-closed": 1, "destroy": 1,
    }
    tab.change(Status.FAILED)
    tab.change(Status.FAILED)
    tab.emit("session-closed", original.alias, False)
    owner.win.tree.set_host_status_for_key.assert_called_once_with(host_config_key(original), "failed")


def test_shutdown_does_not_write_inventory():
    original = host()
    tab = Page(original)
    owner = controller(tab)
    bind(owner, tab, original)
    owner.win.closing = True
    tab.change(Status.FAILED)
    tab.change(Status.CONNECTED, True)
    tab.emit("destroy")
    owner.win.tree.set_host_status_for_key.assert_not_called()
    owner.notify_connection_success.assert_not_called()


def test_native_session_page_status_close_and_destroy_signals():
    from tests.gtk_window_fixture import display_available

    if not display_available():
        pytest.skip("GTK display unavailable")
    from gi.repository import Gtk
    from ophion.gtkui.session_page import SessionPage

    original = host()
    first, second = SessionPage(), SessionPage()
    for page in (first, second):
        page._host = original
    first._status, second._status = Status.CONNECTING, Status.CONNECTED
    owner = controller(first, second)
    container = Gtk.Box()
    container.pack_start(first, True, True, 0)
    container.pack_start(second, True, True, 0)
    window = Gtk.Window()
    window.add(container)
    try:
        bind(owner, first, original)
        bind(owner, second, original)
        window.show_all()
        assert window.get_mapped()
        first._status = Status.FAILED
        first.emit("status-changed", original.alias, False)
        first.emit("session-closed", original.alias, False)
        assert owner.win.tree.host_status[host_config_key(original)] == "connected"
        second._status = Status.UNKNOWN
        second.emit("session-closed", original.alias, True)
        assert owner.win.tree.host_status[host_config_key(original)] == "failed"
        first.destroy()
        assert owner.win.tree.host_status[host_config_key(original)] == "failed"
        owner.notify_connection_success.assert_not_called()
    finally:
        window.destroy()


def test_native_manual_split_close_reprojects_at_terminal_destruction(monkeypatch, tmp_path):
    from tests.gtk_window_fixture import display_available

    if not display_available():
        pytest.skip("GTK display unavailable")
    from gi.repository import Gtk
    from ophion.gtk_terminal import TerminalTab

    for variable in ("HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME"):
        directory = tmp_path / variable.lower()
        directory.mkdir()
        monkeypatch.setenv(variable, str(directory))
    # Exercise the real mounted pane and teardown, without starting SSH.
    begin = Mock(side_effect=AssertionError("No authentication or transport work"))
    monkeypatch.setattr(TerminalTab, "_begin_connect", begin)
    original = host()
    primary = TerminalTab(original, lambda *_args: None, autostart=False)
    owner = controller(primary)
    window = Gtk.OffscreenWindow()
    window.add(primary)
    try:
        bind(owner, primary, original)
        window.show_all()
        primary._set_status("Connection failed", False)
        primary._duplicate_pane_once()
        child = primary._secondary_connection
        terminal = primary._secondary_terminal
        assert terminal.get_mapped()
        bind_secondary(primary, child)  # Repeated adoption must not add handlers.
        child._set_status("Connected", True)
        assert owner.win.tree.host_status[host_config_key(original)] == "connected"
        assert primary.status is Status.FAILED
        main_terminal, main_pane = primary._terminal, primary._pane_container
        observed = []
        terminal.connect("destroy", lambda *_args: observed.append(
            (owner.win.tree.host_status[host_config_key(original)], primary._secondary_connection)))
        writes = owner.win.tree.set_host_status_for_key.call_count
        primary._close_duplicate_pane()
        assert observed == [("failed", None)]
        assert owner.win.tree.set_host_status_for_key.call_count == writes + 1
        assert child._inventory_status_projection.destroyed
        assert primary._terminal is main_terminal and primary._pane_container is main_pane
        assert primary.status is Status.FAILED and not primary._destroyed
        assert primary._secondary_terminal is None
        begin.assert_not_called()
    finally:
        window.destroy()
