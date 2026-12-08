"""Native preference controls and choice catalogs shared by Settings page builders."""
from __future__ import annotations
from typing import Callable, Optional
from gi.repository import Gdk, Gtk
from ..i18n import _
from ..tab_labels import TabLabelMode
from ..theme.density import Density
from ..theme.loader import ThemeMode
from ..widgets.forms import entry

TAB_LABEL_CHOICES = [
    (TabLabelMode.NAME.value, _("Name")),
    (TabLabelMode.IP.value, _("IP address")),
    (TabLabelMode.NAME_IP.value, _("Name and IP")),
]

DENSITY_CHOICES = [
    (Density.COMPACT.value, _("Compact")),
    (Density.COMFORTABLE.value, _("Comfortable")),
]

THEME_CHOICES = [
    (ThemeMode.SYSTEM.value, _("Follow system")),
    (ThemeMode.LIGHT.value, _("Light")),
    (ThemeMode.DARK.value, _("Dark")),
]

CURSOR_SHAPES = [("block", _("Block")), ("ibeam", _("I-beam")), ("underline", _("Underline"))]

CONFLICT_CHOICES = [
    ("ask", _("Ask every time")),
    ("overwrite", _("Overwrite")),
    ("overwrite_newer", _("Overwrite if the source is newer")),
    ("skip", _("Skip")),
    ("rename", _("Keep both (rename)")),
    ("resume", _("Resume when possible")),
]

MIDDLE_CLICK_LABELS = (
    ("paste_primary", _("Pastes the selection")),
    ("paste_clipboard", _("Pastes the clipboard")),
    ("none", _("Does nothing")),
)

RIGHT_CLICK_LABELS = (
    ("menu", _("Opens the menu")),
    ("paste_clipboard", _("Pastes the clipboard")),
    ("paste_primary", _("Pastes the selection")),
    ("none", _("Does nothing")),
)

def _combo(choices, active: str) -> Gtk.ComboBoxText:
    combo = Gtk.ComboBoxText()
    for key, label in choices:
        combo.append(key, label)
    if not combo.set_active_id(active):
        combo.set_active(0)
    return combo

def _spin(low: float, high: float, step: float, value: float, digits: int = 0) -> Gtk.SpinButton:
    spin = Gtk.SpinButton.new_with_range(low, high, step)
    spin.set_digits(digits)
    spin.set_value(value)
    spin.set_halign(Gtk.Align.START)
    return spin

def _rgba(color: Optional[str]) -> Optional[Gdk.RGBA]:
    rgba = Gdk.RGBA()
    return rgba if color and rgba.parse(color) else None

def _hex(rgba: Gdk.RGBA) -> str:
    return "#{:02x}{:02x}{:02x}".format(*(int(c * 255 + 0.5) for c in (rgba.red, rgba.green, rgba.blue)))

def _path_row(initial: str, on_browse: Callable[[Gtk.Entry], None]) -> tuple:
    box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
    box.get_style_context().add_class("linked")
    path_entry = entry(initial)
    path_entry.set_hexpand(True)
    box.pack_start(path_entry, True, True, 0)
    browse = Gtk.Button.new_with_mnemonic(_("_Choose…"))
    browse.connect("clicked", lambda *_: on_browse(path_entry))
    box.pack_start(browse, False, False, 0)
    return box, path_entry
