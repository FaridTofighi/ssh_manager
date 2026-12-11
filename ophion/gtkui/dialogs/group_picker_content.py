"""Settings composition and reversible New folder draft for the destination picker."""

from __future__ import annotations

from typing import Callable, Optional

from gi.repository import Gtk

from ..constants import Icons
from ..destinations import Destination, DestinationError, DestinationSnapshot, select_destination, stage_child
from ..i18n import _
from ..theme.tokens import Size, Space
from ..widgets.forms import wrapped_label
from ..widgets.icon_button import set_accessible_name
from ..widgets.icons import make_icon
from ..widgets.settings_forms import SettingsSection
from .group_picker_tree import DestinationTree
from .settings_page_details import action_row, add_action


class GroupPickerContent(Gtk.Box):
    """Selection and staging stay in memory until the caller applies the operation."""

    def __init__(self, snapshot: DestinationSnapshot, *, allow_new: bool,
                 changed: Callable[[], None], color_for: Optional[Callable[[str, str], str]]) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=Space.S)
        self.snapshot = snapshot
        self.allow_new = allow_new
        self.changed = changed
        self.editing = False
        self._anchor: Optional[str] = None
        self.tree = DestinationTree(snapshot, changed=self._selection_changed, color_for=color_for)
        self.pack_start(self.tree, True, True, 0)
        self.new_button = Gtk.Button.new_with_mnemonic(_("_New folder…"))
        self.new_button.set_image(make_icon(Icons.NEW, Size.ICON))
        self.new_button.set_always_show_image(True)
        self.new_button.set_halign(Gtk.Align.START)
        self.new_button.set_no_show_all(True)
        self.new_button.set_tooltip_text(_("Stage a new folder under the selected location; nothing is created yet."))
        self.new_button.connect("clicked", self._begin_new)
        self.tree.toolbar.pack_end(self.new_button, False, False, 0)
        self.new_section = SettingsSection(_("New folder"), _("Created only when the operation is completed."))
        self.new_section.set_no_show_all(True)
        self.anchor_label = wrapped_label(css_class="settings-status")
        self.new_section.add_widget(self.anchor_label)
        self.new_entry = Gtk.Entry()
        self.new_entry.set_activates_default(False)
        folder_backend = snapshot.source.store is None
        self.new_entry.set_placeholder_text(_("Folder name"))
        self.new_row = self.new_section.add(
            _("_Name"), self.new_entry,
            help_text=(_("Hosts are stored in a configuration file. The .conf extension is added when needed.")
                       if folder_backend else _("Use / to stage nested folders.")))
        actions = action_row()
        use = Gtk.Button.new_with_mnemonic(_("_Use new folder"))
        use.connect("clicked", self._stage)
        cancel = Gtk.Button.new_with_mnemonic(_("_Cancel new folder"))
        cancel.connect("clicked", self._cancel_new)
        add_action(actions, use)
        add_action(actions, cancel)
        self.new_section.add_widget(actions)
        self.pack_start(self.new_section, False, False, 0)
        self.new_entry.connect("activate", self._stage)
        self.new_entry.connect("changed", lambda _entry: self.new_row.set_error(None))
        # A single explicit show initializes descendants; no-show-all keeps the
        # retained draft hidden during later parent show_all calls.
        self.new_section.show_all()
        for child in self.new_section.get_children():
            child.show_all()
        self.new_section.hide()
        self.summary = wrapped_label(_("No destination selected."), css_class="settings-status")
        set_accessible_name(self.summary, _("Selected destination"))
        self.summary.set_selectable(True)
        self.error = wrapped_label(css_class="form-error")
        self.error.set_no_show_all(True)
        set_accessible_name(self.error, _("Destination validation"))
        self.connect("style-updated", lambda _widget: self.set_spacing(Space.S))

    @property
    def destination(self) -> Optional[Destination]:
        if self.editing:
            return None
        if self.tree.preview is not None and self.tree.selected_id == self.tree.preview_id:
            return self.tree.preview
        node = self.tree.node
        if node is None or not node.selectable:
            return None
        return select_destination(self.snapshot, node.id)

    def sync(self) -> None:
        node = self.tree.node
        self.new_button.set_visible(self.allow_new and not self.editing)
        self.new_button.set_sensitive(bool(node and node.can_create))
        self.new_button.set_tooltip_text(
            _("Stage a new folder under the selected location; nothing is created yet.")
            if node and node.can_create else _("Select a writable folder first. Configuration files cannot contain folders."))
        destination = self.destination
        if self.editing:
            text = _("Finish or cancel the new folder draft to continue.")
        elif destination is not None:
            text = (_("New folder: {path}") if destination.create_child else _("Selected: {path}")).format(
                path=destination.path)
            if destination.create_child:
                text += "\n" + _("The folder has not been created yet.")
        elif node is not None:
            text = _(node.reason) or _("Choose a folder that can contain hosts, or stage a new folder here.")
        else:
            text = _("No destination selected.")
        self.summary.set_text(text)
        self.summary.set_tooltip_text(text)
        self.changed()

    def set_error(self, message: str) -> None:
        self.error.set_text(message)
        self.error.set_visible(bool(message))

    def _selection_changed(self) -> None:
        self.set_error("")
        self.sync()

    def _begin_new(self, *_args) -> None:
        node = self.tree.node
        if node is None or not node.can_create or not self.allow_new:
            return
        self._anchor = node.id
        self.editing = True
        self.set_error("")
        self.new_entry.set_text("")
        self.new_row.set_error(None)
        self.anchor_label.set_text(_("Inside: {path}").format(
            path="/".join(part for part in (node.parent, node.child) if part)))
        self.tree.set_sensitive(False)
        self.new_section.show()
        self.sync()
        self.new_entry.grab_focus()

    def _stage(self, *_args) -> None:
        if not self.editing or self._anchor is None:
            return
        try:
            proposed = stage_child(self.snapshot, self._anchor, self.new_entry.get_text())
        except DestinationError as exc:
            self.new_row.set_error(_(str(exc)))
            self.new_entry.grab_focus()
            return
        self.tree.show_preview(proposed)
        self._finish_new()

    def _cancel_new(self, *_args) -> None:
        self._finish_new()

    def cancel_draft(self) -> bool:
        if not self.editing:
            return False
        self._finish_new()
        return True

    def _finish_new(self) -> None:
        self.editing = False
        self._anchor = None
        self.new_section.hide()
        self.tree.set_sensitive(True)
        self.sync()
        self.tree.view.grab_focus()


def picker_header(title: str) -> Gtk.Box:
    header = Gtk.Box(spacing=Space.S)
    header.get_style_context().add_class("settings-header")
    header.pack_start(make_icon(Icons.FOLDER, Size.ICON), False, False, 0)
    words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=Space.XS)
    words.pack_start(wrapped_label(title, css_class="settings-heading"), False, False, 0)
    words.pack_start(wrapped_label(
        _("Choose a destination in your inventory. Search keeps matching folders in their hierarchy."),
        css_class="settings-status"), False, False, 0)
    header.pack_start(words, True, True, 0)
    return header
