"""The candidate supplement is opt-in, public-only and uses production dialogs."""
from __future__ import annotations

import ast
import base64
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from tools.recovery_snapshot_scenes import (
    CREDENTIAL_METADATA, RECOVERY_SCENES, SURFACES, forbidden_operation, public_key_line,
)
from tools.snapshot_reference import SCENES

ROOT = Path(__file__).resolve().parents[1]


def test_additive_inventory_covers_all_four_variants_without_legacy_collisions():
    names = {scene.name + ".png" for scene in RECOVERY_SCENES}
    assert len(names) == 64
    assert len(SCENES) == 118
    assert names.isdisjoint(SCENES)
    for surface in SURFACES:
        assert {(scene.theme, scene.density) for scene in RECOVERY_SCENES if scene.surface == surface} == {
            ("light", "compact"), ("light", "comfortable"), ("dark", "compact"), ("dark", "comfortable")}


def test_public_only_fixtures_are_deterministic_and_have_distinct_identities():
    assert len({row[0] for row in CREDENTIAL_METADATA}) == 3
    assert all(len(row) == 3 and all(row) for row in CREDENTIAL_METADATA)
    kind, data, comment = public_key_line().split()
    blob = base64.b64decode(data, validate=True)
    assert kind == "ssh-ed25519" and comment == "synthetic-review"
    assert blob == b"\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20" + bytes(range(32))


def test_renderer_hook_is_disabled_by_default_and_cli_does_not_enable_it():
    source = ast.parse((ROOT / "tools/ui_snapshots.py").read_text())
    run = next(node for node in source.body if isinstance(node, ast.FunctionDef) and node.name == "run")
    assert [(arg.arg, ast.literal_eval(value)) for arg, value in
            zip(run.args.kwonlyargs, run.args.kw_defaults)] == [("recovery", False)]
    hook = next(node for node in run.body if isinstance(node, ast.If)
                and isinstance(node.test, ast.Name) and node.test.id == "recovery")
    assert any(isinstance(node, ast.ImportFrom) and node.module == "tools.recovery_snapshot_scenes"
               for node in hook.body)
    cli = source.body[-1]
    assert isinstance(cli, ast.If)
    assert all(not call.keywords for call in ast.walk(cli)
               if isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == "run")


def test_operation_guard_fails_closed():
    with pytest.raises(AssertionError, match="operation or network"):
        forbidden_operation("review.example.test", 22)


CAPTURE = r'''
import sys
from pathlib import Path
from tools import ui_snapshots
ui_snapshots.run(Path(sys.argv[1]), recovery=True)
'''


@pytest.mark.skipif(not os.environ.get("DISPLAY"), reason="requires the existing private GTK test runner")
@pytest.mark.parametrize("surface", SURFACES)
def test_synthetic_scene_reaches_real_capture_with_expected_state(tmp_path, surface):
    name = f"recovery-{surface}-light-compact"
    result = subprocess.run([sys.executable, "-c", CAPTURE, str(tmp_path), name], cwd=ROOT,
                            env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
                            capture_output=True, text=True, timeout=90)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "failed:" not in result.stdout and "FAILED" not in result.stdout, result.stdout + result.stderr
    assert {path.name for path in tmp_path.glob("*.png")} == {name + ".png"}
    record = json.loads((tmp_path / (name + ".json")).read_text())
    assert record["surface"] == surface and not record["operations_submitted"]
    assert record["capture"] == "ui_snapshots.capture_dialog / Gtk.OffscreenWindow"
    assert record["state"]
    if surface in {"ssh-keys", "known-hosts", "deploy"}:
        assert record["state"]["display_path"].startswith("/home/alice/Ophion/snapshot-fixtures/")
        assert "/tmp/" not in record["state"]["display_path"]


@pytest.mark.parametrize("start,opacity,fail,expected", [
    (0.0, 0.0, False, [1.0, 0.0]),
    (66.0, 0.0, False, [65.0, 66.0]),
    (0.0, 1.0, False, []),
    (0.0, 0.0, True, [1.0, 0.0]),
    (0.0, 0.0, "pump", [1.0, 0.0]),
])
def test_scrollbar_native_trigger_restores_exact_value_and_keeps_readiness(start, opacity, fail, expected):
    from types import SimpleNamespace
    from unittest.mock import Mock

    source = ast.parse((ROOT / "tools/ui_snapshots.py").read_text())
    node = next(node for node in source.body if isinstance(node, ast.FunctionDef)
                and node.name == "_wait_sidebar_scrollbar")
    adjustment = SimpleNamespace(get_value=lambda: start, get_lower=lambda: 0.0,
                                 get_upper=lambda: 554.0, get_page_size=lambda: 488.0,
                                 set_value=Mock())
    bar = SimpleNamespace(get_mapped=lambda: True, get_opacity=lambda: opacity)
    checks = []
    def wait(predicate, description):
        assert description == "Sidebar overlay scrollbar fully visible"
        bar.get_opacity = lambda: 0.5
        assert not predicate(), "half-visible thumb must still fail readiness"
        bar.get_mapped = lambda: False
        bar.get_opacity = lambda: 1.0
        assert not predicate(), "unmapped thumb must still fail readiness"
        bar.get_mapped = lambda: True
        assert predicate()
        checks.append(True)
        if fail:
            raise RuntimeError("synthetic readiness timeout")
    pump = Mock(side_effect=[RuntimeError("synthetic readiness timeout"), None]) if fail == "pump" else Mock()
    scope = {"_pump": pump, "_wait_snapshot_ready": wait}
    helper = next(item for item in source.body if isinstance(item, ast.FunctionDef)
                  and item.name == "_wait_overlay_scrollbars")
    exec(compile(ast.Module(body=[helper, node], type_ignores=[]), "scrollbar", "exec"), scope)
    window = SimpleNamespace(_sidebar=SimpleNamespace(_scroller=SimpleNamespace(
        get_vscrollbar=lambda: bar, get_vadjustment=lambda: adjustment)))
    if fail:
        with pytest.raises(RuntimeError, match="timeout"):
            scope[node.name](window)
    else:
        scope[node.name](window)
    assert [call.args[0] for call in adjustment.set_value.call_args_list] == expected
    assert len(checks) == (0 if fail == "pump" else 2 if expected and not fail else 1)


@pytest.mark.parametrize("fail", [False, True])
def test_multiple_overlay_thumbs_are_ready_together_and_all_positions_restored(fail):
    from types import SimpleNamespace
    from unittest.mock import Mock

    source = ast.parse((ROOT / "tools/ui_snapshots.py").read_text())
    helper = next(node for node in source.body if isinstance(node, ast.FunctionDef)
                  and node.name == "_wait_overlay_scrollbars")
    positions = [0.0, 66.0]
    opacities = [0.0, 0.0]
    scrollers = []
    for index in range(2):
        adjustment = SimpleNamespace(
            get_value=lambda i=index: positions[i], get_lower=lambda: 0.0,
            get_upper=lambda: 554.0, get_page_size=lambda: 488.0,
            set_value=lambda value, i=index: positions.__setitem__(i, value))
        bar = SimpleNamespace(get_mapped=lambda: True, get_opacity=lambda i=index: opacities[i])
        scrollers.append(SimpleNamespace(get_vscrollbar=lambda b=bar: b,
                                         get_vadjustment=lambda a=adjustment: a))
    checks = []
    def wait(predicate, description):
        assert description == "both native thumbs"
        assert positions == ([1.0, 65.0] if not checks else [0.0, 66.0])
        opacities[:] = [1.0, 0.5]
        assert not predicate(), "a ready first pane must not hide a half-visible second pane"
        opacities[:] = [0.5, 1.0]
        assert not predicate(), "a ready last pane must not hide a fading first pane"
        if fail:
            raise RuntimeError("second pane never ready")
        opacities[:] = [1.0, 1.0]
        assert predicate()
        checks.append(True)
    scope = {"_pump": Mock(), "_wait_snapshot_ready": wait}
    exec(compile(ast.Module(body=[helper], type_ignores=[]), "scrollbars", "exec"), scope)
    if fail:
        with pytest.raises(RuntimeError, match="never ready"):
            scope[helper.name](scrollers, "both native thumbs")
    else:
        scope[helper.name](scrollers, "both native thumbs")
        assert len(checks) == 2
    assert positions == [0.0, 66.0]


def test_file_browser_readiness_only_waits_for_overflowing_lists():
    from types import SimpleNamespace
    from unittest.mock import Mock

    source = ast.parse((ROOT / "tools/ui_snapshots.py").read_text())
    helper = next(node for node in source.body if isinstance(node, ast.FunctionDef)
                  and node.name == "_wait_file_browser_scrollbars")
    plain = SimpleNamespace(get_vadjustment=lambda: SimpleNamespace(
        get_upper=lambda: 100.0, get_page_size=lambda: 100.0))
    overflowing = SimpleNamespace(get_vadjustment=lambda: SimpleNamespace(
        get_upper=lambda: 200.0, get_page_size=lambda: 100.0))
    tab = SimpleNamespace(local_pane=SimpleNamespace(view=SimpleNamespace(get_parent=lambda: plain)),
                          remote_pane=SimpleNamespace(view=SimpleNamespace(get_parent=lambda: overflowing)))
    window = SimpleNamespace(terminal_tabs=SimpleNamespace(current_tab=lambda: tab))
    wait = Mock()
    scope = {"_wait_overlay_scrollbars": wait}
    exec(compile(ast.Module(body=[helper], type_ignores=[]), "file-thumb", "exec"), scope)
    scope[helper.name](window)
    wait.assert_called_once_with([overflowing], "File browser overlay scrollbars fully visible")


POPOVER_LIFECYCLE = r'''
import gc, sys
from pathlib import Path
from tools import ui_snapshots as snapshots
from gi.repository import Gio, Gtk

mode, active, fail = sys.argv[2], sys.argv[3] == "True", sys.argv[4] == "True"
app = Gtk.Application(application_id="org.ophion.SnapshotLifecycle", flags=Gio.ApplicationFlags.NON_UNIQUE)
app.register(None)
window = Gtk.ApplicationWindow(application=app)
window.set_default_size(600, 400)
box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
button = Gtk.MenuButton(label="Synthetic actions")
box.pack_start(button, False, False, 0)
window.add(box)
action = Gio.SimpleAction.new("synthetic", None)
window.add_action(action)
item = Gtk.Button(label="Synthetic action")
item.set_action_name("win.synthetic")
popover = Gtk.Popover()
popover.add(item)
button.set_popover(popover)
window.show_all()
snapshots._pump()
button.set_active(active)
snapshots._pump()
visible = popover.get_visible()
assert visible == active
signal = popover.connect("notify::visible", lambda *_: None)
before = set(Gtk.Window.list_toplevels())

def failed():
    raise RuntimeError("intentional capture failure")

def rendered(holder):
    assert holder.get_action_group("win") is window
    assert item.get_sensitive(), "lost action"

pump = snapshots._pump
try:
    if mode == "window":
        snapshots.capture_window(window, Path(sys.argv[1]) / "lifecycle.png", 600, 400,
                                 before_capture=failed if fail else None,
                                 on_rendered=rendered)
    else:
        if fail:
            snapshots._pump = failed
        pixbuf, holder = snapshots.render_window_pixbuf(window, 600, 400)
        assert pixbuf is not None and holder.get_action_group("win") is window
        assert item.get_sensitive()
        holder.restore()
        assert holder.get_action_group("win") is None
        holder.restore()  # cleanup is idempotent, including native ownership.
except RuntimeError as exc:
    assert fail and "intentional capture failure" in str(exc)
else:
    assert not fail
finally:
    snapshots._pump = pump
assert window.get_child() is box and box.get_parent() is window
assert popover.get_relative_to() is button
assert popover.get_visible() == visible and button.get_active() == active
assert popover.handler_is_connected(signal)
assert button.get_popover() is popover and window.lookup_action("synthetic") is action
assert set(Gtk.Window.list_toplevels()) == before
window.destroy()
gc.collect()
snapshots._pump()
print("native lifecycle restored")
'''


@pytest.mark.parametrize("mode", ["window", "pixbuf"])
@pytest.mark.parametrize("active", [False, True])
@pytest.mark.parametrize("fail", [False, True])
def test_native_popover_capture_restores_anchors_visibility_signals_and_actions(tmp_path, mode, active, fail):
    result = subprocess.run(
        [sys.executable, "-c", POPOVER_LIFECYCLE, str(tmp_path), mode, str(active), str(fail)],
        cwd=ROOT, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", G_DEBUG="fatal-criticals"),
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "CRITICAL" not in result.stderr, result.stderr
    assert "native lifecycle restored" in result.stdout


def test_original_popover_allocation_scenes_are_clean_with_fatal_criticals(tmp_path):
    result = subprocess.run(
        [sys.executable, "tools/ui_snapshots.py", str(tmp_path),
         "split-two-panes-dark-comfortable", "tree-icons-dark-compact"],
        cwd=ROOT, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", G_DEBUG="fatal-criticals"),
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "CRITICAL" not in result.stderr and "failed:" not in result.stdout, result.stdout + result.stderr
    assert {p.name for p in tmp_path.glob("*.png")} == {
        "split-two-panes-dark-comfortable.png", "tree-icons-dark-compact.png"}


@pytest.mark.parametrize("draws", [False, True])
def test_snapshot_draw_requires_actual_native_paint_and_disconnects_on_timeout(draws):
    from types import SimpleNamespace
    from unittest.mock import Mock

    source = ast.parse((ROOT / "tools/ui_snapshots.py").read_text())
    helper = next(node for node in source.body if isinstance(node, ast.FunctionDef)
                  and node.name == "_wait_snapshot_draw")
    callbacks = []
    def connect(signal, callback):
        assert signal == "draw"
        callbacks.append(callback)
        return 37
    widget = SimpleNamespace(connect_after=connect, queue_draw=Mock(), disconnect=Mock())
    def wait(predicate, description):
        assert description == "final snapshot draw"
        widget.queue_draw.assert_called_once_with()
        assert not predicate(), "queued is not painted"
        if not draws:
            raise RuntimeError("native draw timeout")
        assert callbacks[0](widget, None) is False
        assert predicate()
    scope = {"_wait_snapshot_ready": wait}
    exec(compile(ast.Module(body=[helper], type_ignores=[]), "draw-readiness", "exec"), scope)
    if draws:
        scope[helper.name](widget)
    else:
        with pytest.raises(RuntimeError, match="draw timeout"):
            scope[helper.name](widget)
    widget.disconnect.assert_called_once_with(37)


SCROLL_PAINT_CAPTURE = r'''
import sys
from pathlib import Path
from tools import ui_snapshots as snapshots
from gi.repository import GdkPixbuf

phase = sys.argv.pop(2)
# Keep the synthetic selection but avoid pre-map scroll_to_cell: the test owns
# the native initial fade phase, while production fixtures retain normal selection.
from ophion.gtkui.file_browser.pane import FilePane, COL_ENTRY
def select_without_scroll(pane, name):
    selection = pane.view.get_selection()
    selection.unselect_all()
    for row in pane.store:
        if row[COL_ENTRY].name == name:
            selection.select_iter(row.iter)
            return
FilePane.select_name = select_without_scroll
capture = snapshots.capture_window
checked = []
def capture_checked(window, path, *args, **kwargs):
    tab = window.terminal_tabs.current_tab()
    pane = tab.remote_pane
    scroller = pane.view.get_parent()
    adjustment = scroller.get_vadjustment()
    bar = scroller.get_vscrollbar()
    native_ready = kwargs["before_capture"]
    def ready():
        original = adjustment.get_value()
        snapshots._wait_snapshot_ready(lambda: bar.get_opacity() == 0.0, "native thumb faded out")
        if phase == "fading":
            adjustment.set_value(original + 1)
            snapshots._wait_snapshot_ready(lambda: 0.0 < bar.get_opacity() < 1.0, "native thumb partially visible")
            adjustment.set_value(original)
        else:
            assert phase == "hidden" and bar.get_opacity() == 0.0
        checked.append(phase)
        native_ready()
        assert adjustment.get_value() == original
        assert [entry.name for entry in pane.selected_entries()] == ["deploy.sh"]
    def rendered(holder):
        assert bar.get_opacity() == 1.0
        before = GdkPixbuf.Pixbuf.new_from_file(str(path))
        snapshots._wait_snapshot_draw(holder.get_toplevel())
        after = holder.get_toplevel().get_pixbuf()
        assert before.get_width() == after.get_width() and before.get_height() == after.get_height()
        assert before.get_pixels() == after.get_pixels(), "capture precedes restored native paint"
    kwargs["before_capture"] = ready
    kwargs["on_rendered"] = rendered
    capture(window, path, *args, **kwargs)
snapshots.capture_window = capture_checked
snapshots.run(Path(sys.argv[1]))
assert checked == [phase]
'''


@pytest.mark.parametrize("phase", ["hidden", "fading"])
def test_file_scroll_restoration_is_painted_from_each_native_thumb_phase(tmp_path, phase):
    result = subprocess.run(
        [sys.executable, "-c", SCROLL_PAINT_CAPTURE, str(tmp_path), phase, "file-browser-transfers-dark"],
        cwd=ROOT, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", G_DEBUG="fatal-criticals"),
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "failed:" not in result.stdout and "FAILED" not in result.stdout, result.stdout + result.stderr
    assert "CRITICAL" not in result.stderr, result.stderr
    assert {path.name for path in tmp_path.glob("*.png")} == {"file-browser-transfers-dark.png"}
