"""Native Sidebar controls and entry routing with a synthetic result model."""
import os

import pytest

from tests.test_sidebar_resize import frames

pytestmark = pytest.mark.skipif(not os.environ.get("DISPLAY"), reason="requires a GTK display")


@pytest.fixture
def scene():
    from gi.repository import Gtk

    from ophion.gtkui.views.sidebar import SidebarView

    window = Gtk.Window()
    model = Gtk.ListStore(str)
    for host in ("web-primary", "web-backup"):
        model.append([host])
    tree = Gtk.TreeView(model=model)
    tree.append_column(Gtk.TreeViewColumn("Host", Gtk.CellRendererText(), text=0))
    sidebar = SidebarView(tree)
    window.add(sidebar)
    window.show_all()
    window.present()
    frames(window)
    yield window, sidebar, sidebar.search_controls
    window.destroy()


def press(window, key):
    from gi.repository import Gdk, Gtk
    display = window.get_display()
    found, entries = Gdk.Keymap.get_for_display(display).get_entries_for_keyval(key)
    assert found
    for kind in (Gdk.EventType.KEY_PRESS, Gdk.EventType.KEY_RELEASE):
        event = Gdk.Event.new(kind)
        event.key.window = window.get_window()
        event.key.keyval = key
        event.key.hardware_keycode = entries[0].keycode
        event.set_device(display.get_default_seat().get_keyboard())
        Gtk.main_do_event(event)


def test_search_count_error_options_and_return(scene):
    from gi.repository import Gdk

    window, sidebar, controls = scene
    assert not controls.get_mapped()
    sidebar.search_entry.set_text("web")
    controls.update(True, 2, "", False)
    sidebar.set_inventory_view("favorites")
    sidebar.set_host_count(19)
    assert sidebar.title_label.get_text() == "Search Results" and sidebar.add_host_button.get_mapped()
    assert sidebar.count_chip.get_accessible().get_name() == "2 matching hosts"
    changed = []
    controls.on_change = lambda: changed.append((controls.exact, controls.tree_mode))
    controls.set_options(True, True)
    assert controls.exact and controls.tree_mode and not changed
    for button in (controls.list_button, controls.exact_button):
        button.grab_focus()
        press(window, Gdk.KEY_space)
        frames(window)
    assert changed == [(True, False), (False, False)]
    controls.update(True, 0, "Unknown field <example>", False)
    assert controls.error.get_text() == "Unknown field <example>" and controls.error.get_mapped()
    controls.help_button.set_active(True)
    frames(window)
    help_popover = controls.help_button.get_popover()
    assert help_popover.get_mapped()
    help_text = help_popover.get_child().get_text()
    assert all(example in help_text for example in (
        "ip:192.0.2.1", "hostname:web.example", "name:web", "alias:backup", "group:servers",
        'env:"Disaster Recovery"', "tag:prod", "user:ops", "protocol:ssh"))
    assert controls.help_button.get_accessible().get_name() == "Search help"
    assert [button.get_accessible().get_name() for button in
            (controls.list_button, controls.tree_button, controls.exact_button)] == [
                "List results", "Tree results", "Exact match"]
    controls.help_button.set_active(False)
    controls.update(False, 0, "", True)
    returned = []
    controls.on_return = lambda: returned.append(True)
    controls.return_button.clicked()
    assert returned == [True] and controls.return_button.get_mapped()
    assert sidebar.title_label.get_text() == "Favorites" and sidebar._add_host_label.get_mapped()
    controls.update(False, 0, "", False)
    window.show_all()
    assert not controls.get_mapped()


def test_clear_empty_query_preserves_filter_and_scope(scene):
    _, sidebar, controls = scene
    sidebar.set_inventory_view("tags")
    sidebar.set_filter_text("tag:prod")
    sidebar.search_entry.set_text("missing")
    controls.update(True, 0, "", False)
    sidebar.set_page("no-results")
    sidebar.no_results.primary_button.clicked()
    assert sidebar.search_text == ""
    assert sidebar.filter_text == "tag:prod"
    controls.update(False, 0, "", False)
    assert sidebar.title_label.get_text() == "Tags"


def test_entry_routes_only_current_selected_result(scene):
    from gi.repository import Gdk

    window, sidebar, controls = scene
    tree = sidebar.tree_view
    entry = sidebar.search_entry
    entry.set_text("web")
    entry.grab_focus()
    controls.update(True, 2, "", False)
    activated = []
    tree.connect("row-activated", lambda _, path, col: activated.append(str(path)))
    tree.get_selection().unselect_all()

    press(window, Gdk.KEY_Return)
    assert entry.has_focus() and not activated
    press(window, Gdk.KEY_Down)
    assert tree.has_focus()
    tree.set_cursor(1)
    entry.grab_focus()
    press(window, Gdk.KEY_KP_Enter)
    assert activated == ["1"]
    entry.set_text("pending query")
    press(window, Gdk.KEY_Return)
    assert activated == ["1"]
    pending = []
    def rebuild(text):
        pending.append(text)
        controls.update(True, 2, "", False)

    sidebar.on_search_changed = rebuild
    press(window, Gdk.KEY_Down)
    assert pending == ["pending query"] and tree.has_focus() and activated == ["1"]
    entry.grab_focus()
    press(window, Gdk.KEY_Escape)
    assert not sidebar.search_text and entry.has_focus()


@pytest.mark.parametrize(("density", "theme"), [("compact", "dark"), ("comfortable", "light")])
def test_controls_fit_minimum_content_width(density, theme):
    from gi.repository import Gdk

    from ophion.gtkui.theme.loader import ThemeMode, get_theme_manager
    from tests.gtk_window_fixture import WindowSandbox

    sandbox = WindowSandbox()
    window = sandbox.window
    previous = window.density, get_theme_manager().font_pt, get_theme_manager().mode
    try:
        window.set_density(density)
        window._apply_ui_font(14)
        window._apply_theme_mode(ThemeMode(theme))
        window.resize(800, 600)
        window.show()
        sidebar = window._sidebar
        controls = sidebar.search_controls
        frames(window)
        sidebar.search_entry.set_text("web")
        window.tree.rebuild()
        controls.update(True, 1032, "", False)
        frames(window)
        window._paned.set_position(sidebar.rail_width + sidebar._content_minimum)
        frames(window)
        assert sidebar.content.get_allocated_width() == sidebar._content_minimum
        assert controls.get_preferred_width()[0] <= sidebar._content_minimum
        heading = sidebar.title_label
        assert not heading.get_layout().is_ellipsized()
        assert heading.get_layout().get_pixel_size()[1] <= heading.get_allocated_height()
        assert sidebar.add_host_button.get_mapped() and sidebar.add_host_button.get_can_focus()
        assert sidebar.search_entry.get_icon_name(1) == "edit-clear-symbolic"
        assert sidebar.search_entry.get_icon_sensitive(1)
        sidebar.add_host_button.grab_focus()
        assert window.get_focus() == sidebar.add_host_button
        added = []
        sidebar.on_add_host = lambda: added.append(True)
        press(window, Gdk.KEY_space)
        assert added == [True]
        assert sidebar._search_row.get_preferred_width()[0] <= sidebar._content_minimum
        assert controls.help_button.get_mapped()
        for button in (controls.exact_button,
                       controls.list_button, controls.tree_button):
            x, y = button.translate_coordinates(controls, 0, 0)
            assert button.get_mapped() and x >= 0 and y >= 0
            assert x + button.get_allocated_width() <= controls.get_allocated_width()
            assert y + button.get_allocated_height() <= controls.get_allocated_height()
        sidebar.set_page("no-results")
        controls.update(True, 0, "Close the quotation marks.", False)
        frames(window)
        clear = sidebar.no_results.primary_button
        x, y = clear.translate_coordinates(window, 0, 0)
        assert clear.get_mapped() and x >= 0 and y >= 0
        assert x + clear.get_allocated_width() <= sidebar.get_allocated_width()
        assert y + clear.get_allocated_height() < window.get_allocated_height()
    finally:
        window.set_density(previous[0])
        window._apply_ui_font(previous[1])
        window._apply_theme_mode(previous[2])
        sandbox.close()
