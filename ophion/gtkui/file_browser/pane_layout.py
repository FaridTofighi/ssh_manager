"""Native file-pane composition; all filesystem actions remain on FilePane."""
from __future__ import annotations

from types import ModuleType
from typing import TYPE_CHECKING

from ..theme import density
from ..theme.loader import current_palette, get_theme_manager
from ..theme.tokens import Size, Space
from ..widgets.icons import make_icon

if TYPE_CHECKING:
    from .pane import FilePane


class PanePresentation:
    def __init__(self, pane: FilePane, namespace: ModuleType) -> None:
        self.pane = pane
        self.g = namespace
        self._transfer_available = False
        self._bands = []
        self._buttons = []

    def build(self) -> None:
        self._identity()
        self._navigation()
        self._location()
        self._table()
        self._states()
        self._footer()
        self.apply_density()
        density.add_listener(self._density_changed)
        self._theme = get_theme_manager()
        self._theme.add_listener(self._theme_changed)

    def _identity(self) -> None:
        pane, g = self.pane, self.g
        row = g.Gtk.Box(orientation=g.Gtk.Orientation.HORIZONTAL, spacing=Space.S)
        row.get_style_context().add_class("file-pane-identity")
        pane.identity_icon = make_icon(g.Icons.DESKTOP if pane.side == "local" else g.Icons.SERVER, Size.ICON)
        pane.identity_icon.set_valign(g.Gtk.Align.CENTER)
        row.pack_start(pane.identity_icon, False, False, 0)
        labels = g.Gtk.Box(orientation=g.Gtk.Orientation.VERTICAL, spacing=Space.XS)
        labels.set_hexpand(True)
        pane.side_label = g.Gtk.Label(xalign=0)
        pane.identity_detail = g.Gtk.Label(xalign=0)
        for label, css in ((pane.side_label, "file-pane-title"), (pane.identity_detail, "file-pane-subtitle")):
            label.get_style_context().add_class(css)
            label.set_ellipsize(g.Pango.EllipsizeMode.END)
            label.set_width_chars(1)
            labels.pack_start(label, False, False, 0)
        pane.identity_detail.set_no_show_all(True)
        row.pack_start(labels, True, True, 0)
        pane.transfer_button = g.Gtk.Button.new_with_mnemonic(g._("_Upload") if pane.side == "local" else g._("_Download"))
        pane.transfer_button.get_style_context().add_class("suggested-action")
        pane.transfer_button.connect("clicked", self._transfer)
        pane.transfer_button.set_valign(g.Gtk.Align.CENTER)
        pane.transfer_button.set_tooltip_text(g._("Transfer selected files to the other pane"))
        pane.transfer_button.set_sensitive(False)
        row.pack_end(pane.transfer_button, False, False, 0)
        pane.pack_start(row, False, False, 0)
        self._bands.append(row)
        self.set_identity(g._("Local") if pane.side == "local" else g._("Remote"),
                          g._("This computer") if pane.side == "local" else "")

    def _navigation(self) -> None:
        pane, g = self.pane, self.g
        navigation = g.Gtk.Box(orientation=g.Gtk.Orientation.HORIZONTAL, spacing=Space.XS)
        navigation.get_style_context().add_class("file-pane-navigation")
        management = g.Gtk.Box(orientation=g.Gtk.Orientation.HORIZONTAL, spacing=Space.XS)
        management.get_style_context().add_class("file-pane-management")
        for name, icon, text, callback, row in (
            ("back_button", g.Icons.CHEVRON_LEFT, g._("Back (Alt+Left)"), pane.go_back, navigation),
            ("forward_button", g.Icons.CHEVRON_RIGHT, g._("Forward (Alt+Right)"), pane.go_forward, navigation),
            ("up_button", "go-up-symbolic", g._("Up one folder (Backspace)"), pane.go_up, navigation),
            ("home_button", "go-home-symbolic", g._("Home folder"), pane.go_home, navigation),
            ("refresh_button", g.Icons.RECONNECT, g._("Refresh (F5)"), pane.refresh, navigation),
            ("new_folder_button", g.Icons.NEW, g._("New folder (F7)"), pane.new_folder, management),
            ("rename_button", g.Icons.EDIT, g._("Rename (F2)"), pane.start_rename, management),
            ("delete_button", g.Icons.DELETE, g._("Delete (Delete)"), pane.delete_selected, management),
        ):
            button = g.IconButton(icon, text, callback)
            setattr(pane, name, button)
            row.pack_start(button, False, False, 0)
            self._buttons.append(button)
        pane.hidden_toggle = g.IconToggleButton(g.Icons.EYE, g._("Show hidden files"), pane.set_show_hidden)
        pane.hidden_toggle.set_active(pane.show_hidden)
        management.pack_end(pane.hidden_toggle, False, False, 0)
        self._buttons.append(pane.hidden_toggle)
        pane.pack_start(navigation, False, False, 0)
        self._bands.extend((navigation, management))
        self._management = management

    def set_identity(self, title: str, subtitle: str = "") -> None:
        for label, value in ((self.pane.side_label, title), (self.pane.identity_detail, subtitle)):
            label.set_text(value)
            label.set_tooltip_text(value or None)
        self.pane.identity_detail.set_visible(bool(subtitle))

    def set_transfer_available(self, available: bool) -> None:
        self._transfer_available = bool(available)
        self.sync_transfer()

    def sync_transfer(self) -> None:
        pane = self.pane
        pane.transfer_button.set_sensitive(bool(self._transfer_available and pane.connected
                                               and not pane.destroyed and pane.selected_entries()))

    def _transfer(self, _button) -> None:
        pane = self.pane
        entries = pane.selected_entries()
        if self._transfer_available and pane.connected and not pane.destroyed and entries:
            pane.on_transfer(entries)

    def _density_changed(self, _tokens) -> None:
        if not self.pane.destroyed:
            self.apply_density()

    def _theme_changed(self, _dark: bool) -> None:
        if not self.pane.destroyed:
            self.pane.view.queue_draw()

    def apply_density(self) -> None:
        pane = self.pane
        pane.identity_icon.set_pixel_size(Size.ICON)
        for band in self._bands:
            band.set_spacing(Space.S)
            band.set_margin_start(Space.S)
            band.set_margin_end(Space.S)
            band.set_margin_top(Space.S)
        for button in self._buttons:
            button.set_size_request(Size.TOOLBAR_BUTTON, Size.TOOLBAR_BUTTON)
            button.get_image().set_pixel_size(Size.ICON)
        for column in pane.columns.values():
            column.set_spacing(Space.S)
            for cell in column.get_cells():
                cell.set_padding(Space.S, max(Space.XS, (Size.TREE_ROW - Size.ICON) // 2))
        pane.filter_entry.set_margin_start(Space.S)
        pane.filter_entry.set_margin_end(Space.S)
        pane.filter_entry.set_margin_top(Space.S)
        pane.filter_entry.set_margin_bottom(Space.S)
        pane.footer.set_margin_start(Space.S)
        pane.footer.set_margin_end(Space.S)
        pane.footer.set_margin_top(Space.S)
        pane.footer.set_margin_bottom(Space.S)
        for state in (pane.empty_state, pane.error_state, pane.waiting_state, pane.no_results_state):
            state.apply_density()
        pane.view.queue_resize()

    def destroy(self) -> None:
        density.remove_listener(self._density_changed)
        self._theme.remove_listener(self._theme_changed)

    def _metadata(self, _column, renderer, model, tree_iter, _data=None) -> None:
        selected = self.pane.view.get_selection().iter_is_selected(tree_iter)
        renderer.set_property("foreground-set", not selected)
        if not selected:
            renderer.set_property("foreground", current_palette().text_secondary)

    def _location(self) -> None:
        pane, g = self.pane, self.g
        # path bar: breadcrumbs, or an entry (Ctrl+L)
        pane.path_stack = g.Gtk.Stack()
        pane.path_stack.set_hhomogeneous(False)
        pane.crumb_box = g.Gtk.Box(orientation=g.Gtk.Orientation.HORIZONTAL, spacing=0)
        pane.crumb_box.get_style_context().add_class("path-bar")
        g.set_accessible_name(pane.crumb_box, g._("Location"))
        crumb_scroller = g.Gtk.ScrolledWindow()
        crumb_scroller.set_policy(g.Gtk.PolicyType.AUTOMATIC, g.Gtk.PolicyType.NEVER)
        crumb_scroller.set_propagate_natural_width(False)
        crumb_scroller.set_min_content_width(0)
        crumb_scroller.add(pane.crumb_box)
        pane.crumb_box.set_focus_hadjustment(crumb_scroller.get_hadjustment())
        edit_button = g.IconButton(g.Icons.EDIT, g._("Type a location (Ctrl+L)"), pane.start_path_entry)
        self._buttons.append(edit_button)
        crumbs_row = g.Gtk.Box(orientation=g.Gtk.Orientation.HORIZONTAL, spacing=0)
        crumbs_row.pack_start(crumb_scroller, True, True, 0)
        crumbs_row.pack_start(edit_button, False, False, 0)
        pane.path_entry = g.Gtk.Entry()
        pane.path_entry.set_width_chars(1)
        g.set_accessible_name(pane.path_entry, g._("Location"))
        pane.path_entry.connect("activate", lambda *_: pane._path_entry_done())
        pane.path_entry.connect("key-press-event", pane._on_path_key)
        pane._completion_store = g.Gtk.ListStore(str)
        completion = g.Gtk.EntryCompletion()
        completion.set_model(pane._completion_store)
        completion.set_text_column(0)
        completion.set_inline_completion(True)
        pane.path_entry.set_completion(completion)
        pane.path_stack.add_named(crumbs_row, "crumbs")
        pane.path_stack.add_named(pane.path_entry, "entry")
        pane.path_error = g.Gtk.Label()
        pane.path_error.set_xalign(0.0)
        pane.path_error.set_line_wrap(True)
        pane.path_error.set_line_wrap_mode(g.Pango.WrapMode.WORD_CHAR)
        pane.path_error.set_max_width_chars(1)
        pane.path_error.get_style_context().add_class("form-error")
        pane.path_error.set_no_show_all(True)
        path_box = g.Gtk.Box(orientation=g.Gtk.Orientation.VERTICAL, spacing=0)
        path_box.get_style_context().add_class("file-pane-location")
        path_box.pack_start(pane.path_stack, False, False, 0)
        path_box.pack_start(pane.path_error, False, False, 0)
        path_box.set_margin_start(Space.S)
        path_box.set_margin_end(Space.S)
        pane.pack_start(path_box, False, False, 0)
        self._bands.append(path_box)
        pane.pack_start(self._management, False, False, 0)

        pane.filter_entry = g.Gtk.SearchEntry()
        pane.filter_entry.set_width_chars(1)
        pane.filter_entry.set_placeholder_text(g._("Filter local files (Ctrl+F)") if pane.side == "local"
                                               else g._("Filter remote files (Ctrl+F)"))
        g.set_accessible_name(pane.filter_entry, g._("Filter files"))
        pane.filter_entry.connect("search-changed", lambda *_: pane.render())
        pane.filter_entry.set_margin_start(Space.S)
        pane.filter_entry.set_margin_end(Space.S)
        pane.filter_entry.set_margin_top(Space.XS)
        pane.pack_start(pane.filter_entry, False, False, 0)

    def _table(self) -> None:
        pane, g = self.pane, self.g
        local = pane.side == "local"
        # the list
        pane.store = g.Gtk.ListStore(g.Gio.Icon, str, str, str, str, str, g.GObject.TYPE_PYOBJECT, str)
        pane.view = g.Gtk.TreeView(model=pane.store)
        pane.view.get_style_context().add_class("file-list")
        g.set_accessible_name(pane.view, g._("Files on this computer") if local else g._("Files on the server"))
        pane.view.get_selection().set_mode(g.Gtk.SelectionMode.MULTIPLE)
        pane.view.set_rubber_banding(True)
        pane.view.set_enable_search(True)
        pane.view.set_search_column(g.COL_NAME)
        pane.view.set_tooltip_column(g.COL_TOOLTIP)
        pane.view.connect("row-activated", pane._on_row_activated)
        pane.view.connect("key-press-event", pane._on_key)
        pane.view.connect("button-press-event", pane._on_button)
        pane.view.get_selection().connect("changed", lambda *_: pane._update_footer())
        pane.columns = {}
        pane._add_name_column()
        for column_id, title, index, xalign in (("size", g._("Size"), g.COL_SIZE, 1.0),
                                                ("mtime", g._("Modified"), g.COL_MTIME, 0.0),
                                                ("perms", g._("Permissions"), g.COL_PERMS, 0.0),
                                                ("owner", g._("Owner"), g.COL_OWNER, 0.0)):
            renderer = g.Gtk.CellRendererText()
            renderer.set_property("xalign", xalign)
            column = g.Gtk.TreeViewColumn(title, renderer, text=index)
            column.set_resizable(True)
            column.set_clickable(True)
            column.set_cell_data_func(renderer, self._metadata)
            column.connect("clicked", lambda _c, cid=column_id: pane.sort_by(cid))
            pane.view.append_column(column)
            pane.columns[column_id] = column
        pane.columns["owner"].set_visible(pane._owner_columns)
        scroller = g.Gtk.ScrolledWindow()
        scroller.set_policy(g.Gtk.PolicyType.AUTOMATIC, g.Gtk.PolicyType.AUTOMATIC)
        scroller.set_propagate_natural_width(False)
        scroller.set_min_content_width(0)
        scroller.set_vexpand(True)
        scroller.add(pane.view)
        self._list_scroller = scroller

    def _states(self) -> None:
        pane, g = self.pane, self.g
        pane.state_stack = g.Gtk.Stack()
        pane.state_stack.set_hhomogeneous(False)
        pane.state_stack.set_vhomogeneous(False)
        pane.empty_state = g.EmptyState(g.Icons.FOLDER, g._("No visible files"),
                                       g._("This folder is empty or contains only hidden files."), compact=True)
        pane.error_state = g.EmptyState(g.Icons.WARNING, g._("Cannot open this folder"), "", action_label=g._("_Retry"),
                                      on_action=pane.refresh, compact=True)
        pane.waiting_state = g.EmptyState(g.Icons.TRANSFER, g._("Not connected"), compact=True)
        pane.no_results_state = g.EmptyState(g.Icons.SEARCH, g._("No matching files"),
                                            g._("Try another name or clear the filter."),
                                            action_label=g._("_Clear filter"),
                                            on_action=lambda: pane.filter_entry.set_text(""), compact=True)
        pane.spinner = g.Gtk.Spinner()
        loading = g.Gtk.Box(orientation=g.Gtk.Orientation.VERTICAL, spacing=Space.S)
        loading.set_valign(g.Gtk.Align.CENTER)
        loading.pack_start(pane.spinner, False, False, 0)
        loading_label = g.Gtk.Label(label=g._("Loading…"))
        loading.pack_start(loading_label, False, False, 0)
        pane.state_stack.add_named(self._list_scroller, "list")
        pane.state_stack.add_named(pane.empty_state, "empty")
        pane.state_stack.add_named(pane.error_state, "error")
        pane.state_stack.add_named(pane.waiting_state, "waiting")
        pane.state_stack.add_named(pane.no_results_state, "no-results")
        pane.state_stack.add_named(loading, "loading")
        pane.pack_start(pane.state_stack, True, True, 0)

    def _footer(self) -> None:
        pane, g = self.pane, self.g
        pane.cap_hint = g.Gtk.Label()
        pane.cap_hint.set_line_wrap(True)
        pane.cap_hint.set_max_width_chars(1)
        pane.cap_hint.get_style_context().add_class("form-help")
        pane.cap_hint.set_no_show_all(True)
        pane.pack_start(pane.cap_hint, False, False, 0)
        pane.footer = g.Gtk.Label()
        pane.footer.set_xalign(0.0)
        pane.footer.set_ellipsize(g.Pango.EllipsizeMode.END)
        pane.footer.set_width_chars(1)
        pane.footer.get_style_context().add_class("file-pane-footer")
        pane.footer.set_margin_start(Space.S)
        pane.footer.set_margin_top(Space.XS)
        pane.footer.set_margin_bottom(Space.XS)
        pane.pack_start(pane.footer, False, False, 0)
        pane.set_read_only(pane.read_only)
        pane._sync_nav()
        if not pane.connected:
            pane.state_stack.set_visible_child_name("waiting")
