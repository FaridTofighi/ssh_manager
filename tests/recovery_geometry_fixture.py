"""Private-display, synthetic mapped geometry support; never a production fixture."""

from __future__ import annotations

import json
import os
import sys
from unittest.mock import patch

import pytest

from tests.gtk_window_fixture import WindowSandbox
from tests.test_local_terminal import pump


class GeometryScene:
    def __init__(self, sandbox, density, font):
        self.sandbox = sandbox
        self.window = sandbox.window
        self.density = density
        self.font = font
        self.windows = []

    def map(self, window, width=900, height=650):
        self.windows.append(window)
        window.set_default_size(width, height)
        window.show_all()
        window.show()  # WindowSandbox deliberately suppresses only toplevel show_all.
        assert pump(1, until=window.get_mapped), "window never mapped on the private display"
        window.get_window().focus(0)  # Xvfb has no window manager to assign input focus.
        pump(.35)  # allow GTK frame-clock allocation and queued layout reconciliation
        self.measure("window", window, requested=(width, height))
        return window

    def host(self, widget, width=640, height=400):
        from gi.repository import Gtk

        window = Gtk.Window()
        window.add(widget)
        return self.map(window, width, height)

    def measure(self, label, widget, **extra):
        allocation = widget.get_allocation()
        record = dict(label=label, density=self.density, font=self.font,
                      allocated=[allocation.width, allocation.height],
                      effective_font=widget.get_pango_context().get_font_description().to_string(),
                      minimum=[widget.get_preferred_width()[0], widget.get_preferred_height()[0]], **extra)
        record["request_mode"] = widget.get_request_mode().value_nick
        record["height_for_actual_width"] = list(widget.get_preferred_height_for_width(allocation.width))
        print("GEOMETRY " + json.dumps(record, sort_keys=True))
        return record


def descendants(widget):
    from gi.repository import Gtk

    yield widget
    if isinstance(widget, Gtk.Container):
        for child in widget.get_children():
            yield from descendants(child)


def contained(widget, ancestor):
    """Assert one viewport/control is inside its allocation, never all scroll rows."""
    assert widget.get_mapped(), f"{type(widget).__name__} is not mapped"
    point = widget.translate_coordinates(ancestor, 0, 0)
    assert point is not None
    x, y = point
    width, height = widget.get_allocated_width(), widget.get_allocated_height()
    bound = ancestor.get_allocated_width(), ancestor.get_allocated_height()
    assert width > 0 and height > 0
    assert x >= 0 and y >= 0 and x + width <= bound[0] and y + height <= bound[1], (
        type(widget).__name__, (x, y, width, height), "outside", bound)


def scroll_end(scroller):
    adjustment = scroller.get_vadjustment()
    adjustment.set_value(adjustment.get_upper() - adjustment.get_page_size())
    pump(.06)
    assert adjustment.get_value() + adjustment.get_page_size() >= adjustment.get_upper() - 1


@pytest.fixture(params=[("compact", 10), ("comfortable", 10), ("compact", 14), ("comfortable", 14)],
                ids=lambda pair: f"{pair[0]}-UI{pair[1]}")
def scene(request):
    if os.environ.get("OPHION_TEST_DISPLAY") != "private-96dpi":
        pytest.skip("requires tools/run_gtk_tests.py private display; never use the user's display")
    from gi.repository import Gtk
    from ophion.gtkui.theme.loader import get_theme_manager
    from ophion.gtkui.dialogs.base import BaseDialog

    sandbox = WindowSandbox(store=True)
    settings = Gtk.Settings.get_default()
    previous_font = settings.get_property("gtk-font-name")
    animations = settings.get_property("gtk-enable-animations")
    theme = get_theme_manager()
    old_font, old_density = theme.font_pt, sandbox.window.density
    density, font = request.param
    errors = []
    scene = GeometryScene(sandbox, density, font)
    # Synthetic 768px work area exercises the existing 85% height policy on real
    # mapped widgets. The X server itself stays the runner's fixed 1920x1200.
    with patch.object(BaseDialog, "_work_area_height", return_value=768), \
            patch.object(sys, "excepthook", lambda *exc: errors.append(exc)):
        settings.set_property("gtk-enable-animations", False)
        sandbox.window.set_density(density)
        sandbox.window._apply_ui_font(font)
        monitor = sandbox.window.get_display().get_monitor(0)
        work = monitor.get_workarea()
        print("DISPLAY " + json.dumps(dict(actual_workarea=[work.width, work.height],
                                           simulated_dialog_workarea_height=768,
                                           gtk_font=settings.get_property("gtk-font-name"))))
        try:
            yield scene
        finally:
            for window in reversed(scene.windows):
                window.destroy()
            pump(.08)
            sandbox.window.set_density(old_density)
            theme.set_ui_font_size(old_font)
            settings.set_property("gtk-font-name", previous_font)
            settings.set_property("gtk-enable-animations", animations)
            sandbox.close()
            pump(.08)
            assert not errors, [(kind.__name__, str(error)) for kind, error, _tb in errors]
