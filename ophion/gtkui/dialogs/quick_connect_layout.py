"""Explicit Quick Connect scrolling: fixed identity/footer, retained form widgets."""
from __future__ import annotations

import warnings
from typing import TYPE_CHECKING

from gi.repository import GLib, Gtk

from ..i18n import _
from ..theme.tokens import Size, Space
from ..constants import Icons
from ..widgets.icons import make_icon
from ..widgets.management import configure_compact_dialog
from .base import MAX_SCREEN_FRACTION
from .layout_policy import content_branch

if TYPE_CHECKING:
    from .quick_connect import QuickConnectDialog


class QuickConnectLayout:
    def __init__(self, dialog: QuickConnectDialog) -> None:
        self.dialog = dialog
        self.initial_scroll = 0
        description = configure_compact_dialog(
            dialog, _("Open a temporary remote session using manual details or a saved credential."))
        self.form = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=Space.S)
        self.form.set_valign(Gtk.Align.START)
        body = dialog.get_content_area()
        body.remove(description)
        header = Gtk.Box(spacing=Space.S)
        header.pack_start(make_icon(Icons.CONNECT, Size.ICON), False, False, 0)
        header.pack_start(description, True, True, 0)
        body.pack_start(header, False, False, 0)
        body.reorder_child(header, 0)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            footer = content_branch(dialog.get_action_area(), body)
        for child in body.get_children():
            if child not in (header, footer, dialog.feedback):
                body.remove(child)
                self.form.pack_start(child, False, False, 0)
        self.scroller = Gtk.ScrolledWindow()
        self.scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.scroller.set_overlay_scrolling(False)
        self.scroller.set_hexpand(True)
        self.scroller.set_vexpand(True)
        self.scroller.add(self.form)
        body.pack_start(self.scroller, True, True, 0)
        body.reorder_child(self.scroller, 1)
        # The form already owns its viewport. Do not let BaseDialog add another.
        dialog._fitted = True
        dialog.connect("map", self._mapped)
        dialog.connect("destroy", self._destroyed)
        dialog.connect("style-updated", self._density)
        self._density()

    def fit(self) -> None:
        limit = int(self.dialog._work_area_height() * MAX_SCREEN_FRACTION)
        if limit > 0:
            width, height = self.dialog.get_default_size()
            self.dialog.set_default_size(width, min(height, limit) if height > 0 else limit)

    def _mapped(self, *_args) -> None:
        # BaseDialog focuses Address first. Reveal its section heading as well,
        # once, rather than retaining a focus-induced partial scroll at opening.
        if not self.initial_scroll:
            self.initial_scroll = GLib.idle_add(self._top)

    def _top(self) -> bool:
        self.initial_scroll = 0
        if not self.dialog._closed:
            adjustment = self.scroller.get_vadjustment()
            adjustment.set_value(adjustment.get_lower())
        return False

    def _destroyed(self, *_args) -> None:
        if self.initial_scroll:
            GLib.source_remove(self.initial_scroll)
            self.initial_scroll = 0

    def _density(self, *_args) -> None:
        self.form.set_spacing(Space.S)
        for side in ("start", "end", "top", "bottom"):
            getattr(self.form, "set_margin_" + side)(Space.XS)


def update_connect(dialog: QuickConnectDialog) -> None:
    if dialog._closed or dialog.primary_button is None:
        return
    saved = dialog.auth_source.get_active_id() == "saved"
    port = dialog.port.get_text().strip()
    from ..validation import validate_port
    dialog.primary_button.set_sensitive(bool(dialog.target.get_text().strip()) and
                                        (not port or not validate_port(port)) and
                                        (not saved or dialog.credential_list.selected() is not None))
