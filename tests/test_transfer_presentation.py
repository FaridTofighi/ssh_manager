"""Pure job presentation and closed-dialog callback contracts; no GUI or connections."""

import unittest

from ophion.transfer.backend import CancelToken, RemoteEntry
from ophion.transfer.engine import Conflict, ConflictInfo, Direction, Endpoint, State, TransferItem, TransferJob
from ophion.gtkui.file_browser.transfer_presentation import (
    conflict_choices, job_presentation, permissions_applied, while_open,
)


def unavailable_backend():
    raise AssertionError("Presentation must never acquire or connect a backend")


def job(state=State.RUNNING, *, local=False, size=100, done=25):
    endpoint = Endpoint("synthetic", unavailable_backend, local=local)
    result = TransferJob(Direction.DOWNLOAD, [RemoteEntry("synthetic.txt", "/synthetic.txt")],
                         "/destination", endpoint, endpoint, state=state)
    result.items = [TransferItem("/synthetic.txt", "/destination/synthetic.txt", size=size, done=done)]
    return result


class JobPresentationTests(unittest.TestCase):
    def test_actual_partial_progress_keeps_pause_cancel_and_no_finished_actions(self):
        value = job_presentation(job())
        self.assertEqual(value.fraction, 0.25)
        self.assertTrue(value.pause and value.cancel)
        self.assertFalse(value.resume or value.retry or value.reveal or value.remove or value.pulse)

    def test_progress_clamps_and_unknown_sizes_follow_existing_done_rule(self):
        for state, size, done, expected in ((State.RUNNING, 10, 20, 1), (State.RUNNING, 10, -5, 0),
                                            (State.RUNNING, None, 0, 0), (State.DONE, None, 0, 1)):
            with self.subTest(state=state, size=size, done=done):
                self.assertEqual(job_presentation(job(state, size=size, done=done)).fraction, expected)

    def test_planning_pulses_and_pause_changes_to_resume(self):
        self.assertTrue(job_presentation(job(State.PLANNING)).pulse)
        paused = job_presentation(job(State.PAUSED))
        self.assertTrue(paused.pause and paused.resume and paused.cancel)
        self.assertFalse(paused.pulse or paused.remove)

    def test_finished_states_do_not_offer_pause_or_cancel(self):
        for state in (State.DONE, State.FAILED, State.SKIPPED, State.CANCELLED):
            with self.subTest(state=state):
                value = job_presentation(job(state))
                self.assertFalse(value.pause or value.cancel)
                self.assertTrue(value.remove)

    def test_retry_requires_actual_failed_files_not_only_failed_job(self):
        failed = job(State.FAILED)
        self.assertFalse(job_presentation(failed).retry)
        failed.items[0].state = State.FAILED
        failed.items[0].error = "synthetic failure"
        self.assertTrue(job_presentation(failed).retry)
        failed.state = State.CANCELLED
        self.assertFalse(job_presentation(failed).retry)

    def test_reveal_requires_done_and_local_destination(self):
        self.assertTrue(job_presentation(job(State.DONE, local=True)).reveal)
        self.assertFalse(job_presentation(job(State.DONE, local=False)).reveal)
        self.assertFalse(job_presentation(job(State.RUNNING, local=True)).reveal)

    def test_reading_presentation_does_not_change_job_or_items(self):
        value = job(State.PAUSED)
        before = dict(vars(value)), dict(vars(value.items[0]))
        job_presentation(value)
        self.assertEqual((vars(value), vars(value.items[0])), before)


class ConflictPresentationTests(unittest.TestCase):
    def test_existing_nonresumable_choices_order_and_overwrite_default(self):
        info = ConflictInfo(TransferItem("/source", "/target"), 5, None, False)
        choices, default = conflict_choices(info)
        self.assertEqual(choices, (Conflict.OVERWRITE, Conflict.OVERWRITE_NEWER, Conflict.SKIP, Conflict.RENAME))
        self.assertIs(default, Conflict.OVERWRITE)

    def test_resume_only_when_supported_and_preserves_existing_default(self):
        info = ConflictInfo(TransferItem("/source", "/target"), 5, None, True)
        choices, default = conflict_choices(info)
        self.assertEqual(choices[-1], Conflict.RESUME)
        self.assertEqual(len(choices), 5)
        self.assertIs(default, Conflict.RESUME)


class DialogLifetimeTests(unittest.TestCase):
    def test_open_dialog_delivers_exact_result_and_error(self):
        token, delivered = CancelToken(), []
        value, error = object(), RuntimeError("synthetic")
        callback = while_open(token, delivered.append)
        callback(value)
        callback(error)
        self.assertEqual(delivered, [value, error])

    def test_queued_callback_after_close_never_touches_dialog(self):
        token, delivered = CancelToken(), []
        callback = while_open(token, delivered.append)
        token.cancel()
        callback(123)
        callback(RuntimeError("synthetic"))
        self.assertEqual(delivered, [])

    def test_success_after_close_refreshes_pane_without_closing_dead_dialog(self):
        token, events = CancelToken(), []
        token.cancel()
        permissions_applied(token, lambda: events.append("refresh"), lambda: events.append("close"))
        self.assertEqual(events, ["refresh"])

    def test_success_while_open_refreshes_before_closing_dialog(self):
        token, events = CancelToken(), []
        permissions_applied(token, lambda: events.append("refresh"), lambda: events.append("close"))
        self.assertEqual(events, ["refresh", "close"])

    def test_callback_errors_are_not_suppressed_when_dialog_is_open(self):
        def fail(_value):
            raise RuntimeError("synthetic callback failure")
        with self.assertRaisesRegex(RuntimeError, "synthetic callback failure"):
            while_open(CancelToken(), fail)(None)
