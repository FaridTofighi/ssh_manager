"""Modeless connection failure presentation; the caller owns trust and retry policy."""
from __future__ import annotations

from typing import TYPE_CHECKING, Callable

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402

from ...text_utils import strip_ansi  # noqa: E402
from ..i18n import _  # noqa: E402
from ..theme.tokens import Size, Space  # noqa: E402
from ..widgets.forms import wrapped_label  # noqa: E402
from ..widgets.icon_button import set_accessible_name  # noqa: E402
from .base import BaseDialog, DialogSize  # noqa: E402
from .management_layout import bind_viewport_height  # noqa: E402

if TYPE_CHECKING:
    from ...connection_failure import Failure


def _plain(text: str) -> str:
    """Display hygiene only: the caller must already have removed all secrets."""
    return "".join(char for char in strip_ansi(text) if char.isprintable() or char in "\n\t")


class ConnectionErrorDialog(BaseDialog):
    """Present a sanitized Failure without starting operations or changing trust.

    Metadata must also be nonsecret and sanitized by the caller. Dismiss, Escape
    and the window close control only destroy this dialog. The explicit Close
    action delegates session closure. The coordinator must revalidate retry
    eligibility when called; this view cannot authorize a new connection.
    """

    def __init__(self, parent: Gtk.Window | None, failure: Failure,
                 metadata: list[tuple[str, str]], on_retry: Callable[[], None],
                 on_close: Callable[[], None]) -> None:
        super().__init__(parent, _plain(failure.title), size=DialogSize.MEDIUM, height=420, modal=False)
        self.use_owned_scrolling()
        self._on_retry: Callable[[], None] | None = on_retry
        self._on_close: Callable[[], None] | None = on_close
        self._retry_allowed = failure.retry_allowed is True
        self._closed = False
        self._details = _plain(failure.details)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=Space.M)
        self.heading = wrapped_label(_plain(failure.title), css_class="section-title")
        self.description = wrapped_label(_plain(failure.description))
        self.guidance = wrapped_label(_plain(failure.guidance))
        for label in (self.heading, self.description, self.guidance):
            content.pack_start(label, False, False, 0)
        self.metadata_label = wrapped_label("\n".join(
            f"{_plain(label)}: {_plain(value)}" for label, value in metadata))
        self.metadata_label.set_selectable(True)
        content.pack_start(self.metadata_label, False, False, 0)
        self.details_expander = Gtk.Expander.new_with_mnemonic(_("_Technical details"))
        details = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=Space.S)
        self.copy_button = Gtk.Button.new_with_mnemonic(_("_Copy details"))
        self.copy_button.set_halign(Gtk.Align.START)
        self.copy_button.connect("clicked", lambda *_: self.copy_details())
        self.details_view = Gtk.TextView()
        self.details_view.set_editable(False)
        self.details_view.set_cursor_visible(False)
        self.details_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.details_view.set_monospace(True)
        self.details_view.get_buffer().set_text(self._details)
        set_accessible_name(self.details_view, _("Sanitized connection details"))
        details.pack_start(self.copy_button, False, False, 0)
        self.details_scroller = Gtk.ScrolledWindow()
        self.details_scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.details_scroller.set_propagate_natural_height(True)
        bind_viewport_height(self.details_scroller, minimum_rows=3, maximum_rows=6)
        self.details_scroller.add(self.details_view)
        details.pack_start(self.details_scroller, True, True, 0)
        self.details_expander.add(details)
        self.details_expander.set_no_show_all(not self._details)
        self.copy_button.set_sensitive(bool(self._details))
        content.pack_start(self.details_expander, False, False, 0)
        self.scroller = Gtk.ScrolledWindow()
        self.scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.scroller.set_min_content_height(3 * Size.TREE_ROW)
        self.scroller.add(content)
        self.add_body(self.scroller, expand=True)
        self.dismiss_button = self.add_cancel(_("_Dismiss"))
        self.close_button = self.add_secondary(_("_Close session"), Gtk.ResponseType.CLOSE)
        self.retry_button = self.add_primary(_("_Retry connection"), Gtk.ResponseType.APPLY, default=False)
        # Keep full labels without making every action as wide as Retry connection.
        row = self.dismiss_button.get_parent()
        for button in (self.dismiss_button, self.close_button, self.retry_button):
            row.set_child_non_homogeneous(button, True)
        self.retry_button.set_no_show_all(not self._retry_allowed)
        self.retry_button.set_visible(self._retry_allowed)
        self.retry_button.set_sensitive(self._retry_allowed)
        self.dismiss_button.set_can_default(True)
        self.set_default_response(Gtk.ResponseType.CANCEL)
        self.set_initial_focus(self.dismiss_button)
        self.connect("response", self._respond)
        self.connect("key-press-event", self._key_pressed)
        self.connect("delete-event", self._delete)
        self.connect("destroy", self._clear)

    def copy_details(self) -> str:
        """Copy the same sanitized text as the view, never raw exceptions/metadata."""
        if self._closed or not self._details:
            return ""
        Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(self._details, -1)
        return self._details

    def _respond(self, _dialog, response: int) -> None:
        if self._closed:
            return
        callback = None
        if response == Gtk.ResponseType.APPLY:
            if not self._retry_allowed or not self.retry_button.get_sensitive():
                return
            callback = self._on_retry
        elif response == Gtk.ResponseType.CLOSE:
            callback = self._on_close
        self.destroy()
        if callback is not None:
            callback()

    def _key_pressed(self, _widget, event) -> bool:
        if event.keyval != Gdk.KEY_Escape:
            return False
        self.response(Gtk.ResponseType.CANCEL)
        return True

    def _delete(self, *_args) -> bool:
        self.response(Gtk.ResponseType.CANCEL)
        return True

    def _clear(self, *_args) -> None:
        self._closed = True
        self._on_retry = self._on_close = None
        self._details = ""
        self.details_view.get_buffer().set_text("")
