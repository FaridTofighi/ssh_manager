"""Transient inventory search presentation. The controller owns the result model."""
from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk, Pango  # noqa: E402

from ..constants import Icons  # noqa: E402
from ..i18n import _  # noqa: E402
from ..theme import density  # noqa: E402
from ..theme.tokens import Layout, Size, Space  # noqa: E402
from .icon_button import set_accessible_name  # noqa: E402
from .icons import make_icon  # noqa: E402


class InventorySearchControls(Gtk.Box):
    def __init__(self, sidebar):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=Space.XS)
        self.sidebar = sidebar
        self.on_change = lambda: None
        self.on_return = lambda: None
        self.active = False
        self.match_count = 0
        self.scope = ""
        self._restoring = False
        self._query = ""
        self.set_margin_start(Space.S)
        self.set_margin_end(Space.S)
        self.set_margin_top(Space.S)
        self.help_button = Gtk.MenuButton()
        self.help_button.set_relief(Gtk.ReliefStyle.NONE)
        self.help_button.add(make_icon(Icons.HELP, Size.ICON))
        self.help_button.set_tooltip_text(_("Search syntax and keyboard help"))
        set_accessible_name(self.help_button, _("Search help"))
        help_text = Gtk.Label(label=_(
            'Separate terms with spaces. Quote a value for an exact match.\n\n'
            'ip:192.0.2.1   hostname:web.example\n'
            'name:web   alias:backup   group:servers\n'
            'env:"Disaster Recovery"   tag:prod\n'
            'user:ops   protocol:ssh\n\n'
            'Down moves to results. Enter opens a selected result. Escape clears the search.'
        ), xalign=0)
        help_text.set_line_wrap(True)
        help_text.set_max_width_chars(32)
        help_text.set_margin_start(Space.M)
        help_text.set_margin_end(Space.M)
        help_text.set_margin_top(Space.M)
        help_text.set_margin_bottom(Space.M)
        popover = Gtk.Popover()
        popover.add(help_text)
        help_text.show()
        self.help_button.set_popover(popover)
        self.help_button.show_all()
        self.help_button.set_no_show_all(True)
        self.help_button.hide()
        sidebar._search_row.pack_end(self.help_button, False, False, 0)

        self.modes = Gtk.Box(spacing=Space.XS)
        self.pack_start(self.modes, False, False, 0)
        self.exact_button = Gtk.CheckButton(label=_("Exact"))
        self.list_button = Gtk.RadioButton.new_with_label(None, _("List"))
        self.tree_button = Gtk.RadioButton.new_with_label_from_widget(self.list_button, _("Tree"))
        for button, name in ((self.exact_button, _("Exact match")), (self.list_button, _("List results")),
                             (self.tree_button, _("Tree results"))):
            set_accessible_name(button, name)
            button.set_tooltip_text(name)
            self.modes.pack_start(button, False, False, 0)
        self.exact_button.connect("toggled", self._options_changed)
        self.tree_button.connect("toggled", self._options_changed)

        self.error = Gtk.Label(xalign=0)
        self.error.set_line_wrap(True)
        self.error.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.error.get_style_context().add_class("form-error")
        self.pack_start(self.error, False, False, 0)
        self.return_button = Gtk.Button(label=_("Return to results"))
        self.return_button.connect("clicked", lambda *_: self.on_return())
        self.pack_start(self.return_button, False, False, 0)
        self.show_all()
        self.set_no_show_all(True)
        self.hide()

    @property
    def exact(self) -> bool:
        return self.exact_button.get_active()

    @property
    def tree_mode(self) -> bool:
        return self.tree_button.get_active()

    def set_options(self, exact: bool, tree_mode: bool) -> None:
        self._restoring = True
        try:
            self.exact_button.set_active(exact)
            (self.tree_button if tree_mode else self.list_button).set_active(True)
        finally:
            self._restoring = False

    def _options_changed(self, _button):
        if not self._restoring:
            self.on_change()

    def clear_query(self):
        self.sidebar.search_entry.set_text("")
        self.sidebar.search_entry.grab_focus()

    def apply_density(self) -> None:
        sidebar = self.sidebar
        side = Layout.Sidebar
        inset = Space.S if self.active else side.SIDE
        header_inset = Space.XS if self.active else side.SIDE
        sidebar._header.set_margin_start(header_inset)
        sidebar._header.set_margin_end(header_inset)
        sidebar._title_row.set_spacing(Space.XS if self.active else Space.S)
        sidebar._header.set_spacing(Space.XS if self.active else Space.M)
        sidebar._eyebrow.set_visible(not self.active and not density.active().variant.SINGLE_ROW_SIDEBAR_HEADER)
        row = sidebar._search_row
        row.set_margin_start(inset)
        row.set_margin_end(Space.S if self.active else side.SEARCH_END)
        row.set_spacing(Space.XS if self.active else side.SEARCH_GAP)
        sidebar.search_entry.set_width_chars(3 if self.active else 6)

    def set_heading(self, scope: str) -> None:
        self.scope = scope
        title = _("Search Results") if self.active else scope
        self.sidebar.title_label.set_text(title)
        self.sidebar.title_label.set_tooltip_text(title)

    def update(self, active: bool, count: int, error: str, can_return: bool) -> None:
        if self.active != active:
            self.active = active
            self.help_button.set_visible(active)
            self.set_heading(self.scope)
            self.apply_density()
            title = self.sidebar.title_label
            style = title.get_style_context()
            if active:
                style.remove_class("sidebar-title")
                style.add_class("form-help")
            else:
                style.remove_class("form-help")
                style.add_class("sidebar-title")
            self.sidebar._add_host_label.set_visible(not active)
            self.sidebar._add_host_label.set_no_show_all(active)
            empty = self.sidebar.no_results
            empty.primary_button.set_label(_("_Clear search") if active else _("_Clear search and filter"))
            empty.set_text(_("No matching hosts"), _("Try another query or clear the search.") if active else
                           _("Try a different search or clear the filter."))
        self.match_count = count
        self.sidebar._sync_count_chip()
        self._query = self.sidebar.search_text
        self.set_visible(active or can_return)
        self.return_button.set_visible(can_return)
        if not self.get_visible():
            return
        self.modes.set_visible(active)
        self.error.set_text(error or "")
        self.error.set_visible(active and bool(error))

    def entry_key(self, entry, event) -> bool:
        if event.state & Gtk.accelerator_get_default_mod_mask():
            return False
        if event.keyval == Gdk.KEY_Escape:
            if entry.get_text():
                self.clear_query()
            else:
                self.sidebar.on_escape_to_tree()
            return True
        if not entry.get_text() or event.keyval not in (
                Gdk.KEY_Down, Gdk.KEY_KP_Down, Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            return False
        down = event.keyval in (Gdk.KEY_Down, Gdk.KEY_KP_Down)
        # Down can arrive before SearchEntry publishes its debounced change.
        if down and self._query != self.sidebar.search_text:
            self.sidebar.on_search_changed(entry.get_text())
        # Never activate the previous query's row.
        if (not self.active or self._query != self.sidebar.search_text or self.error.get_visible()
                or self.sidebar.stack.get_visible_child_name() != "tree"):
            return True
        tree = self.sidebar.tree_view
        model, selected = tree.get_selection().get_selected_rows()
        if down:
            if model is not None and model.get_iter_first() is not None:
                if not selected:
                    tree.set_cursor(Gtk.TreePath.new_first())
                tree.grab_focus()
        elif len(selected) == 1:
            tree.row_activated(selected[0], tree.get_column(0))
        return True
