"""Native tunnel management composition; runtime ownership stays with the controller."""

from __future__ import annotations

from typing import TYPE_CHECKING

from gi.repository import Gtk

from ...tunnels import engine as E
from ...tunnels.model import DYNAMIC, KINDS, LOCAL, LOOPBACK, REMOTE, kind_label
from ..i18n import _
from ..theme.tokens import Size as Size
from ..key_tunnel_presentation import tunnel_summary
from ..widgets.forms import wrapped_label
from ..widgets.icon_button import set_accessible_name
from ..widgets.management import ActionBar, DetailsInspector, configure_dialog
from ..widgets.settings_forms import ChoiceCards, SettingsSection
from .management_layout import bind_viewport_height

if TYPE_CHECKING:
    from .tunnels import ForwardDialog, TunnelsDialog


def forward_form(dialog: ForwardDialog, forward, host_label: str, title: str) -> None:
    configure_dialog(dialog, title, _("Choose how traffic reaches its destination through SSH."), "sshm-transfer")
    route = SettingsSection(_("Forward type"), _("Host: {host}").format(host=host_label) if host_label else "")
    icons = {LOCAL: "go-next-symbolic", REMOTE: "go-previous-symbolic", DYNAMIC: "network-workgroup-symbolic"}
    choices = ChoiceCards([(kind, kind_label(kind), icons[kind]) for kind in KINDS],
                          forward.kind if forward.kind in KINDS else LOCAL)
    # Three homogeneous natural-width cards exceed this editor's declared width.
    # Two columns still collapse natively to one; IDs and radio grouping stay intact.
    choices.set_max_children_per_line(2)
    dialog.kind_buttons = choices.buttons
    route.add_widget(choices)
    dialog.explain = wrapped_label("", css_class="form-help")
    dialog.picture = wrapped_label("", css_class="mono")
    route.add_widget(dialog.explain)
    route.add_widget(dialog.picture)
    dialog.add_body(route)
    endpoints = SettingsSection(_("Endpoints"), _("The listening address controls who can reach this forward."))
    dialog.name = Gtk.Entry(text=forward.name)
    endpoints.add(_("_Name"), dialog.name)
    dialog.bind_host = Gtk.Entry(text=forward.bind_host or LOOPBACK)
    dialog.bind_port = Gtk.SpinButton.new_with_range(1, 65535, 1)
    dialog.bind_port.set_value(forward.bind_port or 8080)
    dialog.bind_host_row = endpoints.add(_("_Listen on"), dialog.bind_host)
    endpoints.add(_("Listening _port"), dialog.bind_port)
    dialog.dest_host = Gtk.Entry(text=forward.dest_host)
    dialog.dest_host.set_placeholder_text(_("resolved by the server (local) or this computer (remote)"))
    dialog.dest_port = Gtk.SpinButton.new_with_range(1, 65535, 1)
    dialog.dest_port.set_value(forward.dest_port or 80)
    dialog.dest_host_row = endpoints.add(_("_Destination"), dialog.dest_host)
    dialog.dest_port_row = endpoints.add(_("Destination p_ort"), dialog.dest_port)
    dialog.add_body(endpoints)
    policy = SettingsSection(_("Access and lifecycle"))
    dialog.allow_remote = Gtk.CheckButton.new_with_mnemonic(_("_Bind to all interfaces (other computers can use it)"))
    dialog.allow_remote.set_active(forward.allow_remote_bind)
    policy.add_widget(dialog.allow_remote)
    dialog.with_session = Gtk.CheckButton.new_with_mnemonic(_("Start with a _session of this host"))
    dialog.with_session.set_active(forward.auto_start_with_session)
    dialog.with_app = Gtk.CheckButton.new_with_mnemonic(_("Start with the _app"))
    dialog.with_app.set_active(forward.auto_start_with_app)
    dialog.stop_last = Gtk.CheckButton.new_with_mnemonic(_("Stop when the _last session of this host closes"))
    dialog.stop_last.set_active(bool(forward.stop_with_last_session))
    for widget in (dialog.with_session, dialog.with_app, dialog.stop_last):
        policy.add_widget(widget)
    dialog.note = Gtk.Entry(text=forward.note)
    dialog.note.set_placeholder_text(_("Note"))
    policy.add(_("_Note"), dialog.note)
    dialog.add_body(policy)
    dialog.messages = wrapped_label("", css_class="form-help")
    dialog.add_body(dialog.messages)
    dialog.set_initial_focus(dialog.name)
    # Initial values are applied before handlers: toggles never observe a half-built form.
    for button in dialog.kind_buttons.values():
        button.connect("toggled", lambda *_a: dialog._update())


def manager_actions(dialog: TunnelsDialog) -> None:
    dialog.use_owned_scrolling()
    configure_dialog(dialog, _("Tunnels"),
                     _("Manage SSH port forwards independently of terminal sessions."), "sshm-transfer")
    dialog.buttons = {}
    for name, label, callback in (("add", _("_Add Forward…"), dialog.add),
                                  ("toggle", _("_Start"), dialog.toggle), ("edit", _("_Edit…"), dialog.edit),
                                  ("delete", _("_Delete…"), dialog.delete),
                                  ("copy", _("_Copy Address"), dialog.copy_address),
                                  ("browser", _("Open in _Browser"), dialog.open_browser),
                                  ("stop_all", _("Stop A_ll"), dialog.stop_all)):
        button = Gtk.Button.new_with_mnemonic(label)
        button.connect("clicked", lambda *_a, action=callback: action())
        dialog.buttons[name] = button
    dialog.buttons["add"].get_style_context().add_class("suggested-action")
    dialog.buttons["delete"].get_style_context().add_class("destructive-action")
    dialog.add_body(ActionBar(dialog.buttons["add"], dialog.buttons["stop_all"]))
    dialog.search = Gtk.SearchEntry()
    dialog.search.set_placeholder_text(_("Search hosts, forwards or addresses"))
    dialog.search.set_activates_default(False)
    set_accessible_name(dialog.search, _("Filter tunnels"))
    dialog.add_body(dialog.search)
    dialog.set_initial_focus(dialog.search)


class TunnelPresentation:
    def __init__(self, dialog: TunnelsDialog) -> None:
        self.dialog = dialog
        self.states: list[str] = []
        self._details = None
        self.state_filter = Gtk.ComboBoxText()
        for value, label in (("", _("All states")), (E.ACTIVE, _("Active")), (E.STARTING, _("Starting")),
                             (E.RECONNECTING, _("Reconnecting")), (E.FAILED, _("Failed")), (E.STOPPED, _("Stopped"))):
            self.state_filter.append(value, label)
        self.state_filter.set_active(0)
        set_accessible_name(self.state_filter, _("Filter by tunnel state"))
        dialog.add_body(ActionBar(self.state_filter))
        self.summary = wrapped_label("", css_class="form-help")
        dialog.add_body(self.summary)
        self.inspector = DetailsInspector(_("Selected forward"))

    def mount_details(self) -> None:
        bind_viewport_height(self.dialog.tree.get_parent(), minimum_rows=5)
        self.dialog.add_body(ActionBar(*(self.dialog.buttons[name] for name in
                                             ("toggle", "edit", "delete", "copy", "browser"))))
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_propagate_natural_height(True)
        bind_viewport_height(scroll, maximum_rows=5)
        scroll.add(self.inspector)
        self.dialog.add_body(scroll)
        self.dialog.search.connect("search-changed", lambda *_a: self.dialog.refresh())
        self.state_filter.connect("changed", lambda *_a: self.dialog.refresh())

    def sync(self) -> None:
        dialog = self.dialog
        shown = sum(len(list(parent.iterchildren())) for parent in dialog.store)
        self.summary.set_text(tunnel_summary(self.states, shown))
        dialog.empty.set_text(_("No matching forwards. Clear the search or choose All states.") if self.states else
                              _("No forwards yet. Add one, or open a host's Port Forwarding page."))
        dialog.empty.set_visible(shown == 0)
        selected = dialog.selected()
        fields = ()
        if selected and selected[1]:
            host, forward = selected
            status = dialog.controller.status(host, forward)
            fields = ((_("Host"), host.alias), (_("Name"), forward.title),
                      (_("Type"), kind_label(forward.kind)), (_("Listen"), forward.listen_address),
                      (_("Destination"), forward.destination or "—"), (_("Status"), E.state_label(status)),
                      (_("Last error"), status.error or _("None reported")), (_("Note"), forward.note or "—"))
        elif selected:
            fields = ((_("Host"), selected[0].alias), (_("Selection"), _("Select a forward to manage it.")))
        if fields != self._details:
            self._details = fields
            if fields:
                self.inspector.set_fields(fields)
            else:
                self.inspector.clear(_("Select a forward to inspect its route, state and available actions."))


def host_picker_content(dialog, hosts):
    from ..widgets.searchable_list import SearchableList
    from ..widgets.management import configure_table

    configure_dialog(dialog, _("Choose an SSH host"), _("Choose the host that will carry this forward."), "sshm-transfer")
    # IDs remain values; only aliases are shown. No implicit selection.
    listing = SearchableList([(key, alias) for alias, key in hosts], search_label=_("Search hosts"),
                             list_label=_("Hosts"), placeholder=_("Search hosts"),
                             on_activate=lambda: dialog.response(Gtk.ResponseType.OK))
    listing.entry.set_activates_default(False)
    configure_table(listing.view)
    dialog.add_body(listing, expand=True)
    dialog.set_initial_focus(listing.entry)
    return listing
