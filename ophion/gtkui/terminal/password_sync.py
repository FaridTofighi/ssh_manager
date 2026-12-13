"""Native-session manual fallback. Output is advisory; it never authorizes a write."""
from __future__ import annotations

from dataclasses import dataclass
import weakref

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from ... import credential_sync  # noqa: E402
from ..controllers.credentials_controller import CredentialController  # noqa: E402
from ..dialogs.credential_sync import CredentialSyncDialog  # noqa: E402
from ..i18n import _  # noqa: E402
from ..theme.tokens import ConnectionStatus  # noqa: E402


def reported_change(text: str) -> bool:
    """Recognize the example only as an untrusted advisory, never as remote proof."""
    value = text.lower().replace("\r", "")
    if "password has expired" not in value or "log in again" not in value:
        return False
    position = 0
    for phrase in ("changing password for", "current password:", "new password:",
                   "retype new password:", "passwd: password updated successfully"):
        index = value.find(phrase, position)
        if index < 0:
            return False
        position = index + len(phrase)
    return True


@dataclass(frozen=True, repr=False)
class Context:
    snapshot: credential_sync.Snapshot
    store: object
    service: CredentialController
    username: str
    remote: str
    generation: object


class SessionSync:
    """No candidate survives disconnect: manual entry happens in an app-owned dialog."""

    def __init__(self, tab) -> None:
        self.tab = weakref.ref(tab)
        self.context: Context | None = None
        self.generation = object()
        self.dialog: CredentialSyncDialog | None = None
        self.button = Gtk.Button.new_with_mnemonic(_("_Update saved credential…"))
        self.button.set_halign(Gtk.Align.START)
        self.button.set_no_show_all(True)
        self.button.hide()
        content = tab._banner.get_content_area()
        content.set_orientation(Gtk.Orientation.VERTICAL)
        content.pack_start(self.button, False, False, 0)
        self.button.connect("clicked", self.open)
        tab.connect("status-changed", self.refresh)
        tab.connect("destroy", self.destroyed)
        tab._terminal.connect("contents-changed", self.refresh)

    def begin(self) -> None:
        if self.dialog is not None:
            self.dialog.destroy()
        tab = self.tab()
        previous = self.context
        if tab is not None and previous is not None:
            if not credential_sync.unchanged(previous.service.credential_store, previous.snapshot):
                tab._session_password = None
        self.context = None
        self.generation = object()
        self.button.hide()

    def capture(self, password: str | None) -> None:
        tab = self.tab()
        if (tab is None or tab.host.protocol != "ssh"
                or tab._password_source not in {"credential", "host"} or not password):
            return
        service = tab._password_service
        if not isinstance(service, CredentialController) or not tab._resolution.credential_id:
            return
        try:
            snapshot = credential_sync.capture(service.credential_store, tab._resolution.credential_id,
                                               expected_password=password)
        except credential_sync.CredentialSyncError:
            return  # unsupported/locked stores never acquire a synchronization operation
        if snapshot is not None:
            hostname, port, username = service.host_connection_params(tab.host)
            if snapshot.username and snapshot.username != username:
                return  # a live tab may retain an older resolved authentication username
            self.context = Context(snapshot, service.credential_store, service, username,
                                   f"{hostname}:{port}", self.generation)

    def refresh(self, *_args) -> None:
        tab = self.tab()
        if tab is None or getattr(tab, "_destroyed", False):
            return
        ended = _ended(tab)
        self.button.set_visible(ended and self.context is not None)
        if ended and self.context is not None:
            reported = reported_change(tab._terminal_tail(tab._terminal))
            self.button.set_tooltip_text(_(
                "The terminal reports a password change; Ophion cannot verify it. Update manually after independent confirmation."
                if reported else "Manually update the credential used for this connection after verifying the remote change."))

    def open(self, *_args) -> None:
        tab, context = self.tab(), self.context
        if context is None or not _ended(tab):
            return
        if self.dialog is not None:
            self.dialog.present()
            return
        parent = tab._parent_window()
        if not isinstance(parent, Gtk.Window):
            return

        def save(password: str) -> str | None:
            if context.generation is not self.generation or getattr(parent, "closing", False):
                return _("This connection was replaced or the application is closing. Nothing was saved.")
            try:
                credential_sync.apply(context.service.credential_store, context.snapshot, password)
            except credential_sync.CredentialConflictError:
                return _("The saved credential changed or was deleted. Nothing was saved. Review Credentials before trying again.")
            except credential_sync.CredentialStorageError:
                return _("The local update could not be confirmed. Review or unlock Credentials before retrying. The remote password was not rolled back.")
            from ..credential_refresh import CredentialRefreshError, after_update
            refresh_error = None
            try:
                after_update(context.service, context.snapshot.credential_id)
            except CredentialRefreshError:
                refresh_error = _("Credential saved, but connection caches could not be refreshed. Close and reopen affected sessions before connecting again.")
            self.context = None
            if self.tab() is not None and not getattr(self.tab(), "_destroyed", False):
                self.button.hide()
            return refresh_error

        self.dialog = CredentialSyncDialog(parent, context.snapshot.name, context.username, context.remote, save)
        self.dialog.connect("destroy", self.dialog_closed)

    def dialog_closed(self, *_args) -> None:
        self.dialog = None

    def destroyed(self, *_args) -> None:
        self.context = None  # an already-open app-owned dialog retains only its captured operation
        self.tab = lambda: None


def install(tab) -> None:
    tab._credential_sync_state = SessionSync(tab)


def _ended(tab) -> bool:
    """Manual verification remains available after a fully ended failed transport."""
    return bool(tab is not None and not getattr(tab, '_destroyed', False)
                and tab.status in (ConnectionStatus.UNKNOWN, ConnectionStatus.FAILED)
                and not tab.is_session_active() and not tab._child_pid and not tab._bridge)


def begin(tab) -> None:
    state = getattr(tab, "_credential_sync_state", None)
    if isinstance(state, SessionSync):
        state.begin()


def capture(tab, password: str | None) -> None:
    state = getattr(tab, "_credential_sync_state", None)
    if isinstance(state, SessionSync):
        state.capture(password)
