"""Small opt-in dialog allocation policies; widgets and domain state stay owned."""
from __future__ import annotations

import warnings

from gi.repository import GLib, Gtk, Pango

from ..theme.tokens import Size


def clamp_owned_height(dialog, fraction: float) -> None:
    """Clamp the window without reparents, rebuilding content or hiding actions."""
    limit = int(dialog._work_area_height() * fraction)
    if limit <= 0:
        return
    width, height = dialog.get_default_size()
    if height > limit:
        dialog.set_default_size(width, limit)
    if dialog.get_mapped() and dialog.get_allocated_height() > limit:
        dialog.resize(dialog.get_allocated_width(), limit)


def content_branch(widget, content):
    """Return the retained direct child containing GTK's registered responses."""
    while widget.get_parent() is not None and widget.get_parent() is not content:
        widget = widget.get_parent()
    return widget


def scroll_form_body(dialog, limit: int) -> None:
    """Legacy form fallback, preserving child visibility, focus and packing."""
    if getattr(dialog, "_fitted", False):
        return
    dialog._fitted = True
    content = dialog.get_content_area()
    focus = dialog.get_focus()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        action_area = dialog.get_action_area()
    body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=content.get_spacing())
    footer = content_branch(action_area, content)
    for child in [c for c in content.get_children() if c is not footer]:
        expand, fill, padding, _pack = content.query_child_packing(child)
        content.remove(child)
        body.pack_start(child, expand, fill, padding)
    scroller = Gtk.ScrolledWindow()
    scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scroller.set_vexpand(True)
    scroller.add(body)
    content.pack_start(scroller, True, True, 0)
    content.reorder_child(scroller, 0)
    # Only the new wrappers need showing. show_all would reveal intentionally
    # hidden retained controls that do not carry no-show-all.
    body.show()
    scroller.get_child().show()  # implicit Gtk.Viewport
    scroller.show()
    width, _height = dialog.get_default_size()
    dialog.set_default_size(width, limit)
    if focus is not None and focus.get_visible():
        focus.grab_focus()


def fit_labels(dialog) -> int:
    """Bound natural requests locally and restore only our own previous limits."""
    limit = dialog.width_limit()
    if dialog.get_mapped():
        limit = max(limit, dialog.get_allocated_width())
    budget = limit - 2 * (Size.DIALOG_PADDING + dialog.get_content_area().get_border_width())
    labels = []

    def collect(widget):
        if isinstance(widget, Gtk.Label) and widget.get_line_wrap():
            labels.append(widget)
        if isinstance(widget, Gtk.Container):
            widget.forall(collect)

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        action_area = dialog.get_action_area()
    for child in dialog.get_content_area().get_children():
        if child is not action_area:
            collect(child)
    changed = set()
    originals = {}
    for label in labels:
        current = (label.get_width_chars(), label.get_max_width_chars())
        last = getattr(label, "_dialog_width_applied", None)
        # A caller's deliberate update supersedes the previous automatic limit.
        if current != last:
            label._dialog_width_original = current
        originals[label] = getattr(label, "_dialog_width_original", current)
        if not getattr(label, "_dialog_width_watched", False):
            label._dialog_width_watched = True
            label.connect("size-allocate", lambda widget, allocation: _local_width(dialog, widget, allocation))
    for _round in range(3):
        for label in labels:
            metrics = label.get_pango_context().get_metrics(None, None)
            char = max(metrics.get_approximate_char_width(), metrics.get_approximate_digit_width()) / Pango.SCALE
            local = label.get_allocated_width() if label.get_mapped() else 0
            available = min(budget, local) if local > 1 else budget
            value = label_limits(*originals[label], available, char)
            if value != (label.get_width_chars(), label.get_max_width_chars()):
                label.set_width_chars(value[0])
                label.set_max_width_chars(value[1])
                changed.add(label)
            label._dialog_width_applied = value
        overflow = dialog.get_preferred_width()[1] - limit
        if overflow <= 0 or not labels or dialog.get_mapped():
            break
        budget -= overflow
    return len(changed)


def label_limits(width: int, maximum: int, pixels: int, char: float) -> tuple[int, int]:
    """Never enlarge an authored cap; an automatic cap can recover on the next fit."""
    if char <= 0:
        return width, maximum
    fitting = max(8, int(pixels / char))
    maximum = min(maximum, fitting) if maximum >= 0 else fitting
    return min(width, maximum) if width >= 0 else width, maximum


def _local_width(dialog, label, allocation) -> None:
    if getattr(label, "_dialog_allocated_width", None) != allocation.width:
        label._dialog_allocated_width = allocation.width
        queue_fit(dialog)


def queue_fit(dialog) -> None:
    if getattr(dialog, "_layout_closed", False) or not dialog.get_mapped():
        return
    if getattr(dialog, "_layout_fit_idle", 0):
        return

    def apply():
        dialog._layout_fit_idle = 0
        if not dialog._layout_closed and dialog.get_mapped():
            dialog.fit_wrapping_labels()
        return False

    dialog._layout_fit_idle = GLib.idle_add(apply)


def watch_layout(dialog) -> None:
    """Coalesce resize/style updates and remove deferred work on destruction."""
    dialog._layout_closed = False
    dialog._layout_fit_idle = 0

    def allocated(_widget, allocation):
        if getattr(dialog, "_layout_allocated_width", None) != allocation.width:
            dialog._layout_allocated_width = allocation.width
            queue_fit(dialog)

    def destroyed(*_args):
        dialog._layout_closed = True
        if dialog._layout_fit_idle:
            GLib.source_remove(dialog._layout_fit_idle)
            dialog._layout_fit_idle = 0

    dialog.connect("size-allocate", allocated)
    dialog.connect("style-updated", lambda *_: queue_fit(dialog))
    dialog.connect("destroy", destroyed)
