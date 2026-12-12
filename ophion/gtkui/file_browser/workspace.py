"""File-workspace chrome composed around the existing session and transfer services."""
from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Pango  # noqa: E402

from ...transfer.engine import FINISHED  # noqa: E402
from ..constants import Icons  # noqa: E402
from ..i18n import _, ngettext  # noqa: E402
from ..theme import density  # noqa: E402
from ..theme.tokens import ConnectionStatus, Size, Space  # noqa: E402
from ..widgets.icon_button import IconMenuButton, IconToggleButton, set_accessible_name  # noqa: E402
from ..widgets.icons import make_icon  # noqa: E402
from .presentation_state import security_presentation, transfer_availability  # noqa: E402


class WorkspaceHeader(Gtk.Box):
    """Protocol policy and workspace tools; Host identity belongs to the remote pane."""

    def __init__(self, tab) -> None:
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL)
        self.get_style_context().add_class("file-browser-header")
        self.protocol_label = Gtk.Label(label=tab.protocol.upper())
        self.protocol_label.get_style_context().add_class("file-protocol-badge")
        self.pack_start(self.protocol_label, False, False, 0)
        self.security_icon_box = Gtk.Box()
        self.security_label = Gtk.Label(xalign=0)
        self.security_label.set_ellipsize(Pango.EllipsizeMode.END)
        self.security_label.set_max_width_chars(24)
        self.security_label.get_style_context().add_class("file-security-label")
        self.pack_start(self.security_icon_box, False, False, 0)
        self.pack_start(self.security_label, True, True, 0)
        self.remote_only = IconToggleButton(Icons.SIDEBAR, _("Show only the server's files"), tab._set_remote_only)
        self.bookmarks_button = IconMenuButton("user-bookmarks-symbolic", _("Bookmarks and recent folders"))
        self.bookmarks_button.connect("toggled", tab._on_bookmarks_toggled)
        self.transfers_toggle = IconToggleButton(Icons.TRANSFER, _("Transfers"),
                                                 lambda active: tab.panel.set_reveal_child(active))
        self.transfers_toggle.set_label(_("Transfers"))
        self.log_toggle = IconToggleButton(Icons.ACTIVITY, _("Connection log"), tab._set_log_visible)
        for button in (self.bookmarks_button, self.log_toggle, self.transfers_toggle, self.remote_only):
            self.pack_start(button, False, False, 0)
        density.add_listener(self._apply_density)
        self.connect("destroy", lambda *_: density.remove_listener(self._apply_density))
        self._apply_density()

    def _apply_density(self, _tokens=None) -> None:
        self.set_spacing(Space.S)
        for side in ("start", "end"):
            getattr(self, f"set_margin_{side}")(Space.M)
        for side in ("top", "bottom"):
            getattr(self, f"set_margin_{side}")(Space.S)
        for button in (self.remote_only, self.transfers_toggle, self.log_toggle):
            button.get_image().set_pixel_size(Size.ICON)
        self.bookmarks_button.get_child().set_pixel_size(Size.ICON)
        for image in self.security_icon_box.get_children():
            image.set_pixel_size(Size.ICON)


def update_security(tab) -> str:
    display = security_presentation(tab.protocol, tab.settings.tls_verify,
                                    tab.status is ConnectionStatus.CONNECTED, tab.server)
    tab.security_label.set_text(display.text)
    tab.security_label.set_tooltip_text(display.tooltip)
    context = tab.security_label.get_style_context()
    for css in ("level-warning", "level-success"):
        context.remove_class(css)
    if display.kind == "plain":
        context.add_class("level-warning")
    for child in tab.security_icon_box.get_children():
        child.destroy()
    image = make_icon(display.icon, Size.ICON)
    tab.security_icon_box.pack_start(image, False, False, 0)
    image.show()
    set_accessible_name(tab.security_label, display.tooltip)
    return display.kind


def sync_transfer_actions(tab) -> None:
    if not hasattr(tab, "local_pane"):
        return
    local, remote = tab.local_pane, tab.remote_pane
    upload, download = transfer_availability(local.connected, tab.status is ConnectionStatus.CONNECTED,
                                            remote.read_only, local.current_path, remote.current_path)
    local.set_transfer_available(upload)
    remote.set_transfer_available(download)


def bind_presentation(tab) -> None:
    tab.local_pane.set_identity(_("Local"), _("This computer"))
    tab.remote_pane.set_identity(_("Remote"), tab.host.alias)
    tab.paned.get_style_context().add_class("file-browser-split")
    tab.local_pane.show_all()
    tab.local_pane.set_no_show_all(True)
    tab.panel.connect("notify::reveal-child",
                      lambda panel, _pspec: tab.transfers_toggle.set_active(panel.get_reveal_child()))
    sync_transfer_actions(tab)


def update_transfer_summary(tab) -> None:
    count = sum(job.state not in FINISHED for job in tab.queue.jobs)
    text = _("Transfers") + (f" · {count}" if count else "")
    tab.transfers_toggle.set_label(text)
    description = ngettext("{n} active transfer", "{n} active transfers", count).format(n=count)
    set_accessible_name(tab.transfers_toggle, description)
