"""Pure navigation checks for existing protocol validation errors; no GTK execution."""

import unittest

from ophion.gtkui.dialogs.protocol_problems import rdp_problem_target
from ophion.rdp.settings import RdpSettings


class ProtocolProblemTests(unittest.TestCase):
    def test_forbidden_password_option_reveals_connection_without_secret(self) -> None:
        for unchecked in (False, True):
            with self.subTest(unchecked=unchecked):
                problems = RdpSettings(extra_args="/p:hunter2", extra_args_unchecked=unchecked).problems()
                self.assertEqual(len(problems), 1)
                self.assertIn("'/p' cannot be set here", problems[0])
                self.assertNotIn("hunter2", problems[0])
                self.assertNotIn("/p:hunter2", problems[0])
                target = rdp_problem_target(problems[0])
                self.assertEqual(target, ("rdp_connection", "extra_args"))
                self.assertNotIn("hunter2", repr(target))
