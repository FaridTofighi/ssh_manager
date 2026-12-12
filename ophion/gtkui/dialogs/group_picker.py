"""Choose an inventory destination in a native, searchable folder hierarchy."""

from __future__ import annotations

import warnings
from pathlib import Path
from typing import Callable, Optional, Sequence, Tuple

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk  # type: ignore  # noqa: E402

from ...config import ConfigManager  # noqa: E402
from ..i18n import _  # noqa: E402
from ..constants import Icons as Icons  # noqa: E402
from ..theme.tokens import Size as Size  # noqa: E402
from ..validation import validators_for as validators_for  # noqa: E402
from ..widgets.icons import add_combo_icon as add_combo_icon  # noqa: E402
from ..widgets.forms import FormSection as FormSection  # noqa: E402
from ..widgets.searchable_list import SearchableList as SearchableList  # noqa: E402
from ..widgets.management import DetailsInspector, configure_dialog  # noqa: E402
from ..destinations import (  # noqa: E402
    Destination, DestinationError, DestinationSnapshot, DestinationSource, capture_destination, snapshot,
)
from .base import BaseDialog, DialogSize, is_accept  # noqa: E402
from .group_picker_content import GroupPickerContent, picker_header  # noqa: E402


# Compatibility constants/imports remain available to existing patch targets.
# The native hierarchy no longer has a flat-control cutoff.
LARGE = 30
LIST_HEIGHT = 4 * 26


class GroupPickerDialog(BaseDialog):
    """Return the captured destination and the existing legacy selection tuple."""

    def __init__(
        self,
        parent: Gtk.Window,
        manager: ConfigManager,
        title: str,
        *,
        allow_new_child: bool = False,
        initial_parent: Optional[str] = None,
        initial_child: Optional[str] = None,
        accept_label: str = "",
        color_for: Optional[Callable[[str, str], str]] = None,
    ) -> None:
        load_error = ""
        try:
            model = snapshot(manager)
        except DestinationError as exc:
            load_error = _(str(exc))
            model = DestinationSnapshot((), DestinationSource(manager, Path(manager.base_dir)))
        BaseDialog.__init__(self, parent, title, size=DialogSize.LARGE, height=600, resizable=True)
        self.get_style_context().add_class("settings-window")
        self._manager = manager
        self._allow_new_child = allow_new_child
        self._captured: Optional[Destination] = None
        self._operation_check: Optional[Callable[[Destination], Optional[str]]] = None
        # Retain names required by the API baseline, without hidden GTK controls.
        self._parent_combo = None
        self._parent_list = None
        self._child_combo = None
        self._child_list = None
        self._content = GroupPickerContent(
            model, allow_new=allow_new_child, changed=self._changed, color_for=color_for)
        self._new_child_entry = self._content.new_entry
        self._new_row = self._content.new_row if allow_new_child else None
        self._error = self._content.error
        self._picker_header = picker_header(title)
        self.add_body(self._picker_header)
        self.add_body(self._content, expand=True)
        self.add_body(self._content.summary)
        self.add_body(self._error)
        self.add_cancel()
        self.add_primary(accept_label or _("_Apply"))
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            self.get_action_area().get_style_context().add_class("settings-footer")
        self.set_response_validator(self._validate)
        self.connect("key-press-event", self._key_press)
        self.set_initial_focus(self._content.tree.search)
        self._content.tree.select_initial(initial_parent, initial_child)
        self.show_all()
        self._content.sync()
        if load_error:
            self._content.set_error(load_error)
            self._content.tree.set_sensitive(False)

    @property
    def destination(self) -> Optional[Destination]:
        """An immutable reference, authority-captured when acceptance succeeds."""
        return self._captured or self._content.destination

    def selected(self) -> Optional[Tuple[str, str, bool]]:
        """``(parent, child, create_child)`` or ``None``; never an implicit first row."""
        destination = self.destination
        return destination.legacy if destination is not None else None

    def configure_operation(self, fields: Sequence[tuple[str, str]],
                            check: Callable[[Destination], Optional[str]]) -> None:
        """Add operation context without changing destination selection semantics."""
        self._operation_check = check
        self._picker_header.hide()
        self._picker_header.set_no_show_all(True)
        header = configure_dialog(self, self.get_title() or _("Move Hosts"),
                                  _("Choose where to move the selected Hosts. Existing sessions stay open."), Icons.MOVE)
        header.show_all()
        details = DetailsInspector(_("Move Hosts"))
        details.set_fields(fields)
        self.add_body(details)
        self.get_content_area().reorder_child(details, 1)
        details.show_all()
        self._changed()

    def _validate(self, response: int) -> bool:
        if not is_accept(response):
            return True
        destination = self._content.destination
        if destination is None:
            self._content.set_error(_("Choose a destination folder or finish the new folder draft."))
            (self._new_child_entry if self._content.editing else self._content.tree.view).grab_focus()
            return False
        try:
            error = self._operation_check(destination) if self._operation_check else None
            if error:
                raise DestinationError(error)
            self._captured = capture_destination(self._manager, destination)
        except DestinationError as exc:
            self._captured = None
            self._content.set_error(_(str(exc)))
            return False
        self._content.set_error("")
        return True

    def _active_parent(self) -> Optional[str]:
        node = self._content.tree.node
        return node.parent if node is not None else None

    def _refresh_child_combo(self, initial_child: Optional[str]) -> None:
        """Compatibility entrypoint: reveal an explicit child in the hierarchy."""
        self._content.tree.select_initial(self._active_parent(), initial_child)

    def _changed(self) -> None:
        self._captured = None
        destination = self._content.destination
        error = self._operation_check(destination) if self._operation_check and destination else None
        if self._operation_check:
            self._content.set_error(error or "")
        if self.primary_button is not None:
            self.primary_button.set_sensitive(destination is not None and not error)

    def _key_press(self, _widget: Gtk.Widget, event: Gdk.EventKey) -> bool:
        return event.keyval == Gdk.KEY_Escape and self._content.cancel_draft()

    def _scroll_body(self, limit: int) -> None:
        # The hierarchy already scrolls. Keep its header, summary and responses
        # outside that scroller when BaseDialog applies its monitor-height clamp.
        self._fitted = True
        width, _height = self.get_default_size()
        self.set_default_size(width, limit)
