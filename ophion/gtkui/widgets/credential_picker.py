"""Reusable metadata-only credential picker with one explicit effective selection."""
from __future__ import annotations

from collections.abc import Callable, Sequence

from gi.repository import Gdk, Gtk, Pango

from ..constants import Icons
from ..credential_selection import CredentialSelection
from ..i18n import _, ngettext
from ..quick_connect import CredentialChoice
from ..theme.tokens import Size, Space
from .forms import wrapped_label
from .icon_button import IconButton, set_accessible_name
from .icons import make_icon, tinted_icon_surface
from .management import configure_plain_tooltip


class CredentialPicker(Gtk.Box):
    """Native table cursor is navigation; click/Enter commits a stable credential ID.

    Search never changes effective authentication. No registry subscriptions or
    store access: the owner supplies refreshed non-secret metadata explicitly.
    """

    def __init__(self, on_changed: Callable[[], None] | None = None) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=Space.S)
        self.state = CredentialSelection()
        self.on_changed = on_changed
        self.get_style_context().add_class("credential-picker")
        self.entry = Gtk.SearchEntry()
        self.entry.set_placeholder_text(_("Search credentials..."))
        self.entry.set_activates_default(False)
        self.entry.set_width_chars(1)
        self.entry.set_hexpand(True)
        set_accessible_name(self.entry, _("Search credentials"))
        self.entry.connect("search-changed", self._search)
        self.entry.connect("key-press-event", self._search_key)
        self.catalog = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=Space.S)
        self.catalog.pack_start(self.entry, False, False, 0)
        self.store = Gtk.ListStore(str, str, str, str)
        self.filter = self.store.filter_new()
        self.filter.set_visible_func(self._visible)
        self.view = Gtk.TreeView(model=self.filter)
        self.view.set_headers_visible(False)
        self.view.set_enable_search(False)
        self.view.set_activate_on_single_click(True)
        self.view.set_grid_lines(Gtk.TreeViewGridLines.NONE)
        self.view.get_selection().set_mode(Gtk.SelectionMode.SINGLE)
        set_accessible_name(self.view, _("Saved credentials"), _("Choose a credential with a click or Enter."))
        self.view.connect("row-activated", self._activate)
        self._cells = build_columns(self.view)
        configure_plain_tooltip(self.view, 3)
        self.scroller = Gtk.ScrolledWindow()
        self.scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.scroller.set_overlay_scrolling(False)
        self.scroller.add(self.view)
        self.catalog.pack_start(self.scroller, True, True, 0)
        self.count = wrapped_label(chars=1, css_class="dim-label")
        self.catalog.pack_start(self.count, False, False, 0)
        self.pack_start(self.catalog, False, False, 0)
        self.card, self.name, self.username, self.clear_button = build_selected(self.clear)
        self.pack_start(self.card, False, False, 0)
        self.notice = wrapped_label(chars=1, css_class="form-error")
        self.pack_start(self.notice, False, False, 0)
        self.show_all()
        for widget in (self.catalog, self.card, self.notice):
            widget.set_no_show_all(True)
        self.connect("style-updated", self._density)
        self._density()
        self._render()

    def set_choices(self, choices: Sequence[CredentialChoice]) -> bool:
        invalidated = self.state.replace(choices)
        if invalidated:
            self.notice.set_text(_("The selected credential is no longer available. Select another credential."))
        self.view.set_model(None)
        self.store = Gtk.ListStore(str, str, str, str)
        for row in self.state.choices:
            self.store.insert_with_valuesv(-1, [0, 1, 2, 3],
                                           [row.id, row.name, row.username, row.name + "\n" + row.username])
        self.filter = self.store.filter_new()
        self.filter.set_visible_func(self._visible)
        self.view.set_model(self.filter)
        self._render()
        return invalidated

    def set_eligible(self, eligible: bool) -> None:
        if self.state.eligible == eligible:
            return
        self.state.set_eligible(eligible)
        self._render()

    def selected(self) -> tuple[str, bool] | None:
        choice = self.state.selected
        return (choice.id, False) if choice is not None else None

    def select_value(self, value: str) -> bool:
        if not self.state.select(value):
            return False
        self.notice.set_text("")
        self._render()
        self.clear_button.grab_focus()
        return True

    def clear(self) -> None:
        self.state.clear()
        self.notice.set_text("")
        self._render()
        self.entry.grab_focus()

    def _search(self, *_args) -> None:
        self.state.query = self.entry.get_text()
        self._render()

    def _search_key(self, _entry, event) -> bool:
        if event.keyval != Gdk.KEY_Down or not self.filter.iter_n_children(None):
            return False
        self.view.grab_focus()
        self.view.set_cursor(Gtk.TreePath.new_first())
        return True

    def _activate(self, _view, path, _column) -> None:
        self.select_value(self.filter[path][0])

    def _visible(self, model, it, _data) -> bool:
        return self.state.matches(model[it][1], model[it][2])

    def _render(self) -> None:
        choice = self.state.selected
        self.catalog.set_visible(choice is None)
        self.card.set_visible(choice is not None)
        self.notice.set_visible(bool(self.notice.get_text()))
        if choice is not None:
            self.name.set_text(choice.name)
            self.username.set_text(choice.username)
            self.card.set_tooltip_text(choice.name + "\n" + choice.username)
            set_accessible_name(self.card, _("Selected credential: {name}, {user}").format(
                name=choice.name, user=choice.username))
        else:
            self.filter.refilter()
            rows = self.filter.iter_n_children(None)
            self.scroller.set_visible(bool(rows))
            self.entry.set_sensitive(self.state.eligible)
            text = (_("This protocol cannot use saved credentials.") if not self.state.eligible else
                    _("No eligible credentials. Open Manage credentials to add or review credentials.")
                    if not self.state.choices else _("No matching credentials. Try another name or username.")
                    if not rows else ngettext("{shown} of {total} credential", "{shown} of {total} credentials",
                                             len(self.state.choices)).format(
                                                 shown=rows, total=len(self.state.choices)))
            self.count.set_text(text)
        if self.on_changed is not None:
            self.on_changed()

    def _density(self, *_args) -> None:
        self.set_spacing(Space.S)
        self.catalog.set_spacing(Space.S)
        # Two full lines plus native padding; never force text into a fixed row height.
        for cell in self._cells:
            cell.set_padding(Space.S, Space.XS)
        row = max(2 * Size.ICON + 4 * Space.XS,
                  sum(cell.get_preferred_height(self.view)[1] for cell in self._cells))
        row += self.view.style_get_property("vertical-separator")
        # Font growth may make the new minimum exceed the preceding maximum.
        self.scroller.set_max_content_height(-1)
        self.scroller.set_min_content_height(3 * row)
        self.scroller.set_max_content_height(4 * row)
        self.scroller.set_propagate_natural_height(True)


def build_columns(view: Gtk.TreeView) -> tuple[Gtk.CellRendererText, ...]:
    icon = Gtk.CellRendererPixbuf()
    icon_column = Gtk.TreeViewColumn("", icon)

    def draw_icon(_column, cell, _model, _it, _data=None):
        color = view.get_style_context().get_color(Gtk.StateFlags.NORMAL).to_string()
        cell.set_property("surface", tinted_icon_surface(Icons.CREDENTIALS, color, widget=view, size=Size.ICON))

    icon_column.set_cell_data_func(icon, draw_icon)
    view.append_column(icon_column)
    area = Gtk.CellAreaBox()
    area.set_orientation(Gtk.Orientation.VERTICAL)
    # The PyGObject constructor treats keywords as renderer attribute mappings.
    # Use GTK's factory to install the vertical cell area at construction time.
    column = Gtk.TreeViewColumn.new_with_area(area)
    column.set_expand(True)
    column.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
    cells = []
    for index in (1, 2):
        cell = Gtk.CellRendererText()
        cell.set_property("ellipsize", Pango.EllipsizeMode.END)
        cell.set_property("width-chars", 1)
        cell.set_property("max-width-chars", 36)
        cell.set_property("weight", Pango.Weight.SEMIBOLD if index == 1 else Pango.Weight.NORMAL)
        area.pack_start(cell, False, False, False)
        column.add_attribute(cell, "text", index)
        cells.append(cell)
    view.append_column(column)
    return tuple(cells)


def build_selected(clear: Callable[[], None]):
    card = Gtk.EventBox()
    card.get_style_context().add_class("credential-selected")
    card.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
    content = Gtk.Box(spacing=Space.S)
    card.add(content)
    content.pack_start(make_icon(Icons.CREDENTIALS, Size.ICON), False, False, 0)
    words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=Space.XS)
    words.pack_start(wrapped_label(_("Selected credential"), chars=1, css_class="caption"), False, False, 0)
    labels = []
    for css in ("heading", "dim-label"):
        label = Gtk.Label(xalign=0)
        label.set_width_chars(1)
        label.set_ellipsize(Pango.EllipsizeMode.END)
        label.get_style_context().add_class(css)
        words.pack_start(label, False, False, 0)
        labels.append(label)
    content.pack_start(words, True, True, 0)
    content.pack_start(make_icon(Icons.CHECK, Size.ICON), False, False, 0)
    button = IconButton(Icons.CLOSE, _("Clear selection"), clear, css_classes=("credential-clear",))
    content.pack_end(button, False, False, 0)

    def hover(_widget, event):
        if event.detail != Gdk.NotifyType.INFERIOR:
            context = card.get_style_context()
            (context.add_class if event.type == Gdk.EventType.ENTER_NOTIFY else context.remove_class)("hovered")
        return False

    def focus(active):
        context = card.get_style_context()
        (context.add_class if active else context.remove_class)("focused")
        return False

    button.connect("focus-in-event", lambda *_: focus(True))
    button.connect("focus-out-event", lambda *_: focus(False))
    card.connect("enter-notify-event", hover)
    card.connect("leave-notify-event", hover)
    return card, labels[0], labels[1], button
