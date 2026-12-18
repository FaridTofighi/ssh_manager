"""Host keys of a terminal tab (moved from ``TerminalTab``): the host-key banners, checking the output for a
changed or unknown key and answering ``ssh``'s prompt, and the passphrase prompt.

See the package docstring for how moved code reads its owner (``self._tab``) and ``gtk_terminal``'s names
(``self._g``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Optional, Protocol

from ...connection_failure import routed, route_trust_message
from . import Component

if TYPE_CHECKING:  # annotations only (moved signatures are unchanged)
    from gi.repository import Gtk  # type: ignore
    from gi.repository import Vte  # type: ignore
    from ophion.gtkui.dialogs.host_key import ChangedKey


def _prepared(tab) -> bool:
    """The prepared SSH attempt owns interactive requests independently of VTE text."""
    return getattr(tab, "_linked_attempt", None) is not None


class HostKeyHost(Protocol):
    """What ``TabHostKeys`` uses of its owner (``TerminalTab``), read at call time."""

    _authenticated: Any
    _banner: Any
    _banner_alive: Any
    _check_host_key_prompt: Any
    _check_passphrase_prompt: Any
    _child_pid: Any
    _hide_host_key_bar: Any
    _host: Any
    _host_key_bar: Any
    _host_key_buttons: Any
    _host_key_change: Any
    _host_key_check_id: Any
    _host_key_icon: Any
    _host_key_label: Any
    _host_key_names: Any
    _host_key_prompt: Any
    _log: Any
    _on_host_key_response: Any
    _passphrase_check_id: Any
    _request_close_ended: Any
    _request_reconnect: Any
    _show_host_key_bar: Any
    _terminal: Any
    _terminal_tail: Any
    get_toplevel: Any
    pack_start: Any
    passphrase_provider: Any
    reconnect: Any
    remove_host_key: Any


class TabHostKeys(Component):
    """The hostkeys part of ``TerminalTab``."""

    def _on_reconnect_clicked(self, _button: Gtk.Button) -> None:
        self._tab.reconnect()

    def _on_banner_response(self, _bar: Gtk.InfoBar, response: int) -> None:
        if response == self._g._RESPONSE_RECONNECT:
            self._tab._request_reconnect()
        elif response == self._g._RESPONSE_CLOSE:
            self._tab._request_close_ended()

    def _build_host_key_bar(self) -> None:
        """ssh's host-key messages, made visible: a changed key (warning) or an unknown one (information).

        It acts on this tab only (never mirrored to broadcast sessions); ssh's own question stays in
        the terminal: nothing is answered for the user.
        """

        self._tab._host_key_change: self._g.Optional[self._g.ChangedKey] = None
        self._tab._host_key_prompt: self._g.Optional[self._g.UnknownHostKeyPrompt] = None
        self._tab._host_key_check_id = 0
        bar = self._g.Gtk.InfoBar()
        bar.set_show_close_button(False)
        self._g.set_accessible_name(bar, self._g._("SSH host key"))
        self._tab._host_key_icon = self._g.Gtk.Image()
        self._tab._host_key_label = self._g.Gtk.Label()
        self._tab._host_key_label.set_xalign(0.0)
        self._tab._host_key_label.set_line_wrap(True)
        self._tab._host_key_label.set_selectable(True)
        area = bar.get_content_area()
        area.pack_start(self._tab._host_key_icon, False, False, 0)
        area.pack_start(self._tab._host_key_label, True, True, 0)
        self._tab._host_key_icon.show()
        self._tab._host_key_label.show()
        self._tab._host_key_buttons = {
            "details": bar.add_button(self._g._("_Details…"), self._g._RESPONSE_HOST_KEY_DETAILS),
            "manage": bar.add_button(self._g._("_Known Hosts…"), self._g.Gtk.ResponseType.HELP),
            "remove": bar.add_button(self._g._("_Remove Old Key and Reconnect…"), self._g._RESPONSE_HOST_KEY_REMOVE),
            "copy": bar.add_button(self._g._("_Copy Fingerprint"), self._g._RESPONSE_HOST_KEY_COPY),
            "review": bar.add_button(self._g._("_Review Host Key…"), self._g._RESPONSE_HOST_KEY_REVIEW),
            "dismiss": bar.add_button(self._g._("D_ismiss"), self._g._RESPONSE_HOST_KEY_DISMISS),
        }
        bar.connect("response", self._tab._on_host_key_response)
        bar.set_no_show_all(True)
        self._tab._host_key_bar = bar
        self._tab.pack_start(bar, False, False, 0)

    def _show_host_key_bar(self, kind: str, text: str) -> None:
        bar = self._tab._host_key_bar
        changed = kind in {"changed", "route-changed"}
        bar.set_message_type(self._g.Gtk.MessageType.WARNING if changed else self._g.Gtk.MessageType.INFO)
        self._tab._host_key_icon.set_from_icon_name("dialog-warning-symbolic" if changed else "dialog-information-symbolic",
                                               self._g.Gtk.IconSize.BUTTON)  # never colour only
        self._tab._host_key_label.set_markup(text)
        self._tab._host_key_buttons["dismiss"].set_label(
            self._g._("_Answer in Terminal") if kind == "unknown" else self._g._("D_ismiss"))
        for name, button in self._tab._host_key_buttons.items():
            button.set_visible(name in {"changed": ("details", "remove", "dismiss"),
                                        "untrusted": ("review", "dismiss"),
                                        "route-changed": ("manage", "dismiss")}.get(kind, ("copy", "dismiss")))
        self._g.set_accessible_name(bar, self._g._("SSH host key"))  # after set_message_type, which names it "Warning"
        bar.get_accessible().set_description(self._tab._host_key_label.get_text())
        bar.show()

    def _hide_host_key_bar(self) -> None:
        self._tab._host_key_change = None
        self._tab._host_key_prompt = None
        if self._tab._host_key_check_id:
            self._g.GLib.source_remove(self._tab._host_key_check_id)
            self._tab._host_key_check_id = 0
        self._tab._host_key_bar.hide()

    def _host_key_names(self, ssh_host: str = "") -> list:
        hostname, port, _user = self._g.host_connection_params(self._tab._host)
        extra = [self._g.split_host(ssh_host)] if ssh_host else []
        return self._g.changed_key_names(hostname, port, extra)

    def _check_host_key_changed(self, term: Vte.Terminal) -> bool:
        """At exit, before authentication: ssh's "REMOTE HOST IDENTIFICATION HAS CHANGED" block."""

        detector = self._g.HostKeyOutputDetector()
        detector.feed(self._tab._terminal_tail(term, self._g.HostKeyOutputDetector.LIMIT))
        found = detector.changed(exited=True)
        if found is None:
            return False
        if routed(self._tab):
            return _route_changed(self._tab, self._g)
        self._tab._host_key_prompt = None
        self._tab._host_key_change = self._g.ChangedKey(
            host_label=self._tab._host.alias, names=self._tab._host_key_names(found.host), new_fingerprint=found.new_fingerprint,
            key_type=found.key_type, known_hosts_path=found.known_hosts_path, line_no=found.line_no)
        self._tab._show_host_key_bar("changed", "<b>{}</b>".format(self._g.GLib.markup_escape_text(self._g.risk_text())))
        # The child-exit owner publishes the single classified failure outcome.
        return True

    def _on_host_key_output(self, *_args) -> None:
        if (_prepared(self._tab) or self._tab._authenticated or self._tab._child_pid is None
                or self._tab._host_key_check_id):
            return
        self._tab._host_key_check_id = self._g.GLib.timeout_add(150, self._tab._check_host_key_prompt)

    def _check_host_key_prompt(self) -> bool:
        """While ssh waits at "Are you sure you want to continue connecting": show the fingerprint."""

        self._tab._host_key_check_id = 0
        if _prepared(self._tab) or self._tab._authenticated or self._tab._child_pid is None:
            return self._g.GLib.SOURCE_REMOVE
        detector = self._g.HostKeyOutputDetector()
        detector.feed(self._tab._terminal_tail(self._tab._terminal, self._g.HostKeyOutputDetector.LIMIT))
        prompt = detector.unknown()
        if prompt is None:
            if self._tab._host_key_prompt is not None:  # answered: the question is gone
                self._tab._hide_host_key_bar()
            return self._g.GLib.SOURCE_REMOVE
        if prompt != self._tab._host_key_prompt:
            self._tab._host_key_prompt = prompt
            text = self._g._("{host} is not known yet. Compare its {type} fingerprint with the one you expect, then answer "
                     "ssh in the terminal:").format(host=self._g.GLib.markup_escape_text(
                         self._g._("An SSH host in the configured route") if routed(self._tab) else self._tab._host.alias),
                                                    type=self._g.GLib.markup_escape_text(prompt.key_type))
            if routed(self._tab):
                # Advisory display only. OpenSSH reads the decision from its controlling tty.
                reported = self._g.GLib.markup_escape_text(prompt.host[:256])
                text += "\n" + self._g._("Identity shown by SSH: {name}").format(name=reported)
            self._tab._show_host_key_bar("unknown", f"{text}\n<tt>{self._g.GLib.markup_escape_text(prompt.fingerprint)}</tt>")
        return self._g.GLib.SOURCE_REMOVE

    def _on_host_key_response(self, _bar: Gtk.InfoBar, response: int) -> None:
        change = self._tab._host_key_change
        window = self._tab.get_toplevel() if isinstance(self._tab.get_toplevel(), self._g.Gtk.Window) else None
        prompt = self._tab._host_key_prompt
        if response == self._g._RESPONSE_HOST_KEY_DISMISS:
            self._tab._hide_host_key_bar()
        elif response == self._g.Gtk.ResponseType.HELP and routed(self._tab):
            dialogs = getattr(window, "app_dialogs", None)
            if dialogs is not None:
                dialogs.open_known_hosts()
        elif response == self._g._RESPONSE_HOST_KEY_REVIEW:
            self._tab._hide_host_key_bar()
            self._tab.reconnect()  # the pre-flight reads the key again and asks
        elif response == self._g._RESPONSE_HOST_KEY_COPY and self._tab._host_key_prompt is not None:
            self._g.Gtk.Clipboard.get(self._g.Gdk.SELECTION_CLIPBOARD).set_text(self._tab._host_key_prompt.fingerprint, -1)
        elif response == self._g._RESPONSE_HOST_KEY_DETAILS and change is not None:
            dialogs = getattr(window, "app_dialogs", None)
            self._g.show_details(window, change, open_manager=(lambda: dialogs.open_known_hosts(self._tab._host))
                         if dialogs is not None else None)
        elif response == self._g._RESPONSE_HOST_KEY_REMOVE and change is not None:
            if self._tab.remove_host_key(window, change):
                self._tab._hide_host_key_bar()
                self._tab.reconnect()  # ssh asks again in the terminal; that answer is the user's

        if (prompt is not None and self._tab._child_pid and not self._tab._authenticated
                and response in (self._g._RESPONSE_HOST_KEY_COPY, self._g._RESPONSE_HOST_KEY_DISMISS)):
            self._tab._terminal.grab_focus()

    def _on_passphrase_output(self, *_args) -> None:
        if (_prepared(self._tab) or self._tab.passphrase_provider is None or self._tab._authenticated
                or self._tab._child_pid is None or self._tab._passphrase_check_id):
            return
        self._tab._passphrase_check_id = self._g.GLib.timeout_add(120, self._tab._check_passphrase_prompt)

    def _check_passphrase_prompt(self) -> bool:
        """ssh waits at "Enter passphrase for key '…':" for the host's own key: type the saved one, once."""

        self._tab._passphrase_check_id = 0
        fill = getattr(self._tab, "_passphrase_fill", None)
        if (_prepared(self._tab) or routed(self._tab) or fill is None or self._tab._authenticated
                or self._tab._child_pid is None or self._tab.passphrase_provider is None):
            return self._g.GLib.SOURCE_REMOVE
        path = self._g.passphrase_prompt(self._tab._terminal_tail(self._tab._terminal))
        if path is None or not fill.should_fill(path):
            return self._g.GLib.SOURCE_REMOVE
        secret = self._tab.passphrase_provider(path)
        if secret:
            fill.filled(path)  # never twice: a wrong saved passphrase leaves ssh's next prompt to the user
            self._tab._terminal.feed_child((secret + "\n").encode("utf-8"))
            self._g.LOGGER.info("%s: the saved key passphrase was entered", self._tab._host.alias)
        return self._g.GLib.SOURCE_REMOVE

    def remove_host_key(self, window: Optional[Gtk.Window], change: ChangedKey) -> bool:
        return not routed(self._tab) and self._g.remove_old_key(window, change, action=self._g._("_Remove and Reconnect"))

    def _on_banner_destroy(self, _banner) -> None:
        self._tab._banner_alive = False

    def _reveal_banner(self, reveal: bool) -> None:
        # A destroyed GtkInfoBar has a NULL revealer: set_revealed() would log
        # "gtk_revealer_get_reveal_child: assertion 'GTK_IS_REVEALER' failed"
        # (the ssh child exits after its tab was closed).
        if not self._tab._banner_alive:
            return
        if reveal:
            self._tab._banner.show()
        self._tab._banner.set_revealed(reveal)


def _route_changed(tab, module) -> bool:
    # Terminal output cannot bind a warning to a trusted destination identity.
    tab._host_key_prompt = tab._host_key_change = None
    text = route_trust_message() + ' ' + module._(
        'Identify and verify the affected hop in the native SSH diagnostic before changing any saved host key.')
    tab._show_host_key_bar("route-changed", module.GLib.markup_escape_text(text))
    return True
