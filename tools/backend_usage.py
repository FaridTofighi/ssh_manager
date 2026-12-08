#!/usr/bin/env python3
"""The inventory-manager members the GTK layer uses, from the source (``ast``), for the backend contract.

    tools/backend_usage.py            # Markdown table on stdout (docs/refactor/backend-contract.md)
    tools/backend_usage.py --json     # {member: {"files": [...], "guarded": bool, "store": bool, "folder": bool}}

Scanned: ``ophion/gtkui/**``, ``ophion/gtk_app.py`` and ``ophion/gtk_terminal.py``. A *use* is an attribute read
``<x>.manager.<member>`` (any receiver: ``self.win.manager``, ``win.manager``, …), ``manager.<member>`` on a name
``manager``, or ``getattr`` / ``hasattr(<one of those>, "<member>")`` (*guarded*: the caller copes with a backend
that lacks it). Excluded as not the inventory manager: ``self.manager`` / ``self.controller.manager`` in
``gtkui/controllers/tunnels.py`` and ``gtkui/dialogs/tunnels.py`` (a ``TunnelManager``) and the local
``manager`` button in ``gtkui/dialogs/host_key.py``.

*In Store* / *In Folder*: the member exists on a ``StoreConfigManager`` / ``ConfigManager`` instance (each
built on an empty temporary inventory).
"""

from __future__ import annotations

import ast
import json
import sys
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Dict, Set

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "ophion"
TUNNEL_FILES = {"gtkui/controllers/tunnels.py", "gtkui/dialogs/tunnels.py"}


def _files():
    yield from sorted((PACKAGE / "gtkui").rglob("*.py"))
    yield PACKAGE / "gtkui" / "gtk_app.py"
    yield PACKAGE / "gtkui" / "gtk_terminal.py"


def _is_manager(node: ast.AST, relative: str) -> bool:
    if isinstance(node, ast.Name):
        return node.id == "manager" and relative != "gtkui/dialogs/host_key.py"
    if isinstance(node, ast.Attribute) and node.attr == "manager":
        if relative in TUNNEL_FILES and isinstance(node.value, (ast.Name, ast.Attribute)):
            receiver = ast.unparse(node.value)
            if receiver in ("self", "self.controller"):
                return False
        return True
    return False


def collect() -> Dict[str, dict]:
    files: Dict[str, Set[str]] = defaultdict(set)
    direct: Set[str] = set()
    guarded: Set[str] = set()
    for path in _files():
        relative = str(path.relative_to(PACKAGE))
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and _is_manager(node.value, relative):
                files[node.attr].add(relative)
                direct.add(node.attr)
            elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                  and node.func.id in ("getattr", "hasattr") and len(node.args) >= 2
                  and _is_manager(node.args[0], relative) and isinstance(node.args[1], ast.Constant)
                  and isinstance(node.args[1].value, str)):
                files[node.args[1].value].add(relative)
                guarded.add(node.args[1].value)
    sys.path.insert(0, str(ROOT))
    from ophion.config import ConfigManager
    from ophion.inventory.manager import StoreConfigManager
    from ophion.inventory.store import InventoryStore

    with tempfile.TemporaryDirectory(prefix="ophion-backend-usage-") as tmp:
        store = InventoryStore(Path(tmp) / "inventory.db")
        store.open()
        try:
            backends = {"store": StoreConfigManager(store), "folder": ConfigManager(Path(tmp) / "conf.d")}
            return {member: {"files": sorted(files[member]), "guarded": member in guarded and member not in direct,
                             "store": hasattr(backends["store"], member),
                             "folder": hasattr(backends["folder"], member)}
                    for member in sorted(files)}
        finally:
            store.close()


def main(argv) -> int:
    usage = collect()
    if "--json" in argv:
        print(json.dumps(usage, indent=1))
        return 0
    print("| Member | Store | Folder | Only through getattr/hasattr | Used in |")
    print("|---|---|---|---|---|")
    for member, info in usage.items():
        print(f"| `{member}` | {'yes' if info['store'] else 'no'} | {'yes' if info['folder'] else 'no'} | "
              f"{'yes' if info['guarded'] else ''} | {', '.join(info['files'])} |")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
