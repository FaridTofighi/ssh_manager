"""Real mapped action access and retained editor/output geometry, synthetic only."""

from types import SimpleNamespace

import pytest

pytest.register_assert_rewrite("tests.recovery_geometry_fixture")

from tests.recovery_geometry_fixture import contained, descendants, scroll_end
from tests.test_local_terminal import pump

pytest_plugins = ["tests.recovery_geometry_fixture"]


def assert_action_access(dialog):
    from gi.repository import Gtk
    from ophion.gtkui.widgets.management import ActionBar

    bars = [widget for widget in descendants(dialog) if isinstance(widget, ActionBar)]
    assert bars
    for bar in bars:
        assert bar.get_mapped(), "populated operation action group is hidden"
        viewport = bar.get_children()[0]
        assert isinstance(viewport, Gtk.ScrolledWindow)
        contained(viewport, dialog)
        buttons = [widget for widget in descendants(bar) if isinstance(widget, Gtk.Button)]
        assert buttons
        for button in buttons:
            assert button.get_mapped(), button.get_label()
            assert button.get_allocated_height() >= button.get_preferred_height_for_width(
                button.get_allocated_width())[0], button.get_label()
            if button.get_sensitive():
                button.grab_focus()
                pump(.03)
                assert button.has_focus(), button.get_label()
                contained(button, viewport)


def test_populated_command_editor_actions_and_streams(scene):
    from gi.repository import Gtk
    from ophion.gtkui.dialogs.multirun import MultiRunDialog
    from ophion.multirun.engine import FAILED, SUCCESS, HostResult

    controller = scene.window.multirun
    keys = list(controller.host_by_key())[:2]
    dialog = MultiRunDialog(None, controller, keys)
    script = "printf synthetic-output\n" * 80
    dialog.set_command(script)
    dialog.options_box.set_expanded(True)
    scene.map(dialog, 1000, 650)
    targets = controller.targets(keys)
    dialog.results.reset(targets)
    dialog.results.update([HostResult(target.key, target.alias, status=SUCCESS if index == 0 else FAILED,
                                     stdout="synthetic output\n" * 80, stderr="synthetic error\n" * 80)
                           for index, target in enumerate(targets)])
    dialog.results.select(keys[0])
    completed = SimpleNamespace(done=True)  # Completed job state, without creating an engine or connection.
    dialog.job = completed
    dialog._sync()
    pump(.35)
    assert dialog.get_allocated_height() <= int(768 * .85)
    assert all(button.get_sensitive() for button in dialog.result_buttons.values())
    assert_action_access(dialog)
    split = dialog.results.presentation.paned
    assert split.get_position() == round(split.get_allocated_width() * .37)
    table = dialog.results.view
    table_char = table.get_pango_context().get_metrics(None, None).get_approximate_char_width() / 1024
    assert dialog.results.tables.get_allocated_width() >= 20 * table_char
    for widget in (dialog.command, dialog.results.stdout_view):
        viewport = widget.get_parent()
        contained(viewport, dialog)
        line_height = widget.get_pango_context().get_metrics(None, None).get_height() / 1024
        assert viewport.get_allocated_height() >= 2 * line_height
        char_width = widget.get_pango_context().get_metrics(None, None).get_approximate_char_width() / 1024
        assert viewport.get_allocated_width() >= 20 * char_width
    assert dialog.command_text == script
    assert len(dialog.results.results) == 2
    output = dialog.results.presentation
    output.streams[1].set_active(True)
    dialog.results.output_search.set_text("synthetic error")
    pump(.08)
    assert dialog.results.output_tabs.get_current_page() == 1
    assert dialog.results.stderr_view.get_mapped()
    buf = dialog.results.stderr_view.get_buffer()
    assert buf.get_text(*buf.get_bounds(), True) == "synthetic error\n" * 80
    output.toggle_expanded()
    pump(.08)
    assert not dialog.results.tables.get_visible()
    output.toggle_expanded()
    pump(.08)
    assert dialog.results.tables.get_mapped()
    assert dialog.results.selected == keys[0]
    assert dialog.results.output_search.get_text() == "synthetic error"
    assert len([w for w in descendants(dialog) if isinstance(w, Gtk.Paned)]) == 2
    assert dialog.job is completed and not dialog.running
    # Negative control: missing no-show-all descendants must fail the same check.
    dialog.saved_button.hide()
    with pytest.raises(AssertionError):
        assert_action_access(dialog)
    dialog.saved_button.show()
    assert_action_access(dialog)
    from ophion.gtkui.theme.tokens import Size

    scene.window.set_density("comfortable" if scene.density == "compact" else "compact")
    pump(.15)
    assert_action_access(dialog)
    options = dialog.options_box.get_child()
    assert options.get_min_content_height() == options.get_max_content_height() == 3 * Size.BUTTON
    scroll_end(options)
    contained(dialog.lang, options)
    assert dialog.command_text == script
    assert dialog.results.selected == keys[0]
    assert dialog.job is completed and not dialog.running


def test_key_actions_and_complete_inspector_reachable(scene):
    from ophion.gtkui.dialogs.ssh_keys import SshKeysDialog
    from ophion.gtkui.theme.tokens import Size
    from ophion.ssh_keys import KeyInfo

    key = KeyInfo(scene.sandbox.root / "synthetic-key", key_type="ed25519", encrypted=False,
                  fingerprint="SHA256:" + "a" * 43, comment="Synthetic comment " * 80,
                  public_line="ssh-ed25519 SYNTHETIC", has_public_file=True)
    controller = SimpleNamespace(ssh_dir=scene.sandbox.root, keys=lambda: [key], usage=lambda: {},
                                 missing_references=lambda: {})
    dialog = SshKeysDialog(None, controller, select=str(key.path))
    scene.map(dialog, 680, 650)
    assert dialog.get_allocated_height() <= int(768 * .85)
    assert_action_access(dialog)
    table = dialog.view.get_parent()
    inspector = dialog.presentation.inspector
    viewport = inspector.get_parent().get_parent()
    assert table.get_allocated_height() >= 5 * Size.TREE_ROW
    assert viewport.get_allocated_height() >= 2 * Size.TREE_ROW
    contained(viewport, dialog)
    scroll_end(viewport)
    last_field = inspector.values.get_children()[-1]
    top = last_field.translate_coordinates(inspector, 0, 0)[1]
    viewport.get_vadjustment().clamp_page(top, top + last_field.get_allocated_height())
    pump(.06)
    contained(last_field, viewport)
    assert dialog.selected() is key

    dialog.buttons["show"].hide()
    with pytest.raises(AssertionError):
        assert_action_access(dialog)
    dialog.buttons["show"].show()
    assert_action_access(dialog)
    scene.window.set_density("comfortable" if scene.density == "compact" else "compact")
    pump(.15)
    assert_action_access(dialog)
    assert table.get_allocated_height() >= 5 * Size.TREE_ROW
    assert viewport.get_allocated_height() >= 2 * Size.TREE_ROW
    assert dialog.selected() is key


def test_forward_editor_preserves_kinds_and_endpoint_draft(scene):
    from ophion.gtkui.dialogs.tunnels import ForwardDialog
    from ophion.tunnels.model import DYNAMIC, LOCAL, REMOTE, Forward
    from tests.dialog_sweep import measure, TOLERANCE

    original = Forward(name="Synthetic forward", kind=LOCAL, bind_host="127.0.0.1", bind_port=8080,
                       dest_host="synthetic.invalid", dest_port=443, note="Synthetic note")
    dialog = ForwardDialog(None, original)
    nominal, opens, _ = measure(dialog, False)
    assert opens <= nominal * TOLERANCE
    scene.map(dialog, nominal, 650)
    for kind in (LOCAL, REMOTE, DYNAMIC, LOCAL):
        dialog.kind_buttons[kind].set_active(True)
        value = dialog.forward()
        assert value.kind == kind
        assert value.id == original.id
        assert value.bind_host == original.bind_host and value.bind_port == original.bind_port
        assert value.dest_host == ("" if kind == DYNAMIC else original.dest_host)
        assert value.dest_port == (0 if kind == DYNAMIC else original.dest_port)
        assert dialog.dest_host.get_text() == original.dest_host
        assert dialog.dest_host.get_sensitive() is (kind != DYNAMIC)
        assert value.note == original.note
    dialog.bind_port.set_value(0)  # Native range clamping is retained.
    assert dialog.bind_port.get_value_as_int() == 1
    dialog.dest_host.set_text("")
    assert not dialog.primary_button.get_sensitive()
    dialog.dest_host.set_text(original.dest_host)
    assert dialog.primary_button.get_sensitive()


def test_key_status_long_location_keeps_actions_accessible(scene):
    from ophion.gtkui.dialogs.ssh_keys import SshKeysDialog
    from ophion.gtkui.theme.tokens import Size
    from ophion.ssh_keys import KeyInfo

    location = scene.sandbox.root.joinpath(*["synthetic-key-directory" for _ in range(12)])
    key = KeyInfo(location / "synthetic-key", key_type="ed25519", encrypted=False,
                  fingerprint="SHA256:" + "a" * 43, comment="Synthetic long-location fixture",
                  public_line="ssh-ed25519 SYNTHETIC", has_public_file=True)
    controller = SimpleNamespace(ssh_dir=location, keys=lambda: [key], usage=lambda: {},
                                 missing_references=lambda: {})
    dialog = SshKeysDialog(None, controller, select=str(key.path))
    scene.map(dialog, 680, 650)
    assert dialog.get_allocated_height() <= int(768 * .85)
    assert dialog.get_allocated_width() <= 680
    expected = f"1 of 1 entries · Keys in {location}"
    assert dialog.status.get_text() == expected
    assert dialog.status.get_tooltip_text() == expected
    assert dialog.status.get_accessible().get_name() == expected
    assert not dialog.status.get_line_wrap()
    assert dialog.status.get_single_line_mode()
    assert_action_access(dialog)
    contained(dialog.primary_button, dialog)
    assert dialog.view.get_parent().get_allocated_height() >= 5 * Size.TREE_ROW
    inspector = dialog.presentation.inspector
    viewport = inspector.get_parent().get_parent()
    assert viewport.get_allocated_height() >= 3 * Size.TREE_ROW
    scroll_end(viewport)
    details = inspector.values.get_children()[-1].get_children()[-1]
    assert details.get_text() == str(key.path)
    assert details.get_tooltip_text() == str(key.path)
    assert dialog.selected() is key
