"""Native transfer Environment controls, kept outside the existing large dialogs."""
from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from ..i18n import _  # noqa: E402
from ..widgets.environment_combo import registry_of  # noqa: E402
from ..widgets.forms import FormSection  # noqa: E402


def export_checks(parent: Gtk.Window | None, section: FormSection, has_smart_groups: bool) -> tuple:
    labels = (_("_Colours of groups and hosts"), _("_Notes and tags"),
              _("C_redential references (names and usernames only)"), _("_Smart groups"),
              _("_Environments (names, colours and protection)"))
    checks = tuple(Gtk.CheckButton.new_with_mnemonic(label) for label in labels)
    for check, active in zip(checks, (True, True, True, False, True)):
        check.set_active(active)
        section.add_widget(check)
    checks[3].set_sensitive(has_smart_groups)
    checks[4].set_sensitive(bool(registry_of(parent).items))
    if not checks[4].get_sensitive():
        checks[4].set_tooltip_text(_("No environments are defined. Existing host environment text is still included."))
    return checks
