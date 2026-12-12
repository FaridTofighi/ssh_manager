"""Construction avoids disposable widgets without changing configuration behavior."""

from unittest import mock

import pytest

from tests.gtk_window_fixture import WindowSandbox, display_available


pytestmark = pytest.mark.skipif(not display_available(), reason="needs a display")


@pytest.fixture
def sandbox():
    owner = WindowSandbox(store=True)
    yield owner
    owner.close()


def test_plain_settings_page_keeps_header_and_default_navigation(sandbox):
    from gi.repository import Gtk
    from ophion.gtkui.dialogs.settings_layout import SettingsPageLayout

    layout = SettingsPageLayout()
    try:
        page = layout.new_page("synthetic", "Synthetic title", "Full description")
        children = page.body.get_children()
        assert len(children) == 2
        heading, description = children
        assert heading.get_text() == "Synthetic title"
        assert heading.get_style_context().has_class("title-1")
        assert description.get_text() == "Full description"
        assert description.get_line_wrap()
        assert description.get_style_context().has_class("section-description")
        control = Gtk.Entry(text="retained draft")
        assert page.append(control) is control
        row = layout._rows["synthetic"]
        assert row.get_child().get_text() == "Synthetic title"
        assert layout.page("synthetic") is page
        assert layout._sidebar.get_selected_row() is row
        assert page.get_policy() == (Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        without_description = layout.new_page("second", "Second title")
        assert [child.get_text() for child in without_description.body.get_children()] == ["Second title"]
    finally:
        layout.destroy()


@pytest.mark.parametrize("kind", ["settings", "host"])
def test_configuration_builds_only_final_headers_and_navigation(sandbox, kind):
    from ophion.gtkui.dialogs import settings_layout
    from ophion.gtkui.dialogs.host_layout import HostLayout
    from ophion.gtkui.dialogs.preferences_layout import PreferencesLayout

    layout = HostLayout() if kind == "host" else PreferencesLayout()
    first, second = ("general", "tags") if kind == "host" else ("appearance", "terminal")
    try:
        with mock.patch.object(settings_layout, "_page_header", wraps=settings_layout._page_header) as header, \
                mock.patch.object(settings_layout.SettingsPageLayout, "_navigation_row",
                                  wraps=settings_layout._page_navigation_row) as plain_row:
            page = layout.new_page(first, "Synthetic title", "Full description")
            layout.new_page(second, "Second title", "Second description")
        header.assert_not_called()
        plain_row.assert_not_called()
        assert isinstance(page, settings_layout.SettingsPage)
        assert page.body.get_children() == []
        assert layout.heading.get_text() == "Synthetic title"
        assert layout.description.get_text() == "Full description"
        row = layout._rows[first]
        image, title = row.get_child().get_children()
        assert image.get_icon_name()[0] == layout.page_metadata[first][1]
        assert title.get_text() == "Synthetic title"
        assert row.get_accessible().get_name() == "Synthetic title"
        assert row.get_tooltip_text() == "Synthetic title"
        layout.show_all()
        group_header = row.get_header()
        assert group_header.get_text() == layout.page_groups[0].upper()
        layout._sidebar.invalidate_headers()
        assert row.get_header() is group_header
        layout.show_page(second)
        assert layout.heading.get_text() == "Second title"
        assert layout.description.get_text() == "Second description"
    finally:
        layout.destroy()


def test_dynamic_navigation_sorts_and_filters_without_replacing_draft(sandbox):
    from gi.repository import Gtk
    from ophion.gtkui.dialogs.preferences_layout import PreferencesLayout

    layout = PreferencesLayout()
    shown = []
    layout.on_page_shown.append(shown.append)
    try:
        first = layout.new_page("appearance", "Appearance", "Look and feel")
        draft = Gtk.Entry(text="synthetic-private-value")
        first.append(draft)
        for page_id, title in (("environments", "Environments"), ("connection", "Connection"),
                               ("terminal", "Terminal")):
            layout.new_page(page_id, title)
        layout.show_all()
        assert [row.page_id for row in layout._sidebar.get_children()] == [
            "appearance", "terminal", "connection", "environments"]
        assert layout.page_ids == ["appearance", "environments", "connection", "terminal"]
        assert shown[0] == "appearance"
        assert layout._sidebar.get_selected_row() is layout._rows["appearance"]
        layout.search.set_text("synthetic-private-value")
        layout._search_changed(layout.search)
        assert layout.empty.get_visible()
        assert layout.page("appearance") is first
        assert draft.get_text() == "synthetic-private-value"
        layout.search.set_text("terminal")
        layout._search_changed(layout.search)
        layout._activate_search(layout.search)
        assert layout._sidebar.get_selected_row() is layout._rows["terminal"]
        assert layout._rows["terminal"].get_header().get_text() == layout.page_groups[0].upper()
        layout.show_page("appearance")
        assert layout.search.get_text() == ""
        assert draft.get_parent() is first.body
        assert draft.get_text() == "synthetic-private-value"
        layout.new_page("secrets", "Secrets", "Policy")
        layout.show_all()
        assert [row.page_id for row in layout._sidebar.get_children()] == [
            "appearance", "terminal", "connection", "secrets", "environments"]
        assert layout._rows["connection"].get_header().get_text() == layout.page_groups[1].upper()
        assert layout._rows["secrets"].get_header() is None
        layout.set_page_visible("connection", False)
        layout._search_changed(layout.search)
        assert layout._rows["secrets"].get_header().get_text() == layout.page_groups[1].upper()
        layout.set_page_visible("connection", True)
        layout._search_changed(layout.search)
        assert layout._rows["secrets"].get_header() is None
    finally:
        layout.destroy()


@pytest.mark.parametrize("mode", ["new", "ssh", "rdp", "copy"])
def test_host_pages_and_values_are_retained_across_navigation(sandbox, mode):
    from ophion.config import HostEntry
    from ophion.gtkui.dialogs.host_layout import HostLayout

    host = None if mode == "new" else HostEntry(
        "synthetic-host", {"hostname": "192.0.2.10", "user": "synthetic"},
        id="synthetic-id", protocol="rdp" if mode == "rdp" else "ssh")
    dialog = sandbox.window.hosts.host_dialog(host, for_copy=mode == "copy")
    try:
        layout = dialog.layout
        assert set(layout.page_ids) == set(HostLayout.page_metadata)
        pages = {name: layout.page(name) for name in layout.page_ids}
        alias = dialog.alias_entry
        alias.set_text("draft-host")
        dialog.hostname_entry.set_text("192.0.2.20")
        for page_id in layout.page_ids:
            if layout.page_visible(page_id):
                layout.show_page(page_id)
                assert layout.page(page_id) is pages[page_id]
                assert layout.heading.get_text() == pages[page_id].title
        assert dialog.alias_entry is alias
        assert alias.get_text() == "draft-host"
        assert dialog.hostname_entry.get_text() == "192.0.2.20"
        assert layout.page_visible("rdp") == (mode == "rdp")
        assert layout.page_visible("connection") == (mode != "rdp")
        assert dialog.build_host("Synthetic", "").id == ("" if mode in {"new", "copy"} else host.id)
    finally:
        dialog.destroy()
