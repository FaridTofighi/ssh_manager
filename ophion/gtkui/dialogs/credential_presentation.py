"""Credentials-only native composition over the unchanged list manager contract."""

from __future__ import annotations

from typing import TYPE_CHECKING

from gi.repository import Gtk, Pango

from ..constants import Icons
from ..i18n import _, ngettext
from ..management_metadata import credential_rows, provider_fields
from ..widgets.empty_state import EmptyState
from ..theme.tokens import Space
from ..widgets.forms import wrapped_label as wrapped_label
from ..widgets.icon_button import set_accessible_name
from ..widgets.management import (ActionBar, DetailsInspector as DetailsInspector,
                                  configure_dialog as configure_dialog, configure_compact_dialog,
                                  configure_plain_tooltip, configure_table)
from ..widgets.settings_forms import SettingsSection as SettingsSection


if TYPE_CHECKING:
    from .credentials import CredentialManagerDialog


class CredentialPresentation:
    def __init__(self, dialog: CredentialManagerDialog) -> None:
        self.dialog = dialog
        dialog.use_owned_scrolling()
        configure_compact_dialog(dialog, _("Manage reusable authentication credentials."))
        body = dialog.get_content_area()
        self.selection = Gtk.Label(xalign=0)
        self.selection.set_ellipsize(Pango.EllipsizeMode.END)
        self.selection.set_width_chars(1)
        self.selection.set_selectable(True)
        selection_bar = Gtk.Box(spacing=Space.S)
        selection_bar.pack_start(self.selection, True, True, 0)
        selection_actions = ActionBar(dialog.edit_button, dialog.delete_button)
        selection_actions.set_hexpand(False)
        selection_bar.pack_end(selection_actions, False, False, 0)
        dialog.add_button_widget.get_style_context().add_class("suggested-action")
        management = ActionBar(dialog.add_button_widget, dialog.import_button, dialog.export_button)
        # Preserve the public extension slot: AppDialogs appends SSH Keys here.
        management.append(dialog.toolbar)
        body.pack_start(management, False, False, 0)
        body.reorder_child(management, 1)
        self.search = Gtk.SearchEntry()
        self.search.set_activates_default(False)
        self.search.set_placeholder_text(_("Search by name or username..."))
        self.search.set_width_chars(1)
        self.search.set_hexpand(True)
        set_accessible_name(self.search, _("Search credentials"))
        body.pack_start(self.search, False, False, 0)
        body.reorder_child(self.search, 3)
        self.count = Gtk.Label(xalign=0)
        self.count.set_ellipsize(Pango.EllipsizeMode.END)
        self.count.set_width_chars(1)
        self.count.get_style_context().add_class("settings-status")
        body.pack_start(self.count, False, False, 0)
        body.reorder_child(self.count, 2)
        configure_table(dialog.view)
        configure_plain_tooltip(dialog.view, 1)
        for column in dialog.view.get_columns():
            for cell in column.get_cells():
                cell.set_property("ellipsize", Pango.EllipsizeMode.END)
                cell.set_property("width-chars", 1)
                cell.set_property("max-width-chars", 36)
        dialog.list_stack.set_hhomogeneous(False)
        dialog.list_stack.set_vhomogeneous(False)
        dialog.list_stack.set_hexpand(True)
        dialog.list_stack.set_vexpand(True)
        body.reorder_child(dialog.list_stack, 4)
        self.no_results = EmptyState(Icons.CREDENTIALS, _("No matching credentials"),
                                     _("Try another name or username, or clear the search."),
                                     action_label=_("_Clear search"),
                                     on_action=lambda: self.search.set_text(""), compact=True)
        dialog.list_stack.add_named(self.no_results, "no-results")
        self.no_results.show_all()
        body.pack_start(selection_bar, False, False, 0)
        body.reorder_child(selection_bar, 5)
        self.provider = Gtk.Label(xalign=0)
        self.provider.set_ellipsize(Pango.EllipsizeMode.END)
        self.provider.set_width_chars(1)
        self.provider.set_selectable(True)
        self.provider.get_style_context().add_class("settings-status")
        set_accessible_name(self.provider, _("Credential storage information"))
        body.pack_start(self.provider, False, False, 0)
        body.reorder_child(self.provider, 6)
        dialog.set_hint("")
        dialog.view.get_selection().connect("changed", lambda *_: self.sync_selection())
        self.search.connect("search-changed", lambda *_: dialog.refresh())
        dialog.set_initial_focus(self.search)
        self.sync_selection()

    def rows(self) -> list[tuple[str, str, str]]:
        credentials = self.dialog._store.list()
        rows = credential_rows(credentials, self.search.get_text())
        self.count.set_text(ngettext("{shown} of {total} credential", "{shown} of {total} credentials",
                                    len(credentials)).format(shown=len(rows), total=len(credentials)))
        self.count.set_tooltip_text(self.count.get_text())
        self.dialog.export_button.set_sensitive(bool(credentials))
        fields = provider_fields(self.dialog._store._secure_store)
        text = " · ".join(value for _name, value in fields)
        self.provider.set_text(text)
        self.provider.set_tooltip_text("\n".join(f"{name}: {value}" for name, value in fields))
        return rows

    def refreshed(self) -> None:
        if not len(self.dialog.store) and self.search.get_text().strip():
            self.dialog.list_stack.set_visible_child_name("no-results")
        self.sync_selection()

    def sync_selection(self) -> None:
        selected = self.dialog.selected_id()
        credential = self.dialog._store.get(selected) if selected else None
        modifiable = credential is not None and self.dialog.can_modify()
        self.dialog.edit_button.set_sensitive(modifiable)
        self.dialog.delete_button.set_sensitive(modifiable)
        self.selection.set_text(credential.name if credential else _("No credential selected"))
        self.selection.set_tooltip_text(
            _("Name: {name}\nUsername: {user}").format(name=credential.name, user=credential.username)
            if credential else _("Select a credential to edit or delete it."))
