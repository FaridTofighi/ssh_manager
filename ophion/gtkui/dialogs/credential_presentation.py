"""Credentials-only native composition over the unchanged list manager contract."""

from __future__ import annotations

from typing import TYPE_CHECKING

from gi.repository import Gtk

from ..constants import Icons
from ..i18n import _, ngettext
from ..management_metadata import credential_rows, provider_fields
from ..widgets.empty_state import EmptyState
from ..widgets.forms import wrapped_label
from ..widgets.icon_button import set_accessible_name
from ..widgets.management import ActionBar, DetailsInspector, configure_dialog, configure_plain_tooltip, configure_table
from ..widgets.settings_forms import SettingsSection


if TYPE_CHECKING:
    from .credentials import CredentialManagerDialog


class CredentialPresentation:
    def __init__(self, dialog: CredentialManagerDialog) -> None:
        self.dialog = dialog
        configure_dialog(dialog, _("Credentials"),
                         _("Reusable accounts for your hosts. Search names and usernames without reading passwords."),
                         Icons.CREDENTIALS)
        self.search = Gtk.SearchEntry()
        self.search.set_activates_default(False)
        self.search.set_placeholder_text(_("Search credential names or usernames…"))
        set_accessible_name(self.search, _("Search credentials"))
        search_section = SettingsSection(_("Saved credentials"))
        search_section.add_widget(self.search)
        dialog.add_button_widget.get_style_context().add_class("suggested-action")
        search_section.add_widget(ActionBar(dialog.add_button_widget))
        body = dialog.get_content_area()
        body.pack_start(search_section, False, False, 0)
        body.reorder_child(search_section, 1)
        configure_table(dialog.view)
        configure_plain_tooltip(dialog.view, 1)
        self.count = wrapped_label(css_class="settings-status")
        search_section.add_widget(self.count)
        self.no_results = EmptyState(Icons.CREDENTIALS, _("No matching credentials"),
                                     _("Try another name or username, or clear the search."),
                                     action_label=_("_Clear search"),
                                     on_action=lambda: self.search.set_text(""), compact=True)
        dialog.list_stack.add_named(self.no_results, "no-results")
        self.no_results.show_all()
        self.details = DetailsInspector(_("Selected credential"))
        self.details.add_widget(ActionBar(dialog.edit_button, dialog.delete_button))
        self.provider = DetailsInspector(_("Password storage"))
        self.provider.set_fields(provider_fields(dialog._store._secure_store))
        self.provider.add_widget(wrapped_label(
            _("Passwords stay hidden here. A provider error is reported by the operation that uses it."),
            css_class="settings-status"))
        self.provider.add_widget(ActionBar(dialog.import_button, dialog.export_button))
        # Existing callers append SSH Keys to this public toolbar after construction.
        body.remove(dialog.toolbar)
        self.provider.add_widget(dialog.toolbar)
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        side.pack_start(self.details, False, False, 0)
        side.pack_start(self.provider, False, False, 0)
        side_scroll = Gtk.ScrolledWindow()
        side_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        side_scroll.add(side)
        body.remove(dialog.list_stack)
        panes = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        panes.pack1(dialog.list_stack, True, False)
        panes.pack2(side_scroll, False, False)
        panes.set_position(400)
        dialog.add_body(panes, expand=True)
        body.reorder_child(panes, 2)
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
        self.dialog.export_button.set_sensitive(bool(credentials))
        self.provider.set_fields(provider_fields(self.dialog._store._secure_store))
        return rows

    def refreshed(self) -> None:
        if not len(self.dialog.store) and self.search.get_text().strip():
            self.dialog.list_stack.set_visible_child_name("no-results")
        self.sync_selection()

    def sync_selection(self) -> None:
        selected = self.dialog.selected_id()
        credential = self.dialog._store.get(selected) if selected else None
        if credential is None:
            self.details.clear(_("Select a credential to edit or delete it."))
        else:
            self.details.set_fields(((_("Name"), credential.name), (_("Username"), credential.username)))
