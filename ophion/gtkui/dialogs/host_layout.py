"""Host configuration metadata for the shared native Settings shell.

Protocol availability, lazy builders and persistence belong to HostDialog.
Search examines only this static navigation metadata, never field values.
"""

from __future__ import annotations

from gi.repository import Gtk

from ..i18n import _
from .preferences_layout import PreferencesLayout


class HostLayout(PreferencesLayout):
    """Grouped host navigation with existing page identities and response actions."""

    page_groups = (_("Host"), _("Connection"), _("Protocol"), _("Advanced"))
    page_metadata = {
        "general": (0, "network-server-symbolic", "name alias address hostname protocol port username"),
        "tags": (0, "tag-symbolic", "tags labels environment owner service search filters"),
        "notes": (0, "document-edit-symbolic", "notes description comments"),
        "connection": (1, "network-wired-symbolic", "ssh identity key jump proxy agent forwarding"),
        "credentials": (1, "dialog-password-symbolic", "authentication username password credential profile session defaults"),
        "transfer": (2, "folder-download-symbolic", "file transfer ftp ftps sftp paths passive tls"),
        "rdp": (2, "video-display-symbolic", "remote desktop engine domain authentication"),
        "rdp_display": (2, "video-display-symbolic", "remote desktop display input resolution keyboard clipboard"),
        "rdp_devices": (2, "drive-harddisk-symbolic", "remote desktop shared folders devices audio drives printers"),
        "rdp_connection": (2, "network-wired-symbolic", "remote desktop gateway network performance reconnect"),
        "ssh_options": (3, "utilities-terminal-symbolic", "ssh raw options advanced"),
        "forwarding": (3, "network-workgroup-symbolic", "ssh tunnels port forwarding local remote dynamic"),
        "permissions": (3, "changes-prevent-symbolic", "permissions viewing connecting editing access"),
    }
    navigation_subtitle = _("Connection details and preferences")
    navigation_status = _("Configuration for this host")
    navigation_icon = "network-server-symbolic"
    search_hint = _("Search host settings…")
    search_name = _("Search host settings")
    empty_message = _("No host settings found. Try another search.")
    close_label = _("Close host configuration")
    reset_visible = False

    def __init__(self, title: str = "") -> None:
        self.navigation_title = title or _("Host configuration")
        super().__init__()

    def mount_footer(self, dialog: Gtk.Dialog) -> None:
        super().mount_footer(dialog)
        self._sync_title(dialog)
        handler = dialog.connect("notify::title", self._sync_title)
        self.connect("destroy", lambda _widget: dialog.disconnect(handler)
                     if dialog.handler_is_connected(handler) else None)

    def _sync_title(self, dialog: Gtk.Dialog, _property=None) -> None:
        self.title_label.set_text(dialog.get_title() or self.navigation_title)

    def set_page_visible(self, page_id: str, visible: bool) -> None:
        super().set_page_visible(page_id, visible)
        self._search_changed(self.search)
