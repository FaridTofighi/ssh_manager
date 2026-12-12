"""Native export composition; values and submission remain in their original owners."""

from gi.repository import Gtk

from ..i18n import _, ngettext
from ..theme.tokens import Space
from ..widgets.forms import wrapped_label
from ..widgets.icon_button import set_accessible_name
from ..widgets.secret_entry import SecretEntry
from ..widgets.settings_forms import ChoiceCards, SettingsSection


def scope_section(group_label: str, host_count: int, scope: str):
    section = SettingsSection(_("Export scope"), _("Choose the inventory content to include in this file."))
    cards = ChoiceCards((("all", _("Whole inventory"), "view-grid-symbolic"),
                         ("groups", _("Selected group"), "folder-symbolic"),
                         ("hosts", _("Selected hosts"), "network-server-symbolic")), scope)
    for key, text in (("all", _("_Whole inventory")), ("groups", _("Selected _group")),
                      ("hosts", _("Selected _hosts"))):
        button = cards.buttons[key]
        for child in button.get_child().get_children():
            if isinstance(child, Gtk.Label):
                child.set_text_with_mnemonic(text)
                child.set_mnemonic_widget(button)
    cards.buttons["groups"].set_sensitive(bool(group_label))
    cards.buttons["hosts"].set_sensitive(host_count > 0)
    cards.buttons["groups"].set_tooltip_text(group_label or _("Select a group in the sidebar first."))
    cards.buttons["hosts"].set_tooltip_text(
        ngettext("One selected host", "{n} selected hosts", host_count).format(n=host_count)
        if host_count else _("Select hosts in the sidebar first."))
    section.add_widget(cards)
    summary = wrapped_label(css_class="settings-status")
    summary.set_selectable(True)
    set_accessible_name(summary, _("Export scope details"))

    def changed(*_args):
        selected = cards.get_active_id()
        text = (_("Every group and host in this inventory.") if selected == "all" else
                _("Group and all subgroups: {name}").format(name=group_label) if selected == "groups" else
                ngettext("One selected host, with its containing groups.",
                         "{n} selected hosts, with their containing groups.", host_count).format(n=host_count))
        summary.set_text(text)

    for button in cards.buttons.values():
        button.connect("toggled", changed)
    changed()
    section.add_widget(summary)
    return section, cards


def protection_fields(section: SettingsSection):
    fields = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=Space.S)
    fields.connect("style-updated", lambda widget: widget.set_spacing(Space.S))
    first, second = SecretEntry(_("Passphrase")), SecretEntry(_("Repeat the passphrase"))
    for text, entry in ((_('Passphrase'), first), (_('Repeat the passphrase'), second)):
        set_accessible_name(entry.entry, text)
        row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=Space.XS)
        label = Gtk.Label.new_with_mnemonic(text)
        label.set_xalign(0)
        label.set_mnemonic_widget(entry.entry)
        row.pack_start(label, False, False, 0)
        row.pack_start(entry, False, False, 0)
        fields.pack_start(row, False, False, 0)
    strength = wrapped_label(css_class="form-help")
    fields.pack_start(strength, False, False, 0)
    section.add_widget(fields)
    fields.show_all()
    fields.set_no_show_all(True)
    return fields, first, second, strength


def privacy_section():
    section = SettingsSection(_("Privacy"))
    notice = wrapped_label(css_class="settings-status")
    section.add_widget(notice)
    section.add_widget(wrapped_label(_(
        "Never exported: passwords, private key contents, certificate pins, macros, the master "
        "password, application settings (except selected environment definitions), history and window state. "
        "Key file paths and credential names and usernames may be included."), css_class="form-help"))
    return section, notice
