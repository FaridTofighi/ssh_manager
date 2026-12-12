"""Mapped recovery acceptance, synthetic only; run with tools/run_gtk_tests.py.

Measurements are assertions about allocation and behavior, not image approval,
remote operation coverage, performance benchmarks, or a complete locale matrix.
"""

from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

pytest.register_assert_rewrite("tests.recovery_geometry_fixture")

from tests.recovery_geometry_fixture import contained, descendants, scroll_end
from tests.test_local_terminal import pump

pytest_plugins = ["tests.recovery_geometry_fixture"]


@pytest.mark.parametrize("requested", [(1000, 650), (1366, 768)])
def test_ui005_multirun_options_and_result_allocations(scene, requested):
    from gi.repository import Gtk
    from ophion.gtkui.dialogs.multirun import MultiRunDialog
    from ophion.multirun.engine import HostResult, SUCCESS

    controller = scene.window.multirun
    keys = list(controller.host_by_key())[:2]
    dialog = MultiRunDialog(None, controller, keys)
    dialog.set_command("printf synthetic-output")
    scene.map(dialog, *requested)
    targets = controller.targets(keys)
    dialog.results.reset(targets)
    dialog.results.update([HostResult(t.key, t.alias, status=SUCCESS, stdout="synthetic output\n" * 80)
                           for t in targets])
    dialog.results.select(keys[0])
    pump(.35)
    assert dialog.results.presentation.paned.get_mapped(), "populated output pane must actually be visible"
    split = next(w for w in descendants(dialog) if isinstance(w, Gtk.Paned)
                 and w.get_orientation() == Gtk.Orientation.VERTICAL)
    problems = []
    for expanded in (False, True):
        dialog.options_box.set_expanded(expanded)
        pump(.35)
        scene.measure("UI005 split", split, position=split.get_position(), options_expanded=expanded,
                      minimum_position=split.get_property("min-position"),
                      maximum_position=split.get_property("max-position"))
        scene.measure("UI005 dialog", dialog, requested=requested, options_expanded=expanded)
        for name, widget in (("setup", split.get_child1()), ("results", split.get_child2()),
                             ("run", dialog.run_button), ("close", dialog.primary_button),
                             ("results actions", dialog.results.presentation.actions)):
            scene.measure("UI005 " + name, widget, options_expanded=expanded,
                          origin=widget.translate_coordinates(dialog, 0, 0))
        for index, flow in enumerate(w for w in descendants(split) if isinstance(w, Gtk.FlowBox)):
            scene.measure(f"UI005 flow {index}", flow, options_expanded=expanded)
        if dialog.get_allocated_height() > int(768 * .85):
            problems.append((expanded, "dialog height", dialog.get_allocated_height()))
    dialog.resize(dialog.get_allocated_width(), int(768 * .85))
    pump(.4)
    scene.measure("UI005 late explicit resize", dialog, requested_height=int(768 * .85))
    for control in (dialog.run_button, dialog.cancel_button, dialog.primary_button, dialog.command):
        contained(control, dialog)
    viewport = dialog.options_box.get_child()
    contained(viewport, dialog)
    scroll_end(viewport)
    contained(dialog.lang, viewport)
    selected = dialog.results.selected
    position = split.get_position()
    split.set_position(position + 20)
    pump(.08)
    assert dialog.results.selected == selected
    assert dialog.command_text == "printf synthetic-output"
    assert dialog.job is None
    assert not problems, problems


def test_ui021_host_picker_popover_scroll_and_enter(scene):
    from gi.repository import Gtk
    from ophion.gtkui.widgets.host_picker import HostPicker

    picker = HostPicker([(str(i), f"Synthetic host {i:02} " + "long-location/" * 6) for i in range(80)],
                        first=("", "Connect directly"), active="79")
    holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    holder.pack_start(picker, False, False, 0)
    scene.host(holder, 480, 600)
    picker.set_active(True)
    pump(.15)
    scene.measure("UI021 popover", picker.popover)
    assert picker.popover.get_mapped()
    assert picker.popover.get_allocated_width() <= 480
    assert picker.popover.get_allocated_height() <= 600
    contained(picker.list.scroller, picker.popover)
    assert picker.list.scroller.get_vadjustment().get_upper() > picker.list.scroller.get_vadjustment().get_page_size()
    scroll_end(picker.list.scroller)
    picker.list.entry.set_text("Synthetic host 79")
    picker.list.refilter(select="79")
    pump(.08)
    contained(picker.list.entry, picker.popover)
    picker.list.entry.emit("activate")
    pump(.06)
    assert picker.get_active_id() == "79"
    assert not picker.list.entry.get_activates_default()
    assert not picker.popover.get_visible()


def test_ui024_sidebar_saved_filters_reachable(scene):
    from gi.repository import Gtk
    from ophion.gtkui.views.sidebar import SidebarView

    sidebar = SidebarView(Gtk.TreeView())
    scene.host(sidebar, 480, 700)
    sidebar.set_smart_groups([f"Synthetic filter {i:02}" for i in range(40)])
    sidebar.filter_button.set_active(True)
    pump(.15)
    popover = sidebar.filter_button.get_popover()
    scene.measure("UI024 forty saved filters", popover)
    assert popover.get_mapped()
    # The private display is 1200px high: even detached popovers must fit it.
    assert popover.get_allocated_height() <= 1200
    contained(sidebar.expand_all_button, popover)
    contained(sidebar.run_on_matches_button, popover)
    rows = sidebar.smart_group_list.get_children()
    scrollers = [w for w in descendants(popover) if isinstance(w, Gtk.ScrolledWindow)]
    if scrollers:
        rows[0].grab_focus()
        sidebar.smart_group_list.select_row(rows[0])
        sidebar.smart_group_list.emit("move-cursor", Gtk.MovementStep.BUFFER_ENDS, 1)
        pump(.12)
        assert sidebar.smart_group_list.get_selected_row() is rows[-1]
        assert rows[-1].has_focus()
        contained(rows[-1], scrollers[0])
        contained(sidebar.expand_all_button, popover)
        contained(sidebar.run_on_matches_button, popover)
    contained(rows[-1], popover)


def test_ui036_credential_import_secondary_dialog(scene):
    from gi.repository import Gtk
    from ophion.credentials_export import ExportedCredential
    from ophion.gtkui.dialogs.credentials_transfer import CredentialImportDialog

    items = [ExportedCredential(f"Synthetic account {i:02}", f"user-{i}", "") for i in range(80)]
    dialog = CredentialImportDialog(None, items)
    scene.map(dialog, 620, 650)
    assert dialog.get_allocated_height() <= int(768 * .85)
    contained(dialog.primary_button, dialog)
    scrollers = [w for w in descendants(dialog) if isinstance(w, Gtk.ScrolledWindow)]
    assert scrollers
    for viewport in scrollers:
        scroll_end(viewport)
    assert dialog.selected() == items
    assert dialog.policy.get_active_id() == "rename"


def test_ui036_public_key_secondary_dialog(scene):
    from gi.repository import Gtk
    from ophion.gtkui.dialogs.base import BaseDialog
    from ophion.gtkui.dialogs.ssh_keys import show_public_key

    text = "ssh-ed25519 " + "SYNTHETIC" * 80 + " sample-only"
    inspected = []

    def inspect(dialog):
        scene.map(dialog, 620, 650)
        contained(dialog.primary_button, dialog)
        assert dialog.get_allocated_height() <= int(768 * .85)
        view = next(w for w in descendants(dialog) if isinstance(w, Gtk.TextView))
        buf = view.get_buffer()
        assert buf.get_text(*buf.get_bounds(), True) == text
        contained(view.get_parent(), dialog)
        inspected.append(True)
        return Gtk.ResponseType.CLOSE

    with patch.object(BaseDialog, "run", inspect):
        show_public_key(None, "synthetic key", text)
    assert inspected == [True]


def test_ui037_target_chooser_selection_and_scroll(scene):
    from gi.repository import Gtk
    from ophion.gtkui.dialogs.multirun_targets import TargetChooserDialog

    dialog = TargetChooserDialog(None, scene.window.manager.tree, selected=("web-01",))
    scene.map(dialog, 620, 650)
    ancestor = dialog.primary_button
    while ancestor is not dialog:
        scene.measure("UI037 footer " + type(ancestor).__name__, ancestor,
                      origin=ancestor.translate_coordinates(dialog, 0, 0))
        ancestor = ancestor.get_parent()
    assert dialog.get_allocated_height() <= int(768 * .85)
    assert not any(isinstance(widget, Gtk.ScrolledWindow) for widget in _ancestors(dialog.primary_button, dialog))
    contained(dialog.primary_button, dialog)
    assert dialog.selected == {"web-01"}
    dialog.search.set_text("no synthetic match")
    dialog.refilter()
    assert dialog.selected == {"web-01"}
    dialog.search.set_text("")
    dialog.refilter()
    for viewport in [w for w in descendants(dialog) if isinstance(w, Gtk.ScrolledWindow)]:
        scroll_end(viewport)
    assert dialog.selected == {"web-01"}


def _ancestors(widget, toplevel):
    widget = widget.get_parent()
    while widget is not toplevel:
        yield widget
        widget = widget.get_parent()


def test_form_fallback_keeps_registered_response_branch_outside_scroll(scene):
    from gi.repository import Gtk
    from ophion.gtkui.dialogs.base import BaseDialog

    dialog = BaseDialog(None, "Synthetic tall form")
    dialog.add_body(Gtk.Label(label="Synthetic form row\n" * 80))
    dialog.add_cancel()
    dialog.add_primary("Accept")
    scene.map(dialog, 480, 650)
    assert getattr(dialog, "_fitted", False)
    assert not any(isinstance(widget, Gtk.ScrolledWindow) for widget in _ancestors(dialog.primary_button, dialog))
    contained(dialog.primary_button, dialog)
    assert dialog.get_allocated_height() <= int(768 * .85)


def test_quick_connect_response_branch_saved_selected_manual(scene):
    from gi.repository import Gtk
    from ophion.gtkui.dialogs.quick_connect import QuickConnectDialog
    from ophion.gtkui.quick_connect import CredentialChoice

    choices = tuple(CredentialChoice(f"id-{i}", f"Synthetic account {i}", f"user-{i}") for i in range(30))
    dialog = QuickConnectDialog(None, credentials=lambda: choices,
                                manage_credentials=lambda: None, validate=lambda _request: None)
    dialog.auth_source.set_active_id("saved")
    scene.map(dialog, 680, 650)
    for state in ("saved-list", "selected-card", "manual"):
        if state == "selected-card":
            assert dialog.credential_list.select_value("id-29")
        elif state == "manual":
            dialog.auth_source.set_active_id("manual")
        pump(.12)
        scene.measure("Quick Connect " + state, dialog)
        assert dialog.get_allocated_height() <= int(768 * .85)
        for button in (dialog.primary_button, dialog.get_widget_for_response(Gtk.ResponseType.CANCEL)):
            assert not any(isinstance(widget, Gtk.ScrolledWindow) for widget in _ancestors(button, dialog))
            contained(button, dialog)
        scroll_end(dialog.layout.scroller)
        contained(dialog.primary_button, dialog)
        if state == "selected-card":
            assert dialog.credential_list.selected()[0] == "id-29"
    assert dialog._submitted is None


def test_ui038_recording_toolbar_narrow_allocation(scene):
    from ophion.gtkui.views.workspace import SessionToolbar

    bar = SessionToolbar()
    status = "Recording 99:59 · 9999 steps"
    bar.set_recording(True, status)
    window = scene.host(bar, 640, 100)
    scene.measure("UI038 recording toolbar", bar, requested_width=640)
    assert window.get_allocated_width() <= 640, "recording chrome forces the requested workspace wider"
    for control in (bar.record, bar.more, bar.reconnect, bar.split):
        contained(control, bar)
    assert bar.record_status.get_tooltip_text() == status
    bar.set_recording(False)
    assert not bar.record_status.get_visible()


def test_keys_table_narrow_and_live_density(scene):
    from ophion.gtkui.dialogs.ssh_keys import SshKeysDialog
    from ophion.gtkui.theme.tokens import Size
    from ophion.ssh_keys import KeyInfo

    key = KeyInfo(scene.sandbox.root / "synthetic-key", key_type="ed25519", encrypted=False,
                  fingerprint="SHA256:" + "a" * 43, comment="Synthetic long comment " * 8,
                  public_line="ssh-ed25519 SYNTHETIC", has_public_file=True)
    controller = SimpleNamespace(ssh_dir=scene.sandbox.root, keys=lambda: [key], usage=lambda: {},
                                 missing_references=lambda: {})
    dialog = SshKeysDialog(None, controller, select=str(key.path))
    scene.map(dialog, 680, 650)
    for index, widget in enumerate(dialog.get_content_area().get_children()):
        scene.measure(f"Keys body {index} {type(widget).__name__}", widget,
                      origin=widget.translate_coordinates(dialog, 0, 0))
    assert dialog.get_allocated_height() <= int(768 * .85)
    contained(dialog.primary_button, dialog)
    contained(dialog.view.get_parent(), dialog)
    assert dialog.selected() is key
    scene.window.set_density("comfortable" if scene.density == "compact" else "compact")
    pump(.12)
    assert dialog.view.get_parent().get_min_content_height() == 5 * Size.TREE_ROW
    assert dialog.selected() is key


def test_file_transfer_narrow_metadata_and_teardown(scene):
    from ophion.gtkui.file_browser.pane import FilePane

    worker = Mock()
    pane = FilePane("remote", worker, lambda: None)
    pane.set_identity("Remote", "Synthetic location " * 20)
    pane.set_connected(False, "Synthetic disconnected state")
    window = scene.host(pane, 480, 500)
    scene.measure("FilePane narrow", pane, requested_width=480)
    assert window.get_allocated_width() <= 480
    contained(pane.filter_entry, pane)
    contained(pane.view.get_parent(), pane)
    pane.destroy()
    pump(.08)
    assert pane.destroyed
    worker.submit.assert_not_called()


def test_rdp_narrow_status_and_timer_teardown(scene):
    from gi.repository import GLib
    from ophion.gtkui.rdp.toolbar import RdpToolbar

    bar = RdpToolbar()
    text = "Synthetic remote status " * 40
    bar.set_status(text)
    window = scene.host(bar, 640, 110)
    scene.measure("RDP narrow", bar, requested_width=640)
    assert window.get_allocated_width() <= 640
    assert bar.status.get_tooltip_text() == text
    for button in bar.buttons.values():
        contained(button, bar)
    bar._schedule_hide()
    source = bar._hide_source
    assert source
    bar.destroy()
    pump(.08)
    assert GLib.MainContext.default().find_source_by_id(source) is None


def test_ui039_pending_scroll_and_layout_destroy(scene):
    from gi.repository import GLib
    from ophion.gtkui.views.workspace import SessionStrip, SessionTab
    from ophion.gtkui.dialogs.base import BaseDialog
    from ophion.gtkui.dialogs.layout_policy import queue_fit

    strip = SessionStrip(lambda: None)
    tab = SessionTab("Synthetic tab", on_close=lambda: None, on_context_menu=lambda _e: None)
    strip.set_tabs([tab])
    scene.host(strip, 480, 100)
    strip.scroll_to(tab)
    strip.destroy()
    pump(.08)
    assert strip._chevrons_idle == 0
    dialog = BaseDialog(None, "Synthetic lifecycle")
    scene.map(dialog, 480, 300)
    queue_fit(dialog)
    source = dialog._layout_fit_idle
    assert source
    dialog.destroy()
    pump(.08)
    assert not dialog._layout_fit_idle
    assert GLib.MainContext.default().find_source_by_id(source) is None
