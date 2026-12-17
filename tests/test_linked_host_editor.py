"""Host edit, selection and save contracts with actual Store rows and no native widgets."""
from dataclasses import replace
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest

from ophion.config import HostEntry
from ophion.gtkui.dialogs import linked_editor as editor
from ophion.gtkui.dialogs import linked_picker
from ophion.inventory.linked_routes import FIELD, GUARD, RouteError, with_links
from ophion.inventory.manager import StoreConfigManager
from ophion.inventory.store import InventoryStore, NewHost


@pytest.fixture
def lab(tmp_path):
    store = InventoryStore(tmp_path / "inventory.db")
    group = store.create_group(None, "Lab")
    edge = store.add_host(NewHost(group.id, "Edge", "edge.invalid", port=2222, user="operator",
                                  options={"IdentityFile": "PRIVATE-FILE-PATH"}))
    gate = store.add_host(NewHost(group.id, "Gateway", "gateway.invalid", user="remote",
                                  metadata={FIELD: [edge.id], "environment": "Training"},
                                  options={"proxycommand": GUARD}))
    dest = store.add_host(NewHost(group.id, "Target", "target.invalid", metadata={"owner": "team"}))
    manager = StoreConfigManager(store)
    hosts = {h.id: h for h in manager.tree["Lab"][""].hosts}
    credential = NS(id="hop-credential", username="bound-user", name="Team login", private=False)
    registry = NS(binding_for_host=lambda _id: credential.id,
                  get=lambda _id: NS(id="staged-credential", username="", name="destination"))
    creds = NS(credential_store=registry, credential_for_host=lambda h: credential,
               display_username_for_host=lambda h: credential.username,
               check_secrets_policy=lambda h: True)
    win = NS(manager=manager, creds=creds)
    yield NS(win=win, manager=manager, store=store, dest=hosts[dest.id], edge=hosts[edge.id],
             gate=hosts[gate.id], group=group)
    store.close()


def controls(lab, original=None):
    host = original or lab.dest
    c = object.__new__(editor.RouteControls)
    c.state = editor.RouteDraft(lab.win, host)
    c.state.mode = "linked"
    c.state.ids = [lab.gate.id]
    c.current_rows = c.state.current()
    c.summary = Mock()
    c.details = Mock()
    c.local_status = Mock()
    c.verification = None
    c.chain = ()
    c.closed = False
    c.index = lambda: 0
    c.dialog = NS(selected_credential_id=lambda: None, _can_edit=True, selected_protocol=lambda: "ssh", _draft_for_copy=False,
                  build_host=lambda *_: c.state.stage(host), route_controls=c)
    return c


def test_preview_uses_actual_inherited_order_and_selected_nonsecret_metadata(lab):
    c = controls(lab)
    assert editor.validate(c.dialog)
    text = c.summary.set_text.call_args.args[0]
    assert text.index("Inherited: Edge") < text.index("Linked: Gateway") < text.index("Destination: Target")
    assert "bound-user@edge.invalid:2222" in text
    c.selection_details()
    summary = c.details.set_text.call_args.args[0]
    for value in ("Gateway", "bound-user@gateway.invalid:22", "Team login", "Lab", "Training"):
        assert value in summary
    for value in (GUARD, "PRIVATE-FILE-PATH", lab.gate.id, lab.edge.id):
        assert value not in text + summary


def test_selected_host_summary_before_destination_exists(lab):
    c = controls(lab)
    c.dialog.build_host = lambda *_: None
    assert not editor.validate(c.dialog)
    c.selection_details()
    assert "Team login" in c.details.set_text.call_args.args[0]


@pytest.mark.parametrize("change", ["delete", "replace", "address", "permission", "manager"])
def test_verify_rejects_stale_or_unavailable_hop(lab, change):
    c = controls(lab)
    if change in ("delete", "replace"):
        lab.store.delete_hosts([lab.edge.id])
        if change == "replace":
            lab.store.add_host(NewHost(lab.group.id, "Edge", "replacement.invalid"))
    elif change == "manager":
        lab.win.manager = StoreConfigManager(lab.store)
    elif change == "permission":
        lab.store.update_host(lab.edge.id, metadata={"permissions": {"can_view": False}})
    else:
        lab.store.update_host(lab.edge.id, hostname="changed.invalid")
    assert not editor.validate(c.dialog)
    assert "Destination:" not in c.summary.set_text.call_args.args[0]
    assert c.state.ids == [lab.gate.id]


def test_manual_round_trip_switch_and_protocol_do_not_mutate_source(lab):
    original = replace(lab.dest, options={"HostName": "target.invalid", "ProxyCommand": "opaque command",
                                          "Compression": "yes"}, metadata={"notes": "same"})
    state = editor.RouteDraft(lab.win, original)
    assert state.mode == "manual" and state.stage(original).options == original.options
    state.mode, state.ids = "linked", [lab.gate.id]
    linked = state.stage(original)
    assert linked.options == {"HostName": "target.invalid", "Compression": "yes", "proxycommand": GUARD}
    assert linked.metadata == {"notes": "same", FIELD: [lab.gate.id]}
    state.mode = "direct"
    assert state.stage(linked).metadata == {"notes": "same"}
    assert "proxycommand" not in state.stage(linked).options
    state.mode = "manual"
    assert state.stage(original).options["ProxyCommand"] == "opaque command"
    state.mode = "linked"
    assert FIELD not in state.stage(replace(linked, protocol="sftp")).metadata
    assert state.stage(original) == linked
    assert original.metadata == {"notes": "same"} and state.ids == [lab.gate.id]


@pytest.mark.parametrize("raw,options", [([], {"proxycommand": GUARD}), (["wrong-id"], {"proxycommand": GUARD}),
                                        (["f" * 32], {"proxycommand": "alternate"})])
def test_corrupt_existing_marker_not_silently_rewritten(lab, raw, options):
    original = replace(lab.dest, metadata={FIELD: raw}, options=options)
    state = editor.RouteDraft(lab.win, original)
    with pytest.raises(RouteError):
        state.stage(original)
    assert original.metadata == {FIELD: raw} and original.options == options


def test_folder_manual_preserved_linked_blocked(lab):
    original = replace(lab.dest, options={"ProxyJump": "user@external,alias"})
    state = editor.RouteDraft(NS(manager=object()), original)
    assert not state.available and state.stage(original) == original
    state.mode = "linked"
    with pytest.raises(RouteError):
        state.stage(original)


def test_remove_reorder_and_reveal_only_affect_draft(lab, monkeypatch):
    c = controls(lab)
    third = lab.store.add_host(NewHost(lab.group.id, "Next", "next.invalid"))
    c.state.ids.append(third.id)
    c.refresh = Mock()
    c.act("down")
    assert c.state.ids == [third.id, lab.gate.id]
    c.index = lambda: 1
    c.act("up")
    assert c.state.ids == [lab.gate.id, third.id]
    c.index = lambda: 0
    reveal = Mock(return_value=True)
    monkeypatch.setattr(linked_picker, "reveal", reveal)
    c.act("reveal")
    reveal.assert_called_once_with(lab.win, lab.gate.id)
    c.act("remove")
    assert c.state.ids == [third.id] and lab.store.get_host(lab.gate.id)


@pytest.mark.parametrize("result", ["cancel", "changed", "duplicate", "cycle", "closed", "valid"])
def test_picker_stages_only_current_eligible_identity(lab, result, monkeypatch):
    c = controls(lab)
    c.state.ids = []
    c.index = lambda: -1
    c.refresh = Mock()

    def choose(dialog, win, exclude_ids):
        assert dialog is c.dialog and win is lab.win and lab.dest.id in exclude_ids
        if result == "cancel":
            return None
        if result == "closed":
            c.closed = True
        if result == "changed":
            lab.store.update_host(lab.edge.id, hostname="different.invalid")
        if result == "cycle":
            return lab.dest.id
        if result == "duplicate":
            c.state.ids.append(lab.gate.id)
        return lab.gate.id

    monkeypatch.setattr(linked_picker, "choose", choose)
    c.act("add")
    assert c.state.ids == ([lab.gate.id] if result in ("valid", "duplicate") else [])
    assert c.refresh.called == (result == "valid")


def form(lab, responses, *, duplicate=False, before_response=None, original=None):
    original = original or lab.dest
    c = controls(lab, original)
    dialog = c.dialog
    dialog._draft_for_copy = duplicate
    def build(parent, child):
        return c.state.stage(replace(original, alias="Target copy" if duplicate else "Edited",
                                     metadata={**original.metadata, "notes": " staged "}, parent_group=parent,
                                     child_group=child, id="" if duplicate else original.id))
    dialog.build_host = build
    answers = iter(responses)
    def answer():
        response = next(answers)
        if before_response:
            before_response(dialog, response)
        return response
    dialog.run = answer
    dialog.layout = NS(set_error=Mock())
    dialog.destroy = Mock()
    dialog.selected_credential_id = lambda: "staged-credential"
    dialog.password_choice = lambda: "staged-choice"
    actions = NS(win=lab.win, log_event=Mock())
    actions.run_host_dialog = lambda d, p, c: editor.run(actions, d, p, c)
    return actions, dialog


@pytest.mark.parametrize("duplicate", [False, True])
def test_one_checked_save_preserves_order_metadata_and_credential_choices(lab, duplicate):
    actions, dialog = form(lab, [-5], duplicate=duplicate)
    host, cred, choice, message = editor.save_form(actions, dialog, "Lab", "", lab.dest)
    assert (cred, choice) == ("staged-credential", "staged-choice")
    assert message and (host.id != lab.dest.id) == duplicate
    persisted = lab.store.get_host(host.id)
    assert persisted.metadata == {"owner": "team", "notes": " staged ", FIELD: [lab.gate.id]}
    assert persisted.options == {"proxycommand": GUARD}
    assert len(lab.store.list_hosts()) == (4 if duplicate else 3)
    if duplicate:
        assert lab.store.get_host(lab.dest.id).metadata == {"owner": "team"}


@pytest.mark.parametrize("mutation", ["source", "inherited", "switch"])
def test_stale_copy_keeps_same_staged_form_until_cancel(lab, mutation):
    def interleave(dialog, response):
        if response == -5:
            if mutation == "inherited":
                lab.store.update_host(lab.edge.id, user="other")
            elif mutation == "source":
                lab.store.update_host(lab.dest.id, alias="Renamed")
            else:
                lab.win.manager = StoreConfigManager(lab.store)
        else:
            assert not dialog.destroy.called
            assert dialog.route_controls.state.ids == [lab.gate.id]
            assert dialog.build_host("Lab", "").metadata["notes"] == " staged "
            assert dialog.layout.set_error.called
    actions, dialog = form(lab, [-5, -6], duplicate=True, before_response=interleave)
    assert editor.save_form(actions, dialog, "Lab", "", lab.dest)[0] is None
    assert len(lab.store.list_hosts()) == 3
    dialog.destroy.assert_called_once()


def test_dry_verification_and_cancel_leave_no_side_effect(lab):
    actions, dialog = form(lab, [-6])
    before = lab.store.list_hosts()
    assert editor.validate(dialog)
    assert editor.save_form(actions, dialog, "Lab", "", lab.dest)[0] is None
    assert lab.store.list_hosts() == before


def test_standard_add_uses_chooser_snapshot_after_final_group_created(lab):
    c = controls(lab)
    group = lab.store.create_group(lab.group.id, "Later")
    host = with_links(HostEntry("new.invalid", metadata={"custom": "retained"}), [lab.gate.id])
    assert editor.persist(lab.win, c.dialog, "Lab", "Later", host)[0]
    row = lab.store.get_host(host.id)
    assert row.group_id == group.id and row.metadata["custom"] == "retained"


def test_existing_linked_duplicate_preserves_refs_without_copying_uuid(lab):
    original = lab.gate
    actions, dialog = form(lab, [-5], duplicate=True, original=original)
    dialog.route_controls.state.ids = [lab.edge.id]
    original_row = lab.store.get_host(original.id)
    clone, *_ = editor.save_form(actions, dialog, "Lab", "", original)
    assert clone.id != original.id and clone.metadata[FIELD] == [lab.edge.id]
    assert lab.store.get_host(original.id) == original_row


def test_actual_host_draft_builder_preserves_staged_fields_across_route_modes(lab):
    from ophion.gtkui.dialogs.host_dialog import HostDialog

    def field(value):
        return NS(get_text=lambda: value)
    d = NS(
        _draft_original=lab.dest, _draft_for_copy=False, _protocol="ssh", _initial_protocol="ssh",
        _metadata=lab.dest.metadata, alias_entry=field("draft"), hostname_entry=field("example.invalid"),
        user_entry=field("operator"), port_entry=field("2222"), identity_entry=field("identity-path"),
        proxy_entry=field("old-manual"), tags_entry=field("lab, test"), _credential_choices=[],
        selected_credential_id=lambda: None, _extras_text=lambda: "Compression=yes",
        forward_agent_check=NS(get_active=lambda: True), environment_entry=field("training"),
        owner_entry=field("team"), service_entry=field("inventory"), notes_entry=field("  keep  "),
        _profile_combo=NS(get_active_id=lambda: "test-profile"), forwards_page=None)
    for right in ("view", "edit", "connect"):
        setattr(d, f"_perm_{right}_check", NS(get_active=lambda: True))
    state = editor.RouteDraft(lab.win, lab.dest)
    state.ids = [lab.gate.id]
    d.route_controls = NS(state=state)
    for mode in ("manual", "linked", "direct", "manual"):
        state.mode = mode
        draft = HostDialog.build_host(d, "Lab", "")
        assert draft.id == lab.dest.id and draft.alias == "draft"
        assert draft.metadata["notes"] == "  keep  " and draft.metadata["default_session_profile_id"] == "test-profile"
        assert draft.options["identityfile"] == "identity-path" and draft.options["Compression"] == "yes"
        assert draft.options.get("proxyjump") == ("old-manual" if mode == "manual" else None)
        assert draft.metadata.get(FIELD) == ([lab.gate.id] if mode == "linked" else None)
        assert draft.options.get("proxycommand") == (GUARD if mode == "linked" else None)
    assert lab.store.get_host(lab.dest.id).metadata == {"owner": "team"}


def test_valid_to_missing_clears_old_preview_and_details(lab):
    c = controls(lab)
    assert editor.validate(c.dialog)
    assert "Team login" in c.details.set_text.call_args.args[0]
    lab.store.delete_hosts([lab.gate.id])
    assert not editor.validate(c.dialog)
    assert "Team login" not in c.details.set_text.call_args.args[0]
    assert "Destination:" not in c.summary.set_text.call_args.args[0]


def test_manual_preview_does_not_render_raw_command_or_userinfo_password():
    d = NS(alias_entry=NS(get_text=lambda: "Target"), route_controls=NS(state=NS(mode="manual")),
           proxy_entry=NS(get_text=lambda: "ops@edge:2200,user:NEVER-DISPLAY@invalid"),
           _extras_text=lambda: "ProxyCommand=NEVER-DISPLAY")
    preview = editor.manual_preview(d)
    assert "ops@edge:2200" in preview and "Destination: Target" in preview and "NEVER-DISPLAY" not in preview
    d.proxy_entry.get_text = lambda: ""
    assert "NEVER-DISPLAY" not in editor.manual_preview(d)


def test_checked_store_edit_allows_unlink_without_touching_upstream(lab):
    original = lab.gate
    actions, dialog = form(lab, [-5], original=original)
    dialog.route_controls.state.mode = "direct"
    before = lab.store.get_host(lab.edge.id)
    edited, *_ = editor.save_form(actions, dialog, "Lab", "", original)
    assert edited.id == original.id and FIELD not in lab.store.get_host(edited.id).metadata
    assert "proxycommand" not in lab.store.get_host(edited.id).options
    assert lab.store.get_host(lab.edge.id) == before


@pytest.mark.parametrize("for_copy", [False, True])
def test_replaced_dialog_and_result_port_still_use_checked_store_write(lab, for_copy):
    dialog = Mock()
    draft = replace(lab.dest, alias="replacement", id="" if for_copy else lab.dest.id)
    actions = NS(win=lab.win, run_host_dialog=Mock(return_value=(draft, None, None)), log_event=Mock())
    host, *_ = editor.save_form(actions, dialog, "Lab", "", lab.dest, for_copy=for_copy)
    assert lab.store.get_host(host.id).alias == "replacement"
    assert (host.id != lab.dest.id) == for_copy


@pytest.mark.parametrize("config_ok", [True, False])
def test_verify_uses_real_local_ssh_config_on_worker_and_releases_before_dispatch(lab, tmp_path, monkeypatch, config_ok):
    import threading
    from ophion.tasks import QueueDispatcher, TaskRunner

    c = controls(lab, HostEntry("new.invalid"))
    draft = c.dialog.build_host("", "")
    before = lab.store.list_hosts()
    user_config, system_config = tmp_path / "user.conf", tmp_path / "system.conf"
    user_config.write_text("Host *\n  Compression yes\n" if config_ok else "Match exec unavailable\n")
    system_config.write_text("")
    for path in (user_config, system_config):
        path.chmod(0o600)
    dispatcher = QueueDispatcher()
    runner = TaskRunner(dispatcher)
    owner = threading.get_ident()
    tasks, prepared, leases = [], [], []
    real_prepare = editor.linked_ssh.prepare

    def prepare(dest, hops, **kwargs):
        assert threading.get_ident() != owner
        prepared.append((dest, hops))
        lease = real_prepare(dest, hops, user_config=user_config, system_config=system_config, **kwargs)
        leases.append(lease)
        return lease

    def submit(fn, **kwargs):
        tasks.append(runner.submit(fn, **kwargs))
        return tasks[-1]

    monkeypatch.setattr(editor.linked_ssh, "prepare", prepare)
    monkeypatch.setattr(editor, "run_task", submit)
    editor.verify_local(c)
    tasks[0].join(5)
    assert tasks[0].done()
    assert bool(leases) == config_ok and all(not lease.directory.exists() for lease in leases)
    assert c.local_status.set_text.call_args.args[0].startswith("Checking")
    assert dispatcher.run_pending() == 1
    text = c.local_status.set_text.call_args.args[0]
    assert text.startswith("Local OpenSSH configuration verified" if config_ok else "Local OpenSSH configuration rejected")
    destination, hops = prepared[0]
    assert len(destination.id) == 32 and destination.id not in {h.id for h in hops}
    assert [h.id for h in hops] == [lab.edge.id, lab.gate.id]
    assert all(h.option("user") == "bound-user" for h in hops)
    assert draft.id == "" and c.state.original.id == "" and lab.store.list_hosts() == before


@pytest.mark.parametrize("change", ["closed", "newer", "edited", "changed-back", "store", "hop", "source",
                                    "binding", "registry", "protocol", "mode"])
def test_verified_result_cannot_publish_after_owner_or_snapshot_changes(lab, monkeypatch, change):
    c = controls(lab)
    pending = []
    monkeypatch.setattr(editor, "run_task", lambda fn, **kwargs: pending.append(kwargs))
    editor.verify_local(c)
    if change == "closed":
        c.stop()
    elif change == "newer":
        editor.verify_local(c)
    elif change == "edited":
        c.dialog.build_host = lambda *_: c.state.stage(replace(lab.dest, alias="changed.invalid"))
    elif change == "changed-back":
        c.invalidate_verification()
    elif change == "store":
        lab.win.manager = StoreConfigManager(lab.store)
    elif change == "hop":
        lab.store.update_host(lab.edge.id, hostname="changed.invalid")
    elif change == "source":
        lab.store.update_host(lab.dest.id, alias="new source")
    elif change == "binding":
        lab.win.creds.credential_store.binding_for_host = lambda _id: "new-binding"
    elif change == "registry":
        lab.win.creds.credential_store = NS()
    elif change == "protocol":
        c.dialog.selected_protocol = lambda: "sftp"
    else:
        c.state.mode = "manual"
    pending[0]["on_result"](None)
    assert "configuration verified" not in c.local_status.set_text.call_args.args[0]
    pending[0]["on_error"](RuntimeError("SECRET"))
    assert "SECRET" not in c.local_status.set_text.call_args.args[0]


@pytest.mark.parametrize("option", ["ForwardAgent", "LocalCommand", "PermitLocalCommand"])
def test_invalid_explicit_policy_rejected_before_process_or_save(lab, option, monkeypatch):
    c = controls(lab)
    host = c.state.stage(replace(lab.dest, options={**lab.dest.options, option: "yes"}))
    c.dialog.build_host = lambda *_: host
    worker = Mock()
    monkeypatch.setattr(editor, "run_task", worker)
    assert not editor.validate(c.dialog)
    assert "Inventory path:" not in c.summary.set_text.call_args.args[0]
    editor.verify_local(c)
    worker.assert_not_called()
    before = lab.store.list_hosts()
    assert not editor.persist(lab.win, c.dialog, "Lab", "", host)[0]
    assert lab.store.list_hosts() == before


def test_inventory_path_succeeds_independently_of_worker_verification(lab, monkeypatch):
    c = controls(lab)
    c.invalidate_verification()
    worker = Mock()
    monkeypatch.setattr(editor, "run_task", worker)
    assert editor.validate(c.dialog)
    assert c.summary.set_text.call_args.args[0].startswith("Inventory path:")
    assert c.local_status.set_text.call_args.args[0].endswith("unverified.")
    worker.assert_not_called()


def test_destroyed_verification_worker_releases_lease_and_discards_callback(lab, monkeypatch):
    import threading
    from ophion.tasks import QueueDispatcher, TaskRunner

    c = controls(lab)
    dispatcher = QueueDispatcher()
    runner = TaskRunner(dispatcher)
    entered, resume = threading.Event(), threading.Event()
    leases, tasks = [], []

    class Lease:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            leases.append("closed")

    def prepare(*_args, cancelled):
        entered.set()
        assert resume.wait(5) and cancelled()
        return Lease()

    def submit(fn, **kwargs):
        tasks.append(runner.submit(fn, **kwargs))

    monkeypatch.setattr(editor.linked_ssh, "prepare", prepare)
    monkeypatch.setattr(editor, "run_task", submit)
    editor.verify_local(c)
    try:
        assert entered.wait(5)
        c.stop()
    finally:
        resume.set()
        tasks[0].join(5)
    assert tasks[0].result() is None and leases == ["closed"]
    c.local_status.set_text.reset_mock()
    assert dispatcher.run_pending() == 1
    c.local_status.set_text.assert_not_called()


def test_current_unexpected_worker_error_sanitized(lab, monkeypatch):
    c = controls(lab)
    pending = []
    monkeypatch.setattr(editor, "run_task", lambda fn, **kwargs: pending.append(kwargs))
    editor.verify_local(c)
    pending[0]["on_error"](OSError("sensitive local path"))
    assert c.local_status.set_text.call_args.args[0] == "Local OpenSSH configuration could not be verified."


def test_credential_metadata_failure_blocks_verification_and_clears_summary(lab):
    from ophion.secure_store import SecureStoreError

    c = controls(lab)
    assert editor.validate(c.dialog)
    lab.win.creds.credential_for_host = Mock(side_effect=SecureStoreError("private context"))
    assert not editor.validate(c.dialog)
    assert "private context" not in c.details.set_text.call_args.args[0] + c.summary.set_text.call_args.args[0]
    assert "Team login" not in c.details.set_text.call_args.args[0]


def test_orphan_guard_requires_explicit_route_repair(lab):
    original = replace(lab.dest, options={"proxycommand": GUARD}, metadata={})
    state = editor.RouteDraft(lab.win, original)
    assert state.mode == "linked" and state.needs_repair
    assert not editor.visible_extra(original, "proxycommand")
    with pytest.raises(RouteError, match="invalid"):
        state.stage(original)
    state.mode = "direct"
    assert "proxycommand" not in state.stage(original).options
    assert original.options == {"proxycommand": GUARD}
