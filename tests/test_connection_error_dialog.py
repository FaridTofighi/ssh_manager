"""Synthetic modeless failure presentation, native actions and bounded geometry."""
from __future__ import annotations

import os
from unittest.mock import patch

import pytest

pytest.register_assert_rewrite("tests.recovery_geometry_fixture")

from tests.gtk_window_fixture import WindowSandbox
from tests.recovery_geometry_fixture import contained, scroll_end
from tests.test_local_terminal import pump

pytest_plugins = ["tests.recovery_geometry_fixture"]


def failure(**changes):
    from ophion.connection_failure import Failure

    values = dict(kind="network", title="Connection failed", description="The synthetic server did not respond.",
                  guidance="Check the address and network, then retry.",
                  details="Synthetic timeout\nCredentials: [redacted]", retry_allowed=True)
    values.update(changes)
    return Failure(**values)


@pytest.fixture
def dialogs():
    if os.environ.get("OPHION_TEST_DISPLAY") != "private-96dpi":
        pytest.skip("requires the private GTK runner")
    from ophion.gtkui.dialogs.connection_error import ConnectionErrorDialog

    sandbox = WindowSandbox(store=True)
    made = []
    actions = []

    def create(data=None):
        def called(action):
            assert dialog._closed and not dialog.get_visible()
            actions.append(action)
            # Reentrant/stale response cannot dispatch a second action.
            dialog.response(-10)

        dialog = ConnectionErrorDialog(sandbox.window, data or failure(), [("Host", "synthetic.invalid")],
                                       lambda: called("retry"), lambda: called("close"))
        made.append(dialog)
        dialog.show_all()
        dialog.show()
        assert pump(1, until=dialog.get_mapped)
        dialog.get_window().focus(0)
        pump(.06)
        return dialog

    yield create, actions
    for dialog in made:
        dialog.destroy()
    sandbox.close()
    pump(.05)


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_mapped_details_and_persistent_actions(scene, theme, monkeypatch):
    from gi.repository import Gtk
    from ophion.gtkui.dialogs.base import BaseDialog
    from ophion.gtkui.dialogs.connection_error import ConnectionErrorDialog
    from ophion.gtkui.theme.loader import get_theme_manager

    manager = get_theme_manager()
    monkeypatch.setattr(BaseDialog, "_work_area_height", lambda _dialog: 480)
    monkeypatch.setattr(BaseDialog, "_work_area_width", lambda _dialog: 640)
    old_mode = manager.mode
    manager.apply(theme)
    try:
        data = failure(description="A long synthetic description. " * 24,
                       details="Synthetic diagnostic <b>plain</b> " + "x" * 200 + "\n" * 2
                       + "More synthetic detail\n" * 120)
        dialog = ConnectionErrorDialog(scene.window, data,
                                       [("Host", "long-synthetic-" * 30), ("Port", "22")],
                                       lambda: None, lambda: None)
        scene.map(dialog, 480, 420)
        assert not dialog.get_modal()
        assert dialog.get_default_widget() is dialog.dismiss_button
        assert dialog.dismiss_button.has_focus()
        assert not dialog.details_expander.get_expanded()
        for expanded in (False, True, False, True):
            dialog.details_expander.set_expanded(expanded)
            pump(.12)
            assert dialog.get_allocated_height() <= int(480 * .85)
            assert dialog.get_allocated_width() <= dialog.width_limit()
            for button in (dialog.dismiss_button, dialog.close_button, dialog.retry_button):
                contained(button, dialog)
                assert not button.is_ancestor(dialog.scroller)
                button.grab_focus()
                pump(.02)
                assert button.has_focus()
            contained(dialog.scroller, dialog)
        visited = set()
        dialog.dismiss_button.grab_focus()
        for _step in range(24):
            visited.add(dialog.get_focus())
            dialog.child_focus(Gtk.DirectionType.TAB_FORWARD)
            pump(.01)
        assert {dialog.dismiss_button, dialog.close_button, dialog.retry_button, dialog.copy_button} <= visited
        dialog.copy_button.grab_focus()
        pump(.04)
        contained(dialog.copy_button, dialog.scroller)
        scroll_end(dialog.scroller)
        assert dialog.scroller.get_vadjustment().get_value() > 0
        assert dialog.details_view.get_buffer().get_text(
            *dialog.details_view.get_buffer().get_bounds(), True) == data.details
        assert dialog.details_view.get_accessible().get_name() == "Sanitized connection details"
        assert dialog.copy_details() == data.details
        dialog.destroy()
        pump(.04)
        assert dialog._on_retry is dialog._on_close is None
        assert dialog._layout_fit_idle == 0
    finally:
        manager.apply(old_mode)


@pytest.mark.parametrize("action", ["retry", "close", "dismiss", "escape", "window", "default"])
def test_native_actions_are_single_use_and_dismiss_is_safe(dialogs, action):
    from gi.repository import Gdk

    create, actions = dialogs
    dialog = create()
    if action in {"retry", "close", "dismiss"}:
        getattr(dialog, action + "_button").clicked()
    elif action == "escape":
        event = Gdk.Event.new(Gdk.EventType.KEY_PRESS)
        event.window = dialog.get_window()
        event.keyval = Gdk.KEY_Escape
        event.set_device(dialog.get_display().get_default_seat().get_keyboard())
        assert dialog.emit("key-press-event", event)
    elif action == "window":
        dialog.close()
    else:
        assert dialog.activate_default()
    assert pump(1, until=lambda: dialog._closed)
    assert actions == ([action] if action in {"retry", "close"} else [])
    assert dialog.copy_details() == ""
    assert dialog.details_view.get_buffer().get_char_count() == 0


def test_forbidden_retry_cannot_be_forced_by_response_or_show_all(dialogs):
    from gi.repository import Gtk

    create, actions = dialogs
    dialog = create(failure(kind="hostkey", retry_allowed=False))
    dialog.show_all()
    assert not dialog.retry_button.get_visible()
    assert not dialog.retry_button.get_sensitive()
    dialog.response(Gtk.ResponseType.APPLY)
    assert actions == [] and not dialog._closed
    dialog.dismiss_button.clicked()
    assert actions == []


def test_details_copy_is_plain_and_uses_only_sanitized_projection(dialogs):
    from gi.repository import Gdk, Gtk

    create, actions = dialogs
    dialog = create(failure(title="<b>Failure</b>", description="<i>literal</i>",
                            details="\x1b[31mSanitized [redacted]\x1b[0m\x00\n<b>literal</b>"))
    assert not dialog.heading.get_use_markup()
    assert dialog.heading.get_text() == "<b>Failure</b>"
    dialog.details_expander.set_expanded(True)
    pump(.05)
    dialog.copy_button.clicked()
    assert Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).wait_for_text() == "Sanitized [redacted]\n<b>literal</b>"
    assert not actions and dialog.get_mapped()


def test_empty_details_and_external_destroy_release_callbacks(dialogs):
    create, actions = dialogs
    dialog = create(failure(details=""))
    assert not dialog.details_expander.get_visible()
    assert not dialog.copy_button.get_sensitive()
    dialog.destroy()
    assert not actions
    assert dialog._on_retry is dialog._on_close is None


def test_parent_destruction_closes_dialog_without_action(dialogs):
    create, actions = dialogs
    dialog = create()
    dialog.get_transient_for().destroy()
    pump(.05)
    assert dialog._closed and not actions


def test_callback_failure_still_leaves_destroyed_dialog(dialogs):
    from gi.repository import Gtk

    create, actions = dialogs
    dialog = create()
    with patch.object(dialog, "_on_retry", side_effect=RuntimeError("synthetic callback failure")):
        with pytest.raises(RuntimeError, match="synthetic callback failure"):
            dialog._respond(dialog, Gtk.ResponseType.APPLY)
    assert dialog._closed and not actions
