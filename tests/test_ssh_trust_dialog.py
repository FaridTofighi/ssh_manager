"""Exercise the real trust queue and dialog response wiring with headless widget ports."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from ophion.gtkui.dialogs import ssh_trust
from ophion.gtkui.terminal.hostkeys import TabHostKeys
from ophion.ssh_trust_prompt import Challenge


ROUTE = (("jump.test", 22, "jump-user"), ("2001:db8::2", 2222, "remote"))
KEY = Challenge("effective-key-alias", "ED25519", "SHA256:" + "A" * 43)


class Signals:
    def __init__(self):
        self.handlers = {}
        self.next_id = 0

    def connect(self, event, callback):
        self.next_id += 1
        self.handlers[self.next_id] = event, callback
        return self.next_id

    def disconnect(self, index):
        del self.handlers[index]

    def destroy(self):
        for event, callback in list(self.handlers.values()):
            if event == "destroy":
                callback(self)


class Tab(Signals):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self._connection_generation = object()
        self._linked_attempt = SimpleNamespace(trust_names=("Bastion", "Inventory alias"))
        self._terminal = object()
        self._hide_host_key_bar = Mock()

    def _parent_window(self):
        return self.window


@pytest.fixture
def views(monkeypatch):
    opened = []

    def present(parent, route, leg, challenge, respond, *, display_name=None):
        view = SimpleNamespace(parent=parent, route=route, leg=leg, challenge=challenge, decide=respond,
                               display_name=display_name, closed=Mock(side_effect=lambda: respond(False)))
        opened.append(view)
        return view.closed

    monkeypatch.setattr(ssh_trust, "present", present)
    return opened


def test_same_window_serializes_and_other_windows_can_proceed(views):
    main, other = Signals(), Signals()
    first, second, third = Tab(main), Tab(main), Tab(other)
    first._host_key_prompt = object()
    results = [Mock(), Mock(), Mock()]
    ssh_trust.request(first, ROUTE, 0, KEY, results[0])
    ssh_trust.request(second, ROUTE, 1, KEY, results[1])
    ssh_trust.request(third, ROUTE, 0, KEY, results[2])
    assert [v.parent for v in views] == [main, other]
    first._hide_host_key_bar.assert_called_once()
    views[0].decide(True)
    results[0].assert_called_once_with(True)
    views[0].closed.assert_called_once()
    assert views[2].parent is main and views[2].challenge is KEY and views[2].route == ROUTE
    assert views[2].display_name == "Inventory alias" and views[2].leg == 1
    views[0].decide(True)
    views[2].decide(False)
    results[1].assert_called_once_with(False)
    results[2].assert_not_called()
    views[1].decide(True)
    results[2].assert_called_once_with(True)
    assert not first.handlers and not second.handlers and not third.handlers


@pytest.mark.parametrize("where", ["active", "queued"])
def test_withdrawal_is_idempotent_and_late_decision_inert(views, where):
    window = Signals()
    first, second = Tab(window), Tab(window)
    a, b = Mock(), Mock()
    cancel_a = ssh_trust.request(first, ROUTE, 0, KEY, a)
    cancel_b = ssh_trust.request(second, ROUTE, 1, KEY, b)
    if where == "active":
        cancel_a()
        cancel_a()
        views[0].decide(True)
        views[1].decide(True)
        a.assert_not_called()
        b.assert_called_once_with(True)
    else:
        cancel_b()
        cancel_b()
        views[0].decide(True)
        assert len(views) == 1
        a.assert_called_once_with(True)
        b.assert_not_called()


@pytest.mark.parametrize("change", ["generation", "attempt", "terminal", "window", "destroyed", "closing"])
def test_accept_revalidates_exact_owner(views, change):
    tab = Tab(Signals())
    decide = Mock()
    ssh_trust.request(tab, ROUTE, 1, KEY, decide)
    if change == "closing":
        tab.window.closing = True
    else:
        field = {"generation": "_connection_generation", "attempt": "_linked_attempt", "terminal": "_terminal",
                 "window": "window", "destroyed": "_destroyed"}[change]
        setattr(tab, field, object())
    views[0].decide(True)
    decide.assert_called_once_with(False)


def test_window_destruction_denies_active_and_queued_without_showing_next(views):
    window = Signals()
    a, b = Mock(), Mock()
    ssh_trust.request(Tab(window), ROUTE, 0, KEY, a)
    ssh_trust.request(Tab(window), ROUTE, 1, KEY, b)
    window.destroy()
    views[0].decide(True)
    assert len(views) == 1
    a.assert_called_once_with(False)
    b.assert_called_once_with(False)


def test_tab_destruction_and_stale_queued_tab(views):
    window = Signals()
    first, second = Tab(window), Tab(window)
    a, b = Mock(), Mock()
    ssh_trust.request(first, ROUTE, 0, KEY, a)
    ssh_trust.request(second, ROUTE, 1, KEY, b)
    second._connection_generation = object()
    first.destroy()
    assert len(views) == 1
    a.assert_called_once_with(False)
    b.assert_called_once_with(False)


def test_no_owner_and_duplicate_and_invalid_requests_are_denied(views):
    tab = Tab(Signals())
    rejected, accepted = Mock(), Mock()
    ssh_trust.request(Tab(None), ROUTE, 0, KEY, rejected)
    ssh_trust.request(tab, ROUTE, -1, KEY, rejected)
    ssh_trust.request(tab, ROUTE, 1, KEY, accepted)
    ssh_trust.request(tab, ROUTE, 0, KEY, rejected)
    assert rejected.call_count == 3 and all(c.args == (False,) for c in rejected.call_args_list)
    assert len(views) == 1
    views[0].decide(True)
    accepted.assert_called_once_with(True)


@pytest.mark.parametrize("leg,scope", [(0, "Jump host 1 of 1"), (1, "Destination")])
@pytest.mark.parametrize("action_name", ["accept", "reject", "generic-ok", "escape", "close", "destroy"])
def test_view_labels_fingerprint_copy_and_explicit_response_ports(monkeypatch, leg, scope, action_name):
    # No GTK widgets are instantiated. Exercise present's actual action wiring.
    dialog, copy, clipboard, decide, label = Mock(), Mock(), Mock(), Mock(), Mock()
    base = Mock(return_value=dialog)
    gtk = SimpleNamespace(Button=SimpleNamespace(new_with_mnemonic=Mock(return_value=copy)),
                          Align=ssh_trust.Gtk.Align, ResponseType=ssh_trust.Gtk.ResponseType,
                          Clipboard=SimpleNamespace(get=Mock(return_value=clipboard)))
    monkeypatch.setattr(ssh_trust, "Gtk", gtk)
    monkeypatch.setattr(ssh_trust, "BaseDialog", base)
    monkeypatch.setattr(ssh_trust, "wrapped_label", label)
    parent = object()
    dismiss = ssh_trust.present(parent, ROUTE, leg, KEY, decide, display_name="Inventory name")
    assert base.call_args.args == (parent, "Verify SSH host identity")
    text = "\n".join(c.args[0] for c in label.call_args_list)
    assert scope in text and "Inventory name" in text and KEY.identity in text
    assert KEY.algorithm in text and KEY.fingerprint in text
    assert "jump-user@jump.test:22 → remote@[2001:db8::2]:2222" in text
    assert "known-hosts policy" in text
    dialog.add_primary.assert_called_once_with("_Accept & Connect", gtk.ResponseType.ACCEPT, default=False)
    dialog.set_default_response.assert_called_once_with(gtk.ResponseType.CANCEL)
    dialog.set_initial_focus.assert_called_once_with(dialog.add_cancel.return_value)
    action = dict(c.args for c in dialog.connect.call_args_list)
    copy.connect.call_args.args[1](copy)
    clipboard.set_text.assert_called_once_with(KEY.fingerprint, -1)
    decide.assert_not_called()
    if action_name == "escape":
        assert action["key-press-event"](dialog, SimpleNamespace(keyval=ssh_trust.Gdk.KEY_Escape))
    elif action_name == "close":
        assert action["delete-event"](dialog, None)
    elif action_name == "destroy":
        action["destroy"](dialog)
    else:
        response = {"accept": gtk.ResponseType.ACCEPT, "reject": gtk.ResponseType.CANCEL,
                    "generic-ok": gtk.ResponseType.OK}[action_name]
        action["response"](dialog, response)
    action["response"](dialog, gtk.ResponseType.ACCEPT)
    action["destroy"](dialog)
    decide.assert_called_once_with(action_name == "accept")
    dismiss()
    dialog.destroy.assert_called_once()


def test_prepared_direct_never_polls_terminal_for_unknown_key_or_passphrase():
    tab = Tab(Signals())
    tab._child_pid = 17
    tab._authenticated = False
    tab._passphrase_fill = Mock()
    tab.passphrase_provider = Mock()
    tab._terminal_tail = Mock(side_effect=AssertionError("Unexpected terminal text access"))
    g = SimpleNamespace(GLib=SimpleNamespace(SOURCE_REMOVE=False, timeout_add=Mock()))
    keys = TabHostKeys(tab, g)
    keys._on_host_key_output()
    keys._on_passphrase_output()
    assert keys._check_host_key_prompt() is False and keys._check_passphrase_prompt() is False
    g.GLib.timeout_add.assert_not_called()
    tab.passphrase_provider.assert_not_called()
    tab._terminal_tail.assert_not_called()



def test_direct_scope_and_invalid_display_name(views):
    tab = Tab(Signals())
    route = (ROUTE[1],)
    tab._linked_attempt.trust_names = ("alias\nmisleading text",)
    cancel = ssh_trust.request(tab, route, 0, KEY, Mock())
    assert ssh_trust._scope(route, 0) == "Direct SSH host"
    assert views[0].display_name is None
    cancel()


def test_untyped_challenge_cannot_open_trust_view(views):
    decide = Mock()
    ssh_trust.request(Tab(Signals()), ROUTE, 1, "accept this terminal text", decide)
    decide.assert_called_once_with(False)
    assert not views


def test_view_failure_denies_only_its_request_and_redacts_exception(monkeypatch, caplog):
    window = Signals()
    replies = [Mock(), Mock(), Mock()]
    views = []

    def present(parent, route, leg, challenge, respond, **kwargs):
        if len(views) == 1:
            views.append(None)
            raise RuntimeError("private-exception-text")
        views.append(respond)
        return lambda: None

    monkeypatch.setattr(ssh_trust, "present", present)
    for reply in replies:
        ssh_trust.request(Tab(window), ROUTE, 0, KEY, reply)
    views[0](False)
    replies[0].assert_called_once_with(False)
    replies[1].assert_called_once_with(False)
    views[2](True)
    replies[2].assert_called_once_with(True)
    assert "could not be displayed" in caplog.text and "private-exception-text" not in caplog.text
