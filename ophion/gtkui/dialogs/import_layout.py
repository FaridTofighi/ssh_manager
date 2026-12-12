"""Stable import page ownership; import state and operations stay in the wizard."""

from gi.repository import Gtk


def configure_import_stack(dialog) -> None:
    """Only the current page contributes size; its own viewport handles overflow."""
    dialog.use_owned_scrolling()
    dialog.stack.set_transition_type(Gtk.StackTransitionType.NONE)
    dialog.stack.set_hhomogeneous(False)
    dialog.stack.set_vhomogeneous(False)
    dialog.stack.set_vexpand(True)


def add_import_page(stack: Gtk.Stack, page: Gtk.Widget, name: str, *, scroll: bool) -> None:
    """Forms scroll as a page; tables/reports retain their existing inner viewport.

    Compose once before mapping. Do not show hidden conditional controls or
    rebuild page contents when switching steps.
    """
    if scroll:
        viewport = Gtk.ScrolledWindow()
        viewport.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        viewport.set_hexpand(True)
        viewport.set_vexpand(True)
        viewport.add(page)
        page = viewport
    stack.add_named(page, name)
