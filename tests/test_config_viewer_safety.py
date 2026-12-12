"""Synthetic config files and exact-method doubles; no GTK objects or owner files."""

import ast
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from ophion.config_viewer import _safe_read, save_config_text, validate_config


ROOT = Path(__file__).resolve().parents[1]
BINARY = (b"SQLite format 3\x00" + bytes(32), b"Host synthetic\n\xdd", b"text\x00data")


def method(relative, name, **namespace):
    tree = ast.parse((ROOT / relative).read_text())
    node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)
    code = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
                            node], type_ignores=[])
    ast.fix_missing_locations(code)
    exec(compile(code, str(relative), "exec"), namespace)
    return namespace[name]


@pytest.mark.parametrize("data", BINARY)
def test_binary_and_invalid_encoding_return_only_error_and_preserve_file(tmp_path, data):
    path = tmp_path / "config"
    path.write_bytes(data)
    text, error = _safe_read(path)
    assert text == ""
    assert "SSH config" in error
    assert "synthetic" not in error and "format 3" not in error
    assert path.read_bytes() == data


def test_unicode_config_remains_lossless(tmp_path):
    path = tmp_path / "config"
    text = "# تنظیمات\nHost example\n  User χρήστης\n"
    path.write_text(text, encoding="utf-8")
    assert _safe_read(path) == (text, "")


def test_missing_and_unreadable_files_remain_errors(tmp_path):
    path = tmp_path / "config"
    assert _safe_read(path)[0] == ""
    path.write_text("Host example\n")
    with patch.object(Path, "read_text", side_effect=PermissionError("synthetic access denied")):
        text, error = _safe_read(path)
    assert not text and "Unable to read" in error


@pytest.mark.parametrize("data", BINARY)
def test_save_refuses_binary_target_even_if_replaced_after_open(tmp_path, data):
    path = tmp_path / "config"
    path.write_text("Host original\n")
    assert not _safe_read(path)[1]
    path.write_bytes(data)
    with pytest.raises(ValueError):
        save_config_text(path, "Host replacement\n")
    assert path.read_bytes() == data
    assert not path.with_suffix(".bak").exists()


def test_missing_config_can_still_be_created_but_not_with_nul(tmp_path):
    path = tmp_path / "config"
    with pytest.raises(ValueError):
        save_config_text(path, "Host example\x00")
    assert not path.exists()
    save_config_text(path, "Host example\n")
    assert path.read_text() == "Host example\n"


@pytest.mark.parametrize("backend", ["store", "single-file", "folder", "missing"])
def test_config_action_never_selects_store_database(tmp_path, backend):
    default = tmp_path / "user-ssh-config"
    base = tmp_path / "inventory"
    manager = SimpleNamespace(base_dir=base)
    if backend in ("store", "single-file"):
        base.write_bytes(BINARY[0] if backend == "store" else b"Host example\n")
    elif backend == "folder":
        base.mkdir()
        (base / "config").write_text("Host example\n")
    if backend == "store":
        manager.store = object()
    resolve = method("ophion/gtkui/controllers/inventory.py", "resolve_config_view_path", Path=Path)
    with patch.object(Path, "expanduser", return_value=default):
        chosen = resolve(SimpleNamespace(win=SimpleNamespace(manager=manager)))
    expected = base if backend == "single-file" else base / "config" if backend == "folder" else default
    assert chosen == expected
    if backend == "store":
        assert base.read_bytes() == BINARY[0]


@pytest.mark.parametrize("data", BINARY)
def test_load_does_not_put_failure_or_binary_in_editor(tmp_path, data):
    path = tmp_path / "config"
    path.write_bytes(data)
    dialog = SimpleNamespace(_path=path, _edit_toggle=Mock(), _set_editing=Mock(), _set_text=Mock(),
                             _populate_results=Mock(), _status_label=Mock())
    load = method("ophion/gtkui/dialogs/config_viewer.py", "_load_config",
                  _safe_read=_safe_read, validate_config=validate_config, _=lambda s: s)
    load(dialog)
    dialog._set_text.assert_called_once_with("")
    dialog._edit_toggle.set_sensitive.assert_called_once_with(False)
    dialog._set_editing.assert_called_once_with(False)
    dialog._populate_results.assert_called_once_with([])
    assert dialog._status_label.set_text.call_args.args[0]


def test_disabled_editor_cannot_be_reenabled_by_callback():
    toggle = Mock()
    toggle.get_sensitive.return_value = False
    toggle.get_active.return_value = False
    dialog = SimpleNamespace(_edit_toggle=toggle, _text_view=Mock(), _save_button=Mock())
    set_editing = method("ophion/gtkui/dialogs/config_viewer.py", "_set_editing")
    set_editing(dialog, True)
    assert dialog._editing is False
    dialog._text_view.set_editable.assert_called_once_with(False)
    dialog._save_button.set_sensitive.assert_called_once_with(False)


@pytest.mark.parametrize("name", ["_import_file", "_import_directory"])
def test_import_refuses_invalid_content_without_replacing_draft(tmp_path, name):
    path = tmp_path / "ssh_config_export.conf"
    path.write_bytes(BINARY[1])
    dialog = SimpleNamespace(_status_label=Mock(), _load_imported=Mock())
    run = method("ophion/gtkui/dialogs/config_viewer.py", name, Path=Path, _safe_read=_safe_read,
                 choose_open_file=lambda *_a, **_kw: str(path),
                 choose_folder=lambda *_a: str(tmp_path), _=lambda s: s)
    run(dialog)
    dialog._load_imported.assert_not_called()
    assert "Import failed" in dialog._status_label.set_text.call_args.args[0]
