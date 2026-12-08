"""Native transfer Environment controls, kept outside the existing large dialogs."""
from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from ..i18n import _  # noqa: E402
from ..widgets.environment_combo import registry_of  # noqa: E402
from ..widgets.forms import FormSection  # noqa: E402
from ...importers.native import ColorPolicy, ImportStatus, NativeImportReport, publish_native  # noqa: E402
from ...importers.native_environments import EnvironmentPolicy  # noqa: E402
from ..theme.tokens import Space  # noqa: E402
from ..widgets.icon_button import set_accessible_name  # noqa: E402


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


class ImportEnvironmentControls(Gtk.Box):
    def __init__(self, changed):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=Space.XS)
        self.check = Gtk.CheckButton.new_with_mnemonic(_("Import _environments"))
        self.check.set_active(True)
        self.policy = Gtk.ComboBoxText()
        self.policy.append(EnvironmentPolicy.ADD_MISSING.value, _("Keep mine (default)"))
        self.policy.append(EnvironmentPolicy.UPDATE_EXISTING.value, _("Also update colour, badge and protection"))
        self.policy.set_active(0)
        set_accessible_name(self.policy, _("If an environment already exists here"))
        self.policy.set_tooltip_text(_("Importing never removes protection from an existing environment."))
        self.pack_start(self.check, False, False, 0)
        label = Gtk.Label.new_with_mnemonic(_("If an environment already exists _here"))
        label.set_xalign(0)
        label.set_line_wrap(True)
        label.set_max_width_chars(45)
        label.set_mnemonic_widget(self.policy)
        self.pack_start(label, False, False, 0)
        label.show()
        self.pack_start(self.policy, False, False, 0)
        self.check.connect("toggled", lambda button: (self.policy.set_sensitive(button.get_active()), changed()))
        self.set_no_show_all(True)
        self.check.show()
        self.policy.show()

    def show_document(self, document):
        self.set_visible(bool(document.environments or any("environment" in h.metadata for h in document.hosts())))

    def values(self) -> dict:
        return dict(import_environments=self.check.get_active(),
                    environment_policy=EnvironmentPolicy(self.policy.get_active_id()))

    def has_definitions(self, document) -> bool:
        return bool(document and document.environments and self.check.get_active())


def import_checks(sync_options, update_selection) -> tuple:
    """Existing options plus the additive Environment controls; callers keep their patchable attributes."""
    what = FormSection(_("What to import"))
    colors = Gtk.CheckButton.new_with_mnemonic(_("Import _colours"))
    colors.set_active(True)
    colors.connect("toggled", lambda *_a: sync_options())
    what.add_widget(colors)
    policy = Gtk.ComboBoxText()
    policy.append(ColorPolicy.IF_EMPTY.value, _("Only where a group or host has no colour yet"))
    policy.append(ColorPolicy.OVERWRITE.value, _("Replace existing colours"))
    policy.append(ColorPolicy.NONE.value, _("Don't change colours"))
    policy.set_active_id(ColorPolicy.IF_EMPTY.value)
    what.add(_("Colours of existing _groups"), policy)
    notes = Gtk.CheckButton.new_with_mnemonic(_("Import _notes and tags"))
    notes.set_active(True)
    what.add_widget(notes)
    protocols = tuple(Gtk.CheckButton.new_with_mnemonic(label) for label in
                      (_("_SSH hosts"), _("_RDP hosts"), _("_FTP / FTPS / SFTP hosts")))
    for check in protocols:
        check.set_active(True)
        check.connect("toggled", lambda *_a: update_selection())
        what.add_widget(check)
    empty = Gtk.CheckButton.new_with_mnemonic(_("Skip _empty groups"))
    what.add_widget(empty)
    smart = Gtk.CheckButton.new_with_mnemonic(_("Import s_mart groups"))
    smart.set_no_show_all(True)
    what.add_widget(smart)
    environments = ImportEnvironmentControls(update_selection)
    what.add_widget(environments)
    return what, colors, policy, notes, *protocols, empty, smart, environments


def prepare_plan(plan, definitions):
    plan.local_environments = tuple(definitions)
    return plan


def committed_result(dialog, value, error):
    """Called only by the GTK task callback, before rendering the result/report."""
    if error is not None:
        value = NativeImportReport(ImportStatus.FAILED, _("The import did not complete. Reopen the inventory before retrying."))
        dialog._manager._native_import_uncertain = True
    publish_native(value, dialog._manager)
    callback = getattr(dialog, "after_commit", None)
    if value.status is ImportStatus.SUCCESS and callback is not None:
        try:
            value.warnings.extend(callback(value))
        except Exception:
            value.warnings.append(_("The hosts were imported, but some settings could not be applied."))
        dialog.after_commit_applied = True
    return value
