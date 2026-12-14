"""Volatile snapshot fixtures reproduce independently while retaining real widget/report state."""
import hashlib
import json
import os
import subprocess
import struct
import sys
from pathlib import Path

import pytest

from tests.gtk_window_fixture import display_available

SCENES = tuple(
    [f"file-browser-{theme}-{density}" for theme in ("dark", "light") for density in ("compact", "comfortable")]
    + [f"file-browser-{kind}-{theme}" for kind in ("log", "transfers") for theme in ("dark", "light")]
    + [f"rdp-session-reconnecting-{theme}" for theme in ("dark", "light")]
    + ["dialog-config-viewer", "popovers-dark"]
    + [f"import-wizard-{step}-{theme}" for theme in ("dark", "light")
       for step in ("1-file", "2-options", "3-credentials", "4-review", "5-result")]
)

SCENARIO_IDS = tuple(n for n in SCENES if not n.startswith("import-wizard-")) + (
    "import-wizard-dark", "import-wizard-light")


# Run inside each isolated renderer process: inspect real widgets/backend rows before capture.
CAPTURE = r"""
import os, stat, sys, time
from pathlib import Path
from tools import ui_snapshots as snapshots
original = snapshots.capture_window
reviews = {}
before_hosts = {}
def checked(window, path, *args, **kwargs):
    if path.name.startswith("file-browser-"):
        tab = window.terminal_tabs.current_tab()
        assert tab.local_backend.home() == "/home/alice/Snapshots"
        entries = list(tab.local_backend.list(tab.local_backend.home()))
        assert {e.name for e in entries} == {"Documents", "notes.txt", "photo.jpg", "site.tar.gz"}
        assert all(e.mtime == 1700000000.0 for e in entries)
        assert all(e.mode == (0o775 if e.is_dir else 0o664) for e in entries)
        assert {e.name:e.size for e in entries if e.size is not None} == {
            "notes.txt":1200, "photo.jpg":2400000, "site.tar.gz":9800000}
        assert len(tab.remote_pane.entries) == 8
        panes = (tab.local_pane, tab.remote_pane)
        selected = [[entry.name for entry in pane.selected_entries()] for pane in panes]
        assert selected == [[], ["deploy.sh"]]
        entries_before = [list(pane.entries) for pane in panes]
        original_ready = kwargs.get("before_capture")
        assert original_ready is not None, "file-list native scrollbars require explicit readiness"
        def ready():
            positions = [pane.view.get_parent().get_vadjustment().get_value() for pane in panes]
            original_ready()
            assert [pane.view.get_parent().get_vadjustment().get_value() for pane in panes] == positions
        def rendered(_holder):
            assert [list(pane.entries) for pane in panes] == entries_before
            assert [[entry.name for entry in pane.selected_entries()] for pane in panes] == selected
            for pane in panes:
                scroller = pane.view.get_parent()
                adjustment = scroller.get_vadjustment()
                if adjustment.get_upper() > adjustment.get_page_size():
                    bar = scroller.get_vscrollbar()
                    assert bar.get_mapped() and bar.get_opacity() == 1.0
        kwargs["before_capture"] = ready
        kwargs["on_rendered"] = rendered
        if path.name.startswith("file-browser-log-"):
            text = tab.connection_log.text()
            assert "Authenticated as alice" in text
            assert all(line.startswith(time.strftime("%H:%M:%S", time.localtime(1700000000)))
                       for line in text.splitlines())
    elif path.name.startswith("rdp-session-reconnecting-"):
        tab = window.terminal_tabs.current_tab()
        assert tab._reconnecting
        assert tab.reconnect_spinner.get_visible() and tab.reconnect_spinner.get_property("active")
    elif path.name == "dialog-config-viewer.png":
        assert str(window._path) == "/home/alice/Ophion/snapshot-fixtures/inventory/production/web.conf"
        physical = Path(os.fspath(window._path))
        assert physical.is_relative_to(snapshots._SANDBOX) and physical.is_file()
        buffer = window._buffer
        assert buffer.get_text(*buffer.get_bounds(), True) == physical.read_text()
        assert "Host web-01" in physical.read_text()
    elif path.name.startswith("import-wizard-"):
        theme = path.stem.rsplit("-", 1)[1]
        if "4-review" in path.name:
            from ophion.gtkui.dialogs.mobaxterm_import import Step
            assert window.step == Step.REVIEW
            assert window.report_text.splitlines()[1] == "2023-11-14 22:13:20"
            assert "File: acme.mxtsessions" in window.report_text
            assert "Summary" in window.report_text and window.job.host_count > 0
            buffer = window.review_text.get_buffer()
            assert buffer.get_text(*buffer.get_bounds(), True) == window.report_text
            reviews[theme] = window.report_text
            before_hosts[theme] = len(window._manager.store.list_hosts())
        elif "5-result" in path.name:
            from ophion.gtkui.dialogs.mobaxterm_import import Step
            from ophion.importers.mobaxterm import ImportStatus
            assert window.step == Step.RESULT and window.report.status == ImportStatus.SUCCESS
            report = window.report
            assert report.hosts == window.job.host_count > 0
            assert len(window._manager.store.list_hosts()) == before_hosts[theme] + report.hosts - window.job.overwritten
            physical = Path(os.fspath(report.log_path))
            assert physical.is_relative_to(snapshots._SANDBOX) and physical.is_file()
            assert stat.S_IMODE(physical.stat().st_mode) == 0o600
            text = physical.read_text()
            assert all(line in text.splitlines() for line in reviews[theme].splitlines())
            assert "Result: success" in text
            assert str(report.log_path) == f"/home/alice/Ophion/snapshot-fixtures/imports/{theme}/mobaxterm-20231114-221320.log"
            assert str(report.log_path) in window.result_detail.get_text()
            assert window.open_report_button.get_visible()
    original(window, path, *args, **kwargs)
snapshots.capture_window = checked
original_popovers = snapshots.capture_popovers
def checked_popovers(window, path):
    items = window._toasts.history.items()
    assert len(items) == 1
    assert items[0].text == "Host key changed for web-02." and items[0].timestamp == 1700000000
    assert not items[0].read
    assert window._header._workspace_path == "/home/alice/Ophion/snapshot-fixtures/inventory"
    assert "/home/alice/Ophion/snapshot-fixtures/inventory" in window._header.workspace_button.get_tooltip_text()
    original_popovers(window, path)
snapshots.capture_popovers = checked_popovers
snapshots.run(Path(sys.argv[1]))
"""


@pytest.mark.skipif(not display_available(), reason="needs the private GTK display")
def test_volatile_scenes_reproduce_in_three_independent_processes(tmp_path):
    root = Path(__file__).resolve().parents[1]
    captures = []
    for index in range(3):
        output = tmp_path / str(index)
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        result = subprocess.run([sys.executable, "-c", CAPTURE, str(output), *SCENARIO_IDS],
                                cwd=root, env=env, capture_output=True, text=True, timeout=120)
        assert result.returncode == 0, result.stdout + result.stderr
        assert "FAILED" not in result.stdout and " failed:" not in result.stdout, result.stdout
        images = {p.stem: hashlib.sha256(p.read_bytes()).hexdigest() for p in output.glob("*.png")}
        assert set(images) == set(SCENES)
        assert struct.unpack(">II", (output / "popovers-dark.png").read_bytes()[16:24]) == (1285, 606)
        captures.append(images)
    assert captures[0] == captures[1] == captures[2]


SESSION_CAPTURE = r"""
import json, sys
from pathlib import Path
from tools import ui_snapshots as snapshots
from ophion.gtkui.gtk_terminal import TerminalNotebook
from gi.repository import GLib, Vte

# A missing readiness condition must fail and remove both bounded GLib sources.
source_ids = []
timeout_add = GLib.timeout_add
def tracked_timeout(*args):
    source = timeout_add(*args)
    source_ids.append(source)
    return source
GLib.timeout_add = tracked_timeout
try:
    try:
        snapshots._wait_snapshot_ready(lambda: False, "deliberately absent output", timeout_ms=15)
    except RuntimeError as exc:
        assert "deliberately absent output" in str(exc)
    else:
        raise AssertionError("missing readiness did not fail")
    assert len(source_ids) == 2
    assert all(GLib.MainContext.default().find_source_by_id(source) is None for source in source_ids)
    snapshots._wait_snapshot_ready(lambda: True, "already ready")
    assert len(source_ids) == 2
finally:
    GLib.timeout_add = timeout_add

created = []
new_terminal = TerminalNotebook.new_terminal
def tracked_terminal(self, *args, **kwargs):
    tab = new_terminal(self, *args, **kwargs)
    created.append((tab, tab._terminal))
    return tab
TerminalNotebook.new_terminal = tracked_terminal
capture = snapshots.capture_window
records = []
def text(term):
    return (term.get_text_range_format(Vte.Format.TEXT, 0, 0, 10000, -1)[0] or "").strip()
def checked(window, path, *args, **kwargs):
    notebook = window.terminal_tabs
    tabs = notebook.tabs()
    assert len(tabs) == 2 and tabs == [entry[0] for entry in created]
    assert len({id(tab) for tab in tabs}) == len({id(term) for _, term in created}) == 2
    assert all(tab._terminal is term for tab, term in created)
    assert notebook.current_tab() is tabs[0]
    labels = [notebook._tab_labels[tab] for tab in tabs]
    assert [label.current for label in labels] == [True, False]
    assert [label.activity.get_visible() for label in labels] == [False, True]
    assert all(label.close_button.get_visible() for label in labels)
    assert [label.close_button.get_opacity() for label in labels] == [1.0, 0.0]
    assert notebook._strip.new_button.get_visible() and notebook._strip.new_menu_button.get_visible()
    contents = [text(term) for _, term in created]
    assert contents == ["ftofighi@apzkrfpspst0103:~$"] * 2
    original_rendered = kwargs.get("on_rendered")
    def rendered(widget):
        if original_rendered:
            original_rendered(widget)
        assert notebook.tabs() == tabs and notebook.current_tab() is tabs[0]
        assert all(tab._terminal is term for tab, term in created)
        assert [text(term) for _, term in created] == contents
        assert [label.activity.get_visible() for label in labels] == [False, True]
        grid = [tabs[0]._terminal.get_column_count(), tabs[0]._terminal.get_row_count()]
        assert grid == [180, 49], grid
        records.append(dict(sessions=[id(t) for t in tabs], terminals=[id(t) for _, t in created],
                            current=0, activity=[False, True], contents=contents, grid=grid,
                            new_button_visible=True, new_menu_visible=True, timeout_cleanup=True))
    kwargs["on_rendered"] = rendered
    capture(window, path, *args, **kwargs)
snapshots.capture_window = checked
output = Path(sys.argv[1])
snapshots.run(output)
assert len(records) == 1, "session capture/semantic assertions failed"
(output / "session-state.json").write_text(json.dumps(records, indent=2))
"""


@pytest.mark.skipif(not display_available(), reason="needs the private GTK display")
def test_session_output_readiness_in_five_independent_processes(tmp_path):
    root = Path(__file__).resolve().parents[1]
    captures = []
    for index in range(5):
        output = tmp_path / str(index)
        result = subprocess.run(
            [sys.executable, "-c", SESSION_CAPTURE, str(output), "compact-session-light"],
            cwd=root, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
            capture_output=True, text=True, timeout=120,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert "FAILED" not in result.stdout and " failed:" not in result.stdout, result.stdout
        assert {p.name for p in output.glob("*.png")} == {"compact-session-light.png"}
        data = (output / "compact-session-light.png").read_bytes()
        assert struct.unpack(">II", data[16:24]) == (1920, 1041)
        captures.append(data)
    assert all(data == captures[0] for data in captures)


COVERAGE_SCENES = (
    "tile-two-light-comfortable", "tile-broadcast-dark-comfortable",
    "tree-icons-dark-comfortable", "tree-icons-light-comfortable",
    "tree-icons-dark-compact", "tree-icons-light-compact",
)

# Approved Activity Rail contract: total sidebar, rail, row pitch, root gap, top gap.
# docs/ui-design-system.md:147,464-469; theme/density.py; session_tree.py:162-170.
TREE_CROP_CONTRACTS = {
    "compact": (284, 37, 30, 3, 6),
    "comfortable": (408, 57, 41, 7, 20),
}


def _tree_crop_size(density):
    total, rail, pitch, gap, top = TREE_CROP_CONTRACTS[density]
    # Eight hosts + seven visible groups; two later roots; existing overlay clearance.
    return total - 1 - rail, top + 15 * pitch + 2 * gap + 8


COVERAGE_CAPTURE = r'''
import json, sys
from pathlib import Path
from types import SimpleNamespace
from tools import ui_snapshots as snapshots
from gi.repository import Gtk, Vte
from ophion.gtkui.constants import TreeColumn

records = []
ready = snapshots._wait_snapshot_ready
snapshots._wait_snapshot_ready = lambda condition, description: ready(condition, description, timeout_ms=15)
scroller = Gtk.ScrolledWindow()
try:
    snapshots._wait_sidebar_scrollbar(SimpleNamespace(_sidebar=SimpleNamespace(_scroller=scroller)))
except RuntimeError as exc:
    assert "Sidebar overlay scrollbar fully visible" in str(exc)
else:
    raise AssertionError("unmapped scrollbar readiness must fail boundedly")
finally:
    snapshots._wait_snapshot_ready = ready
    scroller.destroy()

# A failed readiness condition restores the real window instead of stranding its widgets.
window = Gtk.Window()
child = Gtk.Label(label="readiness cleanup")
window.add(child)
before_windows = set(Gtk.Window.list_toplevels())
def failed_ready():
    raise RuntimeError("deliberate readiness failure")
try:
    snapshots.capture_window(window, Path(sys.argv[1]) / "must-not-exist.png", before_capture=failed_ready)
except RuntimeError as exc:
    assert "deliberate readiness failure" in str(exc)
else:
    raise AssertionError("capture hid the readiness failure")
assert window.get_child() is child and child.get_parent() is window
assert set(Gtk.Window.list_toplevels()) == before_windows
assert not (Path(sys.argv[1]) / "must-not-exist.png").exists()
window.destroy()

# Fixture phase control stays local to each real tree and is safe to prepare twice.
prepare_tree = snapshots.prepare_tree_icons
prepared_trees = []
def checked_prepare(window):
    animations = window.tree_view.get_settings().get_property("gtk-enable-animations")
    prepare_tree(window)
    tree = window.tree_view
    handler = tree._snapshot_phase_handler
    prepare_tree(window)
    assert tree._snapshot_phase_handler == handler and tree.handler_is_connected(handler)
    assert tree.get_settings().get_property("gtk-enable-animations") == animations
    assert animations, "fixture phase must not disable native animations"
    phases = []
    painted = []
    tree.connect("draw", lambda view, _cr: phases.append(view.row_renderer.pulse_phase) or False)
    tree.connect_after("draw", lambda view, _cr: painted.append(
        (view.get_mapped(), view.row_renderer.saw_connecting, view.pulsing)) or False)
    prepared_trees.append((tree, handler, phases, painted))
snapshots.prepare_tree_icons = checked_prepare

extent = snapshots._tree_icons_extent
def checked_extent(window):
    height = extent(window)
    tree = window.tree_view
    assert prepared_trees[-1][0] is tree
    phases = prepared_trees[-1][2]
    assert phases and set(phases) == {0.0}, "connecting badge must paint at the fixture phase"
    # A later unmap may legitimately stop the timer; validate it at the mapped paint boundary.
    assert (True, True, True) in prepared_trees[-1][3], prepared_trees[-1][3]
    model = tree.get_model()
    path = Gtk.TreePath.new_first()
    from ophion.gtkui.theme import density
    from ophion.gtkui.views.session_tree import RelayRowRenderer, font_pixel_size
    from tests.test_snapshot_fixtures import TREE_CROP_CONTRACTS, _tree_crop_size
    tokens = density.active()
    name = tokens.density.value
    total, rail, pitch, gap, top_gap = TREE_CROP_CONTRACTS[name]
    expected_width, expected_height = _tree_crop_size(name)
    sidebar = window._sidebar
    assert tokens.size.SIDEBAR == total
    assert tokens.size.ICON_BUTTON + 2 * tokens.space.S + 1 == rail
    assert tokens.size.TREE_ROW == tokens.size.TREE_GROUP_ROW == pitch
    assert tokens.tree.GROUP_GAP == gap and tokens.sidebar.TREE_TOP_GAP == top_gap
    # Check native style inputs, never infer the expected pitch from allocated rectangles.
    assert round(font_pixel_size(tree)) == tokens.font.TREE == (13 if name == "compact" else 16)
    assert max(pitch, round(pitch * font_pixel_size(tree) / tokens.font.TREE)) == pitch
    separator = int(tree.style_get_property("vertical-separator"))
    assert 0 <= separator < pitch
    assert window._paned.get_position() == sidebar.get_allocated_width() == total - 1
    assert sidebar.rail.get_allocated_width() == rail
    assert sidebar.stack.get_allocated_width() == expected_width
    assert sidebar._scroller.get_margin_top() == top_gap
    _, tree_top = tree.translate_coordinates(sidebar.stack, 0, 0)
    assert tree_top == top_gap
    assert sidebar._scroller.get_vadjustment().get_value() == 0
    hosts = {}
    rows = []
    next_top = top_gap
    roots = []
    probe = RelayRowRenderer({})
    while True:
        row = model[path]
        indices = path.get_indices()
        is_root = len(indices) == 1
        row_gap = gap if is_root and indices[0] > 0 else 0
        column = tree.get_column(0)
        probe.props.kind = row[TreeColumn.KIND]
        probe.props.depth = len(indices) - 1
        probe.props.gap = row_gap
        preferred = probe.get_preferred_height(tree)
        assert tuple(preferred) == (pitch + row_gap - separator,) * 2
        rect = tree.get_background_area(path, column)
        _, row_y = tree.convert_bin_window_to_widget_coords(rect.x, rect.y)
        assert rect.height == pitch + row_gap
        assert tree_top + row_y == next_top
        rows.append(dict(path=path.to_string(), kind=row[TreeColumn.KIND],
                         top=next_top, height=rect.height))
        next_top += pitch + row_gap
        if is_root:
            roots.append(row[TreeColumn.PARENT])
        if row[TreeColumn.HOST] is not None:
            rect = tree.get_background_area(path, tree.get_column(0))
            _, y = tree.convert_bin_window_to_widget_coords(rect.x, rect.y)
            _, top = tree.translate_coordinates(window._sidebar.stack, 0, 0)
            assert top + y >= 0 and top + y + rect.height + 8 <= height
            hosts[row[TreeColumn.ALIAS]] = dict(status=row[TreeColumn.STATUS],
                                               read_only=row[TreeColumn.READ_ONLY],
                                               top=top+y, bottom=top+y+rect.height)
        if not snapshots._next_visible_path(tree, path):
            break
    assert len(rows) == 15 and len(roots) == 3
    assert set(roots) == {"legacy", "pardis", "staging"}
    assert height == next_top + 8 == expected_height
    assert set(hosts) == {"web-stage-01", "web-stage-02", "broker-01", "10.60.110.74",
                         "apzkrfpspst0103.fns", "apzkrfpspst0107.fns", "zk-connecting", "zk-shared"}
    assert hosts["zk-connecting"]["status"] == "connecting"
    assert hosts["zk-shared"]["read_only"]
    assert hosts["apzkrfpspst0103.fns"]["status"] == "connected"
    assert hosts["apzkrfpspst0107.fns"]["status"] == "failed"
    real_height = window._sidebar.stack.get_allocated_height
    window._sidebar.stack.get_allocated_height = lambda: 1
    try:
        extent(window)
    except RuntimeError as exc:
        assert "clips an expanded row" in str(exc)
    else:
        raise AssertionError("truncated fixture must not silently crop required rows")
    finally:
        window._sidebar.stack.get_allocated_height = real_height
    records.append(dict(kind="tree", density=name, width=expected_width, height=height,
                        separator=separator, rows=rows, hosts=hosts))
    return height
snapshots._tree_icons_extent = checked_extent

capture = snapshots.capture_window
def checked_capture(window, path, *args, **kwargs):
    notebook = window.terminal_tabs
    tabs = notebook.tabs()
    terminals = [tab._terminal for tab in tabs]
    broadcast = path.name.startswith("tile-broadcast")
    assert len(tabs) == (3 if broadcast else 2)
    assert notebook.current_tab() is tabs[0]
    assert notebook._broadcast_mode == broadcast
    if broadcast:
        assert [notebook._broadcast_included.get(tab, True) for tab in tabs] == [True, True, False]
    def rendered(holder):
        assert notebook.tabs() == tabs and all(tab._terminal is term for tab, term in zip(tabs, terminals))
        assert notebook.current_tab() is tabs[0]
        text = [(term.get_text_range_format(Vte.Format.TEXT, 0, 0, 10000, -1)[0] or "").strip()
                for term in terminals]
        assert text == ["ftofighi@apzkrfpspst0103:~$"] * len(tabs), text
        scroller = window._sidebar._scroller
        bar = scroller.get_vscrollbar()
        adjustment = scroller.get_vadjustment()
        assert scroller.get_overlay_scrolling() and bar.get_mapped() and bar.get_visible()
        assert bar.get_opacity() == 1.0
        assert adjustment.get_upper() > adjustment.get_page_size() > 0
        records.append(dict(kind="tile", scene=path.name, sessions=len(tabs), broadcast=broadcast,
                            text=text, opacity=bar.get_opacity(), visible=bar.get_visible(),
                            adjustment=[adjustment.get_value(), adjustment.get_upper(), adjustment.get_page_size()],
                            grids=[[term.get_column_count(), term.get_row_count()] for term in terminals]))
    kwargs["on_rendered"] = rendered
    assert kwargs["before_capture"] is not None
    capture(window, path, *args, **kwargs)
snapshots.capture_window = checked_capture
output = Path(sys.argv[1])
snapshots.run(output)
assert len(records) == 6, records
assert len(prepared_trees) == 4
assert all(not tree.handler_is_connected(handler) and not tree.pulsing
           for tree, handler, phases, painted in prepared_trees)
(output / "coverage-state.json").write_text(json.dumps(records, indent=2))
'''


@pytest.mark.skipif(not display_available(), reason="needs the private GTK display")
def test_scrollbar_phase_and_complete_tree_coverage_in_three_processes(tmp_path):
    root = Path(__file__).resolve().parents[1]
    captures = []
    for index in range(3):
        output = tmp_path / str(index)
        result = subprocess.run(
            [sys.executable, "-c", COVERAGE_CAPTURE, str(output), *COVERAGE_SCENES],
            cwd=root, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
            capture_output=True, text=True, timeout=120,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert "FAILED" not in result.stdout and " failed:" not in result.stdout, result.stdout
        images = {p.stem: p.read_bytes() for p in output.glob("*.png")}
        assert set(images) == set(COVERAGE_SCENES)
        records = json.loads((output / "coverage-state.json").read_text())
        tree_records = [record for record in records if record["kind"] == "tree"]
        assert len(tree_records) == 4
        for density in TREE_CROP_CONTRACTS:
            matching = [record for record in tree_records if record["density"] == density]
            assert len(matching) == 2
            assert matching[0] == matching[1], "both themes must retain identical full-row geometry and state"
        for name, data in images.items():
            expected = ((1280, 800) if name.startswith("tile-")
                        else _tree_crop_size(name.rsplit("-", 1)[1]))
            assert struct.unpack(">II", data[16:24]) == expected
        captures.append(images)
    assert captures[0] == captures[1] == captures[2]
