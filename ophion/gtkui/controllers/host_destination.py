"""Add Host destination orchestration, retaining drafts through save failures."""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable, Optional

from ...config import HostEntry
from ...credentials import PasswordChoice
from ...templates import HostTemplate
from ..destinations import DestinationError, DestinationRef, ref_for, validate_destination
from ..dialogs.base import is_accept
from ..dialogs.host_destination import install_destination
from ..i18n import _

if TYPE_CHECKING:
    from ..dialogs.host_dialog import HostDialog
    from .host_actions import HostActions


def choose(actions: HostActions, initial: Optional[DestinationRef] = None, *,
           initial_path: tuple[Optional[str], Optional[str]] = (None, None),
           owner: Optional[HostDialog] = None) -> Optional[DestinationRef]:
    """Keep the public tuple picker seam, retaining its authoritative reference."""
    actions._picked_destination = None
    selected = actions.pick_group(
        _("Choose destination"), allow_new_child=True,
        initial_parent=initial.parent if initial else initial_path[0],
        initial_child=initial.child if initial else initial_path[1], accept_label=_("_Continue"),
        transient_for=owner or actions.win,
    )
    if selected is None:
        return None
    captured = actions._picked_destination
    if captured is not None and captured.legacy == selected:
        return captured
    # Public picker replacements still return the established tuple contract.
    parent, child, create = selected
    return ref_for(actions.win.manager, parent, child, create=create)


class AddDestinationFlow:
    """One dialog-local destination and the existing two-step inventory write."""

    def __init__(self, actions: HostActions, dialog: HostDialog, destination: DestinationRef) -> None:
        self.actions = actions
        self.dialog = dialog
        self.manager = actions.win.manager
        self.destination = destination
        self.persisted = False
        self.closed = False
        self.card = install_destination(dialog, summary=destination.path, on_change=self.change)
        self.card.set_destination(destination.path, staged=destination.create_child)
        dialog.set_response_validator(self.validate_response)
        dialog.connect("destroy", self.destroyed)

    def destroyed(self, *_args) -> None:
        self.closed = True

    def error(self, message: str) -> None:
        if not self.closed:
            self.card.set_error(message)
            self.dialog.layout.set_error(message)
            self.dialog.layout.show_page("tags")
            self.card.change_button.grab_focus()

    def validate_destination(self) -> bool:
        if self.actions.win.manager is not self.manager or getattr(self.actions.win, "closing", False):
            self.error(_("The inventory changed. Cancel and open Add Host again."))
            return False
        message = validate_destination(self.manager, self.destination)
        if message:
            self.error(_(message))
            return False
        return True

    def validate_response(self, response: int) -> bool:
        return not is_accept(response) or (self.dialog.validate() and self.validate_destination())

    def change(self) -> None:
        if self.closed:
            return
        try:
            selected = choose(self.actions, self.destination, owner=self.dialog)
        except DestinationError as exc:
            self.error(_(str(exc)))
            return
        if selected is not None and not self.closed:
            self.destination = selected
            self.card.set_destination(selected.path, staged=selected.create_child)
            self.dialog.layout.set_error("")

    def save(self, host: HostEntry) -> bool:
        """Keep folder creation staged until acceptance; never undo an independent write."""
        if not self.validate_destination():
            return False
        destination = self.destination
        parent, child = destination.parent, destination.child
        created = False
        if destination.create_child:
            ok, message = self.manager.create_child_group(parent, child)
            self.actions.log_event(message, ok)
            if not ok:
                self.error(message)
                return False
            created = True
            try:
                self.destination = ref_for(self.manager, parent, child)
            except DestinationError as exc:
                self.error(_("Folder created, but the destination is unavailable: {error}").format(error=_(str(exc))))
                return False
            if not self.closed:
                self.card.set_destination(self.destination.path)
        host.parent_group, host.child_group = parent, child
        from ..dialogs import linked_editor

        success, message = linked_editor.persist(self.actions.win, self.dialog, parent, child, host)
        if not success:
            # Backends own failed-write isolation. Do not reload here: Folder
            # refresh can create a removed base directory and obscure the error.
            self.actions.log_event(message, False)
            self.error((_('Folder created; the host was not saved. ') if created else "") + message)
            return False
        self.persisted = True
        self.save_message = message
        return True

    def run(self) -> tuple[Optional[HostEntry], Optional[str], Optional[PasswordChoice]]:
        try:
            while is_accept(self.dialog.run()):
                host = self.dialog.build_host(self.destination.parent, self.destination.child)
                if host is not None and self.save(host):
                    return host, self.dialog.selected_credential_id(), self.dialog.password_choice()
            return None, None, None
        finally:
            self.dialog.destroy()


def prompt(actions: HostActions, template: Optional[HostTemplate], prefill: Optional[HostEntry],
           finish_save: Callable[..., bool]) -> None:
    """Use explicit real context, otherwise ask; never guess from a virtual row."""
    target = actions.selected_target()
    try:
        destination = ref_for(actions.win.manager, *target) if target is not None else None
    except DestinationError:
        destination = None
    try:
        if destination is None:
            parent, child = actions.win.tree.infer_target_group()
            # Structural Folder nodes can seed navigation without becoming a
            # host destination. Virtual grouping rows have no inferred path.
            initial = (parent, child) if parent and not parent.startswith("[Shared] ") else (None, None)
            destination = choose(actions, initial_path=initial)
    except DestinationError as exc:
        actions.log_event(_(str(exc)), False)
        return
    if destination is None:
        return
    if prefill is not None:
        dialog = actions.host_dialog(prefill, for_copy=True)
        dialog.set_title(_("Save to Inventory"))
    else:
        dialog = actions.host_dialog(template_defaults=template.defaults if template else None)
    flow = AddDestinationFlow(actions, dialog, destination)
    dialog._inventory_destination_flow = flow
    host, credential, choice = actions.run_host_dialog(dialog, destination.parent, destination.child)
    if host is None or (not flow.persisted and not flow.save(host)):
        return
    finish_save(actions, host, credential, choice, flow.save_message)
    actions.win.tree.rebuild(refresh=True)
    actions.win.tree.select_host(flow.destination.parent, flow.destination.child, host.alias)
