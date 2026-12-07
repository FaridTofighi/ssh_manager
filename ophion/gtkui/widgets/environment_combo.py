"""The environment drop-down of the host dialog, the template editor and the bulk dialog.

Entries: "None", then the defined environments in order (colour dot + name), and — when the stored value matches
none of them — ``"<value> (not in list)"``, selected, so editing a host never drops or changes it. A flat
"Manage environments…" button opens Settings → Environments; the combo refreshes from the registry afterwards and
keeps its selection.

:class:`EnvironmentCombo` has an entry's ``get_text`` / ``set_text``, so code that filled or read the former
``Gtk.Entry`` keeps working. ``get_text`` returns the canonical environment name, except that a stored value the
user did not change is returned exactly as it was (an old ``prod`` is not rewritten just by opening the dialog).
"""

from __future__ import annotations

from typing import Callable, Optional

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # type: ignore  # noqa: E402

from ...environments import EnvironmentRegistry  # noqa: E402
from ..i18n import _  # noqa: E402
from .icon_button import set_accessible_name  # noqa: E402

NONE_ID = "\x01none"
UNLISTED_ID = "\x01unlisted"


def registry_of(window: object) -> EnvironmentRegistry:
    """The window's registry (``win.environments.registry``), else the defaults (dialogs opened in tests)."""

    controller = getattr(window, "environments", None)
    registry = getattr(controller, "registry", None)
    return registry if isinstance(registry, EnvironmentRegistry) else EnvironmentRegistry()


def manager_of(window: object) -> Optional[Callable[[], None]]:
    """Opens Settings → Environments on ``window`` (``None`` when it cannot)."""

    dialogs = getattr(window, "app_dialogs", None)
    opener = getattr(dialogs, "open_settings", None)
    return (lambda: opener("environments")) if callable(opener) else None


class EnvironmentCombo(Gtk.Box):
    def __init__(self, value: str = "", registry: Optional[EnvironmentRegistry] = None,
                 manage: Optional[Callable[[], None]] = None) -> None:
        Gtk.Box.__init__(self, orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.registry = registry or EnvironmentRegistry()
        self.combo = Gtk.ComboBox()
        self.store = Gtk.ListStore(str, str)  # id, markup
        self.combo.set_model(self.store)
        self.combo.set_id_column(0)
        cell = Gtk.CellRendererText()
        self.combo.pack_start(cell, True)
        self.combo.add_attribute(cell, "markup", 1)
        set_accessible_name(self.combo, _("Environment"))
        self.pack_start(self.combo, True, True, 0)
        self.hint = Gtk.Label(label=_("No environments defined"))
        self.hint.get_style_context().add_class("dim-label")
        self.hint.set_no_show_all(True)
        self.pack_start(self.hint, False, False, 0)
        self.manage_button = Gtk.Button.new_with_mnemonic(_("_Manage environments…"))
        self.manage_button.set_relief(Gtk.ReliefStyle.NONE)
        self.manage_button.set_no_show_all(manage is None)
        self._manage = manage
        self.manage_button.connect("clicked", lambda *_a: self._on_manage())
        self.pack_start(self.manage_button, False, False, 0)
        self._original = ""
        self._unlisted = ""
        self.set_text(value)
        unsubscribe = self.registry.subscribe(lambda _registry: self.refresh())
        self.connect("destroy", lambda *_args: unsubscribe())

    # ------------------------------------------------------------------ entries
    def _fill(self, selected: str) -> None:
        self._original_id = self._id_for(self._original)
        self.store.clear()
        self.store.append([NONE_ID, GLib.markup_escape_text(_("None"))])
        for env in self.registry.items:
            dot = f'<span foreground="{self.registry.color_of(env)}">●</span>'
            self.store.append([env.name, f"{dot}  {GLib.markup_escape_text(env.name)}"])
        if self._unlisted:
            text = _("{value} (not in list)").format(value=self._unlisted)
            self.store.append([UNLISTED_ID, f"<i>{GLib.markup_escape_text(text)}</i>"])
        self.combo.set_active_id(selected)
        if self.combo.get_active() < 0:
            self.combo.set_active(0)
        empty = not self.registry.items
        self.combo.set_sensitive(not empty or bool(self._unlisted))
        self.hint.set_visible(empty)

    def _id_for(self, value: str) -> str:
        if not value:
            return NONE_ID
        env = self.registry.resolve(value)
        return env.name if env is not None else UNLISTED_ID

    # ------------------------------------------------------------- entry API
    def set_text(self, value: object) -> None:
        """Select ``value`` (a name, an alias, unlisted text or ``""``); it becomes the unchanged value."""

        text = str(value or "")
        self._original = text
        self._unlisted = text if text and self.registry.resolve(text) is None else ""
        self._fill(self._id_for(text))

    def get_text(self) -> str:
        active = self.combo.get_active_id() or NONE_ID
        if active == self._original_id and (active != UNLISTED_ID or self._unlisted == self._original):
            return self._original  # untouched: exactly what was stored
        if active == NONE_ID:
            return ""
        if active == UNLISTED_ID:
            return self._unlisted
        return active  # the canonical name

    def do_mnemonic_activate(self, _group_cycling: bool) -> bool:  # the form label's mnemonic focuses the combo
        self.combo.grab_focus()
        return True

    # the names the environments prompt uses
    environment_value = get_text
    set_environment = set_text

    def refresh(self) -> None:
        """Re-read the registry (after "Manage environments…"), keeping the selection."""

        current, original = self.get_text(), self._original
        unlisted = [v for v in (current, original) if v and self.registry.resolve(v) is None]
        self._unlisted = unlisted[0] if unlisted else ""  # keep the user's selected value after deletion
        self._fill(self._id_for(current))

    def _on_manage(self) -> None:
        if self._manage is not None:
            self._manage()
            self.refresh()


def environment_combo(window: object, value: object = "") -> EnvironmentCombo:
    """The combo for a dialog whose parent is ``window`` (its registry and "Manage environments…")."""

    return EnvironmentCombo(str(value or ""), registry_of(window), manager_of(window))


__all__ = ["EnvironmentCombo", "environment_combo", "manager_of", "registry_of"]
