"""``ControllerBase`` and the controller ports (phase 4.1): call-time forwarding and the ``AppContext`` Protocol.

The forwarders must look the window's attribute up when called: tests patch ``win._notify`` & co. after the
controllers exist, and an early-bound helper would make those tests pass without testing anything (R6).
"""

import unittest
from unittest import mock

from tests.gtk_window_fixture import display_available


class FakeWindow:
    """The smallest window a controller can use (enough for new controller tests without GTK)."""

    def __init__(self) -> None:
        self._settings = object()
        self._credential_store = object()
        self._secure_store = object()
        self._ui = object()
        self.calls = []

    def _notify(self, *args, **kwargs):
        self.calls.append(("notify", args, kwargs))

    def _notify_error(self, *args, **kwargs):
        self.calls.append(("notify_error", args, kwargs))

    def _notify_info(self, *args, **kwargs):
        self.calls.append(("notify_info", args, kwargs))

    def _notify_warning(self, *args, **kwargs):
        self.calls.append(("notify_warning", args, kwargs))

    def _log_event(self, *args, **kwargs):
        self.calls.append(("log_event", args, kwargs))

    def _save_ui_state(self):
        self.calls.append(("save_ui_state", (), {}))


class ControllerBaseTests(unittest.TestCase):
    def test_a_fake_window_satisfies_the_ports(self) -> None:
        from ophion.gtkui.controllers import ports

        win = FakeWindow()
        for protocol in (ports.Notifier, ports.SettingsAccess, ports.CredentialAccess, ports.UiStateAccess,
                         ports.EventLog, ports.AppContext):
            with self.subTest(protocol=protocol.__name__):
                self.assertIsInstance(win, protocol)
        self.assertNotIsInstance(object(), ports.AppContext)

    def test_forwarders_and_properties(self) -> None:
        from ophion.gtkui.controllers.base import ControllerBase

        win = FakeWindow()
        controller = ControllerBase(win)
        self.assertIs(controller.win, win)
        controller.notify("a", level=1)
        controller.notify_error("b")
        controller.notify_info("c")
        controller.notify_warning("d")
        controller.log_event("e", True)
        controller.save_ui_state()
        self.assertEqual(win.calls, [("notify", ("a",), {"level": 1}), ("notify_error", ("b",), {}),
                                     ("notify_info", ("c",), {}), ("notify_warning", ("d",), {}),
                                     ("log_event", ("e", True), {}), ("save_ui_state", (), {})])
        self.assertIs(controller.settings, win._settings)
        self.assertIs(controller.credential_store, win._credential_store)
        self.assertIs(controller.secure_store, win._secure_store)
        self.assertIs(controller.ui, win._ui)
        win._settings = replaced = object()  # the window's current object, never a copy taken earlier
        self.assertIs(controller.settings, replaced)

    def test_lookup_happens_at_call_time(self) -> None:
        from ophion.gtkui.controllers.base import ControllerBase

        win = FakeWindow()
        controller = ControllerBase(win)
        with mock.patch.object(win, "_notify") as notify, mock.patch.object(win, "_log_event") as log:
            controller.notify("patched after the controller was made")
            controller.log_event("x", False)
        notify.assert_called_once_with("patched after the controller was made")
        log.assert_called_once_with("x", False)
        self.assertEqual(win.calls, [])


@unittest.skipUnless(display_available(), "needs a display")
class WindowPortTests(unittest.TestCase):
    def test_the_window_satisfies_the_ports(self) -> None:
        from ophion.gtkui.controllers import ports
        from tests.gtk_window_fixture import WindowSandbox

        sandbox = WindowSandbox()
        self.addCleanup(sandbox.close)
        for protocol in (ports.Notifier, ports.SettingsAccess, ports.CredentialAccess, ports.UiStateAccess,
                         ports.EventLog, ports.AppContext):
            with self.subTest(protocol=protocol.__name__):
                self.assertIsInstance(sandbox.window, protocol)


if __name__ == "__main__":
    unittest.main()
