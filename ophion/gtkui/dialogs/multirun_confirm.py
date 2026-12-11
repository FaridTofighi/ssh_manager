"""Run Command: the confirmation before a run on many hosts or with a command that can disrupt servers.

The host count in the title, the hosts in a scrollable, searchable list of
fixed height (``SearchableList``: never a giant message), and for a command
that matches :data:`~ophion.multirun.safety.DANGEROUS_PATTERNS` a check
box "I understand this can disrupt the servers" that enables **Run**. The
check is advisory: it never says a command is safe.
"""

from __future__ import annotations

from typing import Optional, Sequence

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # type: ignore  # noqa: E402

from ...multirun.engine import Target  # noqa: E402
from ...multirun.safety import dangerous_matches  # noqa: E402
from ..constants import Icons  # noqa: E402
from ..widgets.management import configure_dialog  # noqa: E402
from .multirun_layout import confirmation_review  # noqa: E402
from ..i18n import _, ngettext  # noqa: E402
from ..widgets.searchable_list import SearchableList  # noqa: E402
from .base import BaseDialog, DialogSize, is_accept  # noqa: E402


class RunConfirmDialog(BaseDialog):
    def __init__(self, parent: Optional[Gtk.Window], targets: Sequence[Target], command: str) -> None:
        BaseDialog.__init__(self, parent, _("Run Command"), size=DialogSize.MEDIUM, resizable=False)
        configure_dialog(self, _("Run Command"), _("Review the command and its targets before execution."), Icons.TERMINAL)
        count = len(targets)
        self.matches = dangerous_matches(command)
        self.title_label = Gtk.Label(label=ngettext("Run the command on {n} host?", "Run the command on {n} hosts?",
                                                    count).format(n=count))
        self.title_label.set_xalign(0.0)
        self.title_label.get_style_context().add_class("section-title")
        self.matched_label = Gtk.Label()
        self.matched_label.set_xalign(0.0)
        self.matched_label.set_line_wrap(True)
        self.advisory_label = Gtk.Label()
        self.advisory_label.set_xalign(0.0)
        self.advisory_label.set_line_wrap(True)
        self.advisory_label.get_style_context().add_class("form-help")
        self.understand = Gtk.CheckButton.new_with_mnemonic(_("_I understand this can disrupt the servers"))
        if self.matches:
            self.matched_label.set_text(_("⚠ The command contains: {list}").format(list=", ".join(self.matches)))
            self.matched_label.get_style_context().add_class("form-error")
        self.advisory_label.set_text(_("This check only looks for some known patterns; it never means a command "
                                       "is safe."))
        self.add_body(confirmation_review(self, command))
        items = [(t.key, f"{t.alias}   {t.group}" if t.group else t.alias) for t in targets]  # (value, label)
        self.hosts = SearchableList(items, search_label=_("Search the hosts"), list_label=_("Hosts the command runs on"),
                                    placeholder=_("Search the hosts"), min_height=8 * 24)
        self.hosts.scroller.set_max_content_height(8 * 24)
        self.hosts.scroller.set_propagate_natural_height(False)
        self.hosts.entry.set_activates_default(False)
        self.add_body(self.hosts)
        self.add_cancel()
        self.add_primary(_("_Run"), destructive=bool(self.matches), default=not self.matches)
        self.understand.connect("toggled", lambda *_a: self._sync())
        self._sync()

    def _sync(self) -> None:
        self.primary_button.set_sensitive(not self.matches or self.understand.get_active())

    def ask(self) -> bool:
        return is_accept(self.run_and_destroy())


__all__ = ["RunConfirmDialog"]
