"""Configurable native configuration shell with Settings defaults.

Pages retain their native widgets while navigation changes, so unsaved edits
are not rebuilt. HostLayout supplies host-specific navigation metadata.
"""

from __future__ import annotations

import warnings
from typing import Callable, Optional

from gi.repository import Gdk, Gtk, Pango

from ..i18n import _
from ..theme.density import active
from ..theme.settings import geometry
from ..widgets.icon_button import set_accessible_name
from .base import BaseDialog
from .settings_layout import SettingsPage, SettingsPageLayout


# Static search metadata only: never inspect entry contents or credential values.
PAGES = {
    "appearance": (0, "applications-graphics-symbolic", "theme accent color colour density font tab label"),
    "terminal": (0, "utilities-terminal-symbolic", "font cursor colors mouse clipboard shell zoom"),
    "shortcuts": (0, "input-keyboard-symbolic", "keyboard shortcuts bindings hotkeys"),
    "connection": (1, "network-wired-symbolic", "timeouts latency backend authentication banner paramiko"),
    "ssh_security": (1, "security-high-symbolic", "host keys algorithms ciphers key exchange trust"),
    "secrets": (1, "changes-prevent-symbolic", "plaintext passwords rotation reminders policy"),
    "security": (1, "dialog-password-symbolic", "master password unlock recovery credentials ssh agent keys"),
    "file_transfer": (2, "folder-download-symbolic", "download upload ftp ftps sftp overwrite hidden files limits"),
    "remote_desktop": (2, "video-display-symbolic", "rdp freerdp engine binary diagnostics sessions"),
    "git": (2, "folder-remote-symbolic", "repository watch git sync interval"),
    "audit": (2, "document-open-recent-symbolic", "logging audit file path"),
    "inventory": (2, "drive-harddisk-symbolic", "inventory database backup location export"),
    "environments": (2, "view-list-symbolic", "environment registry badges aliases protected safety colors"),
}
GROUPS = (_("Personalization"), _("Connections"), _("Workspace"))


def _label(text: str, style: str = "") -> Gtk.Label:
    label = Gtk.Label(label=text, xalign=0)
    label.set_line_wrap(True)
    label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    label.set_max_width_chars(50)
    if style:
        label.get_style_context().add_class(style)
    return label


class _ConfigurationPage(SettingsPage):
    """Configuration pages use the shell's persistent title and description."""

    _inline_header = False


class PreferencesLayout(SettingsPageLayout):
    """Native Settings shell; no persistence or page business rules."""

    page_metadata = PAGES
    page_groups = GROUPS
    navigation_title = _("Settings")
    navigation_subtitle = _("Make Ophion your own")
    navigation_status = _("Preferences for this device")
    navigation_icon = "preferences-system-symbolic"
    search_hint = _("Search settings…")
    search_name = _("Search settings")
    empty_message = _("No settings found. Try another search.")
    close_label = _("Close settings")
    clean_status = _("Changes apply when saved")
    reset_visible = True

    def __init__(self) -> None:
        super().__init__()
        # Reuse the original navigation/stack identities and public API.
        nav_scroller = self.get_children()[0]
        self.remove(nav_scroller)
        self.remove(self._stack)
        self._sidebar.get_style_context().remove_class("settings-sidebar")
        nav_scroller.get_style_context().remove_class("settings-sidebar")
        self._sidebar.set_size_request(-1, -1)
        self.navigation = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        self.navigation.get_style_context().add_class("preferences-navigation")
        self.navigation.set_size_request(geometry(active()).navigation, -1)
        title = Gtk.Box(spacing=10)
        title.pack_start(Gtk.Image.new_from_icon_name(self.navigation_icon, Gtk.IconSize.LARGE_TOOLBAR),
                         False, False, 0)
        words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        self.title_label = _label(self.navigation_title, "settings-page-title")
        words.pack_start(self.title_label, False, False, 0)
        words.pack_start(_label(self.navigation_subtitle, "settings-status"), False, False, 0)
        title.pack_start(words, True, True, 0)
        self.navigation.pack_start(title, False, False, 0)
        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text(self.search_hint)
        set_accessible_name(self.search, self.search_name)
        self.search.set_width_chars(14)
        self.search.connect("search-changed", self._search_changed)
        self.search.connect("activate", self._activate_search)
        self.search.connect("key-press-event", self._search_key)
        self.navigation.pack_start(self.search, False, False, 0)
        self.empty = _label(self.empty_message, "settings-status")
        self.empty.set_width_chars(1)
        self.empty.set_max_width_chars(20)
        self.empty.set_no_show_all(True)
        self.navigation.pack_start(self.empty, False, False, 0)
        self.navigation.pack_start(nav_scroller, True, True, 0)
        self.navigation.pack_end(_label(self.navigation_status, "settings-status"), False, False, 0)
        self.pack_start(self.navigation, False, False, 0)
        self.main = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.main.get_style_context().add_class("settings-main")
        self.header = Gtk.Box(spacing=12)
        self.header.get_style_context().add_class("settings-header")
        titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.category = _label("", "settings-eyebrow")
        self.heading = _label("", "settings-heading")
        self.description = _label("", "settings-status")
        for label in (self.category, self.heading, self.description):
            titles.pack_start(label, False, False, 0)
        self.header.pack_start(titles, True, True, 0)
        close = Gtk.Button.new_from_icon_name("window-close-symbolic", Gtk.IconSize.BUTTON)
        close.set_valign(Gtk.Align.START)
        close.set_tooltip_text(self.close_label)
        set_accessible_name(close, self.close_label)
        close.connect("clicked", self._close)
        self.header.pack_end(close, False, False, 0)
        self.main.pack_start(self.header, False, False, 0)
        self._stack.set_hhomogeneous(False)
        self._stack.set_vhomogeneous(False)
        self.main.pack_start(self._stack, True, True, 0)
        self.error = _label("", "form-error")
        self.error.set_no_show_all(True)
        self.error.set_margin_start(geometry(active()).page_padding)
        self.error.set_margin_end(geometry(active()).page_padding)
        self.main.pack_start(self.error, False, False, 0)
        self.footer = Gtk.Box(spacing=10)
        self.footer.get_style_context().add_class("settings-footer")
        self._reset_actions: dict[str, tuple[str, Callable[[], None]]] = {}
        self.reset_button = Gtk.Button.new_with_mnemonic(_("_Reset…"))
        self.reset_button.connect("clicked", self._reset)
        self.reset_button.set_sensitive(False)
        self.reset_button.set_tooltip_text(_("This page has no reset operation."))
        self.reset_button.set_no_show_all(not self.reset_visible)
        self.reset_button.set_visible(self.reset_visible)
        self.reset_button.set_can_focus(self.reset_visible)
        self.footer.pack_start(self.reset_button, False, False, 0)
        self.status = _label(self.clean_status, "settings-status")
        self.footer.pack_start(self.status, True, True, 0)
        self.main.pack_end(self.footer, False, False, 0)
        self.pack_start(self.main, True, True, 0)
        self._sidebar.set_filter_func(self._matches)
        self._sidebar.set_sort_func(self._sort)
        self._sidebar.set_header_func(self._group_header)
        self._descriptions: dict[str, str] = {}
        self._geometry = geometry(active())
        self.connect("style-updated", self._density_changed)

    def new_page(self, page_id: str, title: str, description: str = "") -> SettingsPage:
        self._descriptions[page_id] = description
        page = _ConfigurationPage(page_id, title, description)
        page.body.set_border_width(geometry(active()).page_padding)
        page.body.set_spacing(geometry(active()).gap)
        return self.add_page(page)

    def add_page(self, page: SettingsPage) -> SettingsPage:
        return super().add_page(page)

    def _navigation_row(self, page: SettingsPage) -> Gtk.ListBoxRow:
        row = Gtk.ListBoxRow()
        row.page_id = page.page_id
        content = Gtk.Box(spacing=10)
        group, icon, _keywords = self.page_metadata.get(
            page.page_id, (len(self.page_groups) - 1, "preferences-system-symbolic", ""))
        order = list(self.page_metadata)
        row.settings_order = order.index(page.page_id) if page.page_id in order else len(order)
        row.settings_group = self.page_groups[group]
        content.pack_start(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON), False, False, 0)
        label = _label(page.title)
        label.set_max_width_chars(20)
        content.pack_start(label, True, True, 0)
        row.add(content)
        set_accessible_name(row, page.title)
        row.set_tooltip_text(page.title)
        return row

    def show_page(self, page_id: str) -> None:
        if page_id in self._pages:
            self.search.set_text("")
            self._sidebar.invalidate_filter()
        super().show_page(page_id)

    def _on_row_selected(self, listbox: Gtk.ListBox, row: Optional[Gtk.ListBoxRow]) -> None:
        super()._on_row_selected(listbox, row)
        if row is not None and hasattr(self, "heading"):
            page = self._pages[row.page_id]
            self.heading.set_text(page.title)
            group = self.page_metadata.get(row.page_id, (len(self.page_groups) - 1, "", ""))[0]
            self.category.set_text(self.page_groups[group].upper())
            self.description.set_text(self._descriptions.get(row.page_id, ""))
            self._update_reset()

    def _matches(self, row: Gtk.ListBoxRow) -> bool:
        group, _icon, keywords = self.page_metadata.get(row.page_id, (len(self.page_groups) - 1, "", ""))
        query = self.search.get_text().strip().casefold()
        page = self._pages.get(row.page_id)
        title = page.title if page is not None else row.page_id
        return query in " ".join((title, self.page_groups[group], keywords)).casefold()

    def _search_changed(self, _entry: Gtk.SearchEntry) -> None:
        self._sidebar.invalidate_filter()
        matches = [row for pid, row in self._rows.items() if self.page_visible(pid) and self._matches(row)]
        self.empty.set_visible(not matches)
        self._sidebar.invalidate_headers()

    def _activate_search(self, _entry: Gtk.SearchEntry) -> None:
        rows = [row for row in self._sidebar.get_children()
                if row.get_child_visible() and row.get_visible()]
        if rows:
            self._sidebar.select_row(rows[0])
            rows[0].grab_focus()

    def _search_key(self, _entry: Gtk.SearchEntry, event: Gdk.EventKey) -> bool:
        if event.keyval == Gdk.KEY_Down:
            self._activate_search(self.search)
            return True
        return False

    @staticmethod
    def _sort(left: Gtk.ListBoxRow, right: Gtk.ListBoxRow) -> int:
        return getattr(left, "settings_order", 0) - getattr(right, "settings_order", 0)

    @staticmethod
    def _group_header(row: Gtk.ListBoxRow, before: Optional[Gtk.ListBoxRow]) -> None:
        group = getattr(row, "settings_group", None)
        previous = getattr(before, "settings_group", None)
        if group is None or group == previous:
            row.set_header(None)
        else:
            header = row.get_header()
            if isinstance(header, Gtk.Label) and header.get_text() == group.upper():
                return
            label = _label(group.upper(), "settings-eyebrow")
            label.set_margin_top(14)
            label.set_margin_bottom(8)
            label.set_margin_start(10)
            row.set_header(label)

    def _close(self, _button: Gtk.Button) -> None:
        window = self.get_toplevel()
        if isinstance(window, Gtk.Dialog):
            window.response(Gtk.ResponseType.CANCEL)

    def mount_footer(self, dialog: Gtk.Dialog) -> None:
        """Keep GTK's registered response buttons, in the fixed main-column footer."""
        if isinstance(dialog, BaseDialog):
            dialog.use_owned_scrolling()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            area = dialog.get_action_area()
        area.get_parent().remove(area)
        for setter in (area.set_margin_start, area.set_margin_end, area.set_margin_bottom):
            setter(0)
        self.footer.pack_end(area, False, False, 0)

    def set_dirty(self, dirty: bool) -> None:
        self.status.set_text(_("Unsaved changes") if dirty else self.clean_status)

    def set_error(self, message: str) -> None:
        self.error.set_text(message)
        self.error.set_visible(bool(message))

    def set_reset_action(self, page_id: str, description: str, action: Callable[[], None]) -> None:
        """Expose an existing page reset with an explicit scope, never a global reset."""
        self._reset_actions[page_id] = (description, action)
        self._update_reset()

    def _update_reset(self) -> None:
        action = self._reset_actions.get(self.current_page or "")
        self.reset_button.set_sensitive(action is not None)
        self.reset_button.set_tooltip_text(action[0] if action else _("This page has no reset operation."))

    def _reset(self, _button: Gtk.Button) -> None:
        action = self._reset_actions.get(self.current_page or "")
        if action:
            action[1]()

    def _density_changed(self, _widget: Gtk.Widget) -> None:
        current = geometry(active())
        if current == self._geometry:
            return
        self._geometry = current
        self.navigation.set_size_request(current.navigation, -1)
        for page in self._pages.values():
            page.body.set_border_width(current.page_padding)
            page.body.set_spacing(current.gap)
