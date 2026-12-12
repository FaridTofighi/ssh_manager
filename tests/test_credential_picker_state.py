"""Metadata, identity and GTK contract checks without GTK initialization/widgets."""
import ast
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from ophion import protocols
from ophion.gtkui.credential_selection import CredentialSelection
from ophion.gtkui.quick_connect import CredentialChoice, form_request
from ophion.secure_store import SecureStoreError
from tests.test_management_gtk_contract import methods

ROOT = Path(__file__).resolve().parents[1]
PICKER = ROOT / "ophion/gtkui/widgets/credential_picker.py"
DIALOG = ROOT / "ophion/gtkui/dialogs/quick_connect.py"
LAYOUT = ROOT / "ophion/gtkui/dialogs/quick_connect_layout.py"
CHOICES = (CredentialChoice("first", "Straße <b>literal</b>", "user-نام"),
           CredentialChoice("second", "Same name", "other"), CredentialChoice("third", "Same name", "other"))


def function(path, name, **namespace):
    node = next(node for node in ast.walk(ast.parse(path.read_text()))
                if isinstance(node, ast.FunctionDef) and node.name == name)
    module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
                             node], type_ignores=[])
    ast.fix_missing_locations(module)
    exec(compile(module, str(path), "exec"), namespace)
    return namespace[name]


@pytest.fixture
def state():
    result = CredentialSelection()
    result.replace(CHOICES)
    return result


def test_population_and_filtering_never_choose_a_credential(state):
    for query in ("", "same name", "Straße <b>literal</b>", "first", "absent"):
        state.query = query
        state.visible()
        assert state.selected is None


@pytest.mark.parametrize("query,ids", [(" STRASSE ", ["first"]), ("نام", ["first"]),
                                       ("OTHER", ["second", "third"]), ("first", []), ("absent", [])])
def test_search_is_nonsecret_metadata_only_unicode_casefold(state, query, ids):
    state.query = query
    assert [row.id for row in state.visible()] == ids


def test_hidden_selected_id_is_preserved_and_duplicate_names_are_distinct(state):
    assert state.select("third")
    state.query = "strasse"
    assert state.selected == CHOICES[2]
    assert state.visible() == (CHOICES[0],)
    assert not state.select("Same name")
    assert state.selected.id == "third"


def test_clear_preserves_registry_projection_query_and_does_not_substitute(state):
    state.query = "same"
    state.select("second")
    state.clear()
    assert state.selected is None
    assert state.selected_id == ""
    assert state.choices == CHOICES
    assert len(state.visible()) == 2
    assert state.query == "same"


def test_metadata_refresh_updates_selected_card_by_id(state):
    state.select("first")
    renamed = replace(CHOICES[0], name="Renamed", username="updated")
    assert not state.replace((CHOICES[2], renamed))
    assert state.selected is renamed


def test_removed_selection_never_resolves_duplicate_name_replacement(state):
    state.select("second")
    assert state.replace((CHOICES[2],))
    assert state.selected is None
    assert not state.replace(CHOICES)
    assert state.selected is None


def test_incompatible_then_compatible_requires_explicit_reselection(state):
    state.select("first")
    assert state.set_eligible(False)
    assert not state.select("second")
    assert state.visible() == ()
    assert state.selected is None
    state.set_eligible(True)
    assert state.visible() == CHOICES and state.selected is None


@pytest.mark.parametrize("rows", [(CredentialChoice("", "Invalid", "user"),), (CHOICES[0], CHOICES[0])])
def test_ambiguous_identity_rejected_without_replacing_prior_selection(state, rows):
    state.select("first")
    with pytest.raises(ValueError):
        state.replace(rows)
    assert state.selected == CHOICES[0]


def test_large_projection_does_not_lose_deep_match_or_identity(state):
    rows = tuple(CredentialChoice(str(i), "Account " + str(i), "user") for i in range(5000))
    state.replace(rows)
    state.select("4999")
    state.query = "account 4999"
    assert state.visible() == (rows[-1],) and state.selected is rows[-1]


def test_clear_adapter_invalidates_submission_then_restores_search_focus(state):
    state.select("first")
    owner = SimpleNamespace(state=state, notice=Mock(), _render=Mock(), entry=Mock())
    function(PICKER, "clear")(owner)
    selected = function(PICKER, "selected")(owner)
    submission = form_request(target="example.invalid", auth_source="saved",
                              credential_id=selected[0] if selected else "")
    assert submission.credential_id == ""
    owner._render.assert_called_once_with()
    owner.entry.grab_focus.assert_called_once_with()
    assert state.choices == CHOICES


def test_activation_uses_filtered_stable_id_not_path_or_name():
    owner = SimpleNamespace(filter={"visible-path": ("third", "Same name", "other")}, select_value=Mock())
    function(PICKER, "_activate")(owner, None, "visible-path", None)
    owner.select_value.assert_called_once_with("third")


def test_selected_render_uses_plain_metadata_and_same_effective_id(state):
    state.select("first")
    owner = SimpleNamespace(state=state, catalog=Mock(), card=Mock(), notice=Mock(), name=Mock(),
                            username=Mock(), on_changed=Mock())
    owner.notice.get_text.return_value = ""
    accessible = Mock()
    function(PICKER, "_render", _=lambda s: s, set_accessible_name=accessible)(owner)
    owner.name.set_text.assert_called_once_with(CHOICES[0].name)
    owner.username.set_text.assert_called_once_with(CHOICES[0].username)
    owner.name.set_markup.assert_not_called()
    owner.catalog.set_visible.assert_called_once_with(False)
    owner.card.set_visible.assert_called_once_with(True)
    assert function(PICKER, "selected")(owner) == ("first", False)


@pytest.mark.parametrize("source,selected,port,target,enabled", [
    ("saved", None, "", "example.invalid", False),
    ("saved", ("first", False), "", "example.invalid", True),
    ("manual", None, "", "example.invalid", True),
    ("saved", ("first", False), "65536", "example.invalid", False),
    ("saved", ("first", False), "2200", "", False),
])
def test_connect_eligibility_tracks_clear_and_required_form_values(source, selected, port, target, enabled):
    owner = SimpleNamespace(_closed=False, primary_button=Mock(),
                            auth_source=SimpleNamespace(get_active_id=lambda: source),
                            port=SimpleNamespace(get_text=lambda: port),
                            target=SimpleNamespace(get_text=lambda: target),
                            credential_list=SimpleNamespace(selected=lambda: selected))
    # Only the existing pure port validator is imported by this exact helper.
    fn = function(LAYOUT, "update_connect", __package__="ophion.gtkui.dialogs")
    fn(owner)
    owner.primary_button.set_sensitive.assert_called_once_with(enabled)


@pytest.mark.parametrize("source,protocol,target,eligible,keys", [
    ("saved", "ssh", "host.invalid", True, False),
    ("saved", "auto", "rdp://host.invalid", True, False),
    ("saved", "auto", "unknown://host.invalid", False, False),
    ("saved", "unknown", "host.invalid", False, False),
    ("manual", "auto", "alias", True, True),
    ("manual", "ftp", "host.invalid", True, False),
])
def test_auth_source_and_protocol_changes_keep_existing_registry_rules(source, protocol, target, eligible, keys):
    owner = SimpleNamespace(_closed=False, feedback=Mock(), password=Mock(), manual_section=Mock(),
                            saved_section=Mock(), key_section=Mock(), credential_list=Mock(),
                            auth_source=SimpleNamespace(get_active_id=lambda: source), refresh_credentials=Mock(),
                            protocol=SimpleNamespace(get_active_id=lambda: protocol),
                            target=SimpleNamespace(get_text=lambda: target))
    function(DIALOG, "_configuration_changed", protocols=protocols, update_connect=Mock())(owner)
    owner.credential_list.set_eligible.assert_called_once_with(eligible)
    owner.key_section.set_visible.assert_called_once_with(keys)
    if source == "saved":
        owner.password.set_text.assert_called_once_with("")
        owner.refresh_credentials.assert_called_once_with()
    else:
        owner.password.set_text.assert_not_called()


@pytest.mark.parametrize("closed,refreshing,managing", [(True, False, False), (False, True, False), (False, False, True)])
def test_refresh_guard_prevents_callbacks_into_closed_or_reentrant_dialog(closed, refreshing, managing):
    owner = SimpleNamespace(_closed=closed, _refreshing=refreshing, _managing=managing, _credentials=Mock())
    function(DIALOG, "refresh_credentials", SecureStoreError=SecureStoreError)(owner)
    owner._credentials.assert_not_called()


def test_unavailable_registry_clears_effective_id_and_reports_recovery(state):
    state.select("first")
    picker = SimpleNamespace(set_choices=state.replace)
    owner = SimpleNamespace(_closed=False, _refreshing=False, _managing=False, _choices=CHOICES,
                            _credentials=Mock(side_effect=SecureStoreError("synthetic unavailable")),
                            credential_list=picker, set_error=Mock())
    function(DIALOG, "refresh_credentials", SecureStoreError=SecureStoreError, _=lambda s: s)(owner)
    assert state.selected is None and owner._choices == () and not owner._refreshing
    assert "Manage credentials" in owner.set_error.call_args[0][0]


def test_registry_callback_that_closes_owner_cannot_update_picker():
    owner = SimpleNamespace(_closed=False, _refreshing=False, _managing=False, credential_list=Mock())
    def close():
        owner._closed = True
        return CHOICES
    owner._credentials = close
    function(DIALOG, "refresh_credentials", SecureStoreError=SecureStoreError)(owner)
    owner.credential_list.set_choices.assert_not_called()
    assert not owner._refreshing


def test_layout_destroy_removes_pending_initial_scroll():
    glib = Mock()
    owner = SimpleNamespace(initial_scroll=91)
    function(LAYOUT, "_destroyed", GLib=glib)(owner)
    glib.source_remove.assert_called_once_with(91)
    assert owner.initial_scroll == 0


def test_delayed_scroll_after_close_does_not_touch_widgets():
    owner = SimpleNamespace(initial_scroll=91, dialog=SimpleNamespace(_closed=True), scroller=Mock())
    assert function(LAYOUT, "_top")(owner) is False
    owner.scroller.get_vadjustment.assert_not_called()


@pytest.mark.parametrize("receiver,gtk_type", [
    ("view", "TreeView"), ("area", "CellAreaBox"), ("column", "TreeViewColumn"),
    ("cell", "CellRendererText"), ("card", "EventBox"), ("label", "Label"),
])
def test_native_picker_calls_exist_in_installed_gtk3_typelib(receiver, gtk_type):
    tree = ast.parse(PICKER.read_text())
    calls = {node.func.attr for node in ast.walk(tree) if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name)
             and node.func.value.id == receiver}
    calls -= {"connect", "set_property"}  # PyGObject overrides
    assert calls
    assert not calls - methods(gtk_type)


def test_two_separate_text_cells_and_no_markup_or_secret_registry_access():
    source = ast.parse(PICKER.read_text())
    calls = {node.func.attr for node in ast.walk(source)
             if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)}
    assert not calls & {"set_markup", "get_password", "delete", "resolve_password"}
    columns = function(PICKER, "build_columns")
    # No widget construction: verify the exact column source uses separate model fields.
    node = next(n for n in source.body if isinstance(n, ast.FunctionDef) and n.name == columns.__name__)
    loops = [n for n in ast.walk(node) if isinstance(n, ast.For)]
    assert ast.literal_eval(loops[0].iter) == (1, 2)


def test_picker_styles_are_scoped_and_clear_remains_visible_without_hover():
    from ophion.gtkui.theme.settings import stylesheet
    from ophion.gtkui.theme.density import COMPACT, COMFORTABLE
    for tokens in (COMPACT, COMFORTABLE):
        css = stylesheet(tokens)
        assert ".credential-picker .credential-clear { opacity: 0.7; }" in css
        assert ".credential-picker .credential-clear:focus { opacity: 1; }" in css
        assert "PICKERpx" not in css


def test_native_filter_uses_same_metadata_projection_without_touching_effective_selection(state):
    state.select("third")
    state.query = "STRASSE"
    owner = SimpleNamespace(state=state)
    visible = function(PICKER, "_visible")
    assert visible(owner, {0: ("first", CHOICES[0].name, CHOICES[0].username)}, 0, None)
    assert not visible(owner, {0: ("third", "Same name", "other")}, 0, None)
    assert state.selected_id == "third"


def test_manage_refreshes_metadata_after_modal_and_cannot_submit_by_itself():
    owner = SimpleNamespace(_closed=False, _managing=False, _manage_credentials=Mock(), refresh_credentials=Mock())
    function(DIALOG, "_manage")(owner)
    owner._manage_credentials.assert_called_once_with()
    owner.refresh_credentials.assert_called_once_with()
    assert not owner._managing


def test_fit_preserves_work_area_limit_without_another_scroll_wrapper():
    dialog = SimpleNamespace(_work_area_height=lambda: 640, get_default_size=lambda: (760, 680),
                             set_default_size=Mock())
    function(LAYOUT, "fit", MAX_SCREEN_FRACTION=0.85)(SimpleNamespace(dialog=dialog))
    dialog.set_default_size.assert_called_once_with(760, 544)


def test_no_effective_id_blocks_authoritative_validator_until_explicit_reselection():
    owner = SimpleNamespace(_closed=False, auth_source=SimpleNamespace(get_active_id=lambda: "saved"),
                            refresh_credentials=Mock(), target_row=SimpleNamespace(validate=lambda: True),
                            port=SimpleNamespace(get_text=lambda: ""), credential_list=SimpleNamespace(
                                selected=lambda: None, entry=Mock()), target=SimpleNamespace(get_text=lambda: "host.invalid"),
                            protocol=SimpleNamespace(get_active_id=lambda: "auto"),
                            username=SimpleNamespace(get_text=lambda: "manual-name"),
                            password=SimpleNamespace(get_text=lambda: "synthetic-only"),
                            key_section=SimpleNamespace(get_visible=lambda: False), set_error=Mock(), _validate=Mock())
    assert function(DIALOG, "request", form_request=form_request, _=lambda s: s)(owner) is None
    owner._validate.assert_not_called()
    owner.credential_list.entry.grab_focus.assert_called_once_with()


@pytest.mark.parametrize("attribute,gtk_type", [
    ("entry", "SearchEntry"), ("view", "TreeView"), ("scroller", "ScrolledWindow"),
    ("filter", "TreeModelFilter"), ("store", "ListStore"),
])
def test_picker_member_calls_are_supported_gtk3(attribute, gtk_type):
    tree = ast.parse(PICKER.read_text())
    calls = {node.func.attr for node in ast.walk(tree) if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Attribute)
             and isinstance(node.func.value.value, ast.Name) and node.func.value.value.id == "self"
             and node.func.value.attr == attribute}
    calls -= {"connect", "set_property", "insert_with_valuesv"}  # PyGObject ListStore override
    assert calls
    assert not calls - methods(gtk_type)


def test_column_factory_preserves_vertical_area_without_constructor_keyword_binding():
    """Exercise the installed Python override with plain ports, not GTK objects.

    Typelib method-existence checks alone miss constructor keyword rewriting.
    This deliberately uses the actual TreeViewColumn override's __init__ body.
    """
    import importlib.util

    override_path = Path(importlib.util.find_spec("gi.overrides").origin).with_name("Gtk.py")
    override_tree = ast.parse(override_path.read_text())
    column_class = next(node for node in override_tree.body if isinstance(node, ast.ClassDef)
                        and node.name == "TreeViewColumn")
    init = next(node for node in column_class.body if isinstance(node, ast.FunctionDef) and node.name == "__init__")
    native_init = Mock(return_value=None)
    namespace = {"Gtk": SimpleNamespace(TreeViewColumn=SimpleNamespace(__init__=native_init))}
    exec(compile(ast.Module(body=[init], type_ignores=[]), str(override_path), "exec"), namespace)

    class Column:
        __init__ = namespace["__init__"]

        def pack_start(self, renderer, expand):
            assert renderer is not None

        def add_attribute(self, renderer, name, index):
            if renderer is None:
                raise TypeError("Argument 1 does not allow None as a value")
            bindings.append((renderer, name, index))

        @classmethod
        def new_with_area(cls, area):
            result = cls()
            result.area = area
            return result

        set_cell_data_func = Mock()
        set_expand = Mock()
        set_sizing = Mock()

    assert "new_with_area" in methods("TreeViewColumn")
    bindings = []
    area = Mock()
    primary, secondary = Mock(), Mock()
    gtk = SimpleNamespace(TreeViewColumn=Column, CellRendererPixbuf=Mock(), CellAreaBox=lambda: area,
                          CellRendererText=Mock(side_effect=[primary, secondary]),
                          Orientation=SimpleNamespace(VERTICAL="vertical"),
                          TreeViewColumnSizing=SimpleNamespace(FIXED="fixed"))
    pango = SimpleNamespace(EllipsizeMode=SimpleNamespace(END="end"),
                            Weight=SimpleNamespace(SEMIBOLD=600, NORMAL=400))
    view = Mock()
    assert function(PICKER, "build_columns", Gtk=gtk, Pango=pango)(view) == (primary, secondary)
    column = view.append_column.call_args_list[1].args[0]
    assert column.area is area
    area.set_orientation.assert_called_once_with("vertical")
    assert bindings == [(primary, "text", 1), (secondary, "text", 2)]
