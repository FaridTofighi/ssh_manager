"""Volatile snapshot fixtures reproduce independently while retaining real widget/report state."""
import hashlib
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
