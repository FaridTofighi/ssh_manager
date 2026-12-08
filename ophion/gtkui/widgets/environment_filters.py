"""Sidebar Environment filter chips; inventory navigation lives in the activity rail."""
from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk, Pango  # noqa: E402

from ..constants import Icons  # noqa: E402
from ..i18n import _, ngettext  # noqa: E402
from ..theme import density as density_tokens  # noqa: E402
from ..theme.loader import get_theme_manager  # noqa: E402
from ..theme.tokens import Layout, Size, Space, environment_style  # noqa: E402
from .icon_button import IconButton, set_accessible_name  # noqa: E402


class EnvironmentFilters(Gtk.Box):
    def __init__(self) -> None:
        Gtk.Box.__init__(self, orientation=Gtk.Orientation.VERTICAL, spacing=Space.XS)
        self.on_mode = lambda _mode: None
        self.on_filter = lambda _name, _multiple: None
        self._updating = False
        self._tree_scroller = None
        self._view_active = False
        # Widget-owned geometry only; colours, text and focus remain Relay styles.
        self._padding = Gtk.CssProvider()
        self.set_no_show_all(True)
        self.mode_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        self.mode_row.set_no_show_all(True)
        self.mode_row.get_style_context().add_class("environment-mode")
        self.mode_row.get_style_context().add_provider(self._padding, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
        self.mode_buttons = {}
        for mode, label in (("folders", _("Folders")), ("environment", _("Environment"))):
            button = Gtk.ToggleButton(label=label)
            button.set_can_focus(False)
            button.get_style_context().add_provider(self._padding, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
            set_accessible_name(button, _("Group by {mode}").format(mode=label))
            button.connect("clicked", lambda _button, value=mode: self.on_mode(value) if not self._updating else None)
            self.mode_buttons[mode] = button
            self.mode_row.pack_start(button, True, True, 0)
        # Retained as detached compatibility objects, never another navigation UI.
        self.connect("destroy", lambda *_: self.mode_row.destroy())
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=Space.XS)
        self.scroller = Gtk.ScrolledWindow()
        self.scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        self.scroller.set_propagate_natural_width(False)
        self.scroller.set_min_content_width(0)
        self.chips = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=Space.XS)
        self.scroller.add(self.chips)
        self.chips.set_focus_hadjustment(self.scroller.get_hadjustment())
        self.scroller.connect("size-allocate", self._focus_visible)
        row.pack_start(self.scroller, True, True, 0)
        self.reset = IconButton(Icons.CLEAR, _("Clear environment filters"))
        self.reset.get_style_context().add_provider(self._padding, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
        self.reset.set_no_show_all(True)
        self.reset.connect("clicked", lambda *_: self.on_filter(None, False))
        row.pack_end(self.reset, False, False, 0)
        self.pack_start(row, False, False, 0)
        self.buttons = {}
        self.apply_density()

    def apply_density(self, tree_scroller=None) -> None:
        self.set_margin_start(Layout.Sidebar.SIDE)
        self.set_margin_end(Layout.Sidebar.SIDE)
        compact = density_tokens.active().compact
        self.set_margin_top(Space.M if compact else Space.L)
        self.set_spacing(Space.M if compact else Space.L)
        # Keep the existing outward Relay focus ring inside the chip viewport.
        # Native colours, typography, focus and button states remain unchanged.
        inset = Space.S
        self.chips.set_spacing(Space.M if compact else Space.S)
        for edge in ("top", "bottom", "start", "end"):
            getattr(self.chips, f"set_margin_{edge}")(inset)
        inner = Size.BUTTON_MIN + (Space.S if compact else Space.M)
        self._padding.load_from_data(
            f"button {{ padding-top: 0; padding-bottom: 0; min-height: {inner}px; }}".encode()
        )
        if tree_scroller is not None:
            self._tree_scroller = tree_scroller
        self._tree_spacing()
        if hasattr(self, "buttons"):
            self._fit_chips()

    def update(self, definitions, counts, selected, mode) -> None:
        self._updating = True
        try:
            self._update(definitions, counts, selected, mode)
        finally:
            self._updating = False

    def _update(self, definitions, counts, selected, mode) -> None:
        for key, button in self.mode_buttons.items():
            button.set_active(key == mode)
        entries = [(None, _("All"), sum(counts.values()), "")]
        entries += [(env.name, env.name, counts.get(env.name, 0), color) for env, color in definitions
                    if counts.get(env.name, 0) or env.name in selected]
        if counts.get("", 0) or "" in selected:
            entries.append(("", _("No environment"), counts.get("", 0), ""))
        self._render_entries(entries, selected)

    def set_view_active(self, active: bool) -> None:
        """The Sidebar owns chip visibility independently of registry contents."""
        self._view_active = bool(active)
        self.set_visible(self._view_active)
        self._tree_spacing()

    def _render_entries(self, entries, selected) -> None:
        wanted = {name for name, _label, _count, _color in entries}
        for key in list(self.buttons):
            if key not in wanted:
                self.buttons.pop(key).destroy()
        dark = get_theme_manager().is_dark
        for index, (name, label, count, color) in enumerate(entries):
            button = self.buttons.get(name)
            if button is None:
                button = Gtk.ToggleButton()
                button.get_style_context().add_provider(self._padding, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
                text = Gtk.Label()
                text.set_ellipsize(Pango.EllipsizeMode.END)
                text.set_max_width_chars(24)
                button.add(text)
                button.connect("clicked", self._clicked, name)
                button.connect("focus-in-event", self._focus_visible)
                button.connect("key-press-event", self._chip_key)
                self.buttons[name] = button
                self.chips.pack_start(button, False, False, 0)
            dot = ('<span foreground="{}">●</span> '.format(environment_style(color, dark).dot) if color else "")
            text = label if count is None else f"{label} {count}"
            button.get_child().set_markup(dot + GLib.markup_escape_text(text))
            accessible = label if count is None else ngettext(
                "{name}, {n} host, filter", "{name}, {n} hosts, filter", count).format(name=label, n=count)
            set_accessible_name(button, accessible)
            button.set_tooltip_text(accessible)
            button.set_active(not selected if name is None else name in selected)
            self.chips.reorder_child(button, index)
        for child in self.get_children():
            child.show_all()
        self._fit_chips()
        self.set_visible(self._view_active)
        self.reset.set_visible(bool(selected))

    def _tree_spacing(self) -> None:
        if self._tree_scroller is not None:
            self._tree_scroller.set_margin_top(
                Space.L if self.get_visible() else Layout.Sidebar.TREE_TOP_GAP
            )

    def _fit_chips(self) -> None:
        buttons = list(self.buttons.values())
        width = sum(button.get_preferred_width()[1] for button in buttons)
        self.chips.set_size_request(width + self.chips.get_spacing() * max(0, len(buttons) - 1), -1)

    def _focus_visible(self, _scroller, _allocation) -> None:
        # A single long chip must fit inside the viewport, including its focus
        # outline. The complete name remains in its tooltip/accessibility name.
        available = self.scroller.get_allocated_width() - 2 * self.chips.get_margin_start()
        resized = False
        for chip in self.buttons.values():
            context = chip.get_style_context()
            padding = context.get_padding(chip.get_state_flags())
            border = context.get_border(chip.get_state_flags())
            label = chip.get_child()
            metrics = label.get_pango_context().get_metrics(None, None)
            # GtkLabel's character width uses the larger digit/character metric,
            # rounded up to pixels, rather than the average glyph advance.
            units = max(metrics.get_approximate_char_width(), metrics.get_approximate_digit_width())
            char_width = max(1, (units + Pango.SCALE - 1) // Pango.SCALE)
            text_width = available - padding.left - padding.right - border.left - border.right
            chars = max(1, min(24, text_width // char_width))
            if label.get_max_width_chars() != chars:
                label.set_max_width_chars(chars)
                resized = True
        if resized:
            self._fit_chips()
        button = self.chips.get_focus_child()
        if button is not None and button.has_focus():
            allocation = button.get_allocation()
            inset = self.chips.get_margin_start()
            self.scroller.get_hadjustment().clamp_page(allocation.x - inset, allocation.x + allocation.width + inset)

    def _clicked(self, _button, name) -> None:
        if self._updating:
            return
        present, modifiers = Gtk.get_current_event_state()
        multiple = present and bool(modifiers & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK))
        self.on_filter(name, multiple)

    def _chip_key(self, button, event) -> bool:
        if event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            button.clicked()
            return True
        if event.state & Gtk.accelerator_get_default_mod_mask():
            return False
        if event.keyval in (Gdk.KEY_Left, Gdk.KEY_Right, Gdk.KEY_Home, Gdk.KEY_End):
            buttons = self.chips.get_children()
            index = buttons.index(button)
            index = (index + (1 if event.keyval == Gdk.KEY_Right else -1)) % len(buttons)
            if event.keyval in (Gdk.KEY_Home, Gdk.KEY_End):
                index = 0 if event.keyval == Gdk.KEY_Home else len(buttons) - 1
            buttons[index].grab_focus()
            return True
        return False
