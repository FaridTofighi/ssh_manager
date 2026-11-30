"""Setting an environment on many hosts: a folder's hosts (context menu) and the selected hosts (bulk dialog).

The dialog asks; the hosts are written on the main thread through ``environment_writes.apply_changes`` (one
store transaction), read-only and shared hosts are skipped with a notice, and the editable-inventory guard is
always called first (found bug #3: the UI guard is the only protection for a single-file inventory).
"""

from __future__ import annotations

from typing import Any, List, Optional, Sequence, Tuple

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # type: ignore  # noqa: E402

from ...environment_hosts import Change, set_all, snapshot  # noqa: E402
from ..dialogs.base import BaseDialog, DialogSize, is_accept  # noqa: E402
from ..i18n import _, ngettext  # noqa: E402
from ..theme.tokens import Level  # noqa: E402
from ..widgets.environment_combo import environment_combo  # noqa: E402
from ..widgets.forms import FormSection, wrapped_label  # noqa: E402

CONFIRM_ABOVE = 10  # more hosts than this: one more confirmation


def folder_hosts(tree: Any, parent: str, child: str = "", subfolders: bool = True) -> List[Any]:
    """The hosts of folder ``parent``/``child`` (and its subfolders when asked)."""

    hosts: List[Any] = []
    for name, group in (tree.get(parent) or {}).items():
        if child:
            match = name == child or (subfolders and name.startswith(child + "/"))
        else:
            match = subfolders or "/" not in name  # a top-level folder: its own groups, or all of them
        if match:
            hosts.extend(group.hosts)
    return hosts


class SetEnvironmentDialog(BaseDialog):
    """Choose the environment for a folder's hosts."""

    def __init__(self, parent: Optional[Gtk.Window], folder: str, count_for, *, subfolders: bool = True) -> None:
        BaseDialog.__init__(self, parent, _("Set Environment"), size=DialogSize.SMALL, resizable=False)
        self._count_for = count_for
        self.intro = wrapped_label("")
        self._folder = folder
        self.add_body(self.intro)
        section = FormSection()
        self.combo = environment_combo(parent, "")
        self.combo.manage_button.set_no_show_all(True)  # Settings from inside this dialog would stack modals
        section.add(_("_Environment"), self.combo)
        self.subfolders_check = Gtk.CheckButton.new_with_mnemonic(_("Include _subfolders"))
        self.subfolders_check.set_active(subfolders)
        self.subfolders_check.connect("toggled", lambda *_a: self._update())
        section.add_widget(self.subfolders_check)
        self.add_body(section)
        self.add_cancel()
        self.add_primary(_("_Set"))
        self._update()

    def _update(self) -> None:
        count = self._count_for(self.subfolders_check.get_active())
        self.intro.set_text(ngettext("Sets the environment of {n} host in {folder}.",
                                     "Sets the environment of {n} hosts in {folder}.", count).format(
            n=count, folder=self._folder))
        if self.primary_button is not None:
            self.primary_button.set_sensitive(count > 0)

    def ask(self) -> Optional[Tuple[str, bool]]:
        """``(environment or "", include subfolders)``, or ``None`` when cancelled."""

        self.show_all()
        try:
            if not is_accept(self.run()):
                return None
            return self.combo.get_text(), self.subfolders_check.get_active()
        finally:
            self.destroy()


def _confirm(win: Any, count: int, name: str) -> bool:
    dialog = Gtk.MessageDialog(transient_for=win, modal=True, message_type=Gtk.MessageType.QUESTION,
                               buttons=Gtk.ButtonsType.OK_CANCEL,
                               text=ngettext("Change the environment of {n} host?", "Change the environment of {n} hosts?",
                                             count).format(n=count))
    dialog.format_secondary_text(_("They will be set to “{name}”.").format(name=name) if name
                                 else _("Their environment will be removed."))
    try:
        return dialog.run() == Gtk.ResponseType.OK
    finally:
        dialog.destroy()


def write(owner: Any, hosts: Sequence[Any], name: str, *, confirm: bool = True) -> int:
    """Set ``name`` on ``hosts`` (main thread); returns how many were written."""

    win = owner.win
    changes: List[Change] = set_all(snapshot(hosts), name)
    if not changes:
        return 0
    if confirm and len(changes) > CONFIRM_ABOVE and not _confirm(win, len(changes), name):
        return 0
    from .environment_writes import apply_changes

    result = apply_changes(win, changes)
    win.tree.rebuild(refresh=True)
    if result.skipped_read_only:
        owner.notify(ngettext("{n} read-only host was skipped.", "{n} read-only hosts were skipped.",
                              result.skipped_read_only).format(n=result.skipped_read_only), Level.WARNING)
    if result.failed:
        owner.notify(_("Some hosts could not be updated; see the log."), Level.ERROR)
    return result.written


def set_folder_environment(owner: Any, parent: str, child: str = "",
                           dialog_factory: Any = SetEnvironmentDialog) -> int:
    """Folder context menu → "Set Environment for All Hosts…"."""

    win = owner.win
    guard = getattr(win, "ensure_editable_inventory", None)
    if guard is not None and not guard():
        return 0
    tree = win.manager.tree
    folder = f"{parent}/{child}" if child else parent
    answer = dialog_factory(win, folder, lambda sub: len(folder_hosts(tree, parent, child, sub))).ask()
    if answer is None:
        return 0
    name, subfolders = answer
    return write(owner, folder_hosts(win.manager.tree, parent, child, subfolders), name, confirm=False)


__all__ = ["CONFIRM_ABOVE", "SetEnvironmentDialog", "folder_hosts", "set_folder_environment", "write"]
