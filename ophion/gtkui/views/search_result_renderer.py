"""Native two-line presentation for the SessionTreeView's flat Host projection."""
from __future__ import annotations

import re
from typing import Protocol, Sequence

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, Gtk, Pango, PangoCairo

from ..constants import Icons, RowKind, TreeColumn
from ..controllers.tree_controller import host_key
from ..i18n import _
from ..inventory_view_state import host_identity
from ..theme import density
from ..theme.loader import current_palette
from ..theme.tokens import Layout, Space
from ..view_models import status_text


class SearchMatch(Protocol):
    @property
    def subtitle(self) -> str: ...
    @property
    def primary_ranges(self) -> Sequence[tuple[int, int]]: ...
    @property
    def secondary_ranges(self) -> Sequence[tuple[int, int]]: ...
    @property
    def favorite(self) -> bool: ...


def set_matches(view, matches, tree_mode):
    if not (matches or view._search_matches):
        return
    if bool(matches) != bool(view._search_matches):
        # Gtk's tooltip-column handler interprets the raw model string as markup.
        # Search owns the entire tooltip, including blank areas and unmatched groups.
        view.set_tooltip_column(-1 if matches else TreeColumn.TOOLTIP)
        view.set_has_tooltip(True)
    view._flat_results = bool(matches) and not tree_mode
    view._search_matches = dict(matches)
    column = view.get_column(0)
    if column.get_visible():
        # Refresh GTK's cached AtkText cells as well as the row pitches. A
        # queue_resize alone leaves previously focused cells reading old text.
        column.set_visible(False)
        column.set_visible(True)
    column.queue_resize()


def lookup(matches, row, model, tree_iter):
    if row is not None and row.host is not None and row.host is model.get_value(tree_iter, TreeColumn.HOST):
        scoped = matches.get(host_identity(row.host, shared=row.shared))
        if scoped is not None:
            return scoped
    # Also accept the view API's parent::child::alias keys.

    parent, child, alias = model.get(tree_iter, TreeColumn.PARENT, TreeColumn.CHILD, TreeColumn.ALIAS)
    return matches.get(host_key(parent, child, alias))


def bind_row(view, cell, row, model, tree_iter, primary):
    match = lookup(view._search_matches, row, model, tree_iter) if view._search_matches else None
    cell.tree_highlights = match.primary_ranges if match and not view._flat_results else ()
    cell.search_match = match if view._flat_results else None
    if cell.search_match is None:
        cell.props.text = primary
        return
    cell.props.gap = 0
    cell.search_primary = primary
    if row is not None:
        cell.environment_badge = row.env_badge  # Flat results lack the scoped group header.
    parts = (primary, match.subtitle, status_text(cell.props.status), cell.environment_badge,
             _("Favorite") if match.favorite else "")
    cell.props.text = "\n".join(filter(None, parts))


def attributes(text, ranges):
    """Pango uses UTF-8 byte offsets. Keep the supplied text literal, including markup characters."""
    attrs = Pango.AttrList()
    if ranges:
        offsets = [0]
        for character in text:
            offsets.append(offsets[-1] + len(character.encode("utf-8")))
        for start, end in ranges:
            if 0 <= start < end <= len(text):
                attr = Pango.attr_weight_new(Pango.Weight.BOLD)
                attr.start_index, attr.end_index = offsets[start], offsets[end]
                attrs.insert(attr)
                attr = Pango.attr_underline_new(Pango.Underline.SINGLE)
                attr.start_index, attr.end_index = offsets[start], offsets[end]
                attrs.insert(attr)
    return attrs


def _line(widget, font, text, ranges, width, ellipsize=Pango.EllipsizeMode.END):
    layout = widget.create_pango_layout(text)
    layout.set_single_paragraph_mode(True)
    layout.set_font_description(font)
    layout.set_attributes(attributes(text, ranges))
    layout.set_ellipsize(ellipsize)
    layout.set_width(max(1, width) * Pango.SCALE)
    return layout


def pitch(widget, font, pixel_size):
    preset = density.active()
    metrics = widget.get_pango_context().get_metrics(font, None)
    line = (metrics.get_ascent() + metrics.get_descent()) / Pango.SCALE
    base = 46 if preset.compact else 56
    return max(base, round(base * pixel_size / preset.font.TREE), round(2 * line) + 2 * Space.XS)


def paint(cell, cr, widget, kind, width, mid, selected, font, paint_badge):
    match = cell.search_match
    palette = current_palette()
    size = Layout.Tree.ICON
    scale = widget.get_scale_factor()
    left = Layout.Tree.LEAD + Space.XS
    cell._paint_tree_icon(cr, widget, kind, selected, size, left, mid, scale)
    left += size + Layout.Tree.ICON_GAP
    right = width - Layout.Tree.COUNT_RIGHT
    caption = font.copy()
    caption_ratio = density.active().font.CAPTION / density.active().font.TREE
    caption_size = round(font.get_size() * caption_ratio)
    if font.get_size_is_absolute():
        caption.set_absolute_size(caption_size)
    else:
        caption.set_size(caption_size)
    secondary = _line(widget, caption, match.subtitle, match.secondary_ranges, right - left,
                      Pango.EllipsizeMode.MIDDLE)
    secondary_height = secondary.get_pixel_size()[1]
    primary_mid = mid - secondary_height / 2
    if match.favorite:
        right -= size
        cell._paint_icon(cr, Icons.STAR_FILLED, palette.accent_text, size, right, primary_mid, scale)
        right -= Space.XS
    style = cell.environment_style
    if cell.environment_badge and style:
        right -= paint_badge(cell, cr, widget, cell.environment_badge, right, primary_mid,
                             caption_ratio, selected, style) + Space.XS
    primary = _line(widget, font, cell.search_primary, match.primary_ranges, right - left)
    primary_height = primary.get_pixel_size()[1]
    top = primary_mid - primary_height / 2
    for layout, color, y in ((primary, palette.accent_text if selected else palette.text_primary, top),
                             (secondary, palette.text_secondary, top + primary_height)):
        cr.set_source_rgba(*cell._channels(color))
        cr.move_to(left, y)
        PangoCairo.show_layout(cr, layout)


def _result_address(host, native_tip):
    """Use the native display user only with the current host's verified address fields."""
    if host is None:
        return ""
    target = host.option("hostname", "host") or host.alias
    if not re.fullmatch(r"[\w.:%\[\]-]+", target):
        return ""
    port = host.option("port")
    lines = (native_tip or "").splitlines()
    if len(lines) < 2:
        return target
    address = lines[1]
    user, at, peer = address.rpartition("@")
    if at and not re.fullmatch(r"[\w.+\\-]+", user):
        return target
    if peer == target or (port and port.isdecimal() and peer == f"{target}:{port}"):
        return address
    return target


def tooltip(view, x, y, keyboard, tip):
    if not view._search_matches:
        return False
    found, _, _, model, path, tree_iter = view.get_tooltip_context(x, y, keyboard)
    if not found:
        return False
    if model.get_value(tree_iter, TreeColumn.KIND) != RowKind.HOST.value:
        tip.set_text(model.get_value(tree_iter, TreeColumn.TOOLTIP) or "")
        view.set_tooltip_row(tip, path)
        return True
    row = view.environment_row(path)
    match = lookup(view._search_matches, row, model, tree_iter)
    parent, child, alias, host, state, native_tip = model.get(
        tree_iter, TreeColumn.PARENT, TreeColumn.CHILD, TreeColumn.TEXT, TreeColumn.HOST,
        TreeColumn.STATUS, TreeColumn.TOOLTIP)
    folder = " / ".join(filter(None, (parent, *child.split("/"))))
    # Imported hostnames can contain URI credentials or embedded newlines. The
    # ordinary tooltip is display text, not a safe source of arbitrary lines.
    lines = (alias, _result_address(host, native_tip), status_text(state), row.env_name if row else "",
             folder, match.subtitle if match else "")
    tip.set_text("\n".join(dict.fromkeys(filter(None, lines))))
    view.set_tooltip_row(tip, path)
    return True


def install_handlers(view):
    view.connect("query-tooltip", tooltip)
    # A flat host is a source for inventory actions, never a folder drop target.
    view.connect("drag-motion", _motion)
    view.connect("drag-drop", _drop)
    view.connect("drag-data-received", _received)


def _motion(view, context, _x, _y, time):
    if not view._flat_results:
        return False
    view.set_drag_dest_row(None, Gtk.TreeViewDropPosition.BEFORE)
    Gdk.drag_status(context, Gdk.DragAction(0), time)
    return True


def _drop(view, _context, _x, _y, _time):
    if view._flat_results:
        view.stop_emission_by_name("drag-drop")
    return False


def _received(view, context, _x, _y, _data, _info, time):
    if view._flat_results:
        view.stop_emission_by_name("drag-data-received")
        context.finish(False, False, time)
