"""Settings draft lifetime, dirty feedback and reversible preview ownership."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import fields
from typing import TYPE_CHECKING, Optional

from gi.repository import GLib, Gtk

from ..controllers.preferences_state import preview_tree_colors
from ..i18n import _
from ..theme.loader import get_theme_manager
from ..theme.tokens import Level
from .base import is_accept
from .confirm import confirm

if TYPE_CHECKING:
    from ..controllers.app_dialogs import AppDialogs
    from .environments_page import EnvironmentsPage
    from .preferences import PreferencesDialog, PreferencesValues


def confirm_discard(dialog: Gtk.Dialog) -> bool:
    return confirm(dialog, _("Discard unsaved changes?"),
                   _("Your unsaved preferences and requested host changes will be discarded. "
                     "Security, backup and export actions already completed are not undone."),
                   confirm_label=_("_Discard changes"), destructive=True, default_confirm=False)


class PreferencesDraft:
    """A dialog-local snapshot; no settings singleton, timer polling or storage."""

    def __init__(self, owner: AppDialogs, dialog: PreferencesDialog,
                 page: Optional[EnvironmentsPage]) -> None:
        self.owner, self.dialog, self.page = owner, dialog, page
        self.initial = self.snapshot()
        self.settings = deepcopy(owner.settings)
        self.pending = 0
        self.connections = []
        self.widgets = set()
        for page_id in dialog.layout.page_ids:
            self.watch(dialog.layout.page(page_id))
        self.refresh()

    def snapshot(self) -> tuple:
        return (deepcopy(self.dialog.values()),
                self.page.settings.copy() if self.page is not None else None,
                dict(self.page.changes) if self.page is not None else {},
                (self.dialog.group_color_picker.value, self.dialog.host_color_picker.value))

    def dirty(self) -> bool:
        return self.snapshot() != self.initial

    def watch(self, widget: Gtk.Widget) -> None:
        if widget in self.widgets:
            return
        self.widgets.add(widget)
        self.connections.append((widget, widget.connect("destroy", self.unwatch)))
        signals = []
        if isinstance(widget, (Gtk.Entry, Gtk.ComboBox)):
            signals.append("changed")
        if isinstance(widget, Gtk.ToggleButton):
            signals.append("toggled")
        if isinstance(widget, Gtk.ColorButton):
            signals.append("color-set")
        if isinstance(widget, Gtk.Label):
            signals.append("notify::label")
        for signal in signals:
            self.connections.append((widget, widget.connect(signal, self.changed)))
        if isinstance(widget, Gtk.Container):
            self.connections.append((widget, widget.connect("add", self.added)))
            self.connections.append((widget, widget.connect("remove", self.removed)))
            for child in widget.get_children():
                self.watch(child)

    def added(self, _container: Gtk.Container, widget: Gtk.Widget) -> None:
        self.watch(widget)
        self.changed()

    def removed(self, _container: Gtk.Container, widget: Gtk.Widget) -> None:
        if isinstance(widget, Gtk.Container):
            for child in widget.get_children():
                self.removed(widget, child)
        self.unwatch(widget)
        self.changed()

    def changed(self, *_args) -> None:
        if not self.pending:
            self.pending = GLib.idle_add(self.refresh_idle)

    def unwatch(self, widget: Gtk.Widget) -> None:
        self.widgets.discard(widget)
        remaining = []
        for item, handler in self.connections:
            if item is widget:
                if item.handler_is_connected(handler):
                    item.disconnect(handler)
            else:
                remaining.append((item, handler))
        self.connections = remaining

    def refresh_idle(self) -> bool:
        self.pending = 0
        return self.refresh()

    def refresh(self) -> bool:
        setter = getattr(self.dialog.layout, "set_dirty", None)
        if setter is not None:
            setter(self.dirty())
        return False

    def error(self, message: str) -> None:
        setter = getattr(self.dialog.layout, "set_error", None)
        if setter is not None:
            setter(message)

    def values(self) -> Optional[PreferencesValues]:
        """Preserve concurrent untouched fields and reject conflicting draft edits."""
        values = self.dialog.values()
        if self.page is not None:
            values.environments = self.page.values()
        original = self.initial[0]
        for field in fields(values):
            name = field.name
            if name == "environments" or not hasattr(self.settings, name):
                continue
            value = getattr(values, name)
            if value is None:
                continue
            current = getattr(self.owner.settings, name)
            if value == getattr(original, name):
                setattr(values, name, deepcopy(current))
            elif current != getattr(self.settings, name):
                message = _("A preference you edited changed elsewhere. Reopen Settings before saving.")
                self.error(message)
                self.owner.notify(message, Level.WARNING)
                return None
        return values

    def rollback_preview(self) -> None:
        get_theme_manager().set_accent(self.dialog.initial_accent)
        colors = self.dialog.initial_tree_colors
        if colors is not None and colors != (self.owner.win.colors.default_group_color,
                                             self.owner.win.colors.default_host_color):
            preview_tree_colors(self.owner.win.colors, group=colors[0], host=colors[1])

    def close(self) -> None:
        if self.pending:
            GLib.source_remove(self.pending)
            self.pending = 0
        for widget, handler in self.connections:
            if widget.handler_is_connected(handler):
                widget.disconnect(handler)
        self.connections.clear()
        self.widgets.clear()


def run_preferences(owner: AppDialogs, dialog: PreferencesDialog,
                    page: Optional[EnvironmentsPage]) -> None:
    """Only failed pre-commit saves are retryable; committed partial results close."""
    draft = PreferencesDraft(owner, dialog, page)
    saved = False
    try:
        while True:
            response = dialog.run()
            if not is_accept(response):
                if draft.dirty() and not confirm_discard(dialog):
                    continue
                break
            values = draft.values()
            if values is None:
                continue
            owner._preferences_tree_colors = (dialog.group_color_picker.value, dialog.host_color_picker.value)
            owner._preferences_saved = False
            try:
                owner.apply_preferences(values)
            finally:
                saved = owner._preferences_saved
            if saved:
                break
            draft.error(getattr(owner, "_preferences_error", _("Settings could not be saved.")))
            draft.refresh()
    finally:
        draft.close()
        if not saved:
            draft.rollback_preview()
        owner._preferences_tree_colors = None
        dialog.destroy()
