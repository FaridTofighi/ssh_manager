"""``ophion/results.py`` (phase 5.2): ``Result`` is an ``(ok, message)`` tuple for every existing use of one."""

import copy
import pickle
import unittest

from ophion.results import Result


class ResultTests(unittest.TestCase):
    def test_it_is_the_tuple(self) -> None:
        result = Result(True, "Created group 'prod'.")
        ok, message = result
        self.assertEqual((ok, message), (True, "Created group 'prod'."))
        self.assertEqual(result, (True, "Created group 'prod'."))
        self.assertEqual((True, "Created group 'prod'."), result)
        self.assertEqual(hash(result), hash((True, "Created group 'prod'.")))
        self.assertEqual((result[0], result[1], result[-1], len(result)), (True, "Created group 'prod'.",
                                                                           "Created group 'prod'.", 2))
        self.assertEqual(list(result), [True, "Created group 'prod'."])
        self.assertIsInstance(result, tuple)
        self.assertTrue(result[0])
        self.assertEqual(result[:1], (True,))

    def test_code_is_extra_and_does_not_change_equality(self) -> None:
        failed = Result(False, "Group 'x' does not exist.", code="not-found")
        self.assertEqual(failed.code, "not-found")
        self.assertEqual(failed, (False, "Group 'x' does not exist."))
        self.assertEqual(failed, Result(False, "Group 'x' does not exist."))
        self.assertEqual(Result(True, "x").code, "")
        self.assertEqual((failed.ok, failed.message), (False, "Group 'x' does not exist."))
        self.assertIs(Result(1, "x")[0], True)  # ok is a bool, as in the managers' tuples

    def test_helpers_copy_pickle_repr(self) -> None:
        self.assertEqual(Result.success("done"), (True, "done"))
        self.assertEqual(Result.failure("no", code="e"), (False, "no"))
        original = Result(False, "busy", code="locked")
        for clone in (copy.copy(original), copy.deepcopy(original), pickle.loads(pickle.dumps(original))):
            with self.subTest(clone=clone):
                self.assertIsInstance(clone, Result)
                self.assertEqual((clone, clone.code), ((False, "busy"), "locked"))
        self.assertEqual(repr(original), "Result(False, 'busy', code='locked')")
        self.assertEqual(repr(Result(True, "ok")), "Result(True, 'ok')")


if __name__ == "__main__":
    unittest.main()
