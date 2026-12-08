"""Mandatory static checks, exercised in synthetic repositories without touching application files."""

import json
import os
import shutil
import site
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class StaticGateTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="ophion-static-gate-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        (self.root / "tools").mkdir()
        shutil.copyfile(ROOT / "tools/refactor_gate.sh", self.root / "tools/refactor_gate.sh")
        shutil.copyfile(ROOT / "pyproject.toml", self.root / "pyproject.toml")
        for name in ("dirname", "mktemp", "rm", "date", "grep", "tail", "cat", "sed", "cut"):
            executable = shutil.which(name)
            self.assertIsNotNone(executable, name)
            (self.bin / name).symlink_to(executable)
        self.script("git", 'case "$1" in diff) exit 0;; rev-parse) echo synthetic;; log) echo fixture;; esac')
        # These stubs isolate shell dispatch, not analyzer or unrelated-stage correctness.
        self.script("python3", 'echo "2005 passed, 1 skipped"')
        for name in ("refactor_crossversion.sh", "refactor_smoke.sh"):
            path = self.root / "tools" / name
            path.write_text('#!/bin/sh\necho "synthetic unrelated stage"\nexit "${UNRELATED_EXIT:-0}"\n')
            path.chmod(0o755)
        self.env = dict(os.environ, PATH=str(self.bin), TMPDIR=str(self.root),
                        PYTHONDONTWRITEBYTECODE="1", PYTHONPYCACHEPREFIX=str(self.root / "pycache"))

    def script(self, name, body, version=None):
        approved = {"ruff": "0.14.2", "mypy": "1.18.2"}
        if name in approved and version is not False:
            release = approved[name] if version is None else version
            suffix = " (compiled: yes)" if name == "mypy" else ""
            body = f'if [ "$1" = "--version" ]; then echo "{name} {release}{suffix}"; exit 0; fi\n' + body
        path = self.bin / name
        path.write_text("#!/bin/sh\n" + body + "\n")
        path.chmod(0o755)

    def tool(self, name, status=0, signal=False):
        body = f'echo "{name} diagnostic" >&2\nprintf "%s\\n" "$@" > "{self.root / (name + ".args")}"\n'
        self.script(name, body + ('kill -TERM "$$"' if signal else f"exit {status}"))

    def run_gate(self, label, expected, *args):
        result = subprocess.run(["/bin/bash", str(self.root / "tools/refactor_gate.sh"), *args],
                                env=self.env, text=True, capture_output=True, timeout=45)
        print("Q_CASE " + json.dumps({"case": label, "expected_exit": expected, "actual_exit": result.returncode}))
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def test_both_success_and_exact_arguments(self):
        self.tool("ruff")
        self.tool("mypy")
        output = self.run_gate("both succeed", 0, "--lint-only")
        self.assertIn("ruff diagnostic", output)
        self.assertIn("mypy diagnostic", output)
        self.assertEqual((self.root / "ruff.args").read_text().splitlines(),
                         ["check", "--no-cache", "ophion", "ssh_manager", "tools", "tests", "main.py"])
        self.assertEqual((self.root / "mypy.args").read_text().splitlines(),
                         ["--no-incremental", "--cache-dir=/dev/null"])

    def test_failure_matrix(self):
        cases = [("ruff violation", 1, 0, 1), ("mypy error", 0, 1, 1),
                 ("ruff missing", None, 0, 127), ("mypy missing", 0, None, 127),
                 ("both missing", None, None, 127), ("ruff execution error", 2, 0, 2),
                 ("mypy execution error", 0, 2, 2), ("both errors preserve first", 2, 3, 2)]
        for label, ruff, mypy, expected in cases:
            with self.subTest(label=label):
                for name, code in (("ruff", ruff), ("mypy", mypy)):
                    (self.bin / name).unlink(missing_ok=True)
                    if code is not None:
                        self.tool(name, code)
                output = self.run_gate(label, expected, "--lint-only")
                for name, code in (("ruff", ruff), ("mypy", mypy)):
                    self.assertIn(f"{name} is required but not installed" if code is None
                                  else f"{name} diagnostic", output)
                    if code:
                        self.assertIn(f"{name} failed (exit {code})", output)

    def test_interrupted_tool_is_failure(self):
        for name in ("ruff", "mypy"):
            with self.subTest(tool=name):
                self.tool("ruff", signal=name == "ruff")
                self.tool("mypy", signal=name == "mypy")
                output = self.run_gate(name + " terminated", 143, "--lint-only")
                self.assertIn(f"{name} failed (exit 143)", output)
                self.assertIn("ruff diagnostic", output)
                self.assertIn("mypy diagnostic", output)

    def test_full_gate_propagates_static_failure_and_keeps_all_diagnostics(self):
        self.script("ruff", 'i=0; while [ "$i" -lt 60 ]; do echo "finding-$i"; i=$((i+1)); done; exit 2')
        self.tool("mypy")
        output = self.run_gate("enclosing gate static failure", 1, "--snapshots")
        self.assertIn("FAILED  11", output)
        self.assertIn("finding-0", output)
        self.assertIn("finding-59", output)
        self.assertIn("mypy diagnostic", output)
        self.assertIn("ok      9", output)

    def test_full_gate_missing_tool_fails(self):
        self.tool("mypy")
        output = self.run_gate("enclosing gate missing ruff", 1, "--quick")
        self.assertIn("FAILED  11", output)
        self.assertIn("ruff is required but not installed", output)
        self.assertIn("skipped 5", output)

    def test_unrelated_stage_failure_is_not_hidden_by_static_success(self):
        self.tool("ruff")
        self.tool("mypy")
        self.env["UNRELATED_EXIT"] = "7"
        output = self.run_gate("unrelated failure retained", 1, "--quick")
        self.assertIn("FAILED  7", output)
        self.assertIn("ok      11", output)

    def test_full_gate_success_retains_stage_order_and_phase_options(self):
        self.tool("ruff")
        self.tool("mypy")
        output = self.run_gate("enclosing gate success and phase-end dispatch", 0, "--phase-end")
        positions = [output.index(f"ok      {number}  ") for number in range(1, 12)]
        self.assertEqual(positions, sorted(positions))
        self.assertIn("refactor gate: ok", output)

    def test_unknown_option_still_fails(self):
        self.assertIn("unknown option", self.run_gate("unknown option", 2, "--unknown"))

    def real_tools(self):
        # Snapshot tests sandbox HOME at import time. Keep the invoking interpreter
        # tool installation discoverable without restoring or reading a real profile.
        self.env["PYTHONUSERBASE"] = site.getuserbase()
        for name in ("ruff", "mypy"):
            executable = shutil.which(name)
            self.assertIsNotNone(executable, f"Required analyzer {name} is unavailable")
            (self.bin / name).symlink_to(executable)
        for directory in ("ophion/inventory", "ssh_manager", "tests"):
            (self.root / directory).mkdir(parents=True, exist_ok=True)
        for name in ("__init__", "i18n", "validation", "tasks", "hostmodel", "results", "environments", "environment_hosts"):
            (self.root / "ophion" / (name + ".py")).write_text("")
        for name in ("__init__", "backend"):
            (self.root / "ophion/inventory" / (name + ".py")).write_text("")
        (self.root / "main.py").write_text("")

    def test_real_analyzers_accept_synthetic_configured_scope(self):
        self.real_tools()
        output = self.run_gate("real analyzers success", 0, "--lint-only")
        self.assertIn("All checks passed", output)
        self.assertIn("8 source files", output)

    def test_real_ruff_rejects_configured_f821_violation(self):
        self.real_tools()
        (self.root / "tools/q_fixture.py").write_text("print(undefined_quality_name)\n")
        output = self.run_gate("real Ruff F821", 1, "--lint-only")
        self.assertIn("F821", output)
        self.assertIn("undefined_quality_name", output)
        self.assertIn("8 source files", output)

    def test_real_mypy_rejects_error_in_existing_module_scope(self):
        self.real_tools()
        (self.root / "ophion/i18n.py").write_text('def fixture() -> int:\n    return "wrong type"\n')
        output = self.run_gate("real mypy return-value", 1, "--lint-only")
        self.assertIn("All checks passed", output)
        self.assertIn("[return-value]", output)
        self.assertIn("mypy failed (exit 1)", output)

    def test_mypy_scope_is_not_expanded(self):
        self.real_tools()
        (self.root / "main.py").write_text('def outside_scope() -> int:\n    return "not part of mypy scope"\n')
        self.run_gate("mypy existing scope only", 0, "--lint-only")

    def test_real_tools_keep_working_with_a_synthetic_home(self):
        self.env["HOME"] = str(self.root / "synthetic-home")
        Path(self.env["HOME"]).mkdir()
        self.real_tools()
        output = self.run_gate("real tools with synthetic HOME", 0, "--lint-only")
        self.assertIn("8 source files", output)

    def test_unapproved_versions_fail_without_running_that_analyzer(self):
        for tool, version in (("ruff", "0.14.1"), ("ruff", "0.14.20"),
                              ("mypy", "1.18.1"), ("mypy", "1.18.20")):
            with self.subTest(tool=tool, version=version):
                for name in ("ruff", "mypy"):
                    (self.root / (name + ".args")).unlink(missing_ok=True)
                    self.tool(name)
                self.script(tool, 'echo "unexpected analyzer execution"; exit 0', version=version)
                output = self.run_gate(tool + " rejected version " + version, 2, "--lint-only")
                self.assertIn("expected " + tool, output)
                self.assertIn(version, output)
                self.assertNotIn("unexpected analyzer execution", output)

    def test_version_probe_errors_propagate(self):
        for tool, code in (("ruff", 2), ("mypy", 7)):
            with self.subTest(tool=tool):
                self.tool("ruff")
                self.tool("mypy")
                self.script(tool, f'echo "version probe diagnostic" >&2; exit {code}', version=False)
                output = self.run_gate(tool + " version probe error", code, "--lint-only")
                self.assertIn("version probe diagnostic", output)
                self.assertIn(f"{tool} version check failed (exit {code})", output)

    def test_interrupted_version_probe_is_failure(self):
        self.tool("mypy")
        self.script("ruff", 'kill -TERM "$$"', version=False)
        output = self.run_gate("version probe terminated", 143, "--lint-only")
        self.assertIn("ruff version check failed (exit 143)", output)

    def test_noncompiled_approved_mypy_is_accepted(self):
        self.tool("ruff")
        self.script("mypy", 'if [ "$1" = "--version" ]; then echo "mypy 1.18.2 (compiled: no)"; fi',
                    version=False)
        self.run_gate("approved noncompiled mypy", 0, "--lint-only")
