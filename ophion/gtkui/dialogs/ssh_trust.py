"""Owner-thread decisions for process-verified OpenSSH first-use challenges."""
from __future__ import annotations

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
import logging

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402

from ...ssh_trust_prompt import Challenge  # noqa: E402
from ..i18n import _  # noqa: E402
from ..widgets.forms import wrapped_label  # noqa: E402
from .base import BaseDialog, DialogSize  # noqa: E402


def _endpoint(endpoint):
    host, port, user = endpoint
    address = f"[{host}]" if ":" in host and not host.startswith("[") else host
    return f"{user}@{address}:{port}" if user else f"{address}:{port}"


def _scope(route, leg):
    if len(route) == 1:
        return _("Direct SSH host")
    if leg == len(route) - 1:
        return _("Destination")
    return _("Jump host {number} of {total}").format(number=leg + 1, total=len(route) - 1)


def present(parent, route, leg, challenge, respond, *, display_name=None):
    """Render only verified challenge fields and the prepared effective route."""
    dialog = BaseDialog(parent, _("Verify SSH host identity"), size=DialogSize.MEDIUM)
    dialog.add_body(wrapped_label(_("{scope}: {endpoint}").format(
        scope=_scope(route, leg), endpoint=_endpoint(route[leg])), css_class="section-title"))
    if display_name:
        dialog.add_body(wrapped_label(_("Inventory name: {name}").format(name=display_name)))
    dialog.add_body(wrapped_label(_("OpenSSH does not recognize this key. Compare its fingerprint with a "
                                    "trusted source before accepting it for this host.")))
    dialog.add_body(wrapped_label(_("SSH key identity: {identity}").format(identity=challenge.identity)))
    fingerprint = wrapped_label(_("{algorithm} fingerprint\n{fingerprint}").format(
        algorithm=challenge.algorithm, fingerprint=challenge.fingerprint))
    fingerprint.set_selectable(True)
    dialog.add_body(fingerprint)
    copy = Gtk.Button.new_with_mnemonic(_("_Copy fingerprint"))
    copy.set_halign(Gtk.Align.START)
    copy.connect("clicked", lambda *_: Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(challenge.fingerprint, -1))
    dialog.add_body(copy)
    if len(route) > 1:
        dialog.add_body(wrapped_label(_("Route: {route}").format(route=" → ".join(map(_endpoint, route)))))
    dialog.add_body(wrapped_label(_("OpenSSH handles the accepted key using its configured known-hosts policy.")))

    reject = dialog.add_cancel(_("_Reject"))
    dialog.add_primary(_("_Accept & Connect"), Gtk.ResponseType.ACCEPT, default=False)
    reject.set_can_default(True)
    dialog.set_default_response(Gtk.ResponseType.CANCEL)
    dialog.set_initial_focus(reject)
    answered = False

    def answer(accepted):
        nonlocal answered
        if not answered:
            answered = True
            respond(accepted)

    dialog.connect("response", lambda _dialog, response: answer(response == Gtk.ResponseType.ACCEPT))
    dialog.connect("destroy", lambda *_: answer(False))

    def key_pressed(_dialog, event):
        if event.keyval != Gdk.KEY_Escape:
            return False
        answer(False)
        return True

    def window_close(*_args):
        answer(False)
        return True

    dialog.connect("delete-event", window_close)
    dialog.connect("key-press-event", key_pressed)
    dialog.show_all()
    if not answered:
        dialog.present()
    return dialog.destroy


@dataclass(eq=False, repr=False)
class _Pending:
    tab: object
    route: tuple[tuple[str, int, str], ...]
    leg: int
    challenge: Challenge
    respond: Callable[[bool], None]
    generation: object
    terminal: object
    attempt: object
    display_name: str | None
    destroy_handler: int = 0
    dismiss: Callable[[], None] | None = None
    shown: bool = False

    def current(self, window):
        return (not getattr(self.tab, "_destroyed", False) and not getattr(window, "closing", False)
                and self.tab._parent_window() is window
                and self.tab._connection_generation is self.generation
                and self.tab._terminal is self.terminal and self.tab._linked_attempt is self.attempt)


class _WindowQueue:
    def __init__(self, window):
        self.window = window
        self.pending = deque()
        self.closed = self.advancing = False
        self.destroy_handler = window.connect("destroy", self._destroyed)

    def _destroyed(self, window):
        self.closed = True
        window.disconnect(self.destroy_handler)
        self.window = None
        for item in tuple(self.pending):
            self.finish(item, False)

    def finish(self, item, answer):
        if item not in self.pending:
            return
        accepted = (answer is True and not self.closed and self.pending[0] is item
                    and item.shown and item.current(self.window))
        self.pending.remove(item)  # Ignore destroy signals and late clicks from this view.
        if item.tab._pending_ssh_trust is item:
            item.tab._pending_ssh_trust = None
        item.tab.disconnect(item.destroy_handler)
        try:
            if item.dismiss is not None:
                item.dismiss()
            if answer is not None:
                item.respond(accepted)
        finally:
            self.advance()

    def advance(self):
        if self.closed or self.advancing:
            return
        self.advancing = True
        try:
            while self.pending and not self.pending[0].shown:
                item = self.pending[0]
                if not item.current(self.window):
                    self.finish(item, False)
                    continue
                item.shown = True
                try:
                    dismiss = present(self.window, item.route, item.leg, item.challenge,
                                      lambda answer, item=item: self.finish(item, answer is True),
                                      display_name=item.display_name)
                except Exception as exc:
                    # Deny only this request and allow a different tab to continue.
                    logging.getLogger(__name__).error("SSH trust dialog could not be displayed (%s)", type(exc).__name__)
                    self.finish(item, False)
                    continue
                if item in self.pending:
                    item.dismiss = dismiss
                else:
                    dismiss()  # A synchronous response during presentation.
        finally:
            self.advancing = False


def request(tab, route, leg, challenge, respond):
    """Enqueue an authenticated broker request; return its idempotent withdrawal."""
    parent = tab._parent_window()
    if (parent is None or getattr(parent, "closing", False) or not isinstance(challenge, Challenge)
            or getattr(tab, "_linked_attempt", None) is None or not 0 <= leg < len(route)
            or getattr(tab, "_destroyed", False) or getattr(tab, "_pending_ssh_trust", None) is not None):
        respond(False)
        return lambda: None
    queue = getattr(parent, "_ssh_trust_queue", None)
    if queue is None:
        queue = parent._ssh_trust_queue = _WindowQueue(parent)
    if queue.closed:
        respond(False)
        return lambda: None
    attempt = tab._linked_attempt
    names = getattr(attempt, "trust_names", ())
    name = names[leg] if names and len(names) == len(route) else None
    display_name = name if isinstance(name, str) and len(name) <= 256 and name.isprintable() else None
    item = _Pending(tab, tuple(route), leg, challenge, respond, tab._connection_generation,
                    tab._terminal, attempt, display_name)
    tab._pending_ssh_trust = item
    if getattr(tab, "_host_key_prompt", None) is not None:
        tab._hide_host_key_bar()
    item.destroy_handler = tab.connect("destroy", lambda *_: queue.finish(item, False))
    queue.pending.append(item)
    queue.advance()
    return lambda: queue.finish(item, None)
