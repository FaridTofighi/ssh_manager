"""Invalidate future authentication caches after an explicit saved-secret update.

The caller must have completed the checked credential write and call on the GTK
thread. This helper does not authorize writes, resolve hosts, or restart sessions.
The last resolution supplies provenance; labels and password equality never do.
"""
from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import TYPE_CHECKING, Callable, cast

from ..auth_flow import PasswordResolution

if TYPE_CHECKING:
    from ..credentials import CredentialStore
    from .controllers.credentials_controller import CredentialController
    from .file_browser.tab import FileBrowserTab
    from .gtk_terminal import TerminalTab

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, repr=False)
class _FileRefresh:
    """Non-secret provenance for the attempt invalidated by an explicit update."""

    credential_id: str
    store: CredentialStore
    current_store: Callable[[], CredentialStore]
    provider: Callable[[], PasswordResolution] | None
    secure_store: object
    backend: object


class CredentialRefreshError(RuntimeError):
    """The credential was saved but future file-transfer secrets could not reload."""

    def __init__(self) -> None:
        super().__init__("Credential saved, but some connection caches could not be refreshed.")


def after_update(creds: CredentialController, credential_id: str) -> None:
    """Forget matching cached overrides without disturbing active connections.

    File-transfer endpoints already owned by jobs remain intact. New backend
    authentication uses the refreshed secret; existing connections are reused.
    If the provider is
    unavailable, cached overrides are still cleared. A fixed, non-secret error
    reports incomplete refresh separately from the completed credential write.
    """
    if not credential_id:
        return
    notebook = getattr(creds.win, "terminal_tabs", None)
    terminals: list[TerminalTab] = []
    files: list[FileBrowserTab] = []
    for page in notebook.tabs() if notebook is not None else ():
        if getattr(page, "kind", None) == "terminal" and not getattr(page, "is_local", False):
            for owner in (page, getattr(page, "_secondary_connection", None)):
                if _matches(owner, credential_id):
                    terminals.append(cast("TerminalTab", owner))
        elif (getattr(page, "kind", None) == "files"
              and getattr(page, "protocol", None) in ("ssh", "sftp", "ftp", "ftps")
              and _matches(page, credential_id)):
            files.append(cast("FileBrowserTab", page))

    store = creds.credential_store
    password = None
    failed = False
    if files:
        try:
            password = store.get_password(credential_id)
            failed = password is None
        except Exception:
            # Provider failures can contain sensitive messages. Do not retain,
            # log or chain them; still remove the obsolete cached overrides.
            failed = True
    tunnels = getattr(creds.win, "tunnels", None)
    tunnel_keys = () if tunnels is None else tuple(
        key for key in tunnels._passwords if store.binding_for_host(key) == credential_id
    )
    for tab in terminals:
        tab._session_password = None
        tab._attempt_password = None
        tab._flow.stored = None
    for tab in files:
        secure = getattr(store, "_secure_store", None)
        tab._credential_refresh = _FileRefresh(
            credential_id, store, lambda: creds.credential_store, tab._password_provider,
            secure, getattr(secure, "backend", None),
        )
        tab._typed_password = None
        tab._flow.stored = None
        tab._connected_password = password or ""
        _refresh_file_factory(tab)
    for key in tunnel_keys:
        tunnels._passwords.pop(key, None)
    if failed:
        raise CredentialRefreshError()


def _matches(owner: object, credential_id: str) -> bool:
    resolution = getattr(owner, "_resolution", None)
    return getattr(resolution, "credential_id", None) == credential_id


def _refresh_file_factory(tab: FileBrowserTab) -> None:
    """Keep pool ownership and active/idle connections; refresh only future logins.

    An existing job's retry also uses the new secret if it needs a new backend.
    A factory already executing retains its local argument, just like any
    authentication attempt already in progress. No connection is restarted.
    """
    endpoint = tab._endpoint
    if endpoint is not None:
        endpoint._factory = lambda: tab._make_backend(tab._connected_password)


def begin_file_attempt(tab: FileBrowserTab) -> None:
    """A deliberate new attempt retains ordinary typed-override policy."""
    tab.__dict__.pop("_credential_refresh", None)


def file_save_allowed(tab: FileBrowserTab) -> bool:
    """Do not offer an invalidated attempt's typed password for persistence."""
    return getattr(tab, "_credential_refresh", None) is None


def connected_password(tab: FileBrowserTab, password: str) -> str:
    """Replace a late invalidated attempt's future-job secret, never its transport.

    Retain the marker until the next attempt so the caller can also suppress the
    invalidated attempt's old save offer. Failed identity/provider checks leave
    an empty future-job secret and report only a fixed, non-secret diagnostic.
    """
    marker = getattr(tab, "_credential_refresh", None)
    if marker is None:
        return password
    resolved = None
    try:
        if (isinstance(marker, _FileRefresh)
                and _matches(tab, marker.credential_id)
                and marker.current_store() is marker.store
                and getattr(marker.store, "_secure_store", None) is marker.secure_store
                and getattr(marker.secure_store, "backend", None) is marker.backend
                and tab._password_provider is marker.provider
                and marker.provider is not None):
            current = marker.provider()  # Current binding / Quick Connect validation remains authoritative.
            if (current.credential_id == marker.credential_id
                    and _matches(tab, marker.credential_id)
                    and tab._password_provider is marker.provider
                    and marker.current_store() is marker.store
                    and getattr(marker.store, "_secure_store", None) is marker.secure_store
                    and getattr(marker.secure_store, "backend", None) is marker.backend):
                resolved = current.password
    except Exception:
        # The provider may include a secret in its error; do not log or chain it.
        resolved = None
    tab._typed_password = None
    tab._flow.stored = None
    if resolved is None:
        LOGGER.warning("Saved credential changed or is unavailable; file-transfer password cache cleared.")
    return resolved or ""
