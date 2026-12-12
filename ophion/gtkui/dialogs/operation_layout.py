"""Local scroll ownership for dense operation action groups."""

from __future__ import annotations

from gi.repository import Gtk

from ..widgets.management import ActionBar


def scroll_actions(bar: ActionBar) -> ActionBar:
    """Keep a complete native action row, scrolling overflow without clipping height.

    GTK measures the styled row, including MenuButtons and scrollbar chrome.
    No cached pixel height competes with font or density changes. Native viewport
    focus adjustments reveal keyboard-focused actions outside the current width.
    Call after populating the group, before its owner applies no-show-all.
    """
    flow = bar.flow
    def single_line(widget: Gtk.Widget) -> None:
        if isinstance(widget, Gtk.Label):
            widget.set_line_wrap(False)
            widget.set_width_chars(-1)
            widget.set_max_width_chars(-1)
        elif isinstance(widget, Gtk.Container):
            for child in widget.get_children():
                single_line(child)

    single_line(flow)
    count = max(1, len(flow.get_children()))
    flow.set_max_children_per_line(count)
    flow.set_min_children_per_line(count)
    viewport = Gtk.ScrolledWindow()
    viewport.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
    bar.remove(flow)
    viewport.add(flow)
    bar.pack_start(viewport, False, False, 0)
    return bar
