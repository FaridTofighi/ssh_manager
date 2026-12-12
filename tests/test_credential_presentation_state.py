"""Nonvisual credentials layout/state contracts with synthetic metadata and plain ports."""

import ast
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from ophion.credentials import Credential, CredentialStore
from ophion.credentials_export import export_credentials, import_credentials, read_credentials_export
from ophion.gtkui.management_metadata import credential_rows, provider_fields
from ophion.secure_store import InMemoryKeyring, SecureStore
from tests.test_management_gtk_contract import methods

ROOT = Path(__file__).resolve().parents[1]
PRESENTER = ROOT / "ophion/gtkui/dialogs/credential_presentation.py"
LIST_MANAGER = ROOT / "ophion/gtkui/dialogs/list_manager.py"


def function(path, name, **namespace):
    node = next(n for n in ast.walk(ast.parse(path.read_text()))
                if isinstance(n, ast.FunctionDef) and n.name == name)
    module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
                             node], type_ignores=[])
    ast.fix_missing_locations(module)
    exec(compile(module, str(path), "exec"), namespace)
    return namespace[name]


@pytest.mark.parametrize("selected,available,modifiable", [(None, False, True), ("id", False, True),
                                                           ("id", True, False), ("id", True, True)])
def test_selection_resolves_id_and_gates_actions_without_secrets(selected, available, modifiable):
    credential = Credential("id", "<b>literal</b> " * 50, "unicode-نام")
    store = Mock(spec=["get"])
    store.get.return_value = credential if available else None
    dialog = SimpleNamespace(selected_id=lambda: selected, _store=store, can_modify=lambda: modifiable,
                             edit_button=Mock(), delete_button=Mock())
    owner = SimpleNamespace(dialog=dialog, selection=Mock())
    function(PRESENTER, "sync_selection", _=lambda s: s)(owner)
    for button in (dialog.edit_button, dialog.delete_button):
        button.set_sensitive.assert_called_once_with(bool(selected and available and modifiable))
    if selected:
        store.get.assert_called_once_with("id")
    else:
        store.get.assert_not_called()
    if available:
        owner.selection.set_text.assert_called_once_with(credential.name)
        owner.selection.set_tooltip_text.assert_called_once_with(
            f"Name: {credential.name}\nUsername: {credential.username}")
    else:
        owner.selection.set_text.assert_called_once_with("No credential selected")
    owner.selection.set_markup.assert_not_called()


@pytest.mark.parametrize("query,ids", [("", ["one", "two"]), ("STRASSE", ["one"]),
                                       ("OTHER", ["two"]), ("absent", [])])
def test_search_and_provider_refresh_read_only_nonsecret_metadata(query, ids):
    class NoSecretBackend(InMemoryKeyring):
        def get_password(self, *_):
            raise AssertionError("List presentation must not read passwords")

    credentials = [Credential("one", "Straße", "first"), Credential("two", "Second", "other")]
    store = SimpleNamespace(list=lambda: credentials, _secure_store=SecureStore(NoSecretBackend()))
    dialog = SimpleNamespace(_store=store, export_button=Mock())
    owner = SimpleNamespace(dialog=dialog, search=SimpleNamespace(get_text=lambda: query),
                            count=Mock(), provider=Mock())
    rows = function(PRESENTER, "rows", credential_rows=credential_rows, provider_fields=provider_fields,
                    ngettext=lambda one, many, n: one if n == 1 else many)(owner)
    assert [row[0] for row in rows] == ids
    owner.count.set_text.assert_called_once_with(f"{len(ids)} of 2 credentials")
    # A search with no matches does not disable exporting the authoritative store.
    dialog.export_button.set_sensitive.assert_called_once_with(True)
    owner.provider.set_text.assert_called_once_with("In-memory password store · Availability checked when used")


@pytest.mark.parametrize("name", ["_edit_selected", "_delete_selected"])
@pytest.mark.parametrize("modifiable", [False, True])
def test_contextual_actions_keep_authoritative_identity_dispatch(name, modifiable):
    dialog = SimpleNamespace(selected_id=lambda: "stable-id-not-display-name", can_modify=lambda: modifiable,
                             on_edit=Mock(), on_delete=Mock())
    function(LIST_MANAGER, name)(dialog)
    handler = dialog.on_edit if name == "_edit_selected" else dialog.on_delete
    if modifiable:
        handler.assert_called_once_with("stable-id-not-display-name")
    else:
        handler.assert_not_called()


@pytest.mark.parametrize("query,count,no_results", [("missing", 0, True), ("", 0, False), ("name", 1, False)])
def test_no_results_does_not_select_a_replacement(query, count, no_results):
    dialog = SimpleNamespace(store=[None] * count, list_stack=Mock())
    owner = SimpleNamespace(dialog=dialog, search=SimpleNamespace(get_text=lambda: query), sync_selection=Mock())
    function(PRESENTER, "refreshed")(owner)
    if no_results:
        dialog.list_stack.set_visible_child_name.assert_called_once_with("no-results")
    else:
        dialog.list_stack.set_visible_child_name.assert_not_called()
    owner.sync_selection.assert_called_once_with()


def test_encrypted_export_import_remain_authoritative_and_shared_only(tmp_path):
    source = CredentialStore(SecureStore(InMemoryKeyring()), tmp_path / "source.json")
    shared = source.add("synthetic shared", "example-user", "synthetic-test-password")
    source.create_private("synthetic-host", "private-user", "synthetic-private-password")
    path = tmp_path / "synthetic.sshcred"
    assert export_credentials(source, "synthetic-test-passphrase", path) == 1
    assert b"synthetic-test-password" not in path.read_bytes()
    assert b"synthetic-private-password" not in path.read_bytes()
    items = read_credentials_export(path, "synthetic-test-passphrase")
    target = CredentialStore(SecureStore(InMemoryKeyring()), tmp_path / "target.json")
    imported = import_credentials(target, items)
    assert imported.created == [shared.name]
    assert [(c.name, c.username) for c in target.list()] == [(shared.name, shared.username)]
    assert source.get(shared.id) is shared


def test_full_width_source_composition_retains_existing_action_objects():
    tree = ast.parse(PRESENTER.read_text())
    calls = [ast.unparse(n) for n in ast.walk(tree) if isinstance(n, ast.Call)]
    assert not any(c.startswith(("Gtk.Paned(", "DetailsInspector(", "SettingsSection(")) for c in calls)
    assert "ActionBar(dialog.add_button_widget, dialog.import_button, dialog.export_button)" in calls
    assert "management.append(dialog.toolbar)" in calls  # late SSH Keys insertion remains visible in this group
    assert "ActionBar(dialog.edit_button, dialog.delete_button)" in calls
    assert "dialog.list_stack.set_vexpand(True)" in calls
    assert "self.search.set_hexpand(True)" in calls
    assert "body.reorder_child(self.search, 3)" in calls
    assert "body.reorder_child(dialog.list_stack, 4)" in calls
    assert not any(c.startswith("body.remove(dialog.list_stack") for c in calls)


@pytest.mark.parametrize("receiver,gtk_type", [("self.selection", "Label"), ("self.provider", "Label"),
                                               ("self.search", "SearchEntry"), ("dialog.list_stack", "Stack"),
                                               ("selection_actions", "Box")])
def test_presenter_uses_actual_gtk3_api_metadata(receiver, gtk_type):
    calls = {n.func.attr for n in ast.walk(ast.parse(PRESENTER.read_text()))
             if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
             and ast.unparse(n.func.value) == receiver}
    calls.discard("connect")  # PyGObject override, not a C typelib method.
    assert calls and not (calls - methods(gtk_type))


def test_compact_shell_is_opt_in_idempotent_and_keeps_existing_body():
    import warnings

    body, footer, context, description = Mock(), Mock(), Mock(), Mock()
    dialog = SimpleNamespace(get_content_area=lambda: body, get_action_area=lambda: footer,
                             get_style_context=lambda: context, connect=Mock())
    make_label = Mock(return_value=description)
    configure = function(ROOT / "ophion/gtkui/widgets/management.py", "configure_compact_dialog",
                         warnings=warnings, wrapped_label=make_label, Space=SimpleNamespace(S=8))
    assert configure(dialog, "Manage reusable authentication credentials.") is description
    assert configure(dialog, "Manage reusable authentication credentials.") is description
    make_label.assert_called_once()
    body.pack_start.assert_called_once_with(description, False, False, 0)
    dialog.connect.assert_called_once()
    body.remove.assert_not_called()
    body.destroy.assert_not_called()
    assert context.add_class.call_args_list[-1].args == ("compact-management-window",)
    callback = dialog.connect.call_args.args[1]
    callback(dialog)
    body.pack_start.assert_called_once()  # density does not rebuild the header or content
