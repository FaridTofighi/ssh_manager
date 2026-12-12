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
    exec(compile(ast.Module(body=[node], type_ignores=[]), "scrollbar", "exec"), scope)
    window = SimpleNamespace(_sidebar=SimpleNamespace(_scroller=SimpleNamespace(
        get_vscrollbar=lambda: bar, get_vadjustment=lambda: adjustment)))
    if fail:
        with pytest.raises(RuntimeError, match="timeout"):
            scope[node.name](window)
    else:
        scope[node.name](window)
    assert [call.args[0] for call in adjustment.set_value.call_args_list] == expected
    assert len(checks) == (0 if fail == "pump" else 2 if expected and not fail else 1)
