"""Native Run Command composition; domain handlers and state stay on the dialog."""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable, Optional, Sequence

from gi.repository import Gtk, Pango

from ...multirun.engine import RunOptions
from ..constants import Icons
from ..i18n import _
from ..multirun_presentation import folder_paths
from ..theme.tokens import Space
from ..widgets.forms import FormRow
from ..widgets.management import ActionBar, DetailsInspector as DetailsInspector, configure_dialog
from ..widgets.icon_button import set_accessible_name
from ..widgets.settings_forms import SettingsSection
from .operation_layout import scroll_actions

if TYPE_CHECKING:
    from .multirun import MultiRunDialog
    from .multirun_confirm import RunConfirmDialog
    from .multirun_results import ResultsView
    from .multirun_targets import TargetChooserDialog


def build_options(dialog: MultiRunDialog, defaults: RunOptions) -> None:
    dialog.options_box = Gtk.Expander(label=_("Execution Options"))
    section = SettingsSection(_("Execution options"),
                              _("Jump hosts and keys are used as configured for each host."))
    dialog.concurrency = Gtk.SpinButton.new_with_range(1, 50, 1)
    dialog.concurrency.set_value(defaults.concurrency)
    dialog.connect_timeout = Gtk.SpinButton.new_with_range(1, 300, 1)
    dialog.connect_timeout.set_value(defaults.connect_timeout)
    dialog.command_timeout = Gtk.SpinButton.new_with_range(0, 86400, 5)
    dialog.command_timeout.set_value(defaults.command_timeout)
    dialog.max_output = Gtk.SpinButton.new_with_range(1, 64 * 1024, 64)
    dialog.max_output.set_value(defaults.max_output // 1024)
    for label, widget in ((_("Hosts at a time"), dialog.concurrency),
                          (_("Connect timeout (s)"), dialog.connect_timeout),
                          (_("Command timeout (s, 0 = none)"), dialog.command_timeout),
                          (_("Output kept per host (KiB)"), dialog.max_output)):
        section.add_row(FormRow(label, widget))
    dialog.stop_first = Gtk.CheckButton.new_with_mnemonic(_("Stop at the first _failure"))
    dialog.stop_first.set_active(defaults.stop_at_first_failure)
    dialog.pty = Gtk.CheckButton.new_with_mnemonic(_("Allocate a _terminal (PTY): the text runs as one -c string"))
    dialog.pty.set_active(defaults.pty)
    dialog.lang = Gtk.CheckButton.new_with_mnemonic(_("Run with _LANG=C.UTF-8"))
    dialog.lang.set_active(defaults.lang_c_utf8)
    for widget in (dialog.stop_first, dialog.pty, dialog.lang):
        widget.get_child().set_line_wrap(True)
        section.add_widget(widget)
    scroll = Gtk.ScrolledWindow()
    scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scroll.set_propagate_natural_height(False)
    from .multirun_output import size_viewport
    size_viewport(scroll, options=True)
    scroll.add(section)
    dialog.options_box.add(scroll)


def compose_workspace(dialog: MultiRunDialog, setup: Gtk.Widget, run_row: Gtk.Widget,
                      actions: Gtk.Widget) -> None:
    """Two independent allocations; execution controls belong to configuration."""
    from .multirun_output import initial_split

    scroll_actions(dialog.tools)
    scroll_actions(actions)
    editor = dialog.command.get_parent()
    setup.remove(editor)
    setup.remove(dialog.options_box)
    editing = Gtk.Box(spacing=Space.S)
    editing.pack_start(editor, True, True, 0)
    editing.pack_start(dialog.options_box, False, True, 0)
    setup.pack_start(editing, True, True, 0)
    setup.pack_start(run_row, False, False, 0)
    results = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=Space.XS)
    heading = Gtk.Label(label=_("Execution results"), xalign=0)
    heading.get_style_context().add_class("section-title")
    status = Gtk.Box(spacing=Space.S)
    status.pack_start(heading, False, False, 0)
    summary = dialog.results.presentation.summary
    dialog.results.remove(summary)
    status.pack_start(summary, True, True, 0)
    dialog.progress.set_no_show_all(True)
    dialog.progress.hide()
    dialog.results.presentation.progress = dialog.progress
    status.pack_end(dialog.progress, False, False, 0)
    results.pack_start(status, False, False, 0)
    results.pack_start(dialog.results, True, True, 0)
    actions.show_all()
    actions.set_no_show_all(True)
    actions.hide()
    dialog.results.presentation.actions = actions
    results.pack_start(actions, False, False, 0)
    workspace = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL)
    workspace.set_wide_handle(True)
    workspace.get_style_context().add_class("multirun-workspace")
    workspace.pack1(setup, resize=True, shrink=False)
    workspace.pack2(results, resize=True, shrink=False)
    initial_split(workspace, 0.48)
    dialog.add_body(workspace, expand=True)
    dialog.set_initial_focus(dialog.command)


def configure_command_shell(dialog: MultiRunDialog) -> None:
    """Reuse Relay surfaces with the native title as the single window identity."""
    import warnings
    from gi.repository import Gdk

    for name in ("settings-window", "management-window", "multirun-window"):
        dialog.get_style_context().add_class(name)
    dialog.set_type_hint(Gdk.WindowTypeHint.NORMAL)
    set_accessible_name(dialog, _("Run Command on Hosts — execution configuration and results"))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        footer = dialog.get_action_area()
    footer.get_style_context().add_class("settings-footer")

    def density(_widget: Gtk.Widget) -> None:
        body = dialog.get_content_area()
        body.set_spacing(Space.S)
        for side in ("start", "end", "top", "bottom"):
            getattr(body, "set_margin_" + side)(Space.S)
        # The content already supplies the outer bottom inset around this footer.
        footer.set_margin_bottom(0)
        footer.set_margin_start(0)
        footer.set_margin_end(0)

    dialog.connect("style-updated", density)
    density(dialog)


def fit_command_window(dialog: MultiRunDialog) -> None:
    """Clamp the native window, retaining its independently scrolling panes."""
    from .base import MAX_SCREEN_FRACTION

    limit = int(dialog._work_area_height() * MAX_SCREEN_FRACTION)
    if limit <= 0:
        return
    width, height = dialog.get_default_size()
    dialog.set_default_size(width, min(height, limit) if height > 0 else limit)
    if dialog.get_mapped() and dialog.get_allocated_height() > limit:
        dialog.resize(dialog.get_allocated_width(), limit)


def build_results_toolbar(view: ResultsView, filters: Sequence[tuple[str, str]]) -> ActionBar:
    chips = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
    chips.get_style_context().add_class("linked")
    view.filter_buttons = {}
    group = None
    for name, label in filters:
        button = Gtk.RadioButton.new_with_label_from_widget(group, label)
        button.set_mode(False)
        button.connect("toggled", lambda b, n=name: b.get_active() and view.set_filter(n))
        chips.pack_start(button, False, False, 0)
        view.filter_buttons[name] = button
        group = group or button
    view.group_toggle = Gtk.ToggleButton.new_with_mnemonic(_("_Group by Output"))
    view.group_toggle.connect("toggled", lambda *_a: view.set_grouped(view.group_toggle.get_active()))
    view.diff_button = Gtk.Button.new_with_mnemonic(_("Show _Differences"))
    view.diff_button.set_tooltip_text(_("The selected host's output against the output most hosts have"))
    view.diff_button.connect("clicked", lambda *_a: view.differences())
    return scroll_actions(ActionBar(chips, view.group_toggle, view.diff_button))


def build_target_filters(dialog: TargetChooserDialog) -> SettingsSection:
    filters = SettingsSection(_("Find hosts"))
    dialog.search = Gtk.SearchEntry()
    dialog.search.set_activates_default(False)
    dialog.search.set_placeholder_text(_("Search hosts"))
    set_accessible_name(dialog.search, _("Search hosts"))
    dialog.search.connect("search-changed", lambda *_a: dialog.refilter())
    dialog.search.set_width_chars(10)
    filters.add_widget(dialog.search)
    dialog.tag = Gtk.Entry()
    dialog.tag.set_activates_default(False)
    dialog.tag.set_placeholder_text(_("Tag"))
    dialog.tag.set_width_chars(8)
    set_accessible_name(dialog.tag, _("Only hosts with this tag"))
    dialog.tag.connect("changed", lambda *_a: dialog.refilter())
    dialog.ssh_only = Gtk.CheckButton.new_with_mnemonic(_("_SSH hosts only"))
    dialog.ssh_only.set_active(True)
    dialog.ssh_only.connect("toggled", lambda *_a: dialog.refilter())
    filters.add_widget(ActionBar(dialog.tag, dialog.ssh_only))
    return filters


def confirmation_review(dialog: RunConfirmDialog, command: str) -> SettingsSection:
    review = SettingsSection(_("Command review"))
    review.add_widget(dialog.title_label)
    first = command.strip().splitlines()[0] if command.strip() else ""
    preview = Gtk.Label(label=first[:120] + ("…" if len(first) > 120 or "\n" in command.strip() else ""))
    preview.set_xalign(0.0)
    preview.set_line_wrap(True)
    preview.set_max_width_chars(64)
    preview.set_selectable(True)
    preview.get_style_context().add_class("mono")
    review.add_widget(preview)
    if dialog.matches:
        review.add_widget(dialog.matched_label)
        review.add_widget(dialog.understand)
    review.add_widget(dialog.advisory_label)
    return review


def build_output_identity(view: ResultsView, output: Gtk.Box) -> None:
    """Compatibility entry point for the output-owned metadata composition."""
    from .multirun_output import build_output_identity as compose_identity

    compose_identity(view, output)


def ask_command_name(parent: Gtk.Window) -> Optional[str]:
    from .prompt import PromptDialog

    dialog = PromptDialog(parent, _("Save Command"), field_label=_("Name for this command:"),
                          accept_label=_("_Save"))
    configure_dialog(dialog, _("Save Command"), _("Give this command a name for the Saved Commands menu."),
                     Icons.TERMINAL)
    row = dialog._row
    old_grid = row.control.get_parent()
    for widget in (row.label, row.control, row.help, row.error):
        container = widget.get_parent()
        if container is not None:
            container.remove(widget)
    old_grid.destroy()
    section = SettingsSection(_("Command name"))
    section.add_row(row)
    dialog.add_body(section)
    return dialog.ask()


def populate_targets(dialog: TargetChooserDialog, tree: dict[str, dict[str, object]],
                     key: Callable, group_kind: str, host_kind: str) -> None:
    for parent_name in sorted(tree, key=str.casefold):
        parent = dialog.store.append(None, [False, parent_name, group_kind, f"g:{parent_name}",
                                            parent_name.lower(), "", "", False, parent_name])
        holders = {"": parent}
        for path, parent_path, label in folder_paths(tree[parent_name]):
            full_path = f"{parent_name}/{path}"
            holders[path] = dialog.store.append(holders[parent_path], [
                False, label, group_kind, f"g:{full_path}", full_path.lower(), "", "", False, full_path])
        for child_name in sorted(tree[parent_name], key=str.casefold):
            group = tree[parent_name][child_name]
            holder = holders[child_name]
            for host in sorted(getattr(group, "hosts", []), key=lambda h: h.alias.casefold()):
                host_key = key(host)
                hostname = host.option("hostname") or ""
                protocol = getattr(host, "protocol", "ssh") or "ssh"
                tags = (host.option("tags") or "").lower()
                detail = hostname if protocol == "ssh" else f"{hostname} · {protocol}"
                dialog._hosts[host_key] = dialog.store.append(holder, [
                    host_key in dialog.selected, host.alias, host_kind, host_key,
                    f"{host.alias} {hostname} {parent_name}/{child_name}".lower(),
                    protocol, f",{tags.replace(' ', '')},", False, detail])


def reveal_selected_targets(dialog: TargetChooserDialog) -> None:
    """Reveal only the ancestors of explicit, currently visible selections."""
    for key in dialog.selected:
        tree_iter = dialog._hosts.get(key)
        if tree_iter is not None:
            path = dialog.filtered.convert_child_path_to_path(dialog.store.get_path(tree_iter))
            if path is not None:
                dialog.view.expand_to_path(path)


def build_command_tools(dialog: MultiRunDialog, variables: Sequence[str], shells: Sequence[str]) -> ActionBar:
    """Keep all command actions ahead of the editor in a wrapping native toolbar."""
    tools = ActionBar()
    variable_button = Gtk.MenuButton(label=_("Insert Variable"))
    menu = Gtk.Menu()
    for name in variables:
        item = Gtk.MenuItem(label=name)
        item.connect("activate", lambda _i, text=name: dialog.command.get_buffer().insert_at_cursor(text))
        menu.append(item)
    menu.show_all()
    variable_button.set_popup(menu)
    tools.append(variable_button)
    shell_field = Gtk.Box(spacing=Space.XS)
    shell_field.pack_start(Gtk.Label(label=_("Shell")), False, False, 0)
    dialog.shell = Gtk.ComboBoxText.new_with_entry()
    for shell in shells:
        dialog.shell.append_text(shell)
    dialog.shell.set_active(0)
    dialog.shell.get_child().set_width_chars(10)  # short names; the default 150 px minimum widened the dialog
    set_accessible_name(dialog.shell, _("Shell that runs the script"))
    shell_field.pack_start(dialog.shell, False, False, 0)
    tools.append(shell_field)
    dialog.history = Gtk.ComboBoxText()
    set_accessible_name(dialog.history, _("Recent commands"))
    for cell in dialog.history.get_cells():  # a long command made the dialog as wide as its text
        cell.set_property("ellipsize", Pango.EllipsizeMode.END)
        cell.set_property("width-chars", 1)
        cell.set_property("max-width-chars", 18)
    dialog.history.set_tooltip_text(_("History — load a recent command without running it"))
    dialog.history.connect("changed", dialog._on_history_chosen)
    tools.append(dialog.history)
    dialog.saved_button = Gtk.MenuButton(label=_("Saved Commands"))
    dialog.saved_button.connect("toggled", lambda button: button.get_active() and dialog._fill_saved_menu())
    dialog.saved_menu = Gtk.Menu()
    dialog.saved_button.set_popup(dialog.saved_menu)
    tools.append(dialog.saved_button)
    return tools
