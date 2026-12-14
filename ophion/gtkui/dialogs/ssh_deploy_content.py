"""Native SSH key deployment composition; operations remain on DeployKeyDialog."""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional, Sequence

from gi.repository import Gtk, Pango

from ... import ssh_keys as K
from ..constants import Icons
from ..deploy_presentation import (host_identity, initial_key, inventory_source, key_fields, key_label, recovery,
                                   remote_summary, same_inventory, same_run_key, target_summary)
from ..i18n import _, ngettext
from ..theme.tokens import Space
from ..widgets.forms import wrapped_label
from ..widgets.icon_button import set_accessible_name
from ..widgets.management import ActionBar, DetailsInspector, configure_dialog, configure_plain_tooltip, configure_table
from ..widgets.searchable_list import SearchableList
from ..widgets.settings_forms import SettingsSection

if TYPE_CHECKING:
    from .ssh_keys_deploy import DeployKeyDialog


class DeployKeySelection(SearchableList):
    """Native searchable metadata with the original combo selection accessors."""

    def get_active_id(self) -> Optional[str]:
        selected = self.selected()
        return selected[0] if selected else None

    def set_active_id(self, value: str) -> bool:
        return self.select_value(value)

    def set_active(self, index: int) -> None:
        if index < 0:
            self.view.get_selection().unselect_all()
        else:
            self._select_path(index)


class DeployPresentation:
    def __init__(self, dialog: DeployKeyDialog, key: Optional[K.KeyInfo]) -> None:
        self.dialog = dialog
        self.run_key: Optional[K.KeyInfo] = None
        self.applied: set[str] = set()
        self.failures: dict[str, str] = {}
        self.source: tuple = ()
        self.identities: dict[str, tuple] = {}
        self.closed = False
        dialog.use_owned_scrolling()
        dialog.connect("destroy", self.destroyed)
        self._detail_fields: tuple[tuple[str, str], ...] = ()
        self._result_fields: tuple[tuple[str, str], ...] = ()
        configure_dialog(dialog, _("Install SSH key on hosts"),
                         _("Add a public key using each host's saved credentials, then verify key-only login."),
                         Icons.KEY)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=Space.M)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.add(content)
        dialog.add_body(scroll, expand=True)
        section = SettingsSection(_("Public key"), _("Search key metadata, then verify the selected fingerprint."))
        initial = initial_key(dialog.keys, key)
        dialog.key_combo = DeployKeySelection(
            [(str(info.path), key_label(info)) for info in dialog.keys], initial=initial, min_height=96,
            search_label=_("Search SSH keys"), list_label=_("The key to install"),
            placeholder=_("Search name, type, fingerprint or path…"),
            count_text=lambda shown, total, filtered: ngettext("{n} key", "{n} keys", shown).format(n=shown))
        dialog.key_combo.entry.set_activates_default(False)
        configure_table(dialog.key_combo.view)
        section.add_widget(dialog.key_combo)
        self.key_details = DetailsInspector(_("Selected key"))
        section.add_widget(self.key_details)
        content.pack_start(section, False, False, 0)

        targets = SettingsSection(_("Target hosts"), _("Only the chosen hosts receive the public key."))
        dialog.hosts_label = Gtk.Label(xalign=0)
        dialog.change = Gtk.Button.new_with_mnemonic(_("_Choose Hosts…"))
        dialog.change.connect("clicked", lambda *_a: dialog.change_hosts())
        targets.add_widget(ActionBar(dialog.hosts_label, dialog.change))
        self.targets = wrapped_label("")
        targets.add_widget(self.targets)
        content.pack_start(targets, False, False, 0)

        remote = SettingsSection(_("Remote installation results"))
        self.summary = wrapped_label(_("No deployment results yet."))
        remote.add_widget(self.summary)
        dialog.store = Gtk.ListStore(str, str, str, str, str)
        dialog.view = Gtk.TreeView(model=dialog.store)
        set_accessible_name(dialog.view, _("Results per host"))
        status = Gtk.TreeViewColumn(_("Status"))
        icon = Gtk.CellRendererPixbuf()
        status.pack_start(icon, False)
        status.add_attribute(icon, "icon-name", 4)
        word = Gtk.CellRendererText()
        status.pack_start(word, True)
        status.add_attribute(word, "text", 2)
        dialog.view.append_column(Gtk.TreeViewColumn(_("Host"), Gtk.CellRendererText(), text=1))
        dialog.view.append_column(status)
        message = Gtk.CellRendererText()
        message.set_property("ellipsize", Pango.EllipsizeMode.END)
        column = Gtk.TreeViewColumn(_("Message"), message, text=3)
        column.set_expand(True)
        dialog.view.append_column(column)
        configure_plain_tooltip(dialog.view, 3)
        configure_table(dialog.view)
        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroller.set_min_content_height(140)
        scroller.set_vexpand(True)
        scroller.add(dialog.view)
        remote.add_widget(scroller)
        # SettingsSection's default grid is deliberately non-expanding for forms.
        # This results section instead gives its surplus height to the native table.
        remote.set_child_packing(remote.grid, True, True, 0, Gtk.PackType.START)
        self.result_details = DetailsInspector(_("Selected result"))
        self.result_details.clear(_("Select a host result to see verification and recovery details."))
        remote.add_widget(self.result_details)
        content.pack_start(remote, True, True, 0)

        local = SettingsSection(_("Local IdentityFile setting"),
                                _("Installing the public key does not change the local Inventory. "
                                  "Apply Key Setting updates only hosts with verified key-only login."))
        dialog.set_identity = Gtk.CheckButton.new_with_mnemonic(
            _("_Set as the key for the hosts where it works (IdentityFile)"))
        local.add_widget(dialog.set_identity)
        self.local_status = wrapped_label(_("IdentityFile has not been applied by this dialog."))
        local.add_widget(self.local_status)
        self.apply_hint = wrapped_label("")
        local.add_widget(self.apply_hint)
        dialog.apply_button = self.button(_("_Apply Key Setting"), dialog.apply_identity)
        local.add_widget(ActionBar(dialog.apply_button))
        content.pack_start(local, False, False, 0)

        dialog.install_button = self.button(_("_Install public key"), dialog.start)
        dialog.install_button.get_style_context().add_class("suggested-action")
        dialog.retry_button = self.button(_("_Retry Failed"), dialog.retry_failed)
        dialog.copy_button = self.button(_("_Copy Report"), dialog.copy_report)
        dialog.add_body(ActionBar(dialog.install_button, dialog.retry_button, dialog.copy_button))
        dialog.add_body(wrapped_label(_("Closing this dialog does not cancel an installation already in progress.")))
        dialog.key_combo.view.get_selection().connect("changed", lambda *_a: dialog._sync())
        dialog.view.get_selection().connect("changed", lambda *_a: self.results())

    @staticmethod
    def button(label, callback):
        button = Gtk.Button.new_with_mnemonic(label)
        button.connect("clicked", lambda *_a: callback())
        return button

    def hosts(self) -> None:
        dialog = self.dialog
        hosts = dialog._hosts()
        aliases = [hosts[key].alias for key in dialog.host_keys if key in hosts]
        self.targets.set_text(target_summary(aliases, len(dialog.host_keys) - len(aliases)))
        self.targets.set_tooltip_text("\n".join(aliases))

    def sync(self) -> None:
        key = self.dialog.selected_key()
        fields = key_fields(key) if key else (("", _("Select a key with a readable public half.")),)
        if fields != self._detail_fields:
            self._detail_fields = fields
            self.key_details.set_fields(fields)
        hint = ""
        if self.run_key is not None and not self.can_apply():
            hint = _("Choose the same key used by this run. If Inventory changed, install and verify again.")
        self.apply_hint.set_text(hint)
        self.results()

    def started(self, key: K.KeyInfo) -> None:
        self.run_key = key
        self.source = inventory_source(self.dialog.win.manager)
        hosts = self.dialog._hosts()
        self.identities = {target.key: host_identity(hosts[target.key]) for target in self.dialog.job.targets
                           if target.key in hosts}
        self.failures.clear()
        self.applied.clear()
        self.local_status.set_text(_("IdentityFile has not been applied for this run."))
        self._result_fields = ()
        self.result_details.clear(_("Select a host result to see verification and recovery details."))

    def can_apply(self) -> bool:
        return same_run_key(self.dialog.selected_key(), self.run_key) and same_inventory(
            self.dialog.win.manager, self.source)

    def results(self) -> None:
        dialog = self.dialog
        results = dialog.job.results() if dialog.job else []
        self.summary.set_text(remote_summary(results, dialog.running))
        model, tree_iter = dialog.view.get_selection().get_selected()
        result = next((r for r in results if tree_iter is not None and r.key == model[tree_iter][0]), None)
        if result is None:
            if self._result_fields:
                self._result_fields = ()
                self.result_details.clear(_("Select a host result to see verification and recovery details."))
            return
        fields = [(_("Host"), result.alias), (_("Remote installation"), K.deploy_status_label(result.status)),
                  (_("Key-only login"), _("Verified") if result.verified else _("Not verified")),
                  (_("Message"), result.message), (_("Recovery"), recovery(result))]
        if self.run_key is not None:
            fields.extend(((_("Run key"), self.run_key.name), (_("Fingerprint"), self.run_key.fingerprint)))
        fields.append((_("Local IdentityFile"), self.failures.get(result.key) or (
            _("Apply completed") if result.key in self.applied else _("Not applied by this run"))))
        if tuple(fields) != self._result_fields:
            self._result_fields = tuple(fields)
            self.result_details.set_fields(fields)

    def applied_identity(self, keys: Sequence[str], failures: dict[str, str]) -> None:
        self.applied.update(keys)
        self.failures = failures
        if self.closed:
            return
        self.local_status.set_text(_("Local IdentityFile: {ok} updated; {failed} not updated. "
                                    "Remote installation results are unchanged.").format(ok=len(keys), failed=len(failures)))
        self.results()

    def undone(self, keys: Sequence[str], failures: dict[str, str]) -> None:
        self.applied.difference_update(keys)
        self.failures = failures
        if self.closed:
            return
        self.local_status.set_text(_("Local Undo: {ok} restored; {failed} not restored. "
                                    "Remote public keys remain installed.").format(ok=len(keys), failed=len(failures)))
        self.results()

    def destroyed(self, _widget) -> None:
        self.closed = True
