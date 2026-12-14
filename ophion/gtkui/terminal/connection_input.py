"""Local input for a native connection attempt, separate from command mirroring.

No input is observed or retained here. A clipboard request captures ownership,
never a replacement destination, and VTE performs its ordinary paste filtering.
"""
from __future__ import annotations

from ..theme.tokens import ConnectionStatus


def _notebook(tab):
    ref = getattr(tab, '_input_owner', None)
    return ref() if ref is not None else None


def _connection(tab, term):
    if term is None or getattr(tab, '_destroyed', False):
        return None
    notebook = _notebook(tab)
    if notebook is not None:
        zoomed = getattr(notebook, '_zoomed_tile', None) if getattr(notebook, '_tile_mode', False) else None
        if tab not in notebook._tabs or (zoomed is not None and zoomed is not tab):
            return None
    if term is tab._terminal:
        return tab
    if term is not getattr(tab, '_secondary_terminal', None):
        return None
    connection = getattr(tab, '_secondary_connection', None)
    if connection is None:
        return tab  # Local/legacy split panes retain their containing tab's input policy.
    if connection._terminal is term and not getattr(connection, '_destroyed', False):
        return connection
    return None


def ready(tab, term) -> bool:
    """Additional destination guard; callers retain the existing connected policy."""
    connection = _connection(tab, term)
    return bool(connection is not None and connection._session_active
                and connection.status is not ConnectionStatus.CONNECTING)


def _local(tab, connection) -> bool:
    if connection.status is ConnectionStatus.CONNECTING:
        return bool(getattr(connection, '_child_pid', None))
    return (connection is not tab and connection._session_active
            and (not tab._session_active or tab.status is not ConnectionStatus.CONNECTED))


def key(tab, term, lower, modifiers, module) -> bool | None:
    """Return before ended-session shortcuts or the input observer when local."""
    connection = _connection(tab, term)
    if connection is None:
        return True
    if _local(tab, connection):
        return False  # Let this VTE process the key; no Broadcast/Macro observer.
    if connection.status is ConnectionStatus.CONNECTING:
        return True  # Preflight has no child to receive input yet.
    if connection is not tab and not connection._session_active:
        if not getattr(connection, '_child_pid', None) and modifiers == 0:
            if lower == module.Gdk.KEY_r:
                connection._request_reconnect()
            elif lower == module.Gdk.KEY_q:
                connection._request_close_ended()
        return True
    return None


def _stamp(tab, connection):
    notebook = _notebook(tab)
    return (getattr(connection, '_connection_generation', None),
            getattr(connection, '_primary_spawn_token', None),
            getattr(connection, '_child_pid', None),
            getattr(connection, '_input_revision', 0), getattr(tab, '_input_revision', 0),
            notebook, getattr(notebook, '_input_revision', 0))


def paste(tab, term, selection, module) -> bool:
    """Handle/reject local authentication paste; False leaves connected routing alone."""
    connection = _connection(tab, term)
    if connection is None:
        return True
    if not _local(tab, connection):
        return not ready(tab, term)
    stamp = _stamp(tab, connection)

    def received(_clipboard, text, _data):
        if (text and _connection(tab, term) is connection and _local(tab, connection)
                and _stamp(tab, connection) == stamp):
            term.paste_text(text)

    module.Gtk.Clipboard.get(selection).request_text(received, None)
    return True


def control(tab, term, data: bytes) -> bool:
    """Route an explicit control action locally, without creating command targets."""
    connection = _connection(tab, term)
    if connection is None:
        return True
    if _local(tab, connection):
        term.feed_child(data)
        return True
    return not ready(tab, term)
