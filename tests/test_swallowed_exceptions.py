"""Silent ``except Exception: pass`` may only become rarer (step 2.3; ``docs/refactor/swallowed-exceptions.md``).

A handler counts as *silent* when it catches ``Exception`` (exactly ``except Exception:``, the rule of
``tools/arch_metrics.py``), its body is only ``pass``, and neither its ``except`` line nor its ``pass`` line
carries a comment explaining it. A handler that logs (``LOGGER.debug(…, exc_info=True)``) is not
silent. The count must equal ``SILENT_MAX``: lower the constant when a site gets a trace or an explanation.
"""

import ast
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import arch_metrics  # noqa: E402

SILENT_MAX = 31  # step 2.3: 52 sites at the start of phase 2; 15 now log at debug, 6 carry a comment


def silent_handlers(source: str) -> list:
    lines = source.splitlines()
    found = []
    for node in ast.walk(ast.parse(source)):
        if (isinstance(node, ast.ExceptHandler) and arch_metrics._is_exception_handler(node)
                and len(node.body) == 1 and isinstance(node.body[0], ast.Pass)
                and not any("#" in lines[number - 1] for number in (node.lineno, node.body[0].lineno))):
            found.append(node.lineno)
    return found


def all_silent() -> list:
    return [f"{path.relative_to(ROOT)}:{line}" for path in sorted((ROOT / "ophion").rglob("*.py"))
            for line in silent_handlers(path.read_text(encoding="utf-8"))]


class SwallowedExceptionTests(unittest.TestCase):
    def test_silent_handlers_only_decrease(self) -> None:
        found = all_silent()
        self.assertLessEqual(len(found), SILENT_MAX, "a new silent 'except Exception: pass' (log it at debug or "
                                                     "explain it):\n" + "\n".join(found))
        self.assertEqual(len(found), SILENT_MAX, f"fewer silent handlers ({len(found)}): lower SILENT_MAX")

    def test_the_rule(self) -> None:
        """Not vacuous: what counts as silent and what does not."""

        source = (
            "try:\n    a()\nexcept Exception:\n    pass\n"  # silent
            "try:\n    a()\nexcept:\n    pass\n"  # a bare except: not this rule
            "try:\n    a()\nexcept BaseException:\n    pass\n"  # not this rule
            "try:\n    a()\nexcept Exception:  # best effort: the window is closing\n    pass\n"  # explained
            "try:\n    a()\nexcept Exception:\n    pass  # nothing to undo\n"  # explained
            "try:\n    a()\nexcept Exception:\n    LOGGER.debug('x', exc_info=True)\n"  # leaves a trace
            "try:\n    a()\nexcept OSError:\n    pass\n"  # a specific exception: not counted
        )
        self.assertEqual(silent_handlers(source), [3])


if __name__ == "__main__":
    unittest.main()
