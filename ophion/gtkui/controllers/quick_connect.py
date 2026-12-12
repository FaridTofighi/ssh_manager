"""Quick Connect composition and temporary form submission; no connection engine."""
from __future__ import annotations

from dataclasses import replace

from ... import protocols
from ...protocols.urls import looks_like_url, parse_connection_url
from ...validation import validate_hostname, validate_port
from ..i18n import _
from ..quick_connect import CredentialChoice


def requested_host(request, parser, find_alias):
    """Return (host, existing inventory selection), without reading credentials."""
    target = request.target.strip()
    if request.auth_source not in {"saved", "manual"}:
        raise ValueError(_("Choose an authentication source."))
    plain_alias = (request.protocol == "auto" and not request.port and request.auth_source == "manual"
                   and not request.username and not request.password and not request.identity_file)
    saved = find_alias(target) if plain_alias else None
    if saved is not None:
        return saved, True
    if looks_like_url(target):
        url, reason = parse_connection_url(target)
        if url is None:
            raise ValueError(_(reason))
        if request.protocol != "auto" and request.protocol != url.protocol:
            raise ValueError(_("The selected protocol and address URL must agree."))
    elif request.protocol != "auto":
        target = request.protocol + "://" + target
    host = parser(target)
    if host is None:
        raise ValueError(_("Enter a saved host alias, [user@]host[:port], or a supported connection URL."))
    kind = protocols.kind_for(host)
    if kind is None:
        raise ValueError(_("This connection protocol is unavailable."))
    options = dict(host.options)
    if request.port:
        error = validate_port(request.port, required=True)
        if error:
            raise ValueError(error)
        options["port"] = request.port
    error = validate_hostname(options.get("hostname", ""), required=True)
    if error:
        raise ValueError(error)
    if request.auth_source == "saved":
        if not kind.supports_credentials or not request.credential_id:
            raise ValueError(_("Select an available credential for this protocol."))
        options.pop("user", None)
    else:
        username = request.username or options.get("user", "")
        if username.startswith("-") or any(ch.isspace() or ord(ch) < 32 or ch in "\x7f:;`\"'" for ch in username):
            raise ValueError(_("The user name is not valid."))
        if username:
            options["user"] = username
        if request.identity_file:
            if not kind.supports_keys:
                raise ValueError(_("This protocol does not support SSH identity files."))
            if any(ch in request.identity_file for ch in "\r\n\x00"):
                raise ValueError(_("The identity file path is not valid."))
            options["identityfile"] = request.identity_file
    host = replace(host, options=options)
    errors = kind.validate(host)
    if errors:
        raise ValueError(_(errors[0]))
    return host, False


def run(controller, parser, dialog_factory=None) -> None:
    """One modal form per window, revalidated after nested credential management."""
    from ..dialogs.quick_connect import QuickConnectDialog
    from .temporary_connection import temporary_host

    if getattr(controller, "_quick_connect_open", False) or getattr(controller.win, "closing", False):
        return
    controller._quick_connect_open = True
    store = controller.credential_store
    manager = controller.win.manager
    alive = [True]
    handler = controller.win.connect("destroy", lambda *_args: alive.__setitem__(0, False))

    def prepare(request):
        if (not alive[0] or getattr(controller.win, "closing", False)
                or controller.credential_store is not store or controller.win.manager is not manager):
            raise ValueError(_("The connection context changed. Open Quick Connect again."))
        host, existing = requested_host(request, parser, controller.win.tree.find_host_by_alias)
        return (host, True) if existing else (
            temporary_host(controller.win.creds, host,
                           request.credential_id if request.auth_source == "saved" else None), False)

    def validate(request):
        try:
            prepare(request)
        except ValueError as exc:
            return _(str(exc)) or _("The selected credential is unavailable. Review the selection.")
        return None

    try:
        dialog = (dialog_factory or QuickConnectDialog)(
            controller.win, credentials=lambda: [CredentialChoice(c.id, c.name, c.username) for c in store.list()],
            manage_credentials=controller.win.app_dialogs.open_credentials, validate=validate)
        request = dialog.ask()
        if request is None:
            return
        try:
            host, existing = prepare(request)
        except ValueError as exc:
            controller.notify_warning(_(str(exc)) or _("The selected credential is unavailable."))
            return
        if existing:
            controller.open_hosts([host])
        else:
            # A synchronous handoff to newly constructed session state only.
            controller._quick_connect_submission = (host, request)
            try:
                controller.open_unsaved(host)
            finally:
                controller._quick_connect_submission = None
    finally:
        if alive[0]:
            controller.win.handler_disconnect(handler)
        controller._quick_connect_open = False
