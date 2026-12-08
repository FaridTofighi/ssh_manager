"""Host-editor contracts without widgets, GTK initialization or GUI execution."""

import copy
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

from ophion.config import ConfigManager, HostEntry
from ophion.credentials import CredentialStore, PasswordChoice
from ophion.gtkui.dialogs.host_draft import build_draft, validate_notes
from ophion.inventory.manager import StoreConfigManager
from ophion.inventory.store import InventoryStore
from ophion.rdp.settings import RdpSettings
from ophion.secure_store import InMemoryKeyring, SecureStore, SecureStoreError
from ophion.transfer.settings import TransferSettings


def draft(original, **changes):
    values = dict(alias="renamed", options=dict(original.options), metadata={},
                  parent=original.parent_group, child=original.child_group,
                  protocol=original.protocol)
    values.update(changes)
    return build_draft(original, **values)


def test_unknown_metadata_survives_owned_field_clear_without_aliasing():
    original = HostEntry("before", metadata={
        "notes": "old", "environment": "Production", "owner": "team",
        "future": {"nested": [False, None, "", 0]}, "empty": "", "false": False,
        "null": None, "zero": 0,
    })
    baseline = copy.deepcopy(original)
    updated = draft(original, metadata={"notes": "  first\nsecond\n  "})
    assert updated.metadata == {
        "notes": "  first\nsecond\n  ", "future": {"nested": [False, None, "", 0]},
        "empty": "", "false": False, "null": None, "zero": 0,
    }
    updated.metadata["future"]["nested"].append("edited")
    assert original == baseline


@pytest.mark.parametrize("value", [None, "", "  ", " prod ", "Unknown — محیط"])
def test_explicit_raw_environment_values_are_not_normalized(value):
    original = HostEntry("host", metadata={"environment": "before"})
    updated = draft(original, metadata={"environment": value})
    assert "environment" in updated.metadata
    assert updated.metadata["environment"] == value


def test_protocol_switch_removes_owned_settings_but_preserves_other_metadata():
    original = HostEntry("host", protocol="rdp", metadata={
        "rdp": {"security": "nla"}, "transfer": {"tls_verify": "system"},
        "forwards": [{"id": "t1"}], "default_session_profile_id": "p1",
        "permissions": {"can_edit": False}, "extension": {"enabled": False},
    })
    updated = draft(original, protocol="ssh")
    assert updated.protocol == "ssh"
    assert updated.metadata == {"extension": {"enabled": False}}
    assert "rdp" in original.metadata


@pytest.mark.parametrize("permissions", [{}, {"permissions": {"can_connect": False}}])
def test_unknown_permission_fields_survive_known_permission_reset(permissions):
    original = HostEntry("host", metadata={"permissions": {
        "can_view": False, "can_edit": False, "can_connect": False,
        "future": {"roles": ["observer"]}, "unset": None,
    }})
    proposed = draft(original, metadata=permissions)
    assert proposed.metadata["permissions"] == {
        "future": {"roles": ["observer"]}, "unset": None,
        **permissions.get("permissions", {}),
    }
    proposed.metadata["permissions"]["future"]["roles"].append("new")
    assert original.metadata["permissions"]["future"] == {"roles": ["observer"]}


def test_edit_keeps_identity_copy_clears_it_and_detaches_draft_values():
    original = HostEntry("host", {"proxycommand": "ssh jump -W %h:%p"},
                         id="original-uuid", source_file=Path("group.conf"))
    metadata = {"permissions": {"can_edit": False}}
    edited = draft(original, metadata=metadata)
    copied = draft(original, metadata=metadata, for_copy=True)
    assert (edited.id, edited.source_file) == (original.id, original.source_file)
    assert (copied.id, copied.source_file) == ("", Path(""))
    edited.options["proxycommand"] = "changed"
    edited.metadata["permissions"]["can_edit"] = True
    assert copied.options == original.options
    assert copied.metadata == metadata


def test_new_draft_and_explicit_metadata_source_need_no_store_identity():
    new = build_draft(None, alias="new", options={}, metadata={}, parent="p", child="c", protocol="ssh")
    assert new.id == ""
    # Constructor-level metadata overrides can use an unsaved source entry.
    source = HostEntry("", metadata={"extension": {"enabled": False}})
    assert draft(source).metadata == source.metadata


@pytest.mark.parametrize("text", ["first\nsecond", "first\rsecond", "first\r\nsecond"])
def test_notes_rejects_backend_line_breaks_before_save(text):
    assert validate_notes(text) == "Notes must not contain line breaks."


@pytest.mark.parametrize("text", ["", "  ", "  exact whitespace  ", "یادداشت — notes", "tab\tvalue"])
def test_notes_validation_preserves_supported_text(text):
    assert validate_notes(text) is None
    assert draft(HostEntry("host"), metadata={"notes": text}).metadata["notes"] == text


@pytest.fixture(params=["store", "folder"])
def inventory(request, tmp_path):
    if request.param == "store":
        store = InventoryStore(tmp_path / "inventory.db")
        manager = StoreConfigManager(store)
    else:
        store = None
        manager = ConfigManager(tmp_path)
    assert manager.create_parent_group("group")[0]
    assert manager.create_child_group("group", "hosts.conf")[0]
    yield manager
    if store is not None:
        store.close()


def test_draft_rename_and_copy_round_trip_in_both_backends(inventory):
    host = HostEntry("before", {"hostname": "example.invalid", "proxycommand": "ssh jump -W %h:%p"},
                     metadata={"environment": "Unlisted", "extension": "keep"})
    assert inventory.add_host("group", "hosts.conf", host)[0]
    original = inventory.tree["group"]["hosts.conf"].hosts[0]
    updated = draft(original, metadata={"environment": "Unlisted", "notes": "edited"})
    assert inventory.update_host("group", "hosts.conf", "before", updated)[0]
    cloned = draft(updated, alias="copy", metadata=dict(updated.metadata), for_copy=True)
    assert inventory.add_host("group", "hosts.conf", cloned)[0]
    inventory.refresh()
    saved = {entry.alias: entry for entry in inventory.tree["group"]["hosts.conf"].hosts}
    assert set(saved) == {"renamed", "copy"}
    assert saved["renamed"].metadata == saved["copy"].metadata == updated.metadata
    assert saved["renamed"].option("proxycommand") == "ssh jump -W %h:%p"
    if isinstance(inventory, StoreConfigManager):
        assert saved["renamed"].id == original.id
        assert saved["copy"].id != original.id


def test_store_draft_does_not_retarget_same_path_replacement(tmp_path):
    store = InventoryStore(tmp_path / "inventory.db")
    try:
        manager = StoreConfigManager(store)
        assert manager.create_parent_group("group")[0]
        original = HostEntry("same", metadata={"notes": "original"})
        assert manager.add_host("group", "", original)[0]
        proposed = draft(original, alias="same", metadata={"notes": "stale"})
        assert manager.delete_host("group", "", "same")[0]
        replacement = HostEntry("same", metadata={"notes": "replacement"})
        assert manager.add_host("group", "", replacement)[0]
        assert not manager.update_host("group", "", "same", proposed)[0]
        assert store.get_host(replacement.id).metadata == {"notes": "replacement"}
    finally:
        store.close()


def test_multiline_metadata_rejection_keeps_persisted_host_unchanged(inventory):
    original = HostEntry("before", metadata={"notes": "persisted"})
    assert inventory.add_host("group", "hosts.conf", original)[0]
    source = inventory.tree["group"]["hosts.conf"].hosts[0]
    proposed = draft(source, metadata={"notes": "first\nsecond"})
    ok, message = inventory.update_host("group", "hosts.conf", "before", proposed)
    assert not ok
    assert "line break" in message.lower()
    inventory.refresh()
    saved = inventory.tree["group"]["hosts.conf"].hosts[0]
    assert (saved.alias, saved.metadata) == ("before", {"notes": "persisted"})


def test_folder_failed_detached_draft_does_not_leak_into_later_write(tmp_path):
    manager = ConfigManager(tmp_path)
    assert manager.create_parent_group("group")[0]
    assert manager.create_child_group("group", "hosts.conf")[0]
    assert manager.add_host("group", "hosts.conf", HostEntry("first", metadata={"notes": "old"}))[0]
    original = manager.tree["group"]["hosts.conf"].hosts[0]
    proposed = draft(original, alias="first", metadata={"notes": "rejected"})
    with mock.patch("ophion.config.write_text_atomic", side_effect=OSError("synthetic write failure")):
        assert not manager.update_host("group", "hosts.conf", "first", proposed)[0]
    assert original.metadata == {"notes": "old"}
    assert manager.add_host("group", "hosts.conf", HostEntry("second"))[0]
    reloaded = ConfigManager(tmp_path)
    saved = {h.alias: h for h in reloaded.tree["group"]["hosts.conf"].hosts}
    assert saved["first"].metadata == {"notes": "old"}


@pytest.mark.parametrize("model,key", [(RdpSettings, "rdp"), (TransferSettings, "transfer")])
def test_protocol_unknown_fields_survive_draft_and_store(tmp_path, model, key):
    raw = model().to_json()
    raw["future"] = {"empty": "", "disabled": False, "null": None}
    parsed, warnings = model.from_json(raw)
    assert not warnings
    store = InventoryStore(tmp_path / "inventory.db")
    try:
        manager = StoreConfigManager(store)
        assert manager.create_parent_group("group")[0]
        original = HostEntry("host", metadata={key: raw}, protocol="rdp" if key == "rdp" else "ftps")
        assert manager.add_host("group", "", original)[0]
        edited = draft(original, metadata={key: parsed.to_json(), "notes": "  keep spacing  "})
        assert manager.update_host("group", "", "host", edited)[0]
        persisted = store.get_host(original.id)
        assert persisted.metadata[key] == raw
        assert persisted.metadata["notes"] == "  keep spacing  "
    finally:
        store.close()


def test_failed_credential_binding_preserves_private_secret_and_reload(tmp_path):
    secure = SecureStore(InMemoryKeyring())
    path = tmp_path / "credentials.json"
    credentials = CredentialStore(secure, path=path)
    shared = credentials.add("Shared", "user", "synthetic-shared")
    private = credentials.create_private("host-id", "user", "synthetic-private", based_on=shared.id)
    before = path.read_bytes()
    with mock.patch("ophion.credentials.write_json_atomic", side_effect=OSError("synthetic failure")):
        with pytest.raises(SecureStoreError):
            credentials.bind_host("host-id", shared.id)
    assert path.read_bytes() == before
    reloaded = CredentialStore(secure, path=path)
    assert reloaded.private_for_host("host-id").id == private.id
    assert reloaded.get_password(private.id) == "synthetic-private"
    assert reloaded.shared_for_copy("host-id") == shared.id
    assert "synthetic-private" not in before.decode()
    assert "synthetic-private" not in repr(PasswordChoice(True, "synthetic-private"))


@pytest.mark.parametrize("scenario,expected_page", [
    ("notes", "notes"), ("hidden-ssh", None),
    ("hostname", "general"), ("password", "credentials"),
])
def test_validation_orchestration_without_gtk_widgets(scenario, expected_page):
    from ophion.gtkui.dialogs.host_dialog import HostDialog
    from ophion.gtkui.dialogs import host_pages

    extras = mock.Mock(return_value=True)
    layout = SimpleNamespace(page_visible=lambda page: scenario != "hidden-ssh", set_error=mock.Mock())
    form = SimpleNamespace(
        layout=layout, _sections={"general": SimpleNamespace(validate=lambda: True)},
        _protocol="ftp", hostname_entry=SimpleNamespace(get_text=lambda: "" if scenario == "hostname" else "example.invalid"),
        _hostname_row=SimpleNamespace(set_error=mock.Mock()),
        _extras_row=SimpleNamespace(validate=extras),
        _notes_row=SimpleNamespace(validate=lambda: scenario != "notes"),
        _validate_password=lambda: scenario != "password",
        _validate_transfer=lambda: True, _validate_rdp=lambda: True,
    )
    with mock.patch.object(host_pages, "reveal_error") as reveal:
        assert HostDialog.validate(form) is (expected_page is None)
    if expected_page:
        reveal.assert_called_once_with(form, expected_page)
    else:
        reveal.assert_not_called()
    if scenario == "hidden-ssh":
        extras.assert_not_called()
    if scenario == "hostname":
        form._hostname_row.set_error.assert_called_once()
    layout.set_error.assert_called_once_with("")


@pytest.mark.parametrize("credential_success", [True, False])
def test_host_success_feedback_follows_credential_result(credential_success):
    from ophion.gtkui.controllers.host_actions import _finish_host_save

    events = []

    def credentials(*_args):
        events.append(("credentials", credential_success))
        return credential_success

    actions = SimpleNamespace(
        win=SimpleNamespace(creds=SimpleNamespace(apply_host_credentials=credentials)),
        log_event=lambda message, ok: events.append((message, ok)),
    )
    assert _finish_host_save(actions, HostEntry("host"), None, None, "Saved host") is credential_success
    assert events[0] == ("credentials", credential_success)
    assert len(events) == 2
    if credential_success:
        assert events[1] == ("Saved host", True)
    else:
        assert "Host saved, but credentials could not be updated" in events[1][0]
        assert events[1][1] is False
        assert all(message != "Saved host" for message, _ in events)


def test_failed_folder_rekey_retains_private_binding_without_reapplying_credentials(tmp_path):
    from ophion.gtkui.controllers.host_actions import _finish_host_edit

    secure = SecureStore(InMemoryKeyring())
    credentials = CredentialStore(secure, path=tmp_path / "credentials.json")
    private = credentials.create_private("before", "user", "synthetic-private")
    manager = ConfigManager(tmp_path / "inventory")
    assert manager.create_parent_group("group")[0]
    assert manager.create_child_group("group", "hosts.conf")[0]
    assert manager.add_host("group", "hosts.conf", HostEntry("before"))[0]
    original = manager.tree["group"]["hosts.conf"].hosts[0]
    updated = draft(original)
    assert manager.update_host("group", "hosts.conf", "before", updated)[0]

    def rebind(old_key, new_key):
        try:
            credentials.rebind_host(old_key, new_key)
        except SecureStoreError:
            return False
        return True

    apply = mock.Mock(return_value=True)
    favorites = mock.Mock()
    feedback = mock.Mock()
    actions = SimpleNamespace(win=SimpleNamespace(
        creds=SimpleNamespace(credential_key=lambda host: host.alias,
                              rebind_credential=rebind, apply_host_credentials=apply),
        favorites=SimpleNamespace(rename_host=favorites)), log_event=feedback)
    with mock.patch("ophion.credentials.write_json_atomic", side_effect=OSError("synthetic failure")):
        _finish_host_edit(actions, original, updated, None, None, "Updated host")
    apply.assert_not_called()
    favorites.assert_called_once_with("before", "renamed")
    assert "Host saved, but credentials" in feedback.call_args.args[0]
    assert feedback.call_args.args[1] is False
    assert credentials.private_for_host("before").id == private.id
    assert credentials.private_for_host("renamed") is None
    assert CredentialStore(secure, path=tmp_path / "credentials.json").private_for_host("before").id == private.id
    assert credentials.get_password(private.id) == "synthetic-private"
    manager.refresh()
    assert [h.alias for h in manager.tree["group"]["hosts.conf"].hosts] == ["renamed"]


def test_host_height_clamp_keeps_footer_outside_page_scroll_without_widgets():
    from ophion.gtkui.dialogs.host_dialog import HostDialog

    form = SimpleNamespace(_fitted=False, get_default_size=lambda: (1040, 760), set_default_size=mock.Mock())
    HostDialog._scroll_body(form, 600)
    assert form._fitted is True
    form.set_default_size.assert_called_once_with(1040, 600)
