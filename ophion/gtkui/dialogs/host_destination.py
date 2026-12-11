"""Add Host destination presentation; selection and persistence belong to callers.

Install once on the existing Organization page. Updating this card never rebuilds
host controls, changes the selected page or performs an inventory operation.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable, Optional

from gi.repository import Gtk

from ..i18n import _
from ..widgets.forms import FormRow, wrapped_label
from ..widgets.icon_button import set_accessible_name
from ..widgets.settings_forms import SettingsSection
from .settings_page_details import action_row, add_action

if TYPE_CHECKING:
    from .host_dialog import HostDialog


class DestinationHandle:
    """Retained presentation state with no destination identity or business rules.

    Call on the GTK main thread. Updates after the card is destroyed are ignored;
    destroying it also releases the caller's Change callback.
    """

    def __init__(self, *, summary: str, on_change: Callable[[], None]) -> None:
        self.section = SettingsSection(_("Destination"))
        self._on_change: Optional[Callable[[], None]] = on_change
        self._destroyed = False
        self._summary = wrapped_label(chars=8, max_chars=52)
        self._row = FormRow(_("Inventory location"), self._summary)
        self.section.add_row(self._row)
        actions = action_row()
        self.change_button = Gtk.Button.new_with_mnemonic(_("_Change…"))
        set_accessible_name(self.change_button, _("Change host destination"))
        self.change_button.set_tooltip_text(_("Choose where to add this host."))
        self.change_button.connect("clicked", self._change)
        add_action(actions, self.change_button)
        self.section.add_widget(actions)
        self.section.connect("destroy", self._destroy)
        self.section.show_all()
        self.set_destination(summary)

    def set_destination(self, summary: str, staged: bool = False, error: str = "") -> None:
        """Display caller-supplied plain text, including full paths and errors."""
        if self._destroyed:
            return
        self._summary.set_text(summary)
        self._summary.set_tooltip_text(summary)
        self._row.help.set_text(
            _("This destination will be created when you add the host.") if staged
            else _("The host will be added here."))
        self._row.help.set_visible(True)
        self.set_error(error)

    def set_error(self, error: str = "") -> None:
        """Show or clear inline feedback without altering the host draft."""
        if not self._destroyed:
            self._row.set_error(error or None)
            self._row.error.set_tooltip_text(error or None)

    def _change(self, _button: Gtk.Button) -> None:
        if not self._destroyed and self._on_change is not None:
            self._on_change()

    def _destroy(self, _widget: Gtk.Widget) -> None:
        self._destroyed = True
        self._on_change = None


def install_destination(
    dialog: HostDialog, *, summary: str, on_change: Callable[[], None],
) -> DestinationHandle:
    """Prepend one retained card using the public Organization page surface."""
    page = dialog.layout.page("tags")
    handle = DestinationHandle(summary=summary, on_change=on_change)
    page.append(handle.section)
    page.body.reorder_child(handle.section, 0)
    return handle
