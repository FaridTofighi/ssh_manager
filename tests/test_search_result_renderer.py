"""Exercise the flat renderer in the same mapped GTK model used by inventory actions."""
from types import SimpleNamespace
from unittest import mock

import gi
import pytest

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GLib, Gtk, PangoCairo

from ophion.config import HostEntry
from ophion.gtkui.constants import RowKind, TreeColumn
from ophion.gtkui.controllers.tree_controller import TreeRow, host_tooltip
from ophion.gtkui.view_models import status_text
from ophion.gtkui.inventory_view_state import host_identity
from ophion.gtkui.theme import density
from ophion.gtkui.theme.loader import current_palette, get_theme_manager, ThemeMode
from ophion.gtkui.views import search_result_renderer as renderer
from ophion.gtkui.views.session_tree import SessionTreeView


def pump():
    loop = GLib.MainLoop()
    GLib.timeout_add(55, loop.quit)
    loop.run()


def match(subtitle, favorite=False):
    return SimpleNamespace(subtitle=subtitle, primary_ranges=((1, 3),), secondary_ranges=((0, 1),),
                           favorite=favorite)


@pytest.fixture
def inventory():
    assert Gtk.init_check()[0], "requires a native GTK display"
    window = Gtk.Window()
    window.get_style_context().add_class("sm-window")
    window.get_style_context().add_class("sidebar-pane")
    scroll = Gtk.ScrolledWindow()
    view = SessionTreeView()
    window.add(scroll)
    scroll.add(view)
    window.set_default_size(230, 180)
    rows = [TreeRow(RowKind.HOST, "é<&合", f"group-{i}", "nested/full.conf", "é<&合",
                    HostEntry("é<&合", {}, parent_group=f"group-{i}", child_group="nested/full.conf"), tooltip="original tooltip", env_color="#cc0000", env_badge="PRD",
                    env_scope='["listed","Production"]',
                    status="connecting") for i in range(32)]
    view.populate(rows)
    window.show_all()
    pump()
    yield view, scroll, rows
    window.destroy()


def test_utf8_attributes_are_on_the_original_literal_text():
    text = "<é🪴&合>"
    attrs = renderer.attributes(text, [(1, 3), (4, 5)])
    pairs = [(v.start_index, v.end_index) for v in attrs.get_attributes()]
    assert sorted(pairs) == [(1, 7), (1, 7), (8, 11), (8, 11)]


def native_paints(view, target):
    paints = {}
    show = PangoCairo.show_layout

    def observe(cr, layout):
        if view.row_renderer.search_match is target:
            x, y = cr.user_to_device(*cr.get_current_point())
            paints[layout.get_text()] = x, y, layout.get_pixel_size()[1], cr.get_source().get_rgba()
        show(cr, layout)

    with mock.patch.object(PangoCairo, "show_layout", side_effect=observe):
        view.queue_draw()
        pump()
    return paints


@pytest.mark.parametrize("preset,low,high", [("compact", 44, 48), ("comfortable", 54, 60)])
@pytest.mark.parametrize("mode", [ThemeMode.LIGHT, ThemeMode.DARK])
def test_native_results_and_ordinary_geometry(inventory, preset, low, high, mode, record_property):
    view, scroll, rows = inventory
    theme = get_theme_manager()
    from ophion.gtkui.gtk_app import SSHManagerWindow

    settings = Gtk.Settings.get_default()
    system_font = settings.get_property("gtk-font-name")
    font_owner = SimpleNamespace(_base_font_family="Sans")
    original_mode, original_font = theme.mode, theme.font_pt
    path = Gtk.TreePath.new_from_string("1")
    column = view.get_column(0)

    def height():
        return view.get_background_area(path, column).height

    def select_cell():
        column.cell_set_cell_data(view.store, view.store.get_iter(path), False, False)

    try:
        with density.using(preset):
            SSHManagerWindow._apply_ui_font(font_owner, 11)
            theme.apply(mode)
            view.apply_density()
            pump()
            ordinary = height()
            view.set_cursor(path, column, False)
            matches = {host_identity(r.host, shared=r.shared): match("部署 · " + r.child + " / " + "long context " * 12, i == 1)
                       for i, r in enumerate(rows)}
            view.set_search_results(matches)
            pump()
            assert low <= height() <= high
            record_property("pitch_11pt_px", height() * view.get_scale_factor())
            painted = native_paints(view, matches[host_identity(rows[1].host)])
            x, y, line_height, foreground = painted[rows[1].text]
            sub_x, sub_y, sub_height, sub_foreground = painted[matches[host_identity(rows[1].host)].subtitle]
            assert x == sub_x and sub_y == pytest.approx(y + line_height)
            assert sub_y + sub_height - y <= height()
            assert "PRD" in painted
            record_property("primary_secondary_x_px", (x, sub_x))
            for actual, expected in ((foreground, current_palette().accent_text),
                                     (sub_foreground, current_palette().text_secondary)):
                color = Gdk.RGBA()
                assert color.parse(expected)
                assert actual == pytest.approx((color.red, color.green, color.blue, color.alpha))
            assert view.get_cursor()[0] == path
            assert len(view.get_columns()) == len(column.get_cells()) == 1
            select_cell()
            cell = view.row_renderer
            assert cell.search_match is matches[host_identity(rows[1].host)]
            assert cell.props.gap == 0
            assert all(word in cell.props.text for word in ("é<&合", "部署", "Favorite", "PRD"))
            accessible = view.get_accessible().ref_at(1, 0)
            assert "部署" in accessible.get_name()
            activated = []
            view.connect("row-activated", lambda v, p, _c: activated.append(v.store[p][TreeColumn.HOST]))
            view.row_activated(path, column)
            assert activated == [rows[1].host]
            assert scroll.get_vadjustment().get_upper() > scroll.get_vadjustment().get_page_size()

            captured = []
            original = renderer._line

            def observe(*args):
                layout = original(*args)
                captured.append(layout)
                return layout

            import cairo
            cr = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32, 230, height()))
            area = view.get_background_area(path, column)
            area.y = 0
            with mock.patch.object(renderer, "_line", side_effect=observe), \
                    mock.patch.object(cell, "_paint_icon", wraps=cell._paint_icon) as icon:
                cell.render(cr, view, area, area, Gtk.CellRendererState.SELECTED)
            assert icon.called and cell.saw_connecting
            assert len(captured) == 2 and captured[0].is_ellipsized()
            assert all(layout.get_attributes().get_attributes() for layout in captured)
            assert sum(layout.get_pixel_size()[1] for layout in captured) <= height()

            rows[1].host.options["hostname"] = "host.invalid"
            native_tip = host_tooltip(rows[1].host, "operator", "failed")
            view.store.set(view.store.get_iter(path), [TreeColumn.STATUS, TreeColumn.TOOLTIP],
                           ["failed", native_tip])
            tip = mock.Mock()
            with mock.patch.object(view, "set_tooltip_row"):
                assert renderer.tooltip(view, 0, 0, True, tip)
            text = tip.set_text.call_args.args[0]
            assert all(line in text for line in (status_text("failed"), "operator@host.invalid", "group-1 / nested / full.conf",
                                                  matches[host_identity(rows[1].host)].subtitle))
            standard = height()
            SSHManagerWindow._apply_ui_font(font_owner, 14)
            view.apply_density()
            pump()
            assert height() > standard
            record_property("pitch_14pt_px", height() * view.get_scale_factor())
            SSHManagerWindow._apply_ui_font(font_owner, 11)
            view.set_search_results({})
            pump()
            select_cell()
            assert height() == ordinary
            assert cell.search_match is None and cell.props.text == rows[1].text
            assert view.get_cursor()[0] == path
            assert view.get_accessible().ref_at(1, 0).get_name() == rows[1].text
    finally:
        settings.set_property("gtk-font-name", system_font)
        theme.set_ui_font_size(original_font)
        theme.apply(original_mode)


def test_search_drop_is_rejected_including_already_requested_data(inventory):
    view, _, rows = inventory
    context = mock.Mock()
    view.set_search_results({rows[0].key: match("folder")})
    with mock.patch.object(Gdk, "drag_status") as status:
        assert renderer._motion(view, context, 0, 0, 42)
    status.assert_called_once_with(context, Gdk.DragAction(0), 42)
    with mock.patch.object(view, "stop_emission_by_name") as stop:
        assert not renderer._drop(view, context, 0, 0, 42)
        renderer._received(view, context, 0, 0, None, 0, 42)
    assert stop.call_args_list == [mock.call("drag-drop"), mock.call("drag-data-received")]
    context.finish.assert_called_once_with(False, False, 42)
    view.set_search_results({})
    assert not renderer._motion(view, context, 0, 0, 42)


@pytest.mark.parametrize("target", ["ssh://name:synthetic-secret@host.invalid",
                                    "name:synthetic-secret@host.invalid",
                                    "host.invalid\nsynthetic-secret"])
def test_malformed_address_never_enters_search_tooltip(inventory, target):
    view, _, rows = inventory
    row = rows[0]
    row.host.options["hostname"] = target
    path = Gtk.TreePath.new_from_string("0")
    view.set_search_results({row.key: match("matched tag")})
    view.set_cursor(path)
    native_tip = host_tooltip(row.host, "operator", "failed")
    assert "synthetic-secret" in native_tip
    view.store.set(view.store.get_iter(path), [TreeColumn.TOOLTIP, TreeColumn.STATUS], [native_tip, "failed"])
    for configured in (target, "replacement.invalid"):
        row.host.options["hostname"] = configured  # Includes an out-of-date ordinary tooltip.
        tip = mock.Mock()
        with mock.patch.object(view, "set_tooltip_row"):
            assert renderer.tooltip(view, 0, 0, True, tip)
        text = tip.set_text.call_args.args[0]
        assert "synthetic-secret" not in text
        assert status_text("failed") in text and "group-0 / nested / full.conf" in text


@pytest.mark.parametrize("store", [True, False])
def test_source_identity_separates_identical_display_coordinates(inventory, store):
    view, _, rows = inventory
    personal, shared = rows[:2]
    shared.parent = personal.parent
    shared.host.parent_group = personal.host.parent_group
    shared.shared = True
    if store:
        shared.host.id = personal.host.id = "synthetic-uuid"
    assert personal.key == shared.key
    view.populate([personal, shared])
    matches = {host_identity(personal.host): match("personal result"),
               host_identity(shared.host, shared=True): match("shared result")}
    view.set_search_results(matches)
    for index, expected in enumerate(("personal result", "shared result")):
        tree_iter = view.store.get_iter(str(index))
        view.get_column(0).cell_set_cell_data(view.store, tree_iter, False, False)
        assert view.row_renderer.search_match.subtitle == expected


def test_tree_mode_highlights_native_alias_and_preserves_tree_interaction(inventory):
    view, _, rows = inventory
    row = rows[0]
    row.host.options["hostname"] = "ssh://user:synthetic-secret@host.invalid"
    row.tooltip = host_tooltip(row.host, "user", "connecting")
    group = TreeRow(RowKind.PARENT, "Group", row.parent, children=[row], count=1)
    view.populate([group])
    view.expand_all()
    pump()
    parent, child = (Gtk.TreePath.new_from_string(value) for value in ("0", "0:0"))
    column = view.get_column(0)
    heights = [view.get_background_area(path, column).height for path in (parent, child)]
    view.set_cursor(child)
    view.set_search_results({host_identity(row.host): match("search context")}, tree_mode=True)
    pump()
    assert view.row_expanded(parent) and view.get_cursor()[0] == child
    assert [view.get_background_area(path, column).height for path in (parent, child)] == heights
    assert not renderer._motion(view, None, 0, 0, 42)
    assert view.get_tooltip_column() == -1 and view.get_has_tooltip()
    tip = Gtk.Tooltip()
    with mock.patch.object(Gtk.Tooltip, "set_text", autospec=True) as plain:
        assert view.emit("query-tooltip", 0, 0, True, tip)
    text = plain.call_args.args[-1]
    assert "synthetic-secret" not in text and "group-0 / nested / full.conf" in text
    show = PangoCairo.show_layout
    spans = []

    def inspect(cr, layout):
        if layout.get_text() == row.text:
            spans.extend((a.start_index, a.end_index) for a in layout.get_attributes().get_attributes())
        show(cr, layout)

    with mock.patch.object(PangoCairo, "show_layout", side_effect=inspect):
        view.queue_draw()
        pump()
    assert set(spans) == {(2, 4)}
    assert view.get_accessible().ref_at(1, 0).get_name() == row.text
    view.set_search_results({})
    pump()
    assert view.get_tooltip_column() == TreeColumn.TOOLTIP and view.row_expanded(parent)
