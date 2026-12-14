"""ssh-agent: status and ``ssh-add`` through a pty, against a private agent in a temporary directory."""

import os
import shutil
import stat
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from ophion import ssh_keys as K

PASS = "Agent-passphrase-sentinel"


def stop_private_agent(agent) -> None:
    """Reap the owned process, including one that ignores normal termination."""
    if agent.poll() is None:
        agent.terminate()
    try:
        agent.wait(timeout=5)
    except subprocess.TimeoutExpired:
        agent.kill()
        agent.wait(timeout=5)


def private_agent(test: unittest.TestCase) -> str:
    """Publish only a live, empty private agent; key fixtures keep their own paths."""
    temporary = tempfile.TemporaryDirectory(prefix="ophion-agent-", dir="/tmp")
    test.addCleanup(temporary.cleanup)
    root = Path(temporary.name)
    test.assertEqual(stat.S_IMODE(root.stat().st_mode), 0o700)
    sock = str(root / "agent.sock")
    test.assertLess(len(os.fsencode(sock)), 104, "private agent socket exceeds portable Unix path limit")
    # Capture startup diagnostics without echoing arbitrary child stderr into tests.
    errors = tempfile.TemporaryFile()
    test.addCleanup(errors.close)
    agent = subprocess.Popen(["ssh-agent", "-D", "-a", sock], stdout=subprocess.DEVNULL, stderr=errors)
    test.addCleanup(stop_private_agent, agent)
    deadline = time.monotonic() + 10
    while True:
        code = agent.poll()
        test.assertIsNone(code, f"private ssh-agent exited before socket readiness (exit={code})")
        if Path(sock).exists() and stat.S_ISSOCK(Path(sock).stat().st_mode):
            break
        test.assertLess(time.monotonic(), deadline, "private ssh-agent did not create its socket")
        time.sleep(0.02)
    status = subprocess.run(["ssh-add", "-l"], env=dict(os.environ, SSH_AUTH_SOCK=sock, LC_ALL="C"),
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=5)
    test.assertEqual(status.returncode, 1, "private ssh-agent must answer with an empty identity list")
    test.assertIsNone(agent.poll(), "private ssh-agent exited during readiness verification")
    return sock


class PrivateAgentFixtureTests(unittest.TestCase):
    def test_startup_failure_never_publishes_socket_or_probes_another_agent(self):
        before = dict(os.environ)
        process = mock.Mock()
        process.poll.return_value = 1
        def failed_start(*_args, **kwargs):
            kwargs["stderr"].write(b"synthetic-sensitive-startup-stderr")
            return process
        with mock.patch("subprocess.Popen", side_effect=failed_start), mock.patch("subprocess.run") as probe:
            with self.assertRaisesRegex(AssertionError, "exited before socket readiness") as failure:
                private_agent(self)
        self.assertNotIn("synthetic-sensitive", str(failure.exception))
        self.assertEqual(dict(os.environ), before)
        probe.assert_not_called()

    def test_missing_socket_fails_without_publishing_or_waiting_forever(self):
        before = dict(os.environ)
        process = mock.Mock()
        process.poll.return_value = None
        with mock.patch("subprocess.Popen", return_value=process), \
                mock.patch("time.monotonic", side_effect=[0.0, 11.0]), \
                mock.patch("subprocess.run") as probe:
            with self.assertRaisesRegex(AssertionError, "did not create its socket"):
                private_agent(self)
        self.assertEqual(dict(os.environ), before)
        probe.assert_not_called()

    def test_cleanup_escalates_and_reaps_with_bounded_waits(self):
        process = mock.Mock()
        process.poll.return_value = None
        process.wait.side_effect = [subprocess.TimeoutExpired("synthetic-agent", 5), -9]
        stop_private_agent(process)
        process.terminate.assert_called_once_with()
        process.kill.assert_called_once_with()
        self.assertEqual(process.wait.call_args_list, [mock.call(timeout=5), mock.call(timeout=5)])

    def test_cleanup_of_exited_agent_only_reaps(self):
        process = mock.Mock()
        process.poll.return_value = 1
        stop_private_agent(process)
        process.terminate.assert_not_called()
        process.kill.assert_not_called()
        process.wait.assert_called_once_with(timeout=5)


@unittest.skipUnless(shutil.which("ssh-agent") and shutil.which("ssh-add"), "needs ssh-agent and ssh-add")
class AgentTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.sock = private_agent(self)
        patcher = mock.patch.dict(os.environ, {"SSH_AUTH_SOCK": self.sock})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_status_without_an_agent(self) -> None:
        with mock.patch.dict(os.environ, {"SSH_AUTH_SOCK": ""}):
            status = K.agent_status()
        self.assertFalse(status.reachable)
        self.assertIn("No ssh-agent", status.detail)

    def test_add_a_protected_key_typed_at_the_prompt(self) -> None:
        self.assertEqual(K.agent_status(), K.AgentStatus(True, 0, ""))
        key = K.generate_key(self.root / "id_ed25519", comment="t", passphrase=PASS)
        environ = dict(os.environ)
        ok, message = K.agent_add(key.path, PASS)
        self.assertTrue(ok, message)
        self.assertEqual(K.agent_status().keys, 1)
        self.assertEqual(dict(os.environ), environ)  # nothing put in the environment

    def test_a_wrong_passphrase_fails_without_echoing_it(self) -> None:
        key = K.generate_key(self.root / "id_ed25519", comment="t", passphrase=PASS)
        ok, message = K.agent_add(key.path, PASS + "-wrong", timeout=10)
        self.assertFalse(ok)
        self.assertNotIn(PASS, message)
        self.assertEqual(K.agent_status().keys, 0)

    def test_the_passphrase_is_not_in_argv_or_env(self) -> None:
        key = K.generate_key(self.root / "id_ed25519", comment="t", passphrase=PASS)

        fake = self.root / "ssh-add"  # a stand-in that records what it was started with
        fake.write_text("#!/bin/sh\nprintf '%s\\n' \"$@\" > \"$0.argv\"\nenv > \"$0.env\"\nexit 1\n")
        fake.chmod(0o700)
        with mock.patch("shutil.which", lambda name: str(fake)):
            ok, _message = K.agent_add(key.path, PASS, timeout=5)
        self.assertFalse(ok)
        argv = (self.root / "ssh-add.argv").read_text()
        env = (self.root / "ssh-add.env").read_text()
        self.assertEqual(argv, f"{key.path}\n")
        self.assertNotIn(PASS, argv + env)
        self.assertNotIn("SSH_ASKPASS=", env)
        self.assertIn("SSH_ASKPASS_REQUIRE=never", env)

    def test_an_unprotected_key(self) -> None:
        key = K.generate_key(self.root / "plain", comment="t")
        ok, message = K.agent_add(key.path)
        self.assertTrue(ok, message)
        self.assertEqual(K.agent_status().keys, 1)


if __name__ == "__main__":
    unittest.main()
