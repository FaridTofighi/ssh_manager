"""Explicit, non-secret SSH deployment presentation values; no GTK or IO."""

from __future__ import annotations

from typing import Callable, Optional, Sequence

from ..config import HostEntry

from .. import ssh_keys as K
from .i18n import _, ngettext


def initial_key(keys: Sequence[K.KeyInfo], selected: Optional[K.KeyInfo]) -> Optional[str]:
    """An explicit unavailable key stays unselected; default only without a request."""
    return str(selected.path) if selected is not None else (str(keys[0].path) if keys else None)


def key_fields(key: K.KeyInfo) -> tuple[tuple[str, str], ...]:
    return ((_("Name"), key.name), (_("Type"), key.type_label),
            (_("Fingerprint"), key.fingerprint or _("Unavailable")),
            (_("Key file"), str(key.path)))


def key_label(key: K.KeyInfo) -> str:
    return " — ".join((key.name, key.type_label, key.fingerprint))


def same_run_key(selected: Optional[K.KeyInfo], deployed: Optional[K.KeyInfo]) -> bool:
    return selected is not None and deployed is not None and selected.path == deployed.path \
        and selected.public_line == deployed.public_line


def recovery(result: K.DeployResult) -> str:
    if result.status in (K.INSTALLED, K.ALREADY_PRESENT):
        return (_("Key-only login verified. You may apply the local IdentityFile setting.") if result.verified else
                _("The public key is present, but key-only login was not verified. Review the result message "
                  "and SSH key configuration before applying IdentityFile."))
    return {
        K.AUTH_FAILED: _("Review this host's saved credentials, then Retry Failed."),
        K.HOST_KEY_CHANGED: _("Verify the server identity independently and review Known Hosts before retrying."),
        K.HOST_KEY_UNKNOWN: _("Verify and trust the server through the existing host-key workflow before retrying."),
        K.UNREACHABLE: _("Check the host address, network and jump host, then Retry Failed."),
        K.TIMEOUT: _("Check host availability and network reachability, then Retry Failed."),
        K.FAILED: _("Review the message and server permissions, then Retry Failed."),
        K.CANCELLED: _("This target did not complete. Review the target selection before installing again."),
        K.QUEUED: _("Waiting for a deployment worker."),
        K.RUNNING: _("Installation and key-only verification are in progress."),
    }.get(result.status, _("Review the result message."))


def remote_summary(results: Sequence[K.DeployResult], running: bool) -> str:
    if not results:
        return _("No deployment results yet.")
    present = sum(r.status in (K.INSTALLED, K.ALREADY_PRESENT) for r in results)
    verified = sum(r.verified for r in results)
    failed = sum(r.status in K.DEPLOY_FAILURES for r in results)
    progress = _("Running") if running else _("Finished")
    return _("{state} · {present}/{total} public keys present · {verified} key logins verified · {failed} failed").format(
        state=progress, present=present, total=len(results), verified=verified, failed=failed)


def target_summary(aliases: Sequence[str], missing: int) -> str:
    visible = ", ".join(aliases[:5])
    if len(aliases) > 5:
        visible += _(" and {n} more").format(n=len(aliases) - 5)
    if missing:
        visible += (" · " if visible else "") + ngettext(
            "{n} selected host is unavailable; choose hosts again.",
            "{n} selected hosts are unavailable; choose hosts again.", missing).format(n=missing)
    return visible or _("Choose the hosts that should receive this public key.")


def host_identity(host) -> tuple:
    """Identity and endpoint that received the key; local IdentityFile may change."""
    from ..host_utils import host_connection_params

    return (host.id, host.parent_group, host.child_group, host.alias, host.source_file,
            host.protocol, host_connection_params(host), host.option("proxyjump"), host.option("proxycommand"))


def inventory_source(manager) -> tuple:
    store = getattr(manager, "store", None)
    return (manager, store, getattr(manager, "base_dir", None), getattr(store, "path", None),
            store.conn if store is not None else None)


def same_inventory(manager, captured: tuple) -> bool:
    from ..inventory.store import InventoryError

    try:
        current = inventory_source(manager)
    except InventoryError:
        return False
    return bool(captured) and current[0] is captured[0] and current[1] is captured[1] \
        and current[2:4] == captured[2:4] and current[4] is captured[4]


def update_identity(manager, hosts, values, identities, *,
                    read_only: Optional[Callable[[HostEntry], bool]] = None) -> tuple[dict[str, str], dict[str, str]]:
    """Checked existing backend writes; preserve successful partial outcomes and input values."""
    from copy import deepcopy

    previous: dict[str, str] = {}
    failed: dict[str, str] = {}
    for key, value in values.items():
        host = hosts.get(key)
        if host is None or host_identity(host) != identities.get(key):
            failed[key] = _("The host changed or is unavailable. Install and verify the key again.")
            continue
        permissions = host.metadata.get("permissions", {})
        if (getattr(manager, "read_only", False) or (read_only is not None and read_only(host))
                or (isinstance(permissions, dict) and not permissions.get("can_edit", True))):
            failed[key] = _("This host is read-only. Its local IdentityFile was not changed.")
            continue
        changed = deepcopy(host)
        for name in [name for name in changed.options if name.lower() == "identityfile"]:
            del changed.options[name]
        if value:
            changed.options["IdentityFile"] = value
        ok, message = manager.update_host(host.parent_group, host.child_group, host.alias, changed)
        if ok:
            previous[key] = host.option("identityfile") or ""
        else:
            failed[key] = message
    return previous, failed
