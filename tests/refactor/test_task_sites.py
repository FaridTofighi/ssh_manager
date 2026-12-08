"""Characterization (step 2.2): the background threads that move to ``ophion.tasks``, recorded before the move.

For each site: the worker thread's name and daemon flag, the main-thread callback (run on the main thread,
exactly once), the state afterwards, and the error path. The slow part of each worker is replaced by a recorder
(no network, no key derivation, no ``ssh-add``); everything between the trigger and the callback is the real code.
These tests must pass unchanged before and after each module's migration.
"""

import logging
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from tests.gtk_window_fixture import display_available


def pump(until, timeout: float = 10.0) -> bool:
    from gi.repository import Gtk  # type: ignore

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        if until():
            return True
        time.sleep(0.005)
    return until()


def settle(seconds: float = 0.15) -> None:
    """Run the main loop a little longer: a second delivery would show up here."""

    pump(lambda: False, seconds)


class Recorder:
    """A stand-in for the slow call in a worker: records the thread it ran on, returns or raises."""

    def __init__(self, value=None, error=None) -> None:
        self.value, self.error, self.threads = value, error, []

    def __call__(self, *args, **kwargs):
        current = threading.current_thread()
        self.threads.append((current.name, current.daemon, current is threading.main_thread()))
        if self.error is not None:
            raise self.error
        return self.value


def spy(test: unittest.TestCase, owner, name: str) -> list:
    """Patch ``owner.name`` (a method) to record each call's thread, then run the original."""

    calls: list = []
    original = getattr(owner, name)

    def wrapper(self, *args, **kwargs):
        calls.append((args, threading.current_thread() is threading.main_thread()))
        return original(self, *args, **kwargs)

    patcher = mock.patch.object(owner, name, wrapper)
    patcher.start()
    test.addCleanup(patcher.stop)
    return calls


@unittest.skipUnless(display_available(), "needs a display")
class ExportTaskTests(unittest.TestCase):
    """``gtkui/controllers/native_transfer.py``: the export writes the file in ``ophion-export``."""

    def setUp(self) -> None:
        from ophion.exporters.native import ExportOptions
        from tests.gtk_window_fixture import WindowSandbox

        self.sandbox = WindowSandbox(store=True)
        self.addCleanup(self.sandbox.close)
        self.native = self.sandbox.window.native
        self.target = self.sandbox.root / "out" / "inventory.ophion"
        self.native.choose_path = lambda _name: str(self.target)
        self.native.ask_export = lambda **_kw: ("all", ExportOptions(), None)

    def run_export(self, recorder: Recorder) -> list:
        from ophion.gtkui.controllers.native_transfer import NativeTransferController

        calls = spy(self, NativeTransferController, "_exported")
        with mock.patch("ophion.gtkui.controllers.native_transfer.write_bytes_private", recorder):
            self.native.export("all")
            self.assertTrue(self.native.busy or recorder.threads)
            self.native.wait()
            self.assertTrue(pump(lambda: calls))
            settle()
        return calls

    def test_success(self) -> None:
        recorder = Recorder()
        calls = self.run_export(recorder)
        self.assertEqual(recorder.threads, [("ophion-export", True, False)])
        self.assertEqual(len(calls), 1)
        (target, _report, error), on_main = calls[0]
        self.assertEqual((target, error, on_main), (self.target, None, True))
        self.assertIsNone(self.native.worker)
        self.assertFalse(self.native.busy)

    def test_error(self) -> None:
        failure = OSError(28, "No space left on device")
        calls = self.run_export(Recorder(error=failure))
        self.assertEqual(len(calls), 1)
        (_target, _report, error), on_main = calls[0]
        self.assertIs(error, failure)
        self.assertTrue(on_main)
        self.assertIsNone(self.native.worker)


@unittest.skipUnless(display_available(), "needs a display")
class GitCheckTaskTests(unittest.TestCase):
    """``gtkui/controllers/inventory.py``: Check for Git updates now (an unnamed daemon thread)."""

    def setUp(self) -> None:
        from tests.gtk_window_fixture import WindowSandbox

        self.sandbox = WindowSandbox(store=True)
        self.addCleanup(self.sandbox.close)
        self.inventory = self.sandbox.window.inventory
        self.inventory.git_watch_path = self.sandbox.root / "repo"
        self.inventory.git_updates_available = False

    def test_success(self) -> None:
        from ophion.gtkui.controllers.inventory import InventoryController

        calls = spy(self, InventoryController, "report_git_check")
        recorder = Recorder()
        with mock.patch.object(self.inventory, "check_git_repo_for_updates", recorder):
            self.inventory.check_git_now()
            self.assertTrue(pump(lambda: calls))
            settle()
        self.assertEqual(len(recorder.threads), 1)
        name, daemon, on_main = recorder.threads[0]
        self.assertRegex(name, r"^Thread-\d+ \(worker\)$")
        self.assertEqual((daemon, on_main), (True, False))
        self.assertEqual(calls, [((), True)])

    def test_error_is_not_reported_as_up_to_date(self) -> None:
        from ophion.gtkui.controllers.inventory import InventoryController

        calls = spy(self, InventoryController, "report_git_check")
        recorder = Recorder(error=RuntimeError("git broke"))
        seen, records = [], []
        handler = logging.Handler(level=logging.DEBUG)
        handler.emit = records.append
        root = logging.getLogger()
        root.addHandler(handler)
        self.addCleanup(root.removeHandler, handler)
        with mock.patch.object(self.inventory, "check_git_repo_for_updates", recorder), \
                mock.patch.object(threading, "excepthook", lambda args: seen.append(args.exc_value)):
            self.inventory.check_git_now()
            self.assertTrue(pump(lambda: recorder.threads))
            settle(0.3)
        self.assertEqual(calls, [])  # no "up to date" after a failure
        logged = [r.exc_info[1] for r in records if r.exc_info]
        self.assertEqual(seen + logged, [recorder.error])  # the failure surfaces once (thread hook or log)


@unittest.skipUnless(display_available(), "needs a display")
class KnownHostsTaskTests(unittest.TestCase):
    """``gtkui/dialogs/known_hosts.py``: loading (``sshm-known-hosts``) and Verify (``sshm-verify-host-key``)."""

    def setUp(self) -> None:
        import tempfile

        tmp = tempfile.TemporaryDirectory(prefix="ophion-kh-")
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "known_hosts"
        self.path.write_text("h1.example.org ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SdG6UOoqKLsabgH5C9okWi0dh2"
                             "l9GKJl\n")

    def dialog(self):
        from ophion.gtkui.dialogs.known_hosts import KnownHostsDialog

        dialog = KnownHostsDialog(None, self.path, [("k1", "one", "h1.example.org", 22)],
                                  notify=lambda *_a, **_k: None)
        self.addCleanup(dialog.destroy)
        return dialog

    def test_load(self) -> None:
        from ophion import known_hosts as KH
        from ophion.gtkui.dialogs.known_hosts import KnownHostsDialog

        calls = spy(self, KnownHostsDialog, "_loaded")
        recorder = Recorder()
        real = KH.cached_map

        def cached_map(*args, **kwargs):
            recorder()
            return real(*args, **kwargs)

        with mock.patch.object(KH, "cached_map", cached_map):
            dialog = self.dialog()
            self.assertTrue(pump(lambda: not dialog.loading))
            settle()
        self.assertEqual(recorder.threads, [("sshm-known-hosts", True, False)])
        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0][1])
        self.assertEqual(len(dialog.entries), 1)

    def test_load_error(self) -> None:
        from ophion.gtkui.dialogs.known_hosts import KnownHostsDialog

        calls = spy(self, KnownHostsDialog, "_loaded")
        recorder = Recorder(error=PermissionError(13, "Permission denied"))
        with mock.patch("ophion.known_hosts.KnownHostsFile.load", recorder):
            dialog = self.dialog()
            self.assertTrue(pump(lambda: calls))
            settle()
        self.assertEqual(recorder.threads, [("sshm-known-hosts", True, False)])
        self.assertEqual(len(calls), 1)
        self.assertIn("cannot be read", dialog.status.get_text())

    def verify(self, recorder: Recorder):
        from ophion.gtkui.dialogs.known_hosts import KnownHostsDialog

        dialog = self.dialog()
        self.assertTrue(pump(lambda: not dialog.loading))
        dialog.probe = recorder
        calls = spy(self, KnownHostsDialog, "_verified")
        with mock.patch.object(dialog, "_selected_host", return_value="k1"), \
                mock.patch.object(dialog, "message"):
            dialog.verify_selected()
            self.assertTrue(pump(lambda: calls))
            settle()
        return dialog, calls

    def test_verify(self) -> None:
        key = ("ssh-ed25519", "AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SdG6UOoqKLsabgH5C9okWi0dh2l9GKJl")
        dialog, calls = self.verify(recorder := Recorder(value=key))
        self.assertEqual(recorder.threads, [("sshm-verify-host-key", True, False)])
        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0][1])
        self.assertEqual(dialog.last_verification, key)

    def test_verify_error(self) -> None:
        failure = ConnectionRefusedError(111, "Connection refused")
        dialog, calls = self.verify(Recorder(error=failure))
        self.assertEqual(len(calls), 1)
        self.assertIs(dialog.last_verification, failure)


@unittest.skipUnless(display_available(), "needs a display")
class UnlockDialogTaskTests(unittest.TestCase):
    """``gtkui/dialogs/secrets.py``: the master password is checked in ``unlock``."""

    def run_dialog(self, recorder: Recorder):
        from gi.repository import Gtk  # type: ignore

        from ophion.gtkui.dialogs.secrets import UnlockDialog

        dialog = UnlockDialog(None, "t", "h", "d", recorder, in_thread=True)
        self.addCleanup(dialog.destroy)
        calls = spy(self, UnlockDialog, "_checked")
        dialog.secret.set_text("secret")
        dialog.response(Gtk.ResponseType.OK)
        self.assertTrue(dialog.busy)
        self.assertTrue(pump(lambda: calls))
        settle()
        return dialog, calls

    def test_success(self) -> None:
        dialog, calls = self.run_dialog(recorder := Recorder(value=True))
        self.assertEqual(recorder.threads, [("unlock", True, False)])
        self.assertEqual(calls, [((True, "secret"), True)])
        self.assertFalse(dialog.busy)
        self.assertEqual(dialog.accepted_password, "secret")

    def test_error_is_a_wrong_password(self) -> None:
        dialog, calls = self.run_dialog(Recorder(error=ValueError("damaged key file")))
        self.assertEqual(calls, [((False, "secret"), True)])
        self.assertFalse(dialog.busy)
        self.assertIsNone(dialog.accepted_password)


@unittest.skipUnless(display_available(), "needs a display")
class GenerateKeyTaskTests(unittest.TestCase):
    """``gtkui/dialogs/ssh_keys.py``: a new key is made in ``sshm-keys-generate``."""

    def run_dialog(self, recorder: Recorder):
        from ophion.gtkui.dialogs.ssh_keys import GenerateKeyDialog

        controller = mock.Mock()
        controller.ssh_dir = Path("/nonexistent")
        controller.write_generated.return_value = "written"
        dialog = GenerateKeyDialog(None, controller)
        self.addCleanup(dialog.destroy)
        calls = spy(self, GenerateKeyDialog, "_generated")
        with mock.patch("ophion.ssh_keys.make_private_key", recorder):
            dialog.start()
            self.assertTrue(pump(lambda: calls))
            settle()
        return dialog, calls

    def test_success(self) -> None:
        dialog, calls = self.run_dialog(recorder := Recorder(value="private-key"))
        self.assertEqual(recorder.threads, [("sshm-keys-generate", True, False)])
        self.assertEqual(len(calls), 1)
        (worker, result), on_main = calls[0]
        self.assertEqual((result, on_main), ("private-key", True))
        self.assertEqual(dialog._worker_id, 0)
        self.assertEqual(dialog.result, "written")

    def test_error(self) -> None:
        from ophion.ssh_keys import KeyError_

        dialog, calls = self.run_dialog(Recorder(error=KeyError_("no such key type")))
        self.assertEqual(len(calls), 1)
        self.assertIsInstance(calls[0][0][1], KeyError_)
        self.assertEqual(dialog._worker_id, 0)
        self.assertIsNone(dialog.result)
        dialog.controller.write_generated.assert_not_called()
        self.assertTrue(dialog.primary_button.get_sensitive())  # (the error line is replaced at once: found-bugs #6)


@unittest.skipUnless(display_available(), "needs a display")
class AgentAddTaskTests(unittest.TestCase):
    """``gtkui/dialogs/ssh_agent_section.py``: ``ssh-add`` runs in ``ssh-add``."""

    def test_add(self) -> None:
        from ophion.gtkui.dialogs.ssh_agent_section import AgentSection
        from ophion.ssh_keys import KeyInfo

        controller = mock.Mock()
        with mock.patch.object(AgentSection, "refresh"):
            section = AgentSection(controller)
            self.addCleanup(section.destroy)
            calls = spy(self, AgentSection, "_added")
            recorder = Recorder(value=(True, "Identity added"))
            with mock.patch.object(section, "selected", return_value=KeyInfo(Path("/k/id_ed25519"))), \
                    mock.patch("ophion.ssh_keys.agent_add", recorder):
                self.assertTrue(section.add_key())
                self.assertTrue(section.busy)
                self.assertTrue(pump(lambda: calls))
                settle()
        self.assertEqual(recorder.threads, [("ssh-add", True, False)])
        self.assertEqual(calls, [((True, "Identity added"), True)])
        self.assertFalse(section.busy)
        self.assertEqual(section.last_result, (True, "Identity added"))


@unittest.skipUnless(display_available(), "needs a display")
class TransferTestTaskTests(unittest.TestCase):
    """``gtkui/dialogs/transfer_page.py``: Test Connection runs in ``sshm-test-connection``."""

    def run_test(self, backend):
        from ophion.config import HostEntry
        from ophion.gtkui.dialogs.host_dialog import HostDialog
        from ophion.gtkui.dialogs.transfer_page import TransferPage

        dialog = HostDialog(None, HostEntry("files", {"hostname": "127.0.0.1"}, protocol="sftp"), metadata={})
        self.addCleanup(dialog.destroy)
        page = dialog.transfer_page
        calls = spy(self, TransferPage, "_show_test")
        page.test_connection(lambda: backend)
        self.assertTrue(pump(lambda: calls))
        settle()
        return page, calls

    def test_success(self) -> None:
        backend = mock.Mock()
        recorder = Recorder(value=mock.Mock(lines=lambda: ["Server: test"]))
        backend.connect = recorder
        page, calls = self.run_test(backend)
        self.assertEqual(recorder.threads, [("sshm-test-connection", True, False)])
        self.assertEqual(calls, [((True, "Connected.\nServer: test"), True)])
        backend.close.assert_called_once_with()
        self.assertEqual(page.last_test, (True, "Connected.\nServer: test"))

    def test_error(self) -> None:
        backend = mock.Mock()
        backend.connect = Recorder(error=RuntimeError("boom"))
        page, calls = self.run_test(backend)
        self.assertEqual(calls, [((False, "The test failed: RuntimeError"), True)])
        backend.close.assert_called_once_with()


@unittest.skipUnless(display_available(), "needs a display")
class RdpTestTaskTests(unittest.TestCase):
    """``gtkui/dialogs/rdp_page.py``: Test Connection runs in ``sshm-rdp-test`` (through ``gc_guard.worker``)."""

    def run_test(self, recorder: Recorder):
        from ophion.config import HostEntry
        from ophion.gtkui.dialogs.host_dialog import HostDialog
        from ophion.gtkui.dialogs.rdp_page import RdpPages

        host = HostEntry("win-01", {"hostname": "10.0.0.50", "user": "alice"}, protocol="rdp",
                         metadata={"rdp": {"v": 1}})
        dialog = HostDialog(None, host)
        self.addCleanup(dialog.destroy)
        pages = dialog.rdp_pages
        calls = spy(self, RdpPages, "_show_test")
        with mock.patch("ophion.gtkui.dialogs.rdp_page.probe", recorder), \
                mock.patch.object(RdpPages, "_describe", staticmethod(lambda _result: "described")):
            pages.test_connection()
            self.assertTrue(pump(lambda: calls))
            settle()
        return pages, calls

    def test_success(self) -> None:
        result = mock.Mock(reachable=True, error="", failure="", notes=[])
        pages, calls = self.run_test(recorder := Recorder(value=result))
        self.assertEqual(recorder.threads, [("sshm-rdp-test", True, False)])
        self.assertEqual(calls, [((True, "described"), True)])
        self.assertEqual(pages.last_test, (True, "described"))

    def test_error(self) -> None:
        pages, calls = self.run_test(Recorder(error=TimeoutError("slow")))
        self.assertEqual(calls, [((False, "The test failed: TimeoutError"), True)])


@unittest.skipUnless(display_available(), "needs a display")
class NativeImportTaskTests(unittest.TestCase):
    """``gtkui/dialogs/native_import.py``: each step's work runs in ``ophion-import``."""

    def run_load(self, recorder: Recorder):
        from tests.gtk_window_fixture import WindowSandbox

        from ophion.gtkui.dialogs.native_import import NativeImportDialog

        sandbox = WindowSandbox(store=True)
        self.addCleanup(sandbox.close)
        win = sandbox.window
        dialog = NativeImportDialog(win, win.manager, win._credential_store, report_dir=sandbox.root / "reports")
        self.addCleanup(dialog.destroy)
        calls = spy(self, NativeImportDialog, "_finish_worker")
        with mock.patch("ophion.gtkui.dialogs.native_import.read_native", recorder), \
                mock.patch.object(dialog, "_on_read") as on_read:
            dialog.load_file(sandbox.root / "in.ophion")
            dialog.wait()
            self.assertTrue(pump(lambda: calls))
            settle()
        return dialog, calls, on_read

    def test_success(self) -> None:
        dialog, calls, on_read = self.run_load(recorder := Recorder(value="document"))
        self.assertEqual(recorder.threads, [("ophion-import", True, False)])
        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0][1])
        on_read.assert_called_once_with("document", None)
        self.assertIsNone(dialog._worker)
        self.assertFalse(dialog.busy)

    def test_error(self) -> None:
        failure = ValueError("not an Ophion file")
        dialog, calls, on_read = self.run_load(Recorder(error=failure))
        self.assertEqual(len(calls), 1)
        on_read.assert_called_once_with(None, failure)
        self.assertIsNone(dialog._worker)


@unittest.skipUnless(display_available(), "needs a display")
class MobaXtermImportTaskTests(unittest.TestCase):
    """``gtkui/dialogs/mobaxterm_import.py``: each step's work runs in ``mobaxterm-import``."""

    def run_load(self, recorder: Recorder):
        from tests.gtk_window_fixture import WindowSandbox

        from ophion.gtkui.dialogs.mobaxterm_import import MobaXtermImportDialog

        sandbox = WindowSandbox(store=True)
        self.addCleanup(sandbox.close)
        win = sandbox.window
        dialog = MobaXtermImportDialog(win, win.manager, win._credential_store, report_dir=sandbox.root / "reports")
        self.addCleanup(dialog.destroy)
        calls = spy(self, MobaXtermImportDialog, "_finish_worker")
        with mock.patch("ophion.gtkui.dialogs.mobaxterm_import.parse_mxtsessions", recorder), \
                mock.patch.object(dialog, "_on_parsed") as on_parsed:
            dialog.load_file(sandbox.root / "sessions.mxtsessions")
            dialog.wait()
            self.assertTrue(pump(lambda: calls))
            settle()
        return dialog, calls, on_parsed

    def test_success(self) -> None:
        dialog, calls, on_parsed = self.run_load(recorder := Recorder(value="parsed"))
        self.assertEqual(recorder.threads, [("mobaxterm-import", True, False)])
        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0][1])
        on_parsed.assert_called_once_with("parsed", None)
        self.assertIsNone(dialog._worker)

    def test_error(self) -> None:
        failure = UnicodeDecodeError("utf-8", b"\xff", 0, 1, "bad")
        dialog, calls, on_parsed = self.run_load(Recorder(error=failure))
        on_parsed.assert_called_once_with(None, failure)


@unittest.skipUnless(display_available(), "needs a display")
class KeyDerivationTaskTests(unittest.TestCase):
    """``gtkui/unlock_flow.py``: ``run_off_thread`` runs ``key-derivation`` while the main loop keeps going."""

    def test_value_and_error(self) -> None:
        from gi.repository import GLib  # type: ignore

        from ophion.gtkui.unlock_flow import run_off_thread

        ticks = []
        source = GLib.timeout_add(1, lambda: (ticks.append(1), True)[1])
        self.addCleanup(GLib.source_remove, source)
        recorder = Recorder(value="dek")

        def slow():
            time.sleep(0.05)
            return recorder()

        self.assertEqual(run_off_thread(slow), "dek")
        self.assertEqual(recorder.threads, [("key-derivation", True, False)])
        self.assertTrue(ticks)  # the main loop ran meanwhile
        failure = ValueError("wrong password")
        with self.assertRaises(ValueError) as raised, self.assertNoLogs("ophion.tasks", level="WARNING"):
            run_off_thread(Recorder(error=failure))
        self.assertIs(raised.exception, failure)


class LatencyTaskTests(unittest.TestCase):
    """``gtkui/latency.py``: probes run in ``sshm-latency`` (the default runner)."""

    def test_runner(self) -> None:
        from ophion.gtkui import latency

        recorder, done = Recorder(), threading.Event()
        latency._thread_runner(lambda: (recorder(), done.set()))
        self.assertTrue(done.wait(5))
        self.assertEqual(recorder.threads, [("sshm-latency", True, False)])


if __name__ == "__main__":
    unittest.main()
