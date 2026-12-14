"""Bounded output inspection and split presentation; never starts an operation."""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable, Sequence

from gi.repository import Gtk, Pango

from ..i18n import _
from ..multirun_presentation import result_summary
from ..theme.tokens import Size, Space
from ..widgets.icon_button import set_accessible_name

if TYPE_CHECKING:
    from .multirun_results import ResultsView


def initial_split(paned: Gtk.Paned, fraction: float) -> None:
    """Set an initial proportion once, leaving later user resizing untouched."""
    def allocated(widget: Gtk.Paned, allocation) -> None:
        span = allocation.width if widget.get_orientation() == Gtk.Orientation.HORIZONTAL else allocation.height
        if widget.get_mapped() and span > 1:
            widget.disconnect(handler)
            widget.disconnect(mapped)
            widget.set_position(round(span * fraction))

    handler = paned.connect("size-allocate", allocated)
    # Gtk.Stack can allocate hidden children at a temporary width. Wait for the
    # first allocation after mapping, then leave every user adjustment intact.
    mapped = paned.connect("map", lambda widget: widget.queue_resize())


def size_viewport(viewport: Gtk.ScrolledWindow, *, options: bool = False, rows: int = 2) -> None:
    """Small density-aware minima, with bounded scrolling only for expanded options."""
    def density(_widget: Gtk.Widget) -> None:
        minimum = 3 * Size.BUTTON if options else rows * Size.BUTTON
        child = viewport.get_child()
        if isinstance(child, Gtk.TextView):
            metrics = child.get_pango_context().get_metrics(None, None)
            line = (metrics.get_height() + Pango.SCALE - 1) // Pango.SCALE
            minimum = max(minimum, 2 * line)
        if options:
            viewport.set_max_content_height(-1)
        viewport.set_min_content_height(minimum)
        if options:
            viewport.set_max_content_height(3 * Size.BUTTON)

    viewport.connect("style-updated", density)
    density(viewport)


class ResultIdentity(Gtk.Box):
    """Compact metadata with selectable full values and plain tooltips."""

    def __init__(self) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=Space.XS)
        self.state = Gtk.Label(xalign=0)
        self.state.set_ellipsize(Pango.EllipsizeMode.END)
        self.state.set_width_chars(1)
        self.state.set_selectable(True)
        self.state.get_style_context().add_class("form-help")
        self.pack_start(self.state, False, False, 0)

    def set_fields(self, fields: Sequence[tuple[str, str]]) -> None:
        text = " · ".join(f"{name}: {value}" for name, value in fields if name != _("Host") and value)
        self.state.set_text(text)
        self.state.set_tooltip_text(text or None)

    def clear(self, message: str = "") -> None:
        self.set_fields(())
        self.state.set_text(message)


def build_output_identity(view: ResultsView, output: Gtk.Box) -> None:
    view.output_heading = Gtk.Label(label=_("Select a host to inspect its output"), xalign=0)
    view.output_heading.set_ellipsize(Pango.EllipsizeMode.END)
    view.output_heading.set_width_chars(1)
    view.output_heading.get_style_context().add_class("section-title")
    output.pack_start(view.output_heading, False, False, 0)
    view.inspector = ResultIdentity()
    output.pack_start(view.inspector, False, False, 0)


class OutputPresentation:
    """Own output-only layout state; the ResultsView keeps its models and callbacks."""

    def __init__(self, view: ResultsView, text_view: Callable, scrolled: Callable) -> None:
        self.view = view
        self.progress: Gtk.ProgressBar | None = None
        self.actions: Gtk.Widget | None = None
        self.expanded = False
        self.saved_position = 0
        self.summary = Gtk.Label(xalign=0)
        self.summary.set_ellipsize(Pango.EllipsizeMode.END)
        self.summary.set_width_chars(1)
        self.summary.set_no_show_all(True)
        view.pack_start(self.summary, False, False, 0)
        view.reorder_child(self.summary, 0)
        self.stack = Gtk.Stack()
        self.stack.set_hhomogeneous(False)
        self.stack.set_vhomogeneous(False)
        self.empty = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=Space.XS)
        for text in (_("No execution results yet"),
                     _("Select your targets and run a command to inspect the results.")):
            label = Gtk.Label(label=text, xalign=0)
            label.set_line_wrap(True)
            label.set_max_width_chars(48)
            self.empty.pack_start(label, False, False, 0)
        self.empty.set_valign(Gtk.Align.CENTER)
        self.stack.add_named(self.empty, "empty")

        output = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=Space.XS)
        output.set_hexpand(True)
        build_output_identity(view, output)
        stream_row = Gtk.Box(spacing=Space.XS)
        streams = Gtk.Box()
        streams.get_style_context().add_class("linked")
        self.streams = []
        group = None
        for index, name in enumerate((_("stdout"), _("stderr"))):
            button = Gtk.RadioButton.new_with_label_from_widget(group, name)
            button.set_mode(False)
            button.connect("toggled", lambda b, i=index: b.get_active() and view.output_tabs.set_current_page(i))
            streams.pack_start(button, False, False, 0)
            self.streams.append(button)
            group = group or button
        stream_row.pack_start(streams, False, False, 0)
        self.expand_button = Gtk.Button(label=_("Expand Output"))
        self.expand_button.connect("clicked", lambda *_: self.toggle_expanded())
        stream_row.pack_end(self.expand_button, False, False, 0)
        output.pack_start(stream_row, False, False, 0)
        view.output_search = Gtk.SearchEntry()
        view.output_search.set_activates_default(False)
        view.output_search.set_placeholder_text(_("Search this host's output"))
        view.output_search.set_hexpand(True)
        view.output_search.set_width_chars(1)
        set_accessible_name(view.output_search, _("Search this host's output"))
        view.output_search.connect("search-changed", lambda *_: view.highlight())
        output.pack_start(view.output_search, False, False, 0)
        view.notice = Gtk.Label(xalign=0)
        view.notice.set_ellipsize(Pango.EllipsizeMode.END)
        view.notice.set_width_chars(1)
        view.notice.set_selectable(True)
        view.notice.set_no_show_all(True)
        view.notice.get_style_context().add_class("form-help")
        output.pack_start(view.notice, False, False, 0)
        view.details_button = Gtk.Button.new_with_mnemonic(_("Deta_ils…"))
        view.details_button.set_halign(Gtk.Align.START)
        view.details_button.set_no_show_all(True)
        view.details_button.connect("clicked", lambda *_: view._host_key_details())
        output.pack_start(view.details_button, False, False, 0)
        view.stdout_view, view.stderr_view = text_view(), text_view()
        set_accessible_name(view.stdout_view, _("Standard output"))
        set_accessible_name(view.stderr_view, _("Standard error"))
        view.output_tabs = Gtk.Notebook()
        view.output_tabs.set_show_tabs(False)
        view.output_tabs.set_show_border(False)
        self.empty_stream = Gtk.Label(xalign=0)
        self.empty_stream.set_no_show_all(True)
        self.empty_stream.set_halign(Gtk.Align.CENTER)
        self.empty_stream.set_valign(Gtk.Align.CENTER)
        self.empty_stream.set_sensitive(False)
        for child, name in ((view.stdout_view, _("stdout")), (view.stderr_view, _("stderr"))):
            viewport = scrolled(child)
            size_viewport(viewport, rows=1)
            view.output_tabs.append_page(viewport, Gtk.Label(label=name))
        view.output_tabs.connect("switch-page", self.stream_changed)
        output_area = Gtk.Overlay()
        output_area.add(view.output_tabs)
        output_area.add_overlay(self.empty_stream)
        output_area.set_overlay_pass_through(self.empty_stream, True)
        output.pack_start(output_area, True, True, 0)
        self.paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        self.paned.set_wide_handle(True)
        self.paned.pack1(view.tables, resize=True, shrink=False)
        self.paned.pack2(output, resize=True, shrink=False)
        initial_split(self.paned, 0.37)
        self.stack.add_named(self.paned, "results")
        view.pack_start(self.stack, True, True, 0)

    def stream_changed(self, _notebook, _page, index: int) -> None:
        if not self.streams[index].get_active():
            self.streams[index].set_active(True)
        result = self.view.results.get(self.view.selected)
        text = (result.stdout if index == 0 else result.stderr) if result else ""
        self.empty_stream.set_text(_("No output in this stream") if result else _("Select a host to view output"))
        self.empty_stream.set_visible(not text)

    def toggle_expanded(self) -> None:
        if not self.expanded:
            self.saved_position = self.paned.get_position()
        self.expanded = not self.expanded
        self.view.tables.set_no_show_all(self.expanded)
        self.view.tables.set_visible(not self.expanded)
        self.expand_button.set_label(_("Restore Split View") if self.expanded else _("Expand Output"))
        if not self.expanded:
            self.paned.set_position(self.saved_position)

    def sync(self) -> None:
        populated = bool(self.view.results)
        self.stack.set_visible_child_name("results" if populated else "empty")
        text = result_summary(self.view.results.values())
        self.summary.set_text(text)
        self.summary.set_tooltip_text(text or None)
        self.summary.set_visible(populated)
        self.view.toolbar.set_visible(populated)
        self.view.group_toggle.set_sensitive(populated)
        if self.progress is not None:
            self.progress.set_visible(populated)
        if self.actions is not None:
            self.actions.set_visible(populated)
        self.expand_button.set_sensitive(self.expanded or self.view.selected is not None)
        self.view.notice.set_tooltip_text(self.view.notice.get_text() or None)
        self.stream_changed(self.view.output_tabs, None, max(0, self.view.output_tabs.get_current_page()))
