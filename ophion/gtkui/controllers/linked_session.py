"""Prepare a native linked SSH attempt against its original personal Store.

SQLite and credential metadata stay on the owner thread. Only OpenSSH
configuration preparation runs on the worker. One lease belongs to one attempt.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from sqlite3 import Error as DatabaseError

from ...auth_flow import new_marker_path, sentinel_options, with_sentinel
from ...config import HostEntry
from ...credential_sync import CredentialConflictError, read_bound_password
from ...connection_failure import Failure
from ...i18n import _
from ...inventory.linked_routes import FIELD, MAX_HOPS, RouteError, RouteGraph
from ...inventory.manager import StoreConfigManager, entry_options
from ...inventory.store import InventoryError
from ...linked_route_guard import unsupported
from ...linked_ssh import LinkedConfigError, LinkedSSHError, prepare
from ...local_shell import terminal_env
from ...secure_store import SecureStoreError
from ..tasks import run_task
from ..terminal import connection_lifecycle, route_trust
from ..terminal.linked_attempt import Attempt, release
from ..terminal.linked_password import PasswordRequests


def _changed():
    return RouteError(_("The Inventory route or its authentication configuration changed. Reopen the host."))


@dataclass(frozen=True, repr=False)
class _Route:
    destination: HostEntry
    hops: tuple[HostEntry, ...]
    bindings: tuple[str | None, ...]


class _Authority:
    def __init__(self, controller, host):
        self.win = controller.win
        self.manager = self.win.manager
        self.store = self.manager.store
        self.connection = self.store.conn
        self.credentials = self.win.creds
        self.registry = self.credentials.credential_store
        self.host_id = host.id

    def read(self, host_id):
        if (self.win.manager is not self.manager or self.manager.store is not self.store
                or self.store.conn is not self.connection or self.win.creds is not self.credentials
                or self.credentials.credential_store is not self.registry):
            raise _changed()
        row = self.store.get_host(host_id)
        if row is None:
            raise RouteError(_("A referenced Inventory host is no longer available."))
        return HostEntry(alias=row.alias, id=row.id, protocol=row.protocol, metadata=row.metadata,
                         options=entry_options(row.hostname, row.port, row.user, row.options))

    def snapshot(self, original):
        # A close/open or external commit can land between two UUID reads.
        # Never publish an uncommitted row or a mixture of inventory revisions.
        version = self.store.data_version(), self.connection.total_changes
        if self.connection.in_transaction:
            raise _changed()
        route = self._read_route(original)
        if self.connection.in_transaction or version != (self.store.data_version(), self.connection.total_changes):
            raise _changed()
        return route

    def _read_route(self, original):
        if original.id != self.host_id:
            raise _changed()
        dest = self.read(self.host_id)
        if not unsupported(dest):
            if unsupported(original):
                raise _changed()
            return None
        if dest.protocol != "ssh":
            raise RouteError(_("Only an SSH terminal can open a linked Inventory route."))

        # Load just the reachable rows. RouteGraph performs the authoritative
        # validation, including cycles, repeats and guard/option conflicts.
        rows = {dest.id: dest}
        pending = [dest]
        while pending:
            current = pending.pop()
            refs = current.metadata.get(FIELD)
            if isinstance(refs, list) and len(refs) <= MAX_HOPS:
                for ref in refs:
                    if isinstance(ref, str) and len(ref) == 32 and ref not in rows:
                        if len(rows) > MAX_HOPS:
                            raise RouteError(_("The SSH route exceeds the 16-hop limit."))
                        rows[ref] = self.read(ref)
                        pending.append(rows[ref])

        hops = RouteGraph(rows.values()).resolve(dest)
        if not hops:
            raise _changed()
        bound = []
        identities = []
        for host in (*hops, dest):
            perms = self.credentials.permissions_for_host(host)
            if not perms.get("can_view", True) or not perms.get("can_connect", True):
                raise RouteError(_("Inventory permissions prevent connecting through this route."))
            credential = self.credentials.credential_for_host(host)
            binding = self.registry.binding_for_host(host.id)
            if binding != (credential.id if credential else None):
                raise RouteError(_("A saved credential referenced by this route is unavailable."))
            if host.metadata.get("default_session_profile_id"):
                profile = self.credentials.profile_for_host(host)
                if profile is None or profile.env_vars:
                    raise RouteError(_("This route requires a session profile that cannot be applied safely."))
            bound.append(binding)
            identities.append(self.credentials.host_with_resolved_identity(host))
        return _Route(identities[-1], tuple(identities[:-1]), tuple(bound))


def bind(controller, host, provider):
    """Attach the originating Store to a new, session-private deferred provider."""
    if host.id and isinstance(controller.win.manager, StoreConfigManager):
        provider.inventory_route = _Authority(controller, host)
    return provider


def needs_manual(host, provider):
    if unsupported(host):
        return True
    authority = getattr(provider, "inventory_route", None)
    if isinstance(authority, _Authority):
        try:
            return unsupported(authority.read(host.id))
        except (RouteError, DatabaseError, InventoryError):
            return True  # start() presents the failure without resolving a password.
    return False


def launch(tab, argv):
    # Only the application-owned success marker runs on the destination.
    # Never compose LocalCommand from a tab's possibly obsolete HostEntry.
    marker = new_marker_path()
    extra, method = sentinel_options({}, marker)
    tab._marker, tab._auth_method = marker, method
    env = [f"{key}={value}" for key, value in terminal_env(os.environ).items()]
    route_trust.start(tab, with_sentinel(argv, extra), env)


def _fail(tab, exc):
    release(tab)
    reason = str(exc) if isinstance(exc, (LinkedSSHError, RouteError)) else _("Could not prepare the Inventory route.")
    configuration = isinstance(exc, LinkedConfigError)
    guidance = (_("Correct the reported SSH configuration, then reopen the Inventory host.") if configuration else
                _("Review the destination and its linked jump hosts before retrying."))
    failure = Failure("route", _("Inventory route unavailable"), reason,
                      guidance, reason, retry_allowed=not configuration)
    connection_lifecycle.failed(tab, failure)
    connection_lifecycle.closed(tab, False)


def start(tab) -> bool:
    """Consume a linked attempt before the ordinary password provider is called."""
    authority = getattr(getattr(tab, "_password_provider", None), "inventory_route", None)
    host = tab._host
    try:
        if not isinstance(authority, _Authority):
            if unsupported(host):
                raise RouteError(_("This linked route requires its original personal Inventory Store."))
            return False
        route = authority.snapshot(host)
        if route is None:
            return False
        if getattr(getattr(tab, "_profile", None), "env_vars", None):
            raise RouteError(_("Linked routes cannot use session-profile environment overrides."))
    except (RouteError, DatabaseError, InventoryError, SecureStoreError, OSError) as exc:
        _fail(tab, exc)
        return True

    attempt = tab._linked_attempt = Attempt()
    generation, terminal = tab._connection_generation, tab._terminal
    tab._interactive_ssh_route = True
    tab._set_status("Connecting…", False)

    def current():
        return (not tab._destroyed and tab._connection_generation is generation and tab._terminal is terminal
                and tab._linked_attempt is attempt and getattr(tab, "_connection_failure", None) is None)

    def configure():
        attempt.retain(prepare(route.destination, route.hops, cancelled=lambda: attempt.closed))

    def password(index):
        def check():
            if (not current() or attempt.closed or tab._marker is None or tab._marker.exists()
                    or authority.snapshot(host) != route):
                raise _changed()
        check()
        binding = route.bindings[index]
        leg = (*route.hops, route.destination)[index]
        if binding is None:
            return None
        try:
            secret = read_bound_password(authority.registry, leg.id, binding)
        except CredentialConflictError:
            raise _changed() from None
        except SecureStoreError:
            secret = None  # A locked/unavailable store leaves this prompt manual.
        check()
        if not secret:
            attempt.auth_notice = _("SSH host {number} has no available saved password. "
                                    "Enter its password in the terminal.").format(number=index + 1)
            tab._set_status("Connecting…", False)
            return None
        if attempt.auth_notice:
            attempt.auth_notice = None
            tab._set_status("Connecting…", False)
        return secret

    def stop_passwords():
        if current() and tab._marker is not None and not tab._marker.exists():
            reason = _("The private SSH authentication channel expired or could not verify its process.")
            try:
                if not attempt.password_requests.channel.stop_bound_child():
                    # Binding failed during the guarded VTE spawn completion itself.
                    tab._terminate_current_child()
            except OSError:
                reason = _("The private SSH authentication channel closed, but the SSH process could not be stopped.")
            connection_lifecycle.failed(tab, Failure("route", _("SSH authentication stopped"), reason,
                                                     _("Reconnect to start a new authentication attempt."), reason))
        else:
            attempt.finish_passwords()

    def ready(_result):
        if not current():
            attempt.close()
            return
        try:
            if authority.snapshot(host) != route:
                raise _changed()
            if not attempt.lease.sentinel_allowed:
                raise RouteError(_("This SSH configuration disallows the login marker required for linked routes."))
            endpoint = getattr(attempt.lease, "destination_endpoint", None)
            if endpoint is not None:
                tab._linked_destination = (route.destination.alias, *endpoint)
            attempt.has_bound_credential = any(route.bindings)
            expected = getattr(attempt.lease, 'password_prompts', ())
            if len(expected) == len(route.bindings):
                prompts = tuple(prompt if binding else None for prompt, binding in zip(expected, route.bindings))
                if any(prompts):
                    attempt.password_requests = PasswordRequests(attempt.lease, prompts, password, stop_passwords)
            launch(tab, attempt.lease.argv)
        except (RouteError, DatabaseError, InventoryError, SecureStoreError, OSError, ValueError) as exc:
            _fail(tab, exc)

    def error(exc):
        if current():
            _fail(tab, exc)
        else:
            attempt.close()

    run_task(configure, name="linked-ssh-route", on_result=ready, on_error=error, daemon=False)
    return True
