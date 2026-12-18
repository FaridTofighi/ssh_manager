"""Fresh, credential-free preparation for an independently authenticated split."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from functools import partial
from sqlite3 import Error as DatabaseError
from typing import TYPE_CHECKING, Callable, Optional, Tuple

from ...auth_flow import PasswordResolution
from ...config import HostEntry
from ...host_utils import host_connection_params
from ...inventory.manager import entry_options
from ...inventory.linked_routes import RouteError
from ...inventory.store import InventoryError
from ...profiles import SessionProfile
from ..i18n import _
from . import linked_session, manual_identity, temporary_connection

if TYPE_CHECKING:
    from ..gtk_terminal import TerminalTab
    from .session_controller import SessionController


PasswordProvider = Callable[[], PasswordResolution]
PreparedConnection = Tuple[HostEntry, PasswordProvider, Optional[SessionProfile]]


class SplitConnectionUnavailable(ValueError):
    """The original connection context can no longer be prepared safely."""

    def __init__(self, *, cancelled: bool = False) -> None:
        super().__init__()
        self.cancelled = cancelled


def connection_permitted(controller: SessionController, host: HostEntry,
                         confirm: Callable[..., bool]) -> bool:
    """Use the normal opener's explicit override of local connect permissions."""

    if controller.win.creds.permissions_for_host(host).get("can_connect", True):
        return True
    return confirm(
        controller.win,
        _("Connect to “{alias}” anyway?").format(alias=host.alias),
        _("Connecting is disabled for this host by its local permissions."),
        confirm_label=_("C_onnect Anyway"),
        destructive=True,
    )


def bind_split_connection(controller: SessionController, tab: Optional[TerminalTab],
                          original: HostEntry, provider: PasswordProvider,
                          confirm: Callable[..., bool]) -> None:
    """Bind metadata preparation, never the containing session's attempted password.

    Saved Store hosts retain their UUID; Folder hosts retain the existing path
    lookup contract (not a durable identity guarantee). Temporary entries retain
    a privately owned snapshot and their original deferred credential provider.
    Native split transport remains OpenSSH, including for a Paramiko source tab.
    """

    if tab is None:
        return
    owner = controller.win
    keys = getattr(owner, "ssh_keys", None)
    if keys is not None:
        tab.passphrase_provider = keys.saved_passphrase
    credentials = owner.creds
    manager = owner.manager
    store = getattr(manager, "store", None)
    connection = getattr(store, "conn", None)
    inventory_path = manager.base_dir
    temporary = temporary_connection.is_temporary(original)
    persistent = not temporary and bool(original.id or credentials.find_current_host(original) is not None)
    source = deepcopy(original)
    original_endpoint = host_connection_params(source)

    def current_host() -> HostEntry:
        if temporary:
            if owner.creds is not credentials:
                raise SplitConnectionUnavailable()
            return temporary_connection.prepare_identity(credentials, deepcopy(source))
        if (owner.creds is not credentials or owner.manager is not manager
                or manager.base_dir != inventory_path
                or getattr(manager, "store", None) is not store
                or getattr(store, "conn", None) is not connection):
            raise SplitConnectionUnavailable()
        current = credentials.find_current_host(source) if persistent else source
        if current is None:
            raise SplitConnectionUnavailable()
        if persistent and not source.id:
            # A Folder path is not durable identity. Never carry its binding to
            # a different endpoint or source file; an intentional edit must reopen.
            if (host_connection_params(current) != original_endpoint
                    or current.source_file != source.source_file):
                raise SplitConnectionUnavailable()
        if persistent and store is not None:
            # The manager tree can lag another window's commit. Use the original
            # UUID's authoritative row, not cached connection options or metadata.
            if not source.id:
                raise SplitConnectionUnavailable()
            row = store.get_host(source.id)
            if row is None:
                raise SplitConnectionUnavailable()
            current = replace(current, alias=row.alias, protocol=row.protocol,
                              options=entry_options(row.hostname, row.port, row.user, row.options),
                              metadata=row.metadata, id=row.id)
        if current.protocol != "ssh":
            raise SplitConnectionUnavailable()
        return deepcopy(current)

    def prepare() -> PreparedConnection:
        try:
            current = current_host()
            if not connection_permitted(controller, current, confirm):
                raise SplitConnectionUnavailable(cancelled=True)
            if current_host() != current:
                raise SplitConnectionUnavailable()
            # Identity-only resolution must not unlock/read a password before
            # the independent authentication engine actually requests one.
            resolved = deepcopy(credentials.host_with_resolved_identity(current))
            password_provider = (temporary_connection.connection_provider(credentials, current) if temporary
                                 else partial(credentials.resolve_password, current) if persistent else provider)
            profile = deepcopy(credentials.profile_for_host(resolved))
            manual = getattr(provider, "manual_route", None)
            if isinstance(manual, manual_identity.Authority):
                # A Folder path alone does not identify the original record.
                # Reuse its identity proof, never a live pane's auth channel.
                manual.snapshot(current)
                if temporary:
                    linked_session.bind(controller, current, password_provider)
                else:
                    password_provider.manual_route = manual
            else:
                linked_session.bind(controller, current, password_provider)
            password_provider.native_trust = True
            return resolved, password_provider, profile
        except (DatabaseError, InventoryError, OSError, RouteError, temporary_connection.TemporaryConnectionUnavailable) as exc:
            raise SplitConnectionUnavailable() from exc

    tab._prepare_split_connection = prepare
