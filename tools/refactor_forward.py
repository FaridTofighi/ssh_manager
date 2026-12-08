#!/usr/bin/env python3
"""Use ``ControllerBase``'s forwarders in a controller module (phase 4.1, mechanical; R2, R6).

    tools/refactor_forward.py MODULE CLASS [CLASS …]

In the named classes of MODULE (``ophion/gtkui/controllers/*.py``), located from the AST:

* ``self.win._notify(…)`` / ``_notify_error`` / ``_notify_info`` / ``_notify_warning`` / ``_log_event`` /
  ``_save_ui_state`` **calls** → ``self.notify(…)`` etc. (a bare ``self.win._notify`` handed on as a value stays:
  it is bound when it is read, a forwarder would be bound later);
* reads of ``self.win._settings`` / ``_credential_store`` / ``_secure_store`` / ``_ui`` → ``self.settings`` etc.
  (properties returning the window's current object; assignments stay);
* each class gets ``ControllerBase`` as its (only) base, and the module imports it.

Refused (exit 2, nothing written): a class that already has bases, or that already uses a helper's name
(``self.notify`` …) for something else.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path
from typing import List, Tuple

CALLS = {"_notify": "notify", "_notify_error": "notify_error", "_notify_info": "notify_info",
         "_notify_warning": "notify_warning", "_log_event": "log_event", "_save_ui_state": "save_ui_state"}
READS = {"_settings": "settings", "_credential_store": "credential_store", "_secure_store": "secure_store",
         "_ui": "ui"}
HELPERS = set(CALLS.values()) | set(READS.values())
IMPORT = "from .base import ControllerBase  # noqa: E402\n"


def char_col(line: str, byte_col: int) -> int:
    return len(line.encode("utf-8")[:byte_col].decode("utf-8"))


def is_self_win(node: ast.AST) -> bool:
    return (isinstance(node, ast.Attribute) and node.attr == "win" and isinstance(node.value, ast.Name)
            and node.value.id == "self")


def rewrite(path: Path, classes: List[str]) -> Tuple[int, int]:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    tree = ast.parse(text)
    edits: List[Tuple[int, int, int, str]] = []  # line, col, length, replacement
    for cls in (n for n in tree.body if isinstance(n, ast.ClassDef) and n.name in classes):
        if cls.bases or cls.keywords:
            raise SystemExit(f"refused: {cls.name} already has bases")
        for node in ast.walk(cls):
            if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "self"
                    and node.attr in HELPERS):
                raise SystemExit(f"refused: {cls.name} already uses self.{node.attr}")
            if isinstance(node, ast.FunctionDef) and node.name in HELPERS:
                raise SystemExit(f"refused: {cls.name} defines {node.name}")
        parents = {child: parent for parent in ast.walk(cls) for child in ast.iter_child_nodes(parent)}
        for node in ast.walk(cls):
            if not (isinstance(node, ast.Attribute) and is_self_win(node.value)):
                continue
            helper = None
            if node.attr in CALLS:
                parent = parents.get(node)
                if isinstance(parent, ast.Call) and parent.func is node:
                    helper = CALLS[node.attr]
            elif node.attr in READS and isinstance(node.ctx, ast.Load):
                helper = READS[node.attr]
            if helper is None:
                continue
            line = lines[node.lineno - 1]
            if node.end_lineno != node.lineno:
                raise SystemExit(f"refused: {cls.name}: a split attribute at line {node.lineno}")
            start = char_col(line, node.col_offset)
            end = char_col(line, node.end_col_offset)
            assert line[start:end].replace(" ", "") == f"self.win.{node.attr}", (path, node.lineno, line[start:end])
            edits.append((node.lineno, start, end - start, f"self.{helper}"))
        header = lines[cls.lineno - 1]
        assert header.rstrip().endswith(f"class {cls.name}:"), header
        edits.append((cls.lineno, len(header.rstrip()) - 1, 1, "(ControllerBase):"))
    for lineno, col, length, new in sorted(edits, key=lambda e: (e[0], -e[1])):
        line = lines[lineno - 1]
        lines[lineno - 1] = line[:col] + new + line[col + length:]
    out = "".join(lines)
    if IMPORT not in out:  # after the last top-level relative import statement (its last line: it may be wrapped)
        relative = [n for n in ast.parse(out).body if isinstance(n, ast.ImportFrom) and n.level]
        if not relative:
            raise SystemExit("refused: no relative import to put the ControllerBase import after")
        out_lines = out.splitlines(keepends=True)
        out_lines.insert(relative[-1].end_lineno, IMPORT)
        out = "".join(out_lines)
    path.write_text(out, encoding="utf-8")
    return len([e for e in edits if e[3] != "(ControllerBase):"]), len(classes)


def main(argv: List[str]) -> int:
    path, *classes = argv
    count, n = rewrite(Path(path), classes)
    print(f"refactor_forward: {path}: {count} uses now go through ControllerBase ({n} class(es))")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
