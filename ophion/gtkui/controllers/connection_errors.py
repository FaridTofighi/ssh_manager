"""Connection completion and one foreground error dialog, owned by SessionController.

Status remains on SessionPage; connector state remains ConnectionStateMachine.
The generation guards callbacks, not a separate session-state registry.
"""
from __future__ import annotations

from dataclasses import replace
from functools import wraps, partial
from weakref import ref

from ...i18n import _
from ...connection_failure import Failure, classify, destination_timeout, manual_native_route, routed
from ...connection_state import ConnectionStateMachine
from ...linked_route_guard import RouteError, require_current
from ...host_utils import host_connection_params
from ...secret_mask import mask_secrets
from ..dialogs.connection_error import ConnectionErrorDialog
from ..terminal import connection_lifecycle
from ..theme.tokens import Level
from .temporary_connection import first_paramiko_password, is_temporary


def install(controller, tab) -> None:
    tab._connection_failure_presenter = lambda source, failure: present(controller, source, failure)
    tab._connection_background = bool(getattr(controller, '_opening_bulk', False))


def _safe(tab, value) -> str:
    text = str(value)
    secrets = [getattr(tab, '_attempt_password', None), getattr(tab, '_session_password', None),
               getattr(getattr(tab, '_resolution', None), 'password', None)]
    text = mask_secrets(text, [s for s in secrets if s])
    for secret in secrets:
        if secret:  # The ordinary log masker intentionally ignores short values; this UI does not.
            text = text.replace(secret, '***')
    return ''.join(c for c in text if c.isprintable())[:512]


def metadata(tab, failure):
    host, port, user = host_connection_params(tab.host)
    alias = tab.host.alias
    if getattr(tab, '_linked_destination', None) is not None:
        alias, host, port, user = tab._linked_destination
    values = [('Destination' if routed(tab) else 'Host', alias), ('Address', host), ('Port', port),
              ('Protocol', 'SSH'), ('Username', user), ('Outcome', failure.kind)]
    if routed(tab):
        route = _('Configured SSH proxy route; affected hop unknown')
        if failure.trust_scope == 'destination':
            route = _('Configured SSH proxy route; destination verification failed')
        elif failure.trust_scope:
            route = failure.trust_scope
        values.append(('Route', route))
    timeout = getattr(tab, '_connection_timeout', None)
    if manual_native_route(tab):
        duration = destination_timeout(timeout)
        if duration is not None:
            values.append(('Configured destination connect timeout', duration))
    elif isinstance(timeout, (int, float)) and timeout > 0:
        values.append(('Configured connect timeout', f'{timeout:g} s'))
    return [(name, _safe(tab, value)) for name, value in values]


def present(controller, tab, failure) -> None:
    generation = getattr(tab, '_connection_generation', None)
    page = getattr(tab, '_owner', tab)
    source = ref(tab)  # Notification history must not retain a closed terminal and its authentication state.

    def valid():
        tab = source()
        return (tab is not None and not getattr(tab, '_destroyed', False) and not controller.win.closing
                and generation is getattr(tab, '_connection_generation', None)
                and getattr(tab, '_connection_failure', None) is failure)

    def show():
        if not valid():
            return
        tab = source()
        page = getattr(tab, '_owner', tab)
        previous = getattr(controller, '_connection_error_dialog', None)
        if previous is not None:
            previous.destroy()
        def retry():
            if valid() and failure.retry_allowed:
                tab.reconnect()  # One target; do not trigger Broadcast peer reconnect.
        def close():
            if valid():
                if page is tab:
                    controller.win.terminal_tabs.close_tab(tab)  # user intent retains live split protection
                else:
                    tab._request_close_ended()
        dialog = ConnectionErrorDialog(controller.win, failure, metadata(tab, failure), retry, close)
        controller._connection_error_dialog = tab._connection_error_dialog = dialog
        destroy_handler = tab.connect('destroy', lambda *_: dialog.destroy())
        terminal_handler = tab._terminal.connect('destroy', lambda *_: dialog.destroy())
        def cleared(*_args):
            if tab.handler_is_connected(destroy_handler):
                tab.disconnect(destroy_handler)
            if tab._terminal.handler_is_connected(terminal_handler):
                tab._terminal.disconnect(terminal_handler)
            if getattr(controller, '_connection_error_dialog', None) is dialog:
                controller._connection_error_dialog = None
            if getattr(tab, '_connection_error_dialog', None) is dialog:
                tab._connection_error_dialog = None
        dialog.connect('destroy', cleared)
        dialog.show_all()
        dialog.present()

    summary = failure.description if routed(tab) and failure.kind == 'trust' else f'{_safe(tab, tab.host.alias)}: {failure.title}'
    controller.notify(summary,
                      Level.INFO if failure.kind == 'cancelled' else Level.ERROR,
                      action_label='Details', action=show)
    if (failure.kind != 'cancelled' and not getattr(page, '_connection_background', False)
            and controller.win.terminal_tabs.current_tab() is page
            and getattr(controller, '_connection_error_dialog', None) is None):
        show()


def start_paramiko(controller, tab, connector_type, state_machine_type=ConnectionStateMachine) -> None:
    if getattr(tab, '_destroyed', False) or controller.win.closing or tab in controller.paramiko_connectors:
        return
    connection_lifecycle.begin(tab)
    try:
        require_current(tab.host, controller.inventory_host, getattr(controller.win, 'manager', None))
    except RouteError as error:
        reason = str(error)
        connection_lifecycle.failed(tab, Failure("route", _("Inventory route unavailable"), reason,
                                                 _("Review the host and open it in a native SSH terminal."),
                                                 reason, retry_allowed=False))
        return
    generation = tab._connection_generation
    tab._paramiko_mode = True
    tab._set_status('Connecting…', False)
    cfg = controller.build_host_config(tab.host)
    tab._connection_timeout = cfg.timeout
    connector = connector_type(controller.win._password_dialog, controller.secure_store,
                               controller.settings, state_machine_type())
    controller.paramiko_connectors[tab] = connector
    def current():
        return (not getattr(tab, '_destroyed', False) and not controller.win.closing
                and generation is tab._connection_generation
                and controller.paramiko_connectors.get(tab) is connector)
    def succeeded(session):
        if current():
            controller.on_paramiko_success(tab, session)
        elif session is not getattr(tab, '_session_client', None):
            session.close()  # A stale transport never adopts the replacement terminal.
    connector.add_connect_success_callback(succeeded)
    connector.add_aborted_callback(lambda reason: controller.on_paramiko_aborted(tab, reason) if current() else None)
    # Abort is the sole terminal notification; error+abort are not two user outcomes.
    connector.add_error_callback(lambda _message: None)
    connector.add_warning_callback(lambda message: controller.notify_warning(_safe(tab, message)) if current() else None)
    connector.add_password_verified_callback(tab.offer_save_password)
    provider = (partial(first_paramiko_password, tab, tab._password_provider)
                if is_temporary(tab.host) and tab._session_password else tab._password_provider)
    connector.connect_to_host(cfg, password_provider=provider,
                              describe_source=controller.win.creds.describe_password_source)


def retire(controller, tab) -> None:
    connector = controller.paramiko_connectors.pop(tab, None)
    if connector is not None:
        connector._cancelled = True
        connector._verified_callbacks.clear()


def aborted(controller, tab, reason: str) -> None:
    connector = controller.paramiko_connectors.get(tab)
    retire(controller, tab)
    route = routed(tab)
    failure = classify(reason, route=route)
    if route and getattr(connector, 'destination_key_mismatch', False) is True:
        host, port, _user = host_connection_params(tab.host)
        failure = replace(classify("Host key changed"), trust_scope="destination", description=_(
            "Host key verification failed for SSH destination {host} on port {port}.").format(
                host=_safe(tab, host), port=port))
    connection_lifecycle.failed(tab, failure)


def bulk_open(method):
    @wraps(method)
    def open_hosts(controller, hosts, source=None):
        previous = getattr(controller, '_opening_bulk', False)
        controller._opening_bulk = len(hosts) > 1
        try:
            return method(controller, hosts, source=source)
        finally:
            controller._opening_bulk = previous
    return open_hosts
