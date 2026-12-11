"""Destination orchestration with synthetic stores and plain objects, no GTK UI."""

from types import SimpleNamespace
from unittest import mock

import pytest

from ophion.config import ConfigManager, HostEntry
from ophion.inventory.manager import StoreConfigManager
from ophion.inventory.store import InventoryStore
from ophion.gtkui.destinations import ref_for
from ophion.gtkui.controllers import host_destination as workflow


@pytest.fixture(params=["store", "folder"])
def manager(request, tmp_path):
    store = InventoryStore(tmp_path / "inventory.sqlite") if request.param == "store" else None
    manager = StoreConfigManager(store) if store else ConfigManager(tmp_path / "inventory")
    assert manager.create_parent_group("root")[0]
    assert manager.create_child_group("root", "first.conf")[0]
    assert manager.create_child_group("root", "second.conf")[0]
    yield manager
    if store:
        store.close()


class Draft:
    """Modal response double; never initializes GTK or creates a widget."""

    def __init__(self, responses=()):
        self.responses = iter(responses)
        self.layout = SimpleNamespace(set_error=mock.Mock(), show_page=mock.Mock())
        self.values = {"hostname": "synthetic.invalid", "port": "2222", "tags": "retained"}
        self._destroy = lambda *_: None
        self.destroyed = False

    def set_response_validator(self, callback):
        self.validator = callback

    def connect(self, signal, callback):
        assert signal == "destroy"
        self._destroy = callback

    def validate(self):
        return True

    def set_title(self, title):
        self.title = title

    def run(self):
        return next(self.responses)

    def build_host(self, parent, child):
        return HostEntry("draft", dict(self.values), parent_group=parent, child_group=child,
                         metadata={"notes": "  preserved  ", "extension": {"retained": True}})

    def selected_credential_id(self):
        return "synthetic-reference"

    def password_choice(self):
        return None

    def destroy(self):
        self.destroyed = True
        self._destroy(self)


def make_flow(manager, draft=None, destination=None):
    actions = SimpleNamespace(win=SimpleNamespace(manager=manager, closing=False), log_event=mock.Mock())
    draft = draft or Draft()
    with mock.patch.object(workflow, "install_destination", return_value=mock.Mock()):
        flow = workflow.AddDestinationFlow(actions, draft, destination or ref_for(manager, "root", "first.conf"))
    return flow


def test_cancel_does_not_materialize_staged_destination(manager):
    flow = make_flow(manager, Draft([-6]), ref_for(manager, "root", "new.conf", create=True))
    with mock.patch.object(manager, "create_child_group", wraps=manager.create_child_group) as create:
        assert flow.run() == (None, None, None)
        create.assert_not_called()
    assert "new.conf" not in manager.tree["root"]
    assert flow.dialog.destroyed


def test_change_cancel_retains_reference_and_every_form_value(manager):
    flow = make_flow(manager)
    original = flow.destination
    values = dict(flow.dialog.values)
    with mock.patch.object(workflow, "choose", return_value=None):
        flow.change()
    assert flow.destination is original
    assert flow.dialog.values == values


def test_change_updates_destination_without_reconstructing_draft(manager):
    flow = make_flow(manager, Draft([-5]))
    draft = flow.dialog
    selected = ref_for(manager, "root", "second.conf")
    with mock.patch.object(workflow, "choose", return_value=selected):
        flow.change()
    host, credential, choice = flow.run()
    assert flow.dialog is draft
    assert (host.parent_group, host.child_group) == ("root", "second.conf")
    assert host.options == draft.values
    assert host.metadata["notes"] == "  preserved  "
    assert credential == "synthetic-reference" and choice is None
    assert not manager.tree["root"]["first.conf"].hosts
    assert [h.alias for h in manager.tree["root"]["second.conf"].hosts] == ["draft"]


def test_deleted_destination_keeps_form_and_does_not_recreate(manager):
    flow = make_flow(manager)
    assert manager.delete_child_group("root", "first.conf")[0]
    with mock.patch.object(manager, "add_host", wraps=manager.add_host) as add:
        assert not flow.validate_response(-5)
        assert not flow.save(HostEntry("draft"))
        add.assert_not_called()
    assert not flow.dialog.destroyed
    assert "first.conf" not in manager.tree["root"]
    flow.dialog.layout.show_page.assert_called_with("tags")


def test_inventory_switch_cannot_redirect_pending_host(manager):
    flow = make_flow(manager)
    flow.actions.win.manager = object()
    with mock.patch.object(manager, "add_host") as add:
        assert not flow.save(HostEntry("draft"))
        add.assert_not_called()


def test_failed_host_write_can_retry_without_creating_folder_twice(manager):
    flow = make_flow(manager, Draft([-5, -5]), ref_for(manager, "root", "new.conf", create=True))
    add_host = manager.add_host
    attempts = []

    def add(parent, child, host):
        attempts.append(host)
        if len(attempts) == 1:
            return False, "Synthetic write failure"
        return add_host(parent, child, host)

    with mock.patch.object(manager, "add_host", side_effect=add), \
            mock.patch.object(manager, "create_child_group", wraps=manager.create_child_group) as create:
        host, _credential, _choice = flow.run()
    assert host is not None and flow.persisted
    assert len(attempts) == 2
    assert attempts[0].options == attempts[1].options
    create.assert_called_once_with("root", "new.conf")
    assert len(manager.tree["root"]["new.conf"].hosts) == 1
    assert not flow.destination.create_child
    assert flow.dialog.destroyed


def test_failed_write_then_cancel_keeps_explicitly_created_folder(manager):
    flow = make_flow(manager, Draft([-5, -6]), ref_for(manager, "root", "new.conf", create=True))
    with mock.patch.object(manager, "add_host", return_value=(False, "Synthetic failure")):
        assert flow.run() == (None, None, None)
    assert "new.conf" in manager.tree["root"]
    assert not manager.tree["root"]["new.conf"].hosts
    assert not flow.persisted


def test_folder_failed_write_does_not_publish_host(tmp_path):
    manager = ConfigManager(tmp_path / "folder")
    assert manager.create_parent_group("root")[0]
    assert manager.create_child_group("root", "first.conf")[0]
    flow = make_flow(manager)
    with mock.patch("ophion.config._write_group_file", side_effect=OSError("Synthetic failure")):
        assert not flow.save(HostEntry("draft"))
    assert not manager.tree["root"]["first.conf"].hosts
    assert not (manager.base_dir / "root" / "first.conf").read_text()


def test_failure_cleanup_cannot_recreate_a_removed_inventory(tmp_path):
    import shutil

    manager = ConfigManager(tmp_path / "folder")
    assert manager.create_parent_group("root")[0]
    assert manager.create_child_group("root", "first.conf")[0]
    flow = make_flow(manager)

    def failed_write(*_args):
        shutil.rmtree(manager.base_dir)
        return False, "Synthetic inventory removal during write"

    with mock.patch.object(manager, "add_host", side_effect=failed_write):
        assert not flow.save(HostEntry("draft"))
    assert not manager.base_dir.exists()
    assert not flow.dialog.destroyed
    assert not flow.persisted


@pytest.mark.parametrize("mode", ["normal", "template", "quick-connect"])
def test_explicit_context_bypasses_picker_and_reuses_host_form(manager, mode):
    draft = Draft([-5])
    tree = SimpleNamespace(rebuild=mock.Mock(), select_host=mock.Mock(), infer_target_group=mock.Mock())
    actions = SimpleNamespace(
        win=SimpleNamespace(manager=manager, closing=False, tree=tree), log_event=mock.Mock(),
        selected_target=lambda: ("root", "first.conf"), pick_group=mock.Mock(),
        host_dialog=mock.Mock(return_value=draft),
        run_host_dialog=lambda dialog, _parent, _child: dialog._inventory_destination_flow.run(),
    )
    template = SimpleNamespace(defaults={"user": "synthetic"}) if mode == "template" else None
    prefill = HostEntry("temporary") if mode == "quick-connect" else None
    finished = mock.Mock(return_value=True)
    with mock.patch.object(workflow, "install_destination", return_value=mock.Mock()):
        workflow.prompt(actions, template, prefill, finished)
    actions.pick_group.assert_not_called()
    tree.infer_target_group.assert_not_called()
    assert len(manager.tree["root"]["first.conf"].hosts) == 1
    finished.assert_called_once()
    if mode == "quick-connect":
        actions.host_dialog.assert_called_once_with(prefill, for_copy=True)
    else:
        actions.host_dialog.assert_called_once_with(template_defaults=template.defaults if template else None)
    tree.select_host.assert_called_once_with("root", "first.conf", "draft")


def test_unknown_or_virtual_context_requires_an_explicit_choice(manager):
    actions = SimpleNamespace(
        win=SimpleNamespace(manager=manager, tree=SimpleNamespace(infer_target_group=lambda: (None, None))),
        selected_target=lambda: None, pick_group=mock.Mock(return_value=None), host_dialog=mock.Mock(),
    )
    workflow.prompt(actions, None, None, mock.Mock())
    actions.pick_group.assert_called_once()
    assert actions.pick_group.call_args.kwargs["initial_parent"] is None
    actions.host_dialog.assert_not_called()
