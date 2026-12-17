"""Host page presentation using the shared native configuration components.

Controls and validation remain owned by HostDialog; these builders do not persist.
"""
from __future__ import annotations

from typing import TYPE_CHECKING
from gi.repository import Gtk

from ..i18n import _
from ..theme.tokens import Space
from ..validation import Validator, validate_hostname, validate_port
from ..widgets.settings_forms import SettingsSection
from ..widgets.icon_button import set_accessible_name
from . import linked_editor
from .settings_page_details import action_row, add_action

if TYPE_CHECKING:
    from .host_dialog import HostDialog


def page_general(self: HostDialog, labels: Gtk.SizeGroup) -> None:
    general = self.layout.new_page("general", _("General"), _("Choose a protocol and identify the connection."))
    sec = SettingsSection(_("Connection details"))
    self._protocol_row = sec.add(
        _("Pro_tocol"), self.protocol_combo, label_group=labels,
        help_text="" if self._protocols_enabled else _("This inventory is an OpenSSH config folder: SSH only."))
    self.protocol_combo.set_sensitive(self._protocols_enabled)
    self._alias_row = sec.add(_("Display name / _alias"), self.alias_entry, validator=self._alias_validator, label_group=labels,
                              help_text=_("The name used in the tree and with “ssh <alias>”."))
    self._hostname_row = sec.add(_("_Host name or address"), self.hostname_entry, validator=validate_hostname, label_group=labels,
                                 help_text=_("Leave empty to connect to the alias itself."))
    self._user_row = sec.add(_("_Username"), self.user_entry, label_group=labels)
    self._port_row = sec.add(_("_Port"), self.port_entry, validator=validate_port, label_group=labels)
    general.append(sec)
    self._sections["general"] = sec


def page_connection(self: HostDialog, labels: Gtk.SizeGroup) -> None:
    connection = self.layout.new_page("connection", _("SSH connection"), _("Private keys, jump hosts and agent forwarding for SSH-based connections."))
    sec = SettingsSection(_("Private key"), _("Leave empty to use the existing SSH identity and agent resolution."))
    # The buttons under the path: beside it they made the dialog wider than its standard width.
    picker = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=Space.XS)
    picker.pack_start(self.identity_combo, False, False, 0)
    buttons = action_row()
    browse = Gtk.Button.new_with_mnemonic(_("_Browse…"))
    browse.connect("clicked", lambda *_a: self._browse_identity())
    add_action(buttons, browse)
    if self._open_keys is not None:
        keys = Gtk.Button.new_with_mnemonic(_("SSH _Keys…"))
        keys.connect("clicked", lambda *_a: self._open_keys())
        add_action(buttons, keys)
    picker.pack_start(buttons, False, False, 0)
    self._identity_row = sec.add(_("Private _key"), picker, label_group=labels,
                                 help_text=_("Path of the identity file (IdentityFile)."))
    self.identity_warning = Gtk.Label()
    self.identity_warning.set_xalign(0.0)
    self.identity_warning.get_style_context().add_class("form-error")
    self.identity_warning.set_no_show_all(True)
    sec.add_widget(self.identity_warning)
    connection.append(sec)
    self._sections["connection"] = sec
    network = SettingsSection(_("Network & agent forwarding"))
    self.route_controls = linked_editor.RouteControls(self, network, labels)
    network.add_widget(self.forward_agent_check)
    network.add_widget(self.forward_agent_warning)
    connection.append(network)


def page_credentials(self: HostDialog, labels: Gtk.SizeGroup) -> None:
    creds = self.layout.new_page("credentials", _("Authentication"),
                                 _("Reuse a saved credential; its username replaces the User field."))
    sec = SettingsSection(_("Saved credential"))
    sec.add(_("_Credential"), self._credential_combo, label_group=labels)
    creds.append(sec)
    self._sections["credentials"] = sec

    pw = SettingsSection(_("Password source"))
    choices = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=Space.XS)
    for widget in (self._pw_shared_radio, self._pw_shared_hint, self._pw_host_radio, self._pw_secret,
                   self._pw_status_box):
        choices.pack_start(widget, False, False, 0)
    self._pw_row = pw.add(_("Password"), choices, label_group=labels,
                          help_text=_("Where the password for this host comes from. It is never shown or exported."))
    self._pw_row.label.set_mnemonic_widget(self._pw_shared_radio)
    set_accessible_name(choices, _("Password"))
    set_accessible_name(self._pw_secret.entry, _("Host password"))
    creds.append(pw)
    profile = SettingsSection(_("Session defaults"), _("Use an existing session profile; no active session is changed."))
    profile.add(_("Session _profile"), self._profile_combo, label_group=labels)
    creds.append(profile)
    self._update_password_ui()


def page_tags(self: HostDialog, labels: Gtk.SizeGroup) -> None:
    tags = self.layout.new_page("tags", _("Organization"), _("Used by search, filters and smart groups."))
    sec = SettingsSection(_("Classification"))
    sec.add(_("_Tags"), self.tags_entry, label_group=labels, help_text=_("Comma-separated."))
    sec.add(_("_Environment"), self.environment_entry, label_group=labels)
    sec.add(_("_Owner"), self.owner_entry, label_group=labels)
    sec.add(_("_Service"), self.service_entry, label_group=labels)
    tags.append(sec)
    self._sections["tags"] = sec
    notes = self.layout.new_page("notes", _("Notes"), _("Plain-text information about this host."))
    card = SettingsSection(_("Notes"), _("Keep context, instructions or other non-secret information here."))
    scroller = Gtk.ScrolledWindow()
    scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scroller.set_min_content_height(180)
    scroller.set_vexpand(True)
    scroller.add(self.notes_entry)
    from .host_draft import validate_notes
    from ..widgets.forms import FormRow

    self._notes_row = FormRow(
        _("_Notes"), self.notes_entry, value_getter=self.notes_entry.get_text,
        validator=lambda text: _(message) if (message := validate_notes(text)) else None,
        help_text=_("Text wraps automatically. The inventory format does not support line breaks."))
    for widget in (self._notes_row.label, self._notes_row.help, scroller, self._notes_row.error):
        card.add_widget(widget)
    card.grid.set_vexpand(True)
    card.set_child_packing(card.grid, True, True, 0, Gtk.PackType.START)
    self.notes_entry.get_buffer().connect("changed", lambda *_: self._notes_row.set_error(None))
    set_accessible_name(self.notes_entry, _("Host notes"))
    notes.append(card, expand=True)


def page_ssh_options(self: HostDialog, labels: Gtk.SizeGroup, validator: Validator) -> None:
    options = self.layout.new_page(
        "ssh_options",
        _("SSH Options"),
        _("Any other ssh_config option, one key=value per line — for example ProxyCommand, "
          "ServerAliveInterval, LocalForward, RemoteForward or DynamicForward."),
    )
    scroller = Gtk.ScrolledWindow()
    scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
    scroller.set_shadow_type(Gtk.ShadowType.IN)
    scroller.set_min_content_height(220)
    scroller.add(self.extras_view)
    card = SettingsSection(_("OpenSSH options"), _("These values override inherited SSH configuration."))
    self._extras_row = card.add(
        _("SSH options"),
        scroller,
        validator=validator,
        value_getter=self._extras_text,
    )
    self._extras_row.label.set_mnemonic_widget(self.extras_view)
    set_accessible_name(self.extras_view, _("SSH options"))
    options.append(card, expand=True)
    self.extras_view.get_buffer().connect("changed", lambda *_: self._extras_row.validate())


def page_permissions(self: HostDialog, labels: Gtk.SizeGroup) -> None:
    perms = self.layout.new_page("permissions", _("Permissions"),
                                 _("Local, advisory restrictions for this host. They are stored as comments in the config file."))
    card = SettingsSection(_("Local permissions"), _("Advisory application restrictions, not server-side access control."))
    for check in (self._perm_view_check, self._perm_connect_check, self._perm_edit_check):
        card.add_widget(check)
    perms.append(card)



def reveal_error(self: HostDialog, page_id: str) -> None:
    """Select the invalid page and let native focus reveal the field in its scroller."""
    self.layout.set_error(_("Review the highlighted field before saving."))
    if page_id == "rdp" and self._ensure_rdp_pages().reveal_problem(self.layout.show_page):
        return
    if page_id == "transfer" and self.transfer_page.reveal_problem(self.layout.show_page):
        return
    self.layout.show_page(page_id)
    if page_id == "connection":
        self.route_controls.combo.grab_focus()
        return
    rows = {"general": self._sections["general"].rows, "notes": [self._notes_row],
            "credentials": [self._pw_row], "ssh_options": [self._extras_row]}
    for row in rows.get(page_id, ()):
        if row.error.get_visible():
            focus = {"notes": self.notes_entry, "ssh_options": self.extras_view,
                     "credentials": self._pw_secret.entry if self._pw_secret.get_visible()
                     else self._pw_host_radio}.get(page_id, row.control)
            focus.grab_focus()
            return
