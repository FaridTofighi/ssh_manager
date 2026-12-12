"""Native test seams that retain current controller validation and authority."""

from contextlib import contextmanager
from unittest import mock


@contextmanager
def captured_group_choice(actions, parent, child, create=False):
    """Supply the same captured reference and legacy tuple as the real picker."""
    from ophion.gtkui.destinations import ref_for

    def choose(*_args, **_kwargs):
        destination = ref_for(actions.win.manager, parent, child, create)
        actions._picked_destination = destination
        return destination.legacy

    with mock.patch.object(actions, "pick_group", side_effect=choose) as picker:
        yield picker


@contextmanager
def quick_connect_input(target):
    """Fill the real form and run its validator without an unanswered modal."""
    from ophion.gtkui.dialogs.quick_connect import QuickConnectDialog

    def ask(dialog):
        try:
            dialog.target.set_text(target)
            return dialog.request()
        finally:
            dialog.destroy()

    with mock.patch.object(QuickConnectDialog, "ask", ask):
        yield
