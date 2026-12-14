"""Native destination hierarchy; expansion and filtering are dialog-local."""

from __future__ import annotations

from dataclasses import replace
from typing import Callable, Optional

from gi.repository import Gdk, GLib, Gtk, Pango

from ..constants import Icons
from ..destinations import Destination, DestinationNode, DestinationSnapshot, filter_nodes
from ..i18n import _, ngettext
from ..theme.loader import current_palette
from ..theme.tokens import Size, Space
from ..widgets.forms import wrapped_label
from ..widgets.icon_button import set_accessible_name
from ..widgets.icons import tinted_icon_surface


class DestinationTree(Gtk.Box):
    """One hierarchy, no first-row auto-selection and no inventory mutation."""

    def __init__(self, snapshot: DestinationSnapshot, *, changed: Callable[[], None],
                 color_for: Optional[Callable[[str, str], str]] = None) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=Space.S)
        self.snapshot = snapshot
        self._display_model = snapshot
        self._nodes = {node.id: node for node in snapshot.nodes}
        self.preview: Optional[Destination] = None
        self.preview_id: Optional[str] = None
        self._pending_ids: set[str] = set()
        self.changed = changed
        self.color_for = color_for
        self.selected_id: Optional[str] = None
        self.expanded: set[str] = set()
        self._searching = False
        self._updating = False
        self._iters: dict[str, Gtk.TreeIter] = {}
        self.toolbar = Gtk.Box(spacing=Space.S)
        self.pack_start(self.toolbar, False, False, 0)
        self.search = Gtk.SearchEntry(placeholder_text=_("Search folders by name or path…"))
        self.search.set_width_chars(12)
        self.search.set_activates_default(False)
        set_accessible_name(self.search, _("Search destination folders by name or path"))
        self.toolbar.pack_start(self.search, True, True, 0)
        self.results = wrapped_label(css_class="settings-status")
        self.results.set_no_show_all(True)
        set_accessible_name(self.results, _("Matching destination folders"))
        self.pack_start(self.results, False, False, 0)
        self.store = Gtk.TreeStore(str, str, str, str)
        self.view = Gtk.TreeView(model=self.store)
        self.view.get_style_context().add_class("inventory-destination-tree")
        self.view.set_headers_visible(False)
        self.view.set_enable_search(False)
        self.view.set_activate_on_single_click(False)
        self.view.set_tooltip_column(2)
        self.view.get_selection().set_mode(Gtk.SelectionMode.SINGLE)
        set_accessible_name(self.view, _("Destination folders; use arrow keys to browse and expand"))
        column = Gtk.TreeViewColumn()
        self.icon = Gtk.CellRendererPixbuf()
        column.pack_start(self.icon, False)
        column.set_cell_data_func(self.icon, self._icon)
        self.text = Gtk.CellRendererText()
        self.text.set_property("ellipsize", Pango.EllipsizeMode.END)
        self.text.set_property("width-chars", 1)
        self.text.set_property("max-width-chars", 34)
        column.pack_start(self.text, True)
        column.add_attribute(self.text, "text", 1)
        column.set_expand(True)
        self.view.append_column(column)
        self.count = Gtk.CellRendererText()
        self.count.set_property("xalign", 1.0)
        count_column = Gtk.TreeViewColumn()
        count_column.pack_start(self.count, False)
        count_column.add_attribute(self.count, "text", 3)
        count_column.set_cell_data_func(self.count, self._count_color)
        self.view.append_column(count_column)
        self.scroller = Gtk.ScrolledWindow()
        self.scroller.get_style_context().add_class("inventory-destination-scroll")
        self.scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.scroller.set_vexpand(True)
        self.scroller.add(self.view)
        self.pack_start(self.scroller, True, True, 0)
        self.empty = wrapped_label(css_class="settings-status")
        self.empty.set_no_show_all(True)
        self.pack_start(self.empty, False, False, 0)
        self.search.connect("search-changed", lambda _entry: self.rebuild())
        self.search.connect("activate", self._focus_tree)
        self.search.connect("key-press-event", self._search_key)
        self.view.get_selection().connect("changed", self._selected)
        self.view.connect("row-expanded", self._expanded)
        self.view.connect("row-collapsed", self._collapsed)
        self.view.connect("row-activated", self._activate)
        self.connect("style-updated", self._density)
        self._density(self)
        self.rebuild()

    @property
    def node(self) -> Optional[DestinationNode]:
        return self._nodes.get(self.selected_id) if self.selected_id is not None else None

    def select_initial(self, parent: Optional[str], child: Optional[str]) -> None:
        node = self.snapshot.find(parent, child or "") if parent is not None else None
        self.selected_id = node.id if node is not None else None
        if node is not None:
            ancestor = self._nodes.get(node.parent_id)
            while ancestor is not None:
                self.expanded.add(ancestor.id)
                ancestor = self._nodes.get(ancestor.parent_id)
        _select_existing(self)

    def show_preview(self, ref: Destination) -> None:
        """Reveal a staged branch without changing the authoritative snapshot."""
        anchor = self.snapshot.node(ref.anchor_id)
        if anchor is None:
            return
        nodes = list(self.snapshot.nodes)
        by_path = {(node.parent, node.child): node for node in nodes}
        parent_id = anchor.id
        parts = ref.child.split("/")
        start = len(anchor.child.split("/")) if anchor.child else 0
        self._pending_ids.clear()
        for index in range(start + 1, len(parts) + 1):
            child = "/".join(parts[:index])
            node = by_path.get((ref.parent, child))
            if node is None:
                node = DestinationNode(
                    f"pending:{len(ref.parent)}:{ref.parent}{child}", parent_id,
                    parts[index - 1], ref.parent, child, index == len(parts), False)
                nodes.append(node)
                self._pending_ids.add(node.id)
            self.expanded.add(parent_id)
            parent_id = node.id
        self.preview, self.preview_id = ref, parent_id
        self.selected_id = parent_id
        nodes.sort(key=lambda node: tuple(part.casefold() for part in (node.parent, *node.child.split("/"))))
        # This model is only a search projection. A pending destination always
        # returns ref, whose snapshot is still the original inventory snapshot.
        self._display_model = replace(self.snapshot, nodes=tuple(nodes))
        self._nodes = {node.id: node for node in nodes}
        self.expanded.intersection_update(self._nodes)
        ancestor = self._nodes.get(self._nodes[parent_id].parent_id)
        while ancestor is not None:
            self.expanded.add(ancestor.id)
            ancestor = self._nodes.get(ancestor.parent_id)
        self.search.set_text("")
        self.rebuild()
        selected = self._iters.get(self.selected_id)
        if selected is not None:
            self.view.scroll_to_cell(self.store.get_path(selected), None, True, 0.5, 0.0)
        self.changed()

    def rebuild(self) -> None:
        query = self.search.get_text().strip()
        self._rendered_query = query
        self._searching = bool(query)
        nodes = filter_nodes(self._display_model, query)
        matches = sum(query.casefold() in node.path.casefold() for node in nodes) if query else 0
        self.results.set_text(ngettext("{count} matching folder", "{count} matching folders", matches).format(
            count=matches))
        self.results.set_visible(bool(query))
        self._updating = True
        try:
            self.view.set_model(None)
            self.store.clear()
            self._iters.clear()
            for node in nodes:
                label, hint = self._describe(node, query.casefold())
                count = "" if node.id in self._pending_ids else ngettext(
                    "{count} host", "{count} hosts", node.host_count).format(count=node.host_count)
                tooltip = f"{node.path}\n{hint}"
                if count:
                    tooltip += "\n" + _("{count} directly in this group (excluding subfolders).").format(count=count)
                self._iters[node.id] = self.store.insert_with_values(
                    self._iters.get(node.parent_id), -1, [0, 1, 2, 3],
                    [node.id, label, GLib.markup_escape_text(tooltip), count])
            self.view.set_model(self.store)
            for node in nodes:
                if self._searching or node.id in self.expanded:
                    self.view.expand_row(self.store.get_path(self._iters[node.id]), False)
            selected = self._iters.get(self.selected_id)
            if selected is not None:
                self.view.get_selection().select_iter(selected)
            else:
                self.view.get_selection().unselect_all()
            no_writable = bool(nodes) and not any(node.selectable or node.can_create for node in nodes)
            if no_writable:
                message = _("There are no writable destination folders here.")
            elif query:
                message = _("No matching folders. Try another search.")
            else:
                message = _("No destination folders are available in this inventory.")
            self.empty.set_text(message)
            self.empty.set_visible(not nodes or no_writable)
        finally:
            self._updating = False

    def _describe(self, node: DestinationNode, needle: str) -> tuple[str, str]:
        label = node.label
        if node.id in self._pending_ids:
            label += " · " + _("New — not created")
            if needle and needle not in node.path.casefold():
                label += " · " + _("Ancestor")
            return label, _("This folder is staged for the pending operation.")
        if node.parent.startswith("[Shared] "):
            label += " · " + _("Shared — read-only")
        elif node.reason:
            label += " · " + _(node.reason)
        if needle and needle not in node.path.casefold():
            label += " · " + _("Ancestor")
        if node.reason:
            hint = _(node.reason)
        elif node.selectable:
            hint = _("Select this folder as the destination.")
        elif node.can_create:
            hint = _("Expand to browse groups, or select this folder as the parent for New folder.")
        else:
            hint = _("Expand to browse groups. This location cannot contain hosts or new folders.")
        return label, hint

    def _selected(self, selection: Gtk.TreeSelection) -> None:
        if self._updating:
            return
        model, tree_iter = selection.get_selected()
        self.selected_id = model.get_value(tree_iter, 0) if tree_iter is not None else None
        self.changed()

    def _expanded(self, _view: Gtk.TreeView, tree_iter: Gtk.TreeIter, _path: Gtk.TreePath) -> None:
        if not self._updating and not self._searching:
            self.expanded.add(self.store.get_value(tree_iter, 0))

    def _collapsed(self, _view: Gtk.TreeView, tree_iter: Gtk.TreeIter, _path: Gtk.TreePath) -> None:
        if not self._updating and not self._searching:
            self.expanded.discard(self.store.get_value(tree_iter, 0))

    def _activate(self, _view: Gtk.TreeView, path: Gtk.TreePath, _column: Gtk.TreeViewColumn) -> None:
        # Browsing never submits a move. The explicit response button owns acceptance.
        if self.view.row_expanded(path):
            self.view.collapse_row(path)
        else:
            self.view.expand_row(path, False)

    def _focus_tree(self, *_args) -> None:
        self.view.grab_focus()

    def _search_key(self, _entry: Gtk.Entry, event: Gdk.EventKey) -> bool:
        if event.keyval == Gdk.KEY_Down:
            self._focus_tree()
            return True
        return False

    def _icon(self, _column: Gtk.TreeViewColumn, cell: Gtk.CellRendererPixbuf,
              model: Gtk.TreeModel, tree_iter: Gtk.TreeIter, _data=None) -> None:
        node = self._nodes.get(model.get_value(tree_iter, 0))
        if node is None:
            return
        is_file = self.snapshot.source.store is None and node.selectable and not node.can_create
        name = Icons.FILE_CONF if is_file else Icons.FOLDER
        if name == Icons.FOLDER and self.view.row_expanded(model.get_path(tree_iter)):
            name = Icons.FOLDER_OPEN
        color = self.color_for(node.parent, node.child) if self.color_for else ""
        cell.set_property("surface", tinted_icon_surface(
            name, color or current_palette().icon_default, widget=self.view, size=Size.ICON))

    def _count_color(self, _column: Gtk.TreeViewColumn, cell: Gtk.CellRendererText,
                     model: Gtk.TreeModel, tree_iter: Gtk.TreeIter, _data=None) -> None:
        selected = self.view.get_selection().path_is_selected(model.get_path(tree_iter))
        if selected:
            cell.set_property("foreground-set", False)
        else:
            cell.set_property("foreground", current_palette().text_secondary)

    def _density(self, _widget: Gtk.Widget) -> None:
        self.set_spacing(Space.S)
        self.toolbar.set_spacing(Space.S)
        self.view.set_level_indentation(Space.S)
        for cell in (self.icon, self.text, self.count):
            cell.set_padding(Space.XS, Space.XS)
        self.view.queue_resize()


def _select_existing(tree: DestinationTree) -> None:
    """Restore selection on the existing snapshot without rebuilding its rows."""
    if tree.search.get_text().strip() != tree._rendered_query:
        tree.rebuild()
    tree._updating = True
    try:
        selected = tree._iters.get(tree.selected_id)
        if selected is None:
            tree.view.get_selection().unselect_all()
        else:
            path = tree.store.get_path(selected)
            parent_path = path.copy()
            if parent_path.up():
                tree.view.expand_to_path(parent_path)
            tree.view.get_selection().select_iter(selected)
            tree.view.scroll_to_cell(path, None, True, 0.5, 0.0)
    finally:
        tree._updating = False
    tree.changed()
