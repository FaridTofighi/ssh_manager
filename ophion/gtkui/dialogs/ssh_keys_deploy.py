"""Install SSH Key on hosts ("ssh-copy-id"): choose the key and the hosts, confirm, results per host.

Each host is reached with its usual connection and saved credentials (the same
path as Run Command and the file browser, host-key policy included), the key
is appended to ``~/.ssh/authorized_keys`` only when it is not there, then a
second connection with **only this key** checks that it works. After a run,
"Set as the key for these hosts" (off by default) writes ``IdentityFile`` for
the hosts where it worked. Nothing here turns password login off.
"""

from __future__ import annotations

from ...linked_route_guard import require_current

from typing import Callable, Dict, List, Optional, Sequence

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk, Pango as Pango  # type: ignore  # noqa: E402

from ... import ssh_keys as K  # noqa: E402
from ..deploy_presentation import host_identity, inventory_source, same_inventory, same_run_key, update_identity  # noqa: E402
from ..multirun_context import ensure_target_unchanged, guarded_connection  # noqa: E402
from ..i18n import _, ngettext  # noqa: E402
from ..theme.tokens import Level, Space as Space  # noqa: E402
from ..widgets.icon_button import set_accessible_name as set_accessible_name  # noqa: E402
from .base import BaseDialog, DialogSize  # noqa: E402
from .confirm import confirm  # noqa: E402
from .ssh_deploy_content import DeployKeySelection, DeployPresentation  # noqa: E402

COL_KEY, COL_ALIAS, COL_STATUS, COL_MESSAGE, COL_ICON = range(5)
ICONS = {K.INSTALLED: "emblem-ok-symbolic", K.ALREADY_PRESENT: "emblem-ok-symbolic",
         K.AUTH_FAILED: "dialog-password-symbolic", K.HOST_KEY_CHANGED: "dialog-warning-symbolic",
         K.HOST_KEY_UNKNOWN: "dialog-question-symbolic", K.UNREACHABLE: "network-offline-symbolic",
         K.TIMEOUT: "alarm-symbolic", K.FAILED: "dialog-error-symbolic", K.QUEUED: "content-loading-symbolic",
         K.RUNNING: "media-playback-start-symbolic", K.CANCELLED: "process-stop-symbolic"}


class DeployKeyDialog(BaseDialog):
    def __init__(self, parent: Optional[Gtk.Window], win, key: Optional[K.KeyInfo] = None,
                 host_keys: Sequence[str] = ()) -> None:
        BaseDialog.__init__(self, parent, _("Install SSH Key on Hosts"), size=DialogSize.LARGE, height=520)
        self.win = win
        self.keys = [info for info in win.ssh_keys.keys() if info.public_line]
        self.host_keys: List[str] = list(dict.fromkeys(host_keys))
        self.job: Optional[K.DeployRun] = None
        self._poll_id = 0
        self._iters: Dict[str, Gtk.TreeIter] = {}
        # Test hooks.
        self.confirm_run: Callable[[str, int], bool] = lambda title, count: confirm(
            self, title, _("Each host is reached with its saved credentials; the key is added only if it is "
                           "not there yet."), confirm_label=_("_Install"), default_confirm=True)
        self.choose_hosts: Callable[[], Optional[set]] = self._choose_hosts

        # Retained public control identities, built by the native presentation helper.
        self.key_combo: DeployKeySelection
        self.hosts_label: Gtk.Label
        self.change: Gtk.Button
        self.store: Gtk.ListStore
        self.view: Gtk.TreeView
        self.set_identity: Gtk.CheckButton
        self.install_button: Gtk.Button
        self.retry_button: Gtk.Button
        self.copy_button: Gtk.Button
        self.apply_button: Gtk.Button
        self.presentation = DeployPresentation(self, key)
        self.add_primary(_("_Close"), Gtk.ResponseType.CLOSE)
        self.connect("destroy", lambda *_a: self._stop_poll())
        self.set_identity.connect("toggled", lambda *_a: self._sync())
        self._update_hosts()

    # ------------------------------------------------------------ hosts
    def _hosts(self) -> Dict[str, object]:
        return self.win.multirun.host_by_key()

    def _update_hosts(self) -> None:
        count = len([key for key in self.host_keys if key in self._hosts()])
        self.hosts_label.set_text(ngettext("{n} host", "{n} hosts", count).format(n=count))
        self.presentation.hosts()
        self._sync()

    def _choose_hosts(self) -> Optional[set]:
        from .multirun_targets import TargetChooserDialog

        return TargetChooserDialog(self, self.win.manager.tree, self.host_keys,
                                   key=self.win.creds.credential_key).ask()

    def change_hosts(self) -> None:
        chosen = self.choose_hosts()
        if chosen is not None:
            order = {key: index for index, key in enumerate(self._hosts())}
            self.host_keys = sorted(chosen, key=lambda key: order.get(key, len(order)))
            self._update_hosts()

    def selected_key(self) -> Optional[K.KeyInfo]:
        active = self.key_combo.get_active_id()
        return next((info for info in self.keys if str(info.path) == active), None)

    @property
    def running(self) -> bool:
        return self.job is not None and not self.job.done

    def _sync(self) -> None:
        running = self.running
        ready = self.selected_key() is not None and bool(self.host_keys) and not running
        self.install_button.set_sensitive(ready)
        self.change.set_sensitive(not running)
        self.key_combo.set_sensitive(not running)
        finished = self.job is not None and not running
        results = self.job.results() if finished else []
        self.retry_button.set_sensitive(any(r.status in K.DEPLOY_FAILURES for r in results))
        self.copy_button.set_sensitive(finished)
        works = [r for r in results if r.verified]
        self.apply_button.set_sensitive(bool(works) and self.set_identity.get_active()
                                        and self.presentation.can_apply())
        self.presentation.sync()

    # -------------------------------------------------------------- run
    def _verify(self, key: K.KeyInfo):
        def verify(target, timeout):
            """A connection with only this key: no agent, no password (the host's jump host still applies)."""

            from ...transfer.settings import TransferSettings
            from ...transfer.sftp import backend_for

            if not same_inventory(self.win.manager, self.presentation.source):
                raise LookupError(_("Inventory changed during key verification."))
            host = self._hosts()[target.key]
            if host_identity(host) != self.presentation.identities.get(target.key):
                raise LookupError(_("The host changed during key verification."))
            require_current(host, manager=self.win.manager)
            resolved = ensure_target_unchanged(target, self.win.creds.host_with_resolved_identity(host))
            settings = TransferSettings.for_host(resolved)[0]
            settings.timeout_connect = timeout
            backend = backend_for(resolved, resolved.option("user") or "", "", settings=settings,
                                  host_key_policy=getattr(self.win._settings, "host_key_policy", "reject"),
                                  passphrase=self.win.ssh_keys.saved_passphrase(key.path) or "")
            backend.key_file = str(key.path)
            backend.allow_agent = False
            return backend.open_transport("Key check")

        return verify

    def start(self, keys: Optional[Sequence[str]] = None) -> Optional[K.DeployRun]:
        key = self.selected_key()
        chosen = list(keys if keys is not None else self.host_keys)
        if key is None or not chosen or self.running:
            return None
        source = inventory_source(self.win.manager)
        before = self._hosts()
        identities = {k: host_identity(before[k]) for k in chosen if k in before}
        title = ngettext("Install key {key} on {n} host using its saved credentials?",
                         "Install key {key} on {n} hosts using their saved credentials?",
                         len(chosen)).format(key=key.name, n=len(chosen))
        if not self.confirm_run(title, len(chosen)):
            return None
        if self.presentation.closed or getattr(self.win, "closing", False):
            return None
        current_key = next((info for info in self.win.ssh_keys.keys() if info.path == key.path), None)
        if not same_run_key(key, current_key) or not same_run_key(key, self.selected_key()):
            self.win._notify(_("The selected SSH key changed or is unavailable. Choose the key again."), Level.WARNING)
            return None
        current = self._hosts()
        if not same_inventory(self.win.manager, source) or any(
                k not in current or host_identity(current[k]) != identities.get(k) for k in chosen):
            self.win._notify(_("Selected hosts or Inventory changed. Choose hosts again before installing."), Level.WARNING)
            return None
        targets = self.win.multirun.targets(chosen)
        self.store.clear()
        self._iters = {t.key: self.store.append([t.key, t.alias, K.deploy_status_label(K.QUEUED), "",
                                                 ICONS[K.QUEUED]]) for t in targets}
        self.job = K.DeployRun(targets, key.public_line, connect=guarded_connection(self.win.multirun),
                               verify=self._verify(key))
        self.presentation.started(key)
        self.job.start()
        self._stop_poll()
        self._poll_id = GLib.timeout_add(150, self._poll)
        self._sync()
        return self.job

    def _poll(self) -> bool:
        run = self.job
        if run is None:
            self._poll_id = 0
            return False
        for result in run.results():
            tree_iter = self._iters.get(result.key)
            if tree_iter is None:
                continue
            values = (K.deploy_status_label(result.status), result.message, ICONS.get(result.status, ""))
            for column, value in zip((COL_STATUS, COL_MESSAGE, COL_ICON), values):
                if self.store[tree_iter][column] != value:
                    self.store[tree_iter][column] = value
        self.presentation.results()
        if run.done:
            self._poll_id = 0
            hosts, ok = len(run.results()), sum(r.status in (K.INSTALLED, K.ALREADY_PRESENT) for r in run.results())
            self.win._log_event(f"ssh keys: installed on {ok} of {hosts} hosts", True)
            self._sync()
            return False
        return True

    def _stop_poll(self) -> None:
        if self._poll_id:
            GLib.source_remove(self._poll_id)
            self._poll_id = 0

    def retry_failed(self) -> Optional[K.DeployRun]:
        if self.job is None:
            return None
        failed = [r.key for r in self.job.results() if r.status in K.DEPLOY_FAILURES]
        return self.start(failed) if failed else None

    def report(self) -> str:
        lines = ["host\tstatus\tmessage"]
        for result in self.job.results() if self.job else []:
            lines.append("\t".join((result.alias, K.deploy_status_label(result.status),
                                    result.message.replace("\t", " ").replace("\n", " "))))
        return "\n".join(lines) + "\n"

    def copy_report(self) -> str:
        text = self.report()
        Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(text, -1)
        return text

    def apply_identity(self) -> int:
        """IdentityFile = this key for the hosts where the key login works (one transaction, with Undo)."""

        key = self.selected_key()
        if key is None or self.job is None or self.running or not self.set_identity.get_active() or not self.presentation.can_apply():
            return 0
        hosts = self._hosts()
        works = [r.key for r in self.job.results() if r.verified]
        manager = self.win.manager
        source, identities = self.presentation.source, dict(self.presentation.identities)
        transaction = getattr(manager, "transaction", None)
        from contextlib import nullcontext

        self.presentation.local_status.set_text(_("Local IdentityFile update requested; completion is not confirmed yet."))
        with (transaction() if callable(transaction) else nullcontext()):
            previous, failed = update_identity(manager, hosts, dict.fromkeys(works, str(key.path)),
                                               self.presentation.identities,
                                               read_only=self.win.creds.host_is_read_only)
        self.win.tree.rebuild(refresh=False)
        count = len(previous)
        self.presentation.applied_identity(tuple(previous), failed)

        def undo() -> None:
            if not same_inventory(self.win.manager, source):
                self.win._notify(_("Inventory changed. The local key setting was not undone."), Level.WARNING)
                return
            current = self.win.multirun.host_by_key()
            restored, failures = update_identity(manager, current, previous, identities,
                                                 read_only=self.win.creds.host_is_read_only)
            self.win.tree.rebuild(refresh=False)
            if self.presentation.source == source and self.presentation.run_key == key:
                self.presentation.undone(tuple(restored), failures)
            if failures:
                self.win._notify(_("Some local key settings could not be restored. Review host configuration."),
                                 Level.WARNING)

        self.undo = undo
        message = (ngettext("{n} host uses the key now.", "{n} hosts use the key now.", count).format(n=count)
                   if not failed else _("Local IdentityFile: {ok} updated; {failed} not updated. Review host results.").format(
                       ok=count, failed=len(failed)))
        self.win._notify(message, Level.WARNING if failed else Level.SUCCESS,
                         action_label=_("Undo") if previous else None, action=undo if previous else None)
        return count

    def ask(self) -> None:
        self.run_and_destroy()


__all__ = ["DeployKeyDialog"]
