"""Native XTest Sidebar input, allocation and retained-state contracts; no captures."""
from __future__ import annotations

import ctypes
import os
from unittest.mock import patch

import pytest

from tests.gtk_window_fixture import WindowSandbox
from tests.test_local_terminal import pump


def frames(widget):
    """Wait for two actual frame ticks, bounded by the existing event-loop helper."""
    seen = []

    def tick(*_args):
        seen.append(1)
        return len(seen) < 2

    source = widget.add_tick_callback(tick)
    try:
        assert pump(2, until=lambda: len(seen) == 2), "no native frame clock"
    finally:
        if len(seen) < 2:
            widget.remove_tick_callback(source)


class Pointer:
    def __init__(self, window):
        self.window = window
        self.x = ctypes.CDLL("libX11.so.6")
        self.xt = ctypes.CDLL("libXtst.so.6")
        self.x.XOpenDisplay.argtypes = [ctypes.c_char_p]
        self.x.XOpenDisplay.restype = ctypes.c_void_p
        self.x.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.x.XCloseDisplay.argtypes = [ctypes.c_void_p]
        self.xt.XTestFakeMotionEvent.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                                               ctypes.c_int, ctypes.c_ulong]
        self.xt.XTestFakeButtonEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
        self.display = self.x.XOpenDisplay(None)
        assert self.display

    def move(self, x, y, *, settle=True):
        scale = self.window.get_scale_factor()
        assert self.xt.XTestFakeMotionEvent(self.display, -1, x * scale, y * scale, 0)
        self.x.XSync(self.display, 0)
        if settle:
            frames(self.window)

    def button(self, down):
        assert self.xt.XTestFakeButtonEvent(self.display, 1, int(down), 0)
        self.x.XSync(self.display, 0)
        frames(self.window)

    def close(self):
        self.xt.XTestFakeButtonEvent(self.display, 1, 0, 0)
        self.x.XSync(self.display, 0)
        self.x.XCloseDisplay(self.display)


@pytest.fixture(params=[("compact", "light"), ("compact", "dark"),
                        ("comfortable", "light"), ("comfortable", "dark")])
def scene(request):
    if os.environ.get("OPHION_TEST_DISPLAY") != "private-96dpi":
        pytest.skip("native pointer tests require tools/run_gtk_tests.py private display")
    from ophion.gtkui.theme.loader import ThemeMode, get_theme_manager

    sandbox = WindowSandbox(store=request.param[1] == "dark")
    window = sandbox.window
    previous = window.density, get_theme_manager().font_pt
    window.set_density(request.param[0])
    window._apply_ui_font(11)
    window._apply_theme_mode(ThemeMode(request.param[1]))
    window.resize(1400, 900)
    window.show()
    frames(window)
    pointer = Pointer(window)
    try:
        yield window, pointer
    finally:
        pointer.close()
        window.set_density(previous[0])
        get_theme_manager().set_ui_font_size(previous[1])
        sandbox.close()
        pump(.05)


def handle_point(paned, fraction=.5, offset=4):
    handle = paned.get_handle_window()
    _, x, y = handle.get_origin()
    return x + offset, y + int(handle.get_height() * fraction)


def assert_alignment(window):
    paned = window._paned
    from ophion.gtkui.theme.tokens import Layout

    assert window._sidebar.get_allocated_width() == paned.get_position()
    left = window._sidebar.translate_coordinates(window, 0, 0)[0]
    right = paned.get_child2().translate_coordinates(window, 0, 0)[0]
    assert right - left - paned.get_position() == 1, "hit target must not enlarge layout gap"
    assert window._header.brand.get_size_request()[0] == paned.get_position() + Layout.Topbar.BRAND_DIVIDER_OFFSET
    assert window._header.brand.get_allocated_width() == window._header.brand.get_size_request()[0]


def test_native_hit_area_cursor_and_edges(scene):
    from gi.repository import Gdk

    window, pointer = scene
    paned = window._paned
    handle = paned.get_handle_window()
    assert handle.get_width() == 9
    assert not handle.get_event_compression()
    assert handle.get_height() == paned.get_allocated_height()
    assert handle.get_cursor() == Gdk.Cursor.new_from_name(window.get_display(), "col-resize")
    device = window.get_display().get_default_seat().get_pointer()
    for fraction, offset in ((.05, 0), (.5, 8), (.95, 0), (.5, 4)):
        x, y = handle_point(paned, fraction, offset)
        before = paned.get_position()
        pointer.move(x, y)
        assert device.get_window_at_position()[0] == handle, (fraction, offset)
        assert paned.get_position() == before
        pointer.button(True)
        assert paned.get_style_context().has_class("sidebar-resizing")
        assert handle.get_width() == 9
        assert_alignment(window)
        pointer.move(x + 8, y)
        assert paned.get_position() == before + 8
        pointer.button(False)
        assert not paned.get_style_context().has_class("sidebar-resizing")
        assert_alignment(window)
    for offset in (-1, 9):
        pointer.move(*handle_point(paned, .5, offset))
        assert device.get_window_at_position()[0] != handle, "do not steal input outside handle"


def test_native_drag_precision_bounds_and_state(scene):
    from ophion.config import HostEntry
    from ophion.gtkui.theme.tokens import Size
    from ophion.gtk_terminal import terminal_text

    window, pointer = scene
    tab = window.terminal_tabs.new_terminal(HostEntry("resize-synthetic"), autostart=False)
    terminal = tab._terminal
    terminal.feed(b"resize retained scrollback\r\n")
    searched = []
    entry = window._sidebar.search_entry
    search_handler = entry.connect("search-changed", lambda *_: searched.append(True))
    entry.set_text("web")
    assert pump(2, until=lambda: bool(searched)), "initial search did not finish"
    entry.disconnect(search_handler)
    window.tree_view.expand_all()
    window.tree_view.get_selection().select_iter(window.tree_view.get_model().get_iter_first())
    frames(window)
    paned = window._paned
    model = window.tree_view.get_model()
    selected = window.tree_view.get_selection().get_selected_rows()[1]
    search = window._sidebar.search_entry.get_text()
    expanded = set(window.tree_view.expanded_keys)
    mode = window.environments.sidebar.mode
    broadcast = dict(window.terminal_tabs._broadcast_included)
    allocations = []
    handler = window._sidebar.connect("size-allocate", lambda _, a: allocations.append(a.width))
    x, y = handle_point(paned)
    initial = paned.get_position()
    minimum = paned.props.min_position
    maximum = min(Size.SIDEBAR_MAX, paned.props.max_position)
    positions = []
    with patch.object(window.tree, "rebuild", wraps=window.tree.rebuild) as rebuild, \
            patch.object(window, "_save_ui_state", wraps=window._save_ui_state) as save:
        pointer.move(x, y)
        pointer.button(True)
        for offset in (1, 2, 3, 6, 20, 70, 150, 250, 350, 360, 370, 360, 350, 250, 150,
                       70, 20, 6, 3, 2, 1, 0, -10, -100, -200):
            pointer.move(x + offset, y)
            expected = max(minimum, min(maximum, initial + offset))
            assert paned.get_position() == expected, (offset, paned.get_position(), expected)
            positions.append(expected)
            assert_alignment(window)
        # Fast server-side motion: intermediate events may coalesce, final position may not drift.
        for offset in (20, 50, 90, 110, 100, 70):
            pointer.move(x + offset, y, settle=False)
        frames(window)
        assert paned.get_position() == min(maximum, initial + 70)
        pointer.button(False)
        final = paned.get_position()
        frames(window)
        assert paned.get_position() == final
        assert allocations and all(minimum <= width <= maximum for width in allocations), allocations
        rebuild.assert_not_called()
        save.assert_not_called()  # Existing shutdown/state saves collect the live position.
    window._sidebar.disconnect(handler)
    assert window.tree_view.get_model() is model
    assert window.tree_view.get_selection().get_selected_rows()[1] == selected
    assert window._sidebar.search_entry.get_text() == search
    assert window.tree_view.expanded_keys == expanded
    assert window.environments.sidebar.mode == mode
    assert window.terminal_tabs._broadcast_included == broadcast
    assert tab._terminal is terminal and tab in window.terminal_tabs.tabs()
    assert "resize retained scrollback" in terminal_text(terminal)
    assert window._collect_ui_state().sidebar_width == final
    window._save_ui_state()
    assert window._load_ui_state()["sidebar_width"] == final
    print("DRAG", scene[0].density, minimum, maximum, positions, "final", final)


def test_collapse_restore_keyboard_and_shutdown(scene):
    from ophion.gtkui.controllers.inventory_layout import collapse_content, reopen_content
    from ophion.gtkui.controllers.shutdown import request_close
    from gi.repository import Gtk

    window, pointer = scene
    paned = window._paned
    x, y = handle_point(paned)
    pointer.move(x, y)
    pointer.button(True)
    pointer.move(x + 35, y)
    pointer.button(False)
    final = paned.get_position()
    collapse_content(window.layout)
    frames(window)
    assert paned.get_position() == window._sidebar.rail_width
    assert window._collect_ui_state().sidebar_width == final
    reopen_content(window.layout)
    frames(window)
    assert paned.get_position() == final
    window.layout.set_sidebar_visible(False)
    frames(window)
    window.layout.set_sidebar_visible(True)
    frames(window)
    assert paned.get_position() == final
    paned.grab_focus()
    assert paned.emit("move-handle", Gtk.ScrollType.STEP_RIGHT)
    frames(window)
    assert paned.get_position() == final + 1
    assert_alignment(window)
    # Closing immediately after a native release must save without a debounce dependency.
    assert not request_close(window, lambda *_a, **_k: True)
    assert window._load_ui_state()["sidebar_width"] == final + 1


def test_density_restoration_font_and_unmap_cleanup(scene):
    from ophion.gtkui.theme.tokens import Size

    window, pointer = scene
    paned = window._paned
    window.set_density("comfortable")
    # Programmatic setup tests restoration, not mouse evidence (covered above).
    paned.set_position(Size.SIDEBAR - 1)
    frames(window)
    window.layout.set_sidebar_visible(False)
    window.layout.set_sidebar_visible(True)
    window.set_density("compact")
    frames(window)
    assert paned.get_position() == Size.SIDEBAR - 1 == 283
    assert window._load_ui_state()["sidebar_width"] == 407
    for density in ("comfortable", "compact"):
        window.set_density(density)
        window._apply_ui_font(14)
        frames(window)
        assert paned.get_handle_window().get_width() == 9
        initial = paned.get_position()
        x, y = handle_point(paned)
        pointer.move(x, y)
        pointer.button(True)
        pointer.move(x + 12, y)
        pointer.button(False)
        assert paned.get_position() == initial + 12
        assert_alignment(window)
    x, y = handle_point(paned)
    pointer.move(x, y)
    pointer.button(True)
    assert paned.get_style_context().has_class("sidebar-resizing")
    window.hide()
    assert not paned.get_style_context().has_class("sidebar-resizing")
    # Release while hidden; no deferred position writer or gesture owner survives.
    pointer.xt.XTestFakeButtonEvent(pointer.display, 1, 0, 0)
    pointer.x.XSync(pointer.display, 0)
    window.show()
    frames(window)
    assert not paned.get_style_context().has_class("sidebar-resizing")


def test_constrained_workspace_and_saved_width_on_new_window(scene):
    from ophion.gtkui.theme.tokens import Size

    window, pointer = scene
    window.resize(1000, 700)
    frames(window)
    paned = window._paned
    maximum = min(Size.SIDEBAR_MAX, paned.props.max_position)
    x, y = handle_point(paned)
    pointer.move(x, y)
    pointer.button(True)
    pointer.move(x + 1000, y)
    assert paned.get_position() == maximum
    assert paned.get_child2().get_allocated_width() >= paned.get_child2().get_preferred_width().minimum_width
    pointer.button(False)
    # Startup at <1100px intentionally applies the existing narrow-mode policy.
    # Verify saved-width restoration at a normal width where that policy does not apply.
    window.resize(1400, 900)
    frames(window)
    window._save_ui_state()
    restored = type(window)(window.get_application(), window.manager.base_dir, window._settings,
                            manager=window.manager)
    restored.host_page.latency.enabled = False
    try:
        restored.show()
        frames(restored)
        assert restored._paned.get_position() == maximum
        assert restored._paned.get_handle_window().get_width() == 9
    finally:
        restored.destroy()
