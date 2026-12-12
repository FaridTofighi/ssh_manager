"""Nonvisual controller ports: fake views, no GTK objects or terminal connections."""
from types import SimpleNamespace
from unittest import mock

import pytest

from ophion.gtkui.controllers import macro_management as management
from ophion.gtkui.sidebar_views import SidebarViewId


class Steps:
    def __len__(self):
        return 7

    def __iter__(self):
        raise AssertionError("Sidebar must not inspect command contents")


@pytest.fixture
def bound():
    tab = SimpleNamespace(_session_active=True, _destroyed=False)
    term = object()
    tab._terminals = lambda: [term]
    model = SimpleNamespace(id="stable-id", name="Unicode λ", shortcut=[], steps=Steps())
    listeners = []
    owner = SimpleNamespace(
        win=SimpleNamespace(closing=False, terminal_tabs=SimpleNamespace()),
        state="ready", recording=None, pending_recording=None, last_save_error="",
        store=SimpleNamespace(list_sorted=mock.Mock(return_value=[model])),
        settings=SimpleNamespace(macros=SimpleNamespace(confirm_multi_session=True)),
        _current_terminal=lambda: (tab, term), _busy=lambda _tab: False,
        _label=lambda _tab: "Synthetic session", _status_text=lambda: "0:03 · 2 steps",
        create_macro=mock.Mock(), edit_macro=mock.Mock(), delete_macro=mock.Mock(),
        duplicate_macro=mock.Mock(), run_macro=mock.Mock(), toggle_recording=mock.Mock(),
        save_pending_recording=mock.Mock(), set_confirm_multi_session=mock.Mock(),
        _ensure_unlocked=mock.Mock(), management_open=None,
    )
    def subscribe(callback):
        listeners.append(callback)
        return lambda: listeners.remove(callback)
    owner.subscribe = subscribe
    sidebar, view = mock.Mock(), mock.Mock()
    with mock.patch.object(management, "MacroManagementView", return_value=view):
        management.bind(owner, sidebar)
    yield owner, sidebar, view, tab, term, listeners
    owner.management.close()


def test_open_uses_retained_tool_without_inventory_mutation_or_execution(bound):
    owner, sidebar, view, *_ = bound
    owner.management_open()
    sidebar.on_reopen_content.assert_called_once_with()
    sidebar.show_tool.assert_called_once_with(SidebarViewId.MACROS)
    sidebar.on_view_changed.assert_not_called()
    view.focus_search.assert_called_once_with()
    owner.run_macro.assert_not_called()
    owner.toggle_recording.assert_not_called()


@pytest.mark.parametrize("callback,method", [("on_edit", "edit_macro"), ("on_delete", "delete_macro"),
                                            ("on_duplicate", "duplicate_macro"), ("on_run", "run_macro")])
def test_explicit_actions_delegate_exact_stable_id(bound, callback, method):
    owner, _sidebar, view, *_ = bound
    getattr(view, callback)("stable-id")
    getattr(owner, method).assert_called_once_with("stable-id")


def test_projection_contains_metadata_only_and_effective_shortcut(bound):
    owner, _sidebar, view, *_ = bound
    registry = mock.Mock()
    registry.effective_accels.return_value = ("<Primary>F8",)
    owner.win.shortcut_registry = registry
    with mock.patch.object(management, "accel_text", return_value="Ctrl+F8"):
        owner.management.catalog()
    registry.effective_accels.assert_called_once_with("macro:stable-id")
    row = view.set_items.call_args.args[0][0]
    assert vars(row) == dict(id="stable-id", name="Unicode λ", shortcut_label="Ctrl+F8", step_count=7)


def test_recording_ticks_do_not_reload_catalog(bound):
    owner, _sidebar, view, tab, *_ = bound
    owner.store.list_sorted.reset_mock()
    view.set_items.reset_mock()
    owner.recording = SimpleNamespace(tab=tab)
    owner.management.changed("recording")
    owner.store.list_sorted.assert_not_called()
    view.set_items.assert_not_called()
    assert view.set_recording.call_args.args[:2] == (True, "Recording in Synthetic session · 0:03 · 2 steps")
    assert management.actions_available(owner) == (False, False)


def test_pending_recording_reviews_existing_draft_and_keeps_rail_indicator(bound):
    owner, sidebar, view, *_ = bound
    owner.pending_recording = object()
    owner.management.context()
    view.on_record()
    owner.save_pending_recording.assert_called_once_with()
    owner.toggle_recording.assert_not_called()
    assert sidebar.rail.set_recording.call_args.args[0] is False
    assert sidebar.rail.set_recording.call_args.kwargs == {"pending": True}


def test_new_and_record_use_existing_controller_workflows(bound):
    owner, _sidebar, view, *_ = bound
    view.on_new()
    view.on_record()
    owner.create_macro.assert_called_once_with()
    owner.toggle_recording.assert_called_once_with()


def test_reentrant_actions_are_not_dispatched_twice(bound):
    owner, _sidebar, view, *_ = bound
    owner.create_macro.side_effect = lambda: view.on_new()
    view.on_new()
    owner.create_macro.assert_called_once_with()


def test_unavailable_store_does_not_leak_cached_names(bound):
    owner, _sidebar, view, *_ = bound
    owner.state = "locked"
    owner.store.list_sorted.reset_mock()
    owner.management.catalog()
    owner.store.list_sorted.assert_not_called()
    view.set_items.assert_called_with([])
    view.set_state.assert_called_with("locked", "")
    assert management.actions_available(owner) == (False, True)


def test_failed_save_is_exposed_without_success_claim(bound):
    owner, _sidebar, view, *_ = bound
    owner.last_save_error = "Changes remain unsaved."
    owner.management.changed("state")
    view.set_state.assert_called_with("ready", "Changes remain unsaved.")


def test_disconnect_busy_and_shutdown_disable_actions(bound):
    owner, _sidebar, _view, tab, *_ = bound
    assert management.actions_available(owner) == (True, True)
    tab._session_active = False
    assert management.actions_available(owner) == (False, False)
    tab._session_active = True
    owner._busy = lambda _tab: True
    assert management.actions_available(owner) == (False, False)
    owner.win.closing = True
    assert management.actions_available(owner) == (False, False)


def test_destroy_unsubscribes_and_stale_actions_do_nothing(bound):
    owner, _sidebar, view, _tab, _term, listeners = bound
    assert len(owner.win.terminal_tabs._input_policy_listeners) == len(listeners) == 1
    owner.management.close()
    owner.management.close()
    view.on_new()
    view.on_run("stable-id")
    assert not listeners and not owner.win.terminal_tabs._input_policy_listeners
    assert owner.management_open is None
    owner.create_macro.assert_not_called()
    owner.run_macro.assert_not_called()


def test_bind_is_idempotent(bound):
    owner, sidebar, *_ = bound
    original = owner.management
    with mock.patch.object(management, "MacroManagementView") as constructor:
        management.bind(owner, sidebar)
    constructor.assert_not_called()
    assert owner.management is original
