"""``ophion/tasks.py`` (step 2.1): result, error, cancel, finally, ordering, once-only delivery, thread identity.

The runner is tested with a :class:`QueueDispatcher` (callbacks run when the test drains the queue, on the test's
own thread) and with :class:`GlibDispatcher` on a GLib main context.
"""

import logging
import threading
import time
import unittest

from ophion.tasks import CancelToken, QueueDispatcher, TaskRunner, inline_dispatcher


def drain(dispatcher: QueueDispatcher, handle, timeout: float = 5.0) -> int:
    handle.join(timeout)
    return dispatcher.run_pending(timeout=0.2)


class TaskRunnerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dispatcher = QueueDispatcher()
        self.runner = TaskRunner(self.dispatcher)
        self.events = []

    def test_result_then_finally_on_the_dispatcher_once(self) -> None:
        main = threading.current_thread()
        handle = self.runner.submit(lambda a, b: a + b, 2, 3, name="sum",
                                    on_result=lambda v: self.events.append(("result", v, threading.current_thread())),
                                    on_error=lambda e: self.events.append(("error", e)),
                                    on_finally=lambda: self.events.append(("finally", threading.current_thread())))
        self.assertEqual(self.events, [])  # nothing runs on the worker
        self.assertEqual(drain(self.dispatcher, handle), 1)  # one dispatch carries result and finally
        self.assertEqual(self.events, [("result", 5, main), ("finally", main)])
        self.assertTrue(handle.done())
        self.assertEqual(handle.result(), 5)
        self.assertEqual(self.dispatcher.run_pending(), 0)

    def test_error_reaches_on_error_then_finally(self) -> None:
        boom = ValueError("boom")

        def fail() -> None:
            raise boom

        handle = self.runner.submit(fail, name="fail", on_result=lambda v: self.events.append(("result", v)),
                                    on_error=lambda e: self.events.append(("error", e)),
                                    on_finally=lambda: self.events.append(("finally",)))
        with self.assertNoLogs("ophion.tasks", level="WARNING"):
            drain(self.dispatcher, handle)
        self.assertEqual(self.events, [("error", boom), ("finally",)])
        with self.assertRaises(ValueError):
            handle.result()

    def test_error_without_on_error_is_logged_with_its_traceback(self) -> None:
        def fail() -> None:
            raise RuntimeError("lost?")

        with self.assertLogs("ophion.tasks", level="WARNING") as logs:
            handle = self.runner.submit(fail, name="sshm-example", on_finally=lambda: self.events.append("finally"))
            drain(self.dispatcher, handle)
        self.assertEqual(len(logs.records), 1)
        record = logs.records[0]
        self.assertEqual(record.levelno, logging.WARNING)
        self.assertIn("sshm-example", record.getMessage())
        self.assertIsInstance(record.exc_info[1], RuntimeError)
        self.assertEqual(self.events, ["finally"])  # on_finally still runs

    def test_finally_runs_even_when_the_result_callback_raises(self) -> None:
        def bad(_value) -> None:
            raise KeyError("callback")

        handle = self.runner.submit(lambda: 1, on_result=bad, on_finally=lambda: self.events.append("finally"))
        handle.join(5)
        with self.assertRaises(KeyError):
            self.dispatcher.run_pending(timeout=0.2)
        self.assertEqual(self.events, ["finally"])

    def test_nothing_is_dispatched_without_callbacks(self) -> None:
        handle = self.runner.submit(lambda: 1, name="quiet")
        self.assertEqual(drain(self.dispatcher, handle), 0)
        with self.assertLogs("ophion.tasks", level="WARNING"):
            handle = self.runner.submit(lambda: 1 / 0, name="quiet-error")  # logged, not dispatched
            self.assertEqual(drain(self.dispatcher, handle), 0)

    def test_cooperative_cancel(self) -> None:
        token = CancelToken()
        started = threading.Event()

        def work(cancel: CancelToken) -> str:
            started.set()
            while not cancel.is_set():
                time.sleep(0.001)
            return "stopped"

        handle = self.runner.submit(work, token, cancel=token, on_result=self.events.append)
        self.assertIs(handle.cancel_token, token)
        self.assertTrue(started.wait(5))
        self.assertFalse(handle.done())
        handle.cancel()
        self.assertTrue(token.cancelled)
        drain(self.dispatcher, handle)
        self.assertEqual(self.events, ["stopped"])
        self.assertIsInstance(TaskRunner().submit(lambda: None).cancel_token, CancelToken)

    def test_delivery_happens_once_even_if_dispatched_twice(self) -> None:
        captured = []
        runner = TaskRunner(captured.append)
        handle = runner.submit(lambda: "v", on_result=self.events.append, on_finally=lambda: self.events.append("f"))
        handle.join(5)
        self.assertEqual(len(captured), 1)
        captured[0]()
        captured[0]()
        self.assertEqual(self.events, ["v", "f"])

    def test_ordering_follows_completion(self) -> None:
        gate = threading.Event()
        slow = self.runner.submit(lambda: (gate.wait(5), "slow")[1], on_result=self.events.append)
        fast = self.runner.submit(lambda: "fast", on_result=self.events.append)
        fast.join(5)
        gate.set()
        slow.join(5)
        self.dispatcher.run_pending(timeout=0.2)
        self.assertEqual(self.events, ["fast", "slow"])

    def test_thread_name_daemon_and_default_name(self) -> None:
        seen = []

        def worker() -> None:
            current = threading.current_thread()
            seen.append((current.name, current.daemon))

        self.runner.submit(worker, name="ophion-export").join(5)
        self.runner.submit(worker, name="keep", daemon=False).join(5)
        self.runner.submit(worker).join(5)  # unnamed: Python's default name for the function, as Thread(target=…)
        self.assertEqual(seen[0], ("ophion-export", True))
        self.assertEqual(seen[1], ("keep", False))
        self.assertRegex(seen[2][0], r"^Thread-\d+ \(worker\)$")
        self.assertTrue(seen[2][1])
        reference = threading.Thread(target=worker, daemon=True)
        self.assertRegex(reference.name, r"^Thread-\d+ \(worker\)$")

    def test_inline_dispatcher_runs_on_the_worker(self) -> None:
        threads = []
        handle = TaskRunner(inline_dispatcher).submit(lambda: 1, on_result=lambda _v: threads.append(
            threading.current_thread()))
        handle.join(5)
        self.assertEqual(threads, [handle.thread])


class GlibDispatcherTests(unittest.TestCase):
    def test_callbacks_run_once_on_the_main_context(self) -> None:
        from gi.repository import GLib

        from ophion.gtkui.tasks import GlibDispatcher

        events = []
        dispatcher = GlibDispatcher()
        dispatcher(lambda: events.append("first"))
        GlibDispatcher(priority=GLib.PRIORITY_DEFAULT)(lambda: events.append("high"))
        context = GLib.MainContext.default()
        deadline = time.monotonic() + 2
        while len(events) < 2 and time.monotonic() < deadline:
            context.iteration(False)
        for _ in range(20):  # the idle sources are gone: nothing runs again
            context.iteration(False)
        self.assertEqual(events, ["high", "first"])  # PRIORITY_DEFAULT before the default idle priority

    def test_run_task_delivers_on_the_main_loop_thread(self) -> None:
        from gi.repository import GLib

        from ophion.gtkui.tasks import run_task

        main, seen = threading.current_thread(), []
        handle = run_task(lambda: 42, name="sshm-test-task",
                          on_result=lambda v: seen.append((v, threading.current_thread())))
        handle.join(5)
        context = GLib.MainContext.default()
        deadline = time.monotonic() + 2
        while not seen and time.monotonic() < deadline:
            context.iteration(False)
        self.assertEqual(seen, [(42, main)])
        self.assertEqual(handle.thread.name, "sshm-test-task")


if __name__ == "__main__":
    unittest.main()
