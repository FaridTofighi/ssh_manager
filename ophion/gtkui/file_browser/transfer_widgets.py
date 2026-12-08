"""Compact native transfer rows and shared conflict cards; actions remain caller-owned."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Pango  # noqa: E402

from ...transfer.browse import format_mtime, human_size  # noqa: E402
from ...transfer.engine import Conflict, Direction, State  # noqa: E402
from ..constants import Icons  # noqa: E402
from ..dialogs.settings_page_details import action_row, add_action  # noqa: E402
from ..i18n import _  # noqa: E402
from ..theme.tokens import Space  # noqa: E402
from ..widgets.forms import wrapped_label  # noqa: E402
from ..widgets.icon_button import IconButton, set_accessible_name  # noqa: E402
from ..widgets.settings_forms import SettingsSection  # noqa: E402
from .transfer_presentation import conflict_choices  # noqa: E402


def job_widgets(owner, job, panel, arrow_text):
    owner.get_style_context().add_class("transfer-job")
    box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=Space.S)
    box.set_margin_start(Space.S)
    box.set_margin_end(Space.S)
    box.set_margin_top(Space.XS)
    box.set_margin_bottom(Space.XS)
    middle = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=Space.XS)
    heading = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=Space.S)
    arrow = Gtk.Label(label=arrow_text)
    arrow.set_tooltip_text({Direction.UPLOAD: _("Upload"), Direction.DOWNLOAD: _("Download")}.get(
        job.direction, _("Copy")))
    title = Gtk.Label(label=job.title)
    title.set_xalign(0.0)
    title.set_ellipsize(Pango.EllipsizeMode.END)
    title.set_tooltip_text(job.title)
    title.get_style_context().add_class("transfer-job-title")
    heading.pack_start(arrow, False, False, 0)
    heading.pack_start(title, True, True, 0)
    middle.pack_start(heading, False, False, 0)
    bar = Gtk.ProgressBar()
    bar.get_style_context().add_class("transfer-progress")
    set_accessible_name(bar, _("Transfer progress"))
    middle.pack_start(bar, False, False, 0)
    detail = Gtk.Label()
    detail.set_xalign(0.0)
    detail.set_line_wrap(True)
    detail.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    detail.set_max_width_chars(64)
    detail.get_style_context().add_class("form-help")
    detail.get_style_context().add_class("transfer-job-detail")
    middle.pack_start(detail, False, False, 0)
    box.pack_start(middle, True, True, 0)
    actions = action_row()
    buttons = (
        IconButton("media-playback-pause-symbolic", _("Pause"), lambda: panel.toggle_pause(job)),
        IconButton(Icons.CLOSE, _("Cancel"), lambda: panel.on_cancel(job)),
        IconButton(Icons.RECONNECT, _("Retry the failed files"), lambda: panel.on_retry(job)),
        IconButton(Icons.OPEN_FOLDER, _("Open the destination folder"), lambda: panel.on_reveal(job)),
        IconButton(Icons.CLEAR, _("Remove from the list"), lambda: panel.remove(job)),
    )
    for button in buttons:
        button.set_no_show_all(True)
        add_action(actions, button)
    actions.set_hexpand(False)
    actions.set_valign(Gtk.Align.CENTER)
    box.pack_start(actions, False, False, 0)
    owner.add(box)
    return title, bar, detail, *buttons


def action_visible(button, visible):
    # FlowBoxChild wrappers must disappear with their hidden action.
    button.set_visible(visible)
    wrapper = button.get_parent()
    wrapper.set_no_show_all(not visible)
    wrapper.set_visible(visible)


def job_state_style(widget, state):
    context = widget.get_style_context()
    for value in State:
        (context.add_class if value is state else context.remove_class)("is-" + value.value)


def panel_widgets(panel):
    outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    outer.get_style_context().add_class("transfer-panel")
    toolbar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=Space.XS)
    toolbar.get_style_context().add_class("transfer-toolbar")
    toolbar.set_margin_start(Space.S)
    toolbar.set_margin_end(Space.S)
    toolbar.set_margin_top(Space.XS)
    toolbar.set_margin_bottom(Space.XS)
    heading = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=Space.S)
    title = Gtk.Label(label=_("Transfers"))
    title.get_style_context().add_class("section-title")
    heading.pack_start(title, False, False, 0)
    summary = Gtk.Label()
    summary.set_xalign(0.0)
    summary.set_line_wrap(True)
    summary.get_style_context().add_class("form-help")
    heading.pack_start(summary, True, True, 0)
    toolbar.pack_start(heading, False, False, 0)
    actions = action_row()
    for icon, label, callback in (
        ("media-playback-pause-symbolic", _("Pause all"), panel.pause_all),
        ("media-playback-start-symbolic", _("Resume all"), panel.resume_all),
        (Icons.CLEAR, _("Clear finished"), panel._clear),
    ):
        add_action(actions, IconButton(icon, label, callback))
    limit = Gtk.SpinButton.new_with_range(0, 10_000_000, 100)
    limit.set_tooltip_text(_("Speed limit in KB/s for this tab (0 = unlimited)"))
    set_accessible_name(limit, _("Speed limit"))
    limit.connect("value-changed", lambda spin: panel.on_limit(int(spin.get_value())))
    limit_label = Gtk.Label.new_with_mnemonic(_("_Limit (KB/s)"))
    limit_label.set_mnemonic_widget(limit)
    limit_label.get_style_context().add_class("dim-label")
    speed = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=Space.XS)
    speed.pack_start(limit_label, False, False, 0)
    speed.pack_start(limit, False, False, 0)
    actions.add(speed)
    speed.get_parent().set_can_focus(False)
    toolbar.pack_start(actions, False, False, 0)
    outer.pack_start(toolbar, False, False, 0)
    jobs = Gtk.ListBox()
    jobs.set_selection_mode(Gtk.SelectionMode.NONE)
    set_accessible_name(jobs, _("Transfers"))
    scroller = Gtk.ScrolledWindow()
    scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scroller.set_min_content_height(120)
    scroller.set_max_content_height(220)
    scroller.set_propagate_natural_height(True)
    scroller.add(jobs)
    outer.pack_start(scroller, True, True, 0)
    panel.add(outer)
    return summary, limit, jobs


def conflict_widgets(dialog, info):
    dialog.get_style_context().add_class("settings-window")
    dialog.get_style_context().add_class("transfer-dialog")
    comparison = SettingsSection(_("File conflict"))
    comparison.add_widget(wrapped_label(_("“{name}” already exists in the destination.").format(
        name=info.item.name), chars=24, max_chars=48, css_class="section-description"))
    comparison.get_style_context().add_class("transfer-comparison")
    for title, size, modified in ((_("New file"), info.item.size, info.item.mtime),
                                  (_("Existing file"), info.target_size, info.target_mtime)):
        label = Gtk.Label(label=_("Size: {size}\nModified: {modified}").format(
            size=human_size(size) or "—", modified=format_mtime(modified)[1] or "—"))
        label.set_xalign(0.0)
        label.set_line_wrap(True)
        label.set_selectable(True)
        comparison.add(title, label)
    dialog.add_body(comparison)
    policy = SettingsSection(_("Resolve conflict"))
    choice = Gtk.ComboBoxText()
    labels = {Conflict.OVERWRITE: _("Overwrite"), Conflict.OVERWRITE_NEWER: _("Overwrite if newer"),
              Conflict.SKIP: _("Skip"), Conflict.RENAME: _("Keep both (rename the new one)"),
              Conflict.RESUME: _("Resume the partial file")}
    choices, default = conflict_choices(info)
    for value in choices:
        choice.append(value.value, labels[value])
    choice.set_active_id(default.value)
    policy.add(_("What to do"), choice)
    apply_all = Gtk.CheckButton.new_with_mnemonic(_("_Apply to all conflicts in this transfer"))
    policy.add_widget(apply_all)
    dialog.add_body(policy)
    return choice, apply_all
