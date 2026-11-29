"""Host keys of a terminal tab (moved from ``TerminalTab``): the host-key banners, checking the output for a
changed or unknown key and answering ``ssh``'s prompt, and the passphrase prompt.

See the package docstring for how moved code reads its owner (``self._tab``) and ``gtk_terminal``'s names
(``self._g``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Protocol

from . import Component

if TYPE_CHECKING:  # annotations only (moved signatures are unchanged)
    from gi.repository import Gtk  # type: ignore


class HostKeyHost(Protocol):
    """What ``TabHostKeys`` uses of its owner (``TerminalTab``), read at call time."""

    _host_key_bar: Any
    _host_key_buttons: Any
    _host_key_change: Any
    _host_key_check_id: Any
    _host_key_icon: Any
    _host_key_label: Any
    _host_key_prompt: Any
    _on_host_key_response: Any
    _request_close_ended: Any
    _request_reconnect: Any
    pack_start: Any
    reconnect: Any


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
        changed = kind == "changed"
        bar.set_message_type(self._g.Gtk.MessageType.WARNING if changed else self._g.Gtk.MessageType.INFO)
        self._tab._host_key_icon.set_from_icon_name("dialog-warning-symbolic" if changed else "dialog-information-symbolic",
                                               self._g.Gtk.IconSize.BUTTON)  # never colour only
        self._tab._host_key_label.set_markup(text)
        for name, button in self._tab._host_key_buttons.items():
            button.set_visible(name in {"changed": ("details", "remove", "dismiss"),
                                        "untrusted": ("review", "dismiss")}.get(kind, ("copy", "dismiss")))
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
