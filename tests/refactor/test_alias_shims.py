"""Alias shims (phase 4.3, R6): a moved module's old import path is the very same module object.

Every shim of the package (found by ``tools/arch_metrics.py``) is checked: importing the old path gives the new
module, and a patch through the old path changes what the moved code reads. ``alias_target`` itself is tested on
examples, so a shim it does not recognise (and the tools would then misreport) fails here.
"""

import importlib
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import arch_metrics  # noqa: E402


class AliasTargetTests(unittest.TestCase):
    def test_recognises_shims_and_nothing_else(self) -> None:
        shim = ('"""Moved."""\n\nimport sys\n\nfrom ophion.gtkui import gtk_app as _impl\n\n'
                "sys.modules[__name__] = _impl\n")
        self.assertEqual(arch_metrics.alias_target(shim, "ophion.gtk_app"), "ophion.gtkui.gtk_app")
        relative = "import sys\nfrom .gtkui import vte_bridge as _impl\nsys.modules[__name__] = _impl\n"
        self.assertEqual(arch_metrics.alias_target(relative, "ophion.vte_bridge"), "ophion.gtkui.vte_bridge")
        plain = "import sys\nimport ophion.gtkui.connector as _impl\nsys.modules[__name__] = _impl\n"
        self.assertEqual(arch_metrics.alias_target(plain, "ophion.connector"), "ophion.gtkui.connector")
        for not_a_shim in ("import sys\n", "from .x import y\n",
                           "import sys\nfrom .gtkui import a as _impl\nsys.modules[__name__] = _impl\nX = 1\n",
                           "import sys\nfrom .gtkui import a as impl\nsys.modules[__name__] = impl\n"):
            with self.subTest(source=not_a_shim):
                self.assertIsNone(arch_metrics.alias_target(not_a_shim, "ophion.m"))


class ShimTests(unittest.TestCase):
    def test_every_old_path_is_the_moved_module(self) -> None:
        shims = arch_metrics.alias_shims()
        for old, new in sorted(shims.items()):
            with self.subTest(old=old):
                moved = importlib.import_module(new)
                self.assertIs(importlib.import_module(old), moved)
                self.assertIs(sys.modules[old], moved)
                parent, _dot, leaf = old.rpartition(".")
                self.assertIs(getattr(importlib.import_module(parent), leaf), moved)
                name = next(n for n in sorted(vars(moved)) if not n.startswith("__") and not
                            isinstance(getattr(moved, n), type(sys)))
                with mock.patch(f"{old}.{name}") as patched:
                    self.assertIs(getattr(moved, name), patched)  # the moved code reads the patch


if __name__ == "__main__":
    unittest.main()
