"""Native key management composition; operations remain in ssh_keys."""

from __future__ import annotations

from typing import TYPE_CHECKING

from gi.repository import Gtk, Pango

from ..i18n import _
from ..theme.tokens import Size as Size
from ..key_tunnel_presentation import key_fields, key_matches
from ..widgets.forms import wrapped_label
from ..widgets.icon_button import set_accessible_name
from ..widgets.management import (ActionBar, DetailsInspector, configure_compact_dialog,
                                  configure_dialog, configure_table)
from ..widgets.settings_forms import SettingsSection
from .management_layout import bind_viewport_height
from .operation_layout import scroll_actions

if TYPE_CHECKING:
    from .ssh_keys import GenerateKeyDialog, SshKeysDialog


def _set_location_status(label: Gtk.Label, text: str) -> None:
    """A long directory must not consume the list's vertical allocation."""
    label.set_line_wrap(False)
    label.set_single_line_mode(True)
    label.set_ellipsize(Pango.EllipsizeMode.END)
    label.set_width_chars(1)
    label.set_max_width_chars(1)
    label.set_text(text)
    label.set_tooltip_text(text)
    set_accessible_name(label, text)


def generation_form(dialog: GenerateKeyDialog, keys, kinds, secret_entry) -> None:
    # Controls and key services are passed from the original patchable module.
    K = keys
    configure_dialog(dialog, _("Generate SSH key"), _("Create a key pair and choose how to protect it."), "sshm-key")
    identity = SettingsSection(_("Key identity"), _("The private key stays on this computer."))
    dialog.name = Gtk.Entry(text=dialog.controller.suggest("id_ed25519"))
    dialog.name_row = identity.add(_("File _name"), dialog.name)
    dialog.kind = Gtk.ComboBoxText()
    for index, (_kind, _bits, label) in enumerate(kinds):
        dialog.kind.append(str(index), label)
    dialog.kind.set_active(0)
    identity.add(_("_Type"), dialog.kind)
    dialog.comment = Gtk.Entry(text=dialog.controller.default_comment())
    identity.add(_("_Comment"), dialog.comment)
    dialog.add_body(identity)
    protection = SettingsSection(_("Protection"), _("A passphrase protects the private key file."))
    dialog.passphrase = secret_entry(_("Passphrase"), show_strength=True)
    protection.add(_("_Passphrase"), dialog.passphrase)
    dialog.confirm = secret_entry(_("Repeat the passphrase"))
    dialog.confirm_row = protection.add(_("Con_firm"), dialog.confirm)
    dialog.remember = Gtk.CheckButton.new_with_mnemonic(_("_Remember the passphrase in Ophion (encrypted)"))
    protection.add_widget(dialog.remember)
    dialog.add_body(protection)
    dialog.warning = wrapped_label("", css_class="form-help")
    dialog.add_body(dialog.warning)
    detail = (_("Saved in {folder} (the private key 0600). With a passphrase the key is encrypted "
                "in OpenSSH format.").format(folder=dialog.controller.ssh_dir) if K.bcrypt_available() else
              _("bcrypt is not installed: RSA and ECDSA keys with a passphrase use the encrypted PEM "
                "format; Ed25519 keys need bcrypt for a passphrase."))
    dialog.add_body(wrapped_label(detail, css_class="form-help"))
    dialog.spinner = Gtk.Spinner()
    dialog.add_body(dialog.spinner)
    dialog.set_initial_focus(dialog.name)


class KeyPresentation:
    """Retained table filter and bounded selection inspector; no filesystem reads."""

    def __init__(self, dialog: SshKeysDialog) -> None:
        self.dialog = dialog
        dialog.use_owned_scrolling()
        self._filtering = False
        self._details = None
        configure_compact_dialog(dialog,
                                 _("Manage key files on this computer and the public keys trusted by your hosts."))
        dialog.buttons["generate"].get_style_context().add_class("suggested-action")
        dialog.add_body(scroll_actions(ActionBar(dialog.buttons["generate"], dialog.buttons["import"])))
        self.search = Gtk.SearchEntry()
        self.search.set_activates_default(False)
        self.search.set_placeholder_text(_("Search names, fingerprints, comments or paths"))
        set_accessible_name(self.search, _("Search SSH keys"))
        dialog.add_body(self.search)
        self.filter = dialog.store.filter_new()
        self.filter.set_visible_func(lambda model, iterator, _data: key_matches(
            tuple(model[iterator]), self.search.get_text()))
        dialog.view.set_model(self.filter)
        configure_table(dialog.view)
        self.search.connect("search-changed", self.refilter)
        dialog.set_initial_focus(self.search)
        self.inspector = DetailsInspector(_("Selected key"))
        self.empty = wrapped_label(_("No SSH keys yet. Generate a key or import an existing private key."),
                                   css_class="form-help")
        self.empty.set_no_show_all(True)

    def mount_details(self) -> None:
        dialog = self.dialog
        bind_viewport_height(dialog.view.get_parent(), minimum_rows=5)
        dialog.add_body(self.empty)
        actions = ActionBar(*(dialog.buttons[name] for name in
                              ("copy", "show", "deploy", "derive", "passphrase", "rename", "delete", "reveal")))
        dialog.buttons["delete"].get_style_context().add_class("destructive-action")
        dialog.add_body(scroll_actions(actions))
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_propagate_natural_height(True)
        bind_viewport_height(scroll, minimum_rows=3, maximum_rows=5)
        scroll.add(self.inspector)
        dialog.add_body(scroll)

    def refilter(self, *_args) -> None:
        selected = self.dialog.selected()
        self._filtering = True
        self.filter.refilter()
        self._filtering = False
        if selected:
            self.dialog.select(str(selected.path))
        self.dialog._sync()

    def sync(self) -> None:
        if self._filtering:
            return
        model, iterator = self.dialog.view.get_selection().get_selected()
        fields = key_fields(tuple(model[iterator])) if iterator is not None else ()
        if fields != self._details:
            self._details = fields
            if fields:
                self.inspector.set_fields(fields)
            else:
                self.inspector.clear(_("Select a key to inspect its metadata and available actions."))
        shown, total = len(self.filter), len(self.dialog.store)
        self.empty.set_text(_("No matching keys. Clear the search to show all keys.") if total else
                            _("No SSH keys yet. Generate a key or import an existing private key."))
        self.empty.set_visible(shown == 0)
        _set_location_status(self.dialog.status, _("{shown} of {total} entries · Keys in {folder}").format(
            shown=shown, total=total, folder=self.dialog.controller.ssh_dir))
