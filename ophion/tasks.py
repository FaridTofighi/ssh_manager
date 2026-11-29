"""Background tasks: run a function in a worker thread and deliver its outcome through a dispatcher (GTK-free).

:class:`TaskRunner` starts one daemon ``threading.Thread`` per :meth:`~TaskRunner.submit` (named as the caller
names it; an unnamed one gets Python's default name for the function, as a bare ``Thread(target=fn)`` would).
When the function ends, the runner hands **one** callback to its :data:`Dispatcher` (the GTK main loop's idle
queue in the app, ``ophion/gtkui/tasks.py``), which runs ``on_result(value)`` or ``on_error(exception)`` and
then ``on_finally()`` — each at most once. An exception without an ``on_error`` is logged at ``warning`` with
its traceback, never dropped. Nothing is dispatched when there is nothing to deliver. Cancelling is
cooperative: the function receives nothing extra; it checks the :class:`CancelToken` it was given.
"""

from __future__ import annotations

import functools
import logging
import queue
import threading
from typing import Any, Callable, Optional

LOGGER = logging.getLogger(__name__)

Dispatcher = Callable[[Callable[[], None]], None]


class CancelToken:
    """Cooperative cancellation: the task checks :meth:`is_set` (also usable as ``should_cancel``)."""

    def __init__(self) -> None:
        self._event = threading.Event()

    def cancel(self) -> None:
        self._event.set()

    def is_set(self) -> bool:
        return self._event.is_set()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()


class QueueDispatcher:
    """A thread-safe queue of callbacks, run by :meth:`run_pending` on the calling thread (tests)."""

    def __init__(self) -> None:
        self._queue: "queue.Queue[Callable[[], None]]" = queue.Queue()

    def __call__(self, callback: Callable[[], None]) -> None:
        self._queue.put(callback)

    def run_pending(self, timeout: float = 0.0) -> int:
        """Run the queued callbacks (waiting up to ``timeout`` for the first one); returns how many ran."""

        ran = 0
        while True:
            try:
                callback = self._queue.get(timeout=timeout) if timeout and not ran else self._queue.get_nowait()
            except queue.Empty:
                return ran
            callback()
            ran += 1


def inline_dispatcher(callback: Callable[[], None]) -> None:
    """Run the callback at once, on the worker thread (for callbacks that touch no UI)."""

    callback()


class TaskHandle:
    """A submitted task: its ``thread`` (a started ``threading.Thread``), ``cancel_token`` and outcome."""

    def __init__(self, thread: threading.Thread, cancel_token: CancelToken) -> None:
        self.thread = thread
        self.cancel_token = cancel_token
        self._value: Any = None
        self._error: Optional[BaseException] = None

    def done(self) -> bool:
        """The function has returned or raised (its callbacks may still be waiting for the dispatcher)."""

        return not self.thread.is_alive()

    def join(self, timeout: Optional[float] = None) -> None:
        self.thread.join(timeout)

    def result(self) -> Any:
        """The function's value once :meth:`done`; re-raises its exception."""

        if self._error is not None:
            raise self._error
        return self._value

    def cancel(self) -> None:
        self.cancel_token.cancel()


class TaskRunner:
    """Starts tasks in worker threads; their callbacks go through ``dispatcher`` (default: a
    :class:`QueueDispatcher`)."""

    def __init__(self, dispatcher: Optional[Dispatcher] = None) -> None:
        self.dispatcher: Dispatcher = dispatcher if dispatcher is not None else QueueDispatcher()

    def submit(
        self,
        fn: Callable[..., Any],
        *args: Any,
        name: Optional[str] = None,
        on_result: Optional[Callable[[Any], None]] = None,
        on_error: Optional[Callable[[BaseException], None]] = None,
        on_finally: Optional[Callable[[], None]] = None,
        cancel: Optional[CancelToken] = None,
        daemon: bool = True,
    ) -> TaskHandle:
        token = cancel if cancel is not None else CancelToken()
        handle: Optional[TaskHandle] = None
        delivered = threading.Event()

        def deliver(value: Any, error: Optional[BaseException]) -> None:
            if delivered.is_set():  # once only
                return
            delivered.set()
            try:
                if error is None:
                    if on_result is not None:
                        on_result(value)
                elif on_error is not None:
                    on_error(error)
            finally:
                if on_finally is not None:
                    on_finally()

        @functools.wraps(fn)
        def target() -> None:
            value: Any = None
            error: Optional[BaseException] = None
            try:
                value = fn(*args)
            except BaseException as exc:  # handed to on_error (or logged): never lost with the thread
                error = exc
            assert handle is not None
            handle._value, handle._error = value, error
            if error is not None and on_error is None:
                LOGGER.warning("background task %s failed", thread.name, exc_info=error)
            wanted = on_finally is not None or (on_result if error is None else on_error) is not None
            if wanted:
                self.dispatcher(lambda: deliver(value, error))

        thread = threading.Thread(target=target, name=name, daemon=daemon)
        handle = TaskHandle(thread, token)
        thread.start()
        return handle


__all__ = ["CancelToken", "Dispatcher", "QueueDispatcher", "TaskHandle", "TaskRunner", "inline_dispatcher"]
