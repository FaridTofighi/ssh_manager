"""Properties of one file or folder: size (a folder's on demand), modification time, permissions.

Permissions are editable (octal entry and read / write / execute check boxes,
kept in sync) when the backend supports ``chmod`` and the host is not
read-only. A folder's size is computed in the worker on request and can be
cancelled by closing the dialog.
"""

from __future__ import annotations

from typing import Optional

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # type: ignore  # noqa: E402

from ...transfer.backend import F_CHMOD, BackendError, CancelToken, EntryKind, RemoteEntry  # noqa: E402
from ...transfer.browse import format_mtime as format_mtime, human_size  # noqa: E402
from ..dialogs.base import BaseDialog, DialogSize  # noqa: E402
from ..i18n import _  # noqa: E402
from ..theme.tokens import Space as Space  # noqa: E402
from ..widgets.icon_button import set_accessible_name as set_accessible_name  # noqa: E402

from .property_widgets import permission_controls, property_details, property_row  # noqa: E402
from .transfer_presentation import permissions_applied, while_open  # noqa: E402

MAX_SCAN_DEPTH = 64
MAX_SCAN_ENTRIES = 200_000


def folder_size(backend, path: str, cancel: CancelToken, depth: int = 0, counter: Optional[list] = None) -> int:
    """Sum of file sizes below ``path`` (symlinks not followed; depth and entry caps)."""

    counter = counter if counter is not None else [0]
    if depth > MAX_SCAN_DEPTH:
        return 0
    total = 0
    for entry in backend.list(path, cancel):
        counter[0] += 1
        if counter[0] > MAX_SCAN_ENTRIES:
            raise BackendError(_("The folder is too large to measure."))
        if entry.kind is EntryKind.DIR:
            total += folder_size(backend, entry.path, cancel, depth + 1, counter)
        elif entry.kind is EntryKind.FILE:
            total += entry.size or 0
    return total


class PropertiesDialog(BaseDialog):
    def __init__(self, parent: Optional[Gtk.Window], pane, entry: RemoteEntry) -> None:
        BaseDialog.__init__(self, parent, _("Properties of “{name}”").format(name=entry.name), size=DialogSize.SMALL,
                            resizable=False, modal=False)
        self.pane = pane
        self.entry = entry
        self._token = CancelToken()
        self.size_label, size_button = property_details(self, entry, self._row, self.calculate)
        if size_button is not None:
            self.size_button = size_button

        self.can_chmod = (not pane.read_only and pane.backend() is not None
                          and F_CHMOD in pane.backend().features() and entry.mode is not None)
        self.mode_entry, self.checks, perms_box = permission_controls(self, self._entry_to_checks, self._checks_to_entry)
        self._syncing = False
        self.mode_entry.set_text(f"{(entry.mode or 0) & 0o7777:o}" if entry.mode is not None else "")
        for widget in [self.mode_entry] + [check for _bit, check in self.checks]:
            widget.set_sensitive(self.can_chmod)
        if not self.can_chmod:
            perms_box.set_tooltip_text(_("Permissions cannot be changed here."))
        self.error = Gtk.Label()
        self.error.set_xalign(0.0)
        self.error.set_line_wrap(True)
        self.error.set_max_width_chars(48)
        self.error.get_style_context().add_class("form-error")
        self.error.set_no_show_all(True)
        self.add_body(self.error)
        self.add_cancel(_("_Close"))
        if self.can_chmod:
            self.add_primary(_("_Apply"))
        self.connect("response", self._on_response_done)
        self.connect("destroy", lambda *_: self._token.cancel())
        self.show_all()

    @staticmethod
    def _row(grid: Gtk.Grid, row: int, label: str, widget: Gtk.Widget) -> None:
        property_row(grid, row, label, widget)

    def mode(self) -> Optional[int]:
        text = self.mode_entry.get_text().strip()
        try:
            value = int(text, 8)
        except ValueError:
            return None
        return value if 0 <= value <= 0o7777 else None

    def _entry_to_checks(self) -> None:
        if self._syncing:
            return
        value = self.mode()
        if value is None:
            return
        self._syncing = True
        for bit, check in self.checks:
            check.set_active(bool(value & bit))
        self._syncing = False

    def _checks_to_entry(self) -> None:
        if self._syncing:
            return
        high = (self.mode() or 0) & 0o7000
        value = high | sum(bit for bit, check in self.checks if check.get_active())
        self._syncing = True
        self.mode_entry.set_text(f"{value:o}")
        self._syncing = False

    def calculate(self) -> None:
        if self._token.cancelled:
            return
        backend = self.pane.backend()
        if backend is None:
            return
        self.size_button.set_sensitive(False)
        self.size_label.set_text(_("Calculating…"))
        self.pane.worker.submit(lambda: folder_size(backend, self.entry.path, self._token),
                                while_open(self._token, lambda total: self.size_label.set_text(human_size(total) or "0 B")),
                                while_open(self._token, lambda exc: self.size_label.set_text(
                                    exc.message if isinstance(exc, BackendError) else _("Unknown"))))

    def _on_response_done(self, _dialog, response: int) -> None:
        if self._token.cancelled:
            return
        if response != Gtk.ResponseType.OK:
            self.destroy()
            return
        mode = self.mode()
        if mode is None:
            self.error.set_text(_("Enter permissions as an octal number, for example 644."))
            self.error.show()
            return
        backend = self.pane.backend()
        self.pane.worker.submit(lambda: backend.chmod(self.entry.path, mode),
                                lambda _r: permissions_applied(self._token, self.pane.refresh, self.destroy),
                                while_open(self._token, lambda exc: (
                                    self.error.set_text(exc.message if isinstance(exc, BackendError)
                                                        else _("Could not change the permissions.")),
                                    self.error.show())))
