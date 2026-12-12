"""Key-specific composition around the established prompt and secret dialogs."""

from __future__ import annotations

from typing import Optional

from gi.repository import Gtk

from ..i18n import _
from ..widgets.forms import FormSection
from ..widgets.management import configure_dialog
from ..widgets.secret_entry import SecretEntry
from ..widgets.settings_forms import SettingsSection
from .confirm import ConfirmDialog
from .prompt import PromptDialog


def confirm(parent: Optional[Gtk.Window], title: str, message: str = "", *, confirm_label: str = "",
            destructive: bool = False, default_confirm: Optional[bool] = None) -> bool:
    """Same confirmation contract, including Cancel default for destructive actions."""
    dialog = ConfirmDialog(parent, title, message, confirm_label=confirm_label,
                           destructive=destructive, default_confirm=default_confirm)
    intro = dialog.get_content_area().get_children()[0]
    configure_dialog(dialog, title, message, "sshm-warning" if destructive else "sshm-key")
    intro.destroy()
    return dialog.ask()


def rename_key(parent: Gtk.Window, current: str) -> Optional[str]:
    dialog = PromptDialog(parent, _("Rename Key"), default=current, field_label=_("New file name:"),
                          accept_label=_("_Rename"))
    configure_dialog(dialog, _("Rename key"), _("Rename the key file and its public-key file together."), "sshm-key")
    row = dialog._row
    for widget in (row.label, row.control, row.help, row.error):
        container = widget.get_parent()
        if container is not None:
            container.remove(widget)
    old = dialog.get_content_area().get_children()[1]
    card = SettingsSection(_("File name"))
    card.add_row(row)
    old.destroy()
    dialog.add_body(card)
    return dialog.ask()


def style_secret(dialog) -> None:
    """Reparent the existing validated controls, retaining their secret/lifetime owner."""
    body = dialog.get_content_area()
    intro = body.get_children()[0]
    configure_dialog(dialog, dialog.get_title(), _("Passphrases protect the private key on this computer."), "sshm-key")
    intro.destroy()
    for child in list(body.get_children()):
        if isinstance(child, FormSection):
            section = SettingsSection(_("Passphrase"))
            for row in child.rows:
                for widget in (row.label, row.control, row.help, row.error):
                    container = widget.get_parent()
                    if container is not None:
                        container.remove(widget)
                section.add_row(row)
            position = body.get_children().index(child)
            child.destroy()
            dialog.add_body(section)
            body.reorder_child(section, position)
        elif isinstance(child, SecretEntry):
            position = body.get_children().index(child)
            body.remove(child)
            section = SettingsSection(_("Unlock key"))
            section.add(_("_Passphrase"), child)
            dialog.add_body(section)
            body.reorder_child(section, position)
