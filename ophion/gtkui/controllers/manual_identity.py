"""Owner-thread destination authority for native SSH outside the personal Store."""
from __future__ import annotations

import os
import stat
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

from ...config import ConfigManager, parse_ssh_config_file, split_config_directive
from ...credential_sync import CredentialConflictError, _registry, read_bound_password
from ...i18n import _
from ...inventory.linked_routes import RouteError
from ...ssh_command import has_proxy_route
from . import temporary_connection as temporary


def _changed():
    return RouteError(_("The destination or its saved credential changed. Reopen the host."))


# A larger or indirect configuration keeps OpenSSH's ordinary manual tty.
_MAX_SOURCE = 1024 * 1024


def _stamp(info):
    if not stat.S_ISREG(info.st_mode):
        raise _changed()
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


class _Folder:
    def __init__(self, win, host):
        self.win = win
        self.host = host
        self.group = win.manager.tree.get(host.parent_group, {}).get(host.child_group)
        if self.group is None or self.group.path != host.source_file or not hasattr(os, "memfd_create"):
            raise _changed()
        self.path = self.group.path
        key = win.creds.credential_key(host)
        if key.count("::") != 2 or ":::" in key:
            raise _changed()  # The credential key has ambiguous group/alias boundaries.
        fd = os.open(self.path, os.O_RDONLY | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            self.stamp = _stamp(os.fstat(fd))
            if self.stamp[2] > _MAX_SOURCE:
                raise _changed()
            data = stream.read(_MAX_SOURCE + 1)
            if len(data) > _MAX_SOURCE or self.stamp != _stamp(os.fstat(fd)):
                raise _changed()
        if win.manager.base_dir == self.path and any(
            split_config_directive(line)[0].lower() == "include"
            for line in data.decode("utf-8-sig", errors="ignore").splitlines()
        ):
            raise _changed()  # Single-file inventories expand Includes; this file alone cannot prove uniqueness.
        # The backend parser accepts a Path. Give it the bounded bytes already
        # inspected, without a disk copy, path-reopen race or Include traversal.
        with os.fdopen(os.memfd_create("ophion-folder-stanza"), "wb") as snapshot:
            snapshot.write(data)
            snapshot.flush()
            rows = parse_ssh_config_file(Path(f"/proc/self/fd/{snapshot.fileno()}"), host.parent_group,
                                         host.child_group, follow_includes=False)
        matches = [replace(row, source_file=self.path) for row in rows if row.alias == host.alias]
        if matches != [host]:
            raise _changed()
        self.check()

    def check(self):
        host = self.host
        group = self.win.manager.tree.get(host.parent_group, {}).get(host.child_group)
        if group is not self.group or group.path != self.path or self.stamp != _stamp(self.path.stat()):
            raise _changed()
        matches = [row for row in group.hosts if row.alias == host.alias]
        if len(matches) != 1 or matches[0] is not host:
            raise _changed()
        shared = getattr(getattr(self.win, "inventory", None), "shared_manager", None)
        if shared is not None:
            other = shared.tree.get(host.parent_group, {}).get(host.child_group)
            if other is not None and any(row.alias == host.alias for row in other.hosts):
                raise _changed()


class Authority:
    """Pin the selected record and credential. Attempt cancellation belongs to the caller."""

    def __init__(self, controller, host, make_route, credential, folder, provider):
        self.win = controller.win
        self.manager = self.win.manager
        self.base_dir = self.manager.base_dir
        self.credentials = self.win.creds
        self.registry = self.credentials.credential_store
        self.host = host
        self.original = deepcopy(host)
        self.credential = credential
        self.expected_credential = deepcopy(credential)
        self.folder = folder
        self.provider = provider
        self.make_route = make_route

    def snapshot(self, original):
        if (self.win.manager is not self.manager or self.manager.base_dir != self.base_dir
                or self.win.creds is not self.credentials or self.credentials.credential_store is not self.registry
                or self.host != self.original or (self.credential is not None and (
                    self.registry.get(self.expected_credential.id) is not self.credential
                    or self.credential != self.expected_credential))):
            raise _changed()
        try:
            if self.folder is not None:
                self.folder.check()
            else:
                self.provider.validate()
                if self.provider._creds is not self.credentials or self.provider._host != self.original:
                    raise _changed()
            route = self.make_route(self.credentials, self.registry, self.host, ())
        except (OSError, temporary.TemporaryConnectionUnavailable):
            raise _changed() from None
        expected = self.expected_credential.id if self.expected_credential is not None else None
        if (route.bindings != (expected,) or route.hops
                or (original != self.original and original != route.destination)):
            raise _changed()
        return route

    def read_password(self, leg, binding):
        def check():
            route = self.snapshot(leg)
            if self.expected_credential is None or binding != self.expected_credential.id or leg != route.destination:
                raise _changed()
        check()
        if self.folder is not None:
            secret = read_bound_password(self.registry, self.credentials.credential_key(self.host), binding)
        else:
            # The temporary selection has no host binding. The ordinary
            # provider validates its explicit ID. Check its disk metadata
            # across a potentially reentrant secret read as for a bound host.
            before = self._temporary_registry(binding)
            secure = self.registry._secure_store
            backend, service = secure.backend, secure.service_name
            try:
                result = self.provider()
            except temporary.TemporaryConnectionUnavailable:
                secret = None
            else:
                if result.source != "credential" or result.credential_id != binding:
                    raise _changed()
                secret = result.password
            if (self.registry._secure_store is not secure or secure.backend is not backend
                    or secure.service_name != service or self._temporary_registry(binding) != before):
                raise _changed()
        check()
        return secret

    def _temporary_registry(self, binding):
        try:
            return _registry(self.registry, binding)
        except (CredentialConflictError, OSError, ValueError, KeyError, TypeError, AttributeError):
            raise _changed() from None


def bind(controller, host, provider, make_route):
    """Bind a selected destination only when its exact origin can be revalidated."""
    if host.id or host.protocol != "ssh":
        return None
    win = controller.win
    try:
        credential = win.creds.credential_for_host(host)
        if credential is None and (temporary.is_temporary(host) or has_proxy_route(host)):
            return None
        if temporary.is_temporary(host):
            if (not host.temporary_identity or not temporary.has_saved_credential(host)
                    or type(provider) is not temporary.TemporaryPasswordProvider
                    or provider._creds is not win.creds or provider._host != host):
                return None
            folder = None
        elif isinstance(win.manager, ConfigManager):
            folder = _Folder(win, host)
            provider = None  # Folder's general provider permits a legacy address-based lookup.
        else:
            return None
        authority = Authority(controller, host, make_route, credential, folder, provider)
        authority.snapshot(host)
        return authority
    except (RouteError, OSError, temporary.TemporaryConnectionUnavailable):
        return None
