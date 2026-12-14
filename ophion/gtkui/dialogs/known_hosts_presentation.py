"""Native Known Hosts hierarchy and explicit public-key selection details."""

from __future__ import annotations

from typing import TYPE_CHECKING, Sequence

from gi.repository import Gtk, Pango

from ..constants import Icons
from ..i18n import _, ngettext
from ..management_metadata import known_host_fields
from ..widgets.empty_state import EmptyState
from ..widgets.icon_button import set_accessible_name
from ..widgets.management import ActionBar, DetailsInspector, configure_dialog, configure_plain_tooltip, configure_table
from ..widgets.settings_forms import SettingsSection


if TYPE_CHECKING:
    from .known_hosts import KnownHostsDialog


class KnownHostsPresentation:
    def __init__(self, dialog: KnownHostsDialog, views: Sequence[tuple[str, str]],
                 columns: Sequence[tuple[str, int, bool, bool]], sensitive_column: int, tooltip_column: int) -> None:
        self.dialog = dialog
        dialog.use_owned_scrolling()
        configure_dialog(dialog, _("Known Hosts"),
                         _("Inspect stored SSH host keys. Verification compares keys; it does not change trust."),
                         Icons.KEY)
        filters = SettingsSection(_("Find host keys"))
        group = None
        dialog.view_buttons = {}
        switcher = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        short_labels = (_("All"), _("Missing key"), _("Multiple keys"), _("Unmatched hashes"))
        for (view, label), short_label in zip(views, short_labels):
            button = Gtk.RadioButton.new_with_label_from_widget(group, short_label)
            button.set_mode(False)
            text = button.get_child()
            text.set_line_wrap(False)
            button.set_tooltip_text(label)
            set_accessible_name(button, label)
            button.connect("toggled", dialog._on_view_toggled, view)
            switcher.pack_start(button, False, False, 0)
            dialog.view_buttons[view] = button
            group = group or button
        filter_scroll = Gtk.ScrolledWindow()
        filter_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        filter_scroll.add(switcher)
        filters.add_widget(filter_scroll)
        dialog.search = Gtk.SearchEntry()
        dialog.search.set_activates_default(False)
        dialog.search.set_placeholder_text(_("Search host, address, key type, fingerprint or comment…"))
        set_accessible_name(dialog.search, _("Filter known hosts"))
        dialog.search.connect("search-changed", lambda *_a: dialog._refilter())
        filters.add_widget(dialog.search)
        dialog.add_body(filters)
        dialog.store = Gtk.ListStore(str, str, str, str, int, str, str, bool, int, str, str)
        dialog.filtered = dialog.store.filter_new()
        dialog.filtered.set_visible_func(dialog._visible)
        dialog.tree = Gtk.TreeView(model=dialog.filtered)
        dialog.tree.get_selection().set_mode(Gtk.SelectionMode.MULTIPLE)
        configure_plain_tooltip(dialog.tree, tooltip_column)
        set_accessible_name(dialog.tree, _("Known hosts entries"))
        for title, column, mono, expand in columns:
            cell = Gtk.CellRendererText()
            cell.set_property("ellipsize", Pango.EllipsizeMode.END)
            if mono:
                cell.set_property("family", "monospace")
                cell.set_property("width-chars", 18)
            col = Gtk.TreeViewColumn(title, cell, text=column, sensitive=sensitive_column)
            col.set_resizable(True)
            col.set_expand(expand)
            col.set_sort_column_id(column)
            dialog.tree.append_column(col)
        configure_table(dialog.tree)
        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroller.add(dialog.tree)
        self.list_stack = Gtk.Stack()
        self.list_stack.add_named(scroller, "list")
        self.empty = EmptyState(Icons.KEY, _("No matching host keys"),
                               _("Change the view or clear the search to see other entries."),
                               action_label=_("_Clear search"),
                               on_action=lambda: dialog.search.set_text(""), compact=True)
        self.list_stack.add_named(self.empty, "empty")
        self.list_stack.show_all()
        dialog.add_body(self.list_stack, expand=True)
        self.details = DetailsInspector(_("Selected host key"))
        detail_scroll = Gtk.ScrolledWindow()
        detail_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        detail_scroll.set_min_content_height(90)
        detail_scroll.set_max_content_height(180)
        detail_scroll.set_propagate_natural_height(True)
        detail_scroll.add(self.details)
        dialog.add_body(detail_scroll)
        self._actions()
        dialog.status = Gtk.Label()
        dialog.status.set_xalign(0.0)
        dialog.status.set_line_wrap(True)
        dialog.status.set_selectable(True)
        dialog.status.get_style_context().add_class("settings-status")
        dialog.add_body(dialog.status)
        close = dialog.add_primary(_("_Close"), Gtk.ResponseType.CLOSE)
        close.get_style_context().remove_class("suggested-action")
        dialog.tree.get_selection().connect("changed", lambda *_a: dialog._sync_buttons())
        dialog.tree.get_selection().connect("changed", lambda *_a: self.sync_selection())
        dialog._sync_buttons()
        self.sync_selection()
        dialog.set_initial_focus(dialog.search)

    def _actions(self) -> None:
        dialog = self.dialog
        selection = ActionBar()
        files = ActionBar()

        def button(label, callback, tooltip="", *, bar=selection):
            widget = Gtk.Button.new_with_mnemonic(label)
            if tooltip:
                widget.set_tooltip_text(tooltip)
            widget.connect("clicked", lambda *_a: callback())
            bar.append(widget)
            return widget

        dialog.copy_button = button(_("_Copy Fingerprint"), dialog.copy_fingerprints)
        dialog.verify_button = button(_("_Verify Host Key Now…"), dialog.verify_selected,
                                      _("Connect without logging in and compare the server's key with the stored one"))
        self.export_button = button(_("E_xport Selected…"), dialog.export_selected)
        dialog.delete_button = button(_("_Delete Selected…"), dialog.delete_selected)
        dialog.delete_button.get_style_context().add_class("destructive-action")
        dialog.forget_button = button(_("_Forget Key for This Host…"), dialog.forget_host)
        dialog.forget_button.set_no_show_all(not dialog.host_key)
        dialog.forget_button.get_style_context().add_class("destructive-action")
        if not dialog.host_key:
            dialog.forget_button.hide()
            dialog.forget_button.get_parent().set_no_show_all(True)
            dialog.forget_button.get_parent().hide()
        button(_("_Import…"), dialog.import_file, _("Add the entries of another known_hosts file"), bar=files)
        button(_("_Backup Folder"), dialog.show_backup_folder, bar=files)
        actions = SettingsSection(_("Host key actions"))
        actions.add_widget(selection)
        actions.add_widget(files)
        dialog.add_body(actions)

    def refiltered(self) -> None:
        self.list_stack.set_visible_child_name("empty" if not self.dialog.loading and not len(self.dialog.filtered)
                                               else "list")
        self.sync_selection()

    def sync_selection(self) -> None:
        rows = self.dialog.selected_rows()
        self.export_button.set_sensitive(bool(self.dialog.selected_entries()))
        if len(rows) == 1:
            self.details.set_fields(known_host_fields(tuple(rows[0])))
        elif rows:
            self.details.clear(ngettext("{n} row selected", "{n} rows selected", len(rows)).format(n=len(rows)))
        else:
            self.details.clear(_("Select a row to inspect its full address and fingerprints."))
