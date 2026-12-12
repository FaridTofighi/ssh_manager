"""Check shared helper calls against GTK3 metadata without importing GTK or making widgets."""

import ast
from pathlib import Path

import gi
import pytest

gi.require_version("GIRepository", "2.0")
from gi.repository import GIRepository  # noqa: E402


SOURCE = Path(__file__).resolve().parents[1] / "ophion/gtkui/widgets/management.py"


def methods(type_name):
    repository = GIRepository.Repository.get_default()
    repository.require("Gtk", "3.0", 0)
    info = repository.find_by_name("Gtk", type_name)
    assert info is not None, type_name
    names = set()
    def collect(info):
        if info is None:
            return
        interface = info.get_type() == GIRepository.InfoType.INTERFACE
        count = (GIRepository.interface_info_get_n_methods if interface
                 else GIRepository.object_info_get_n_methods)
        method = (GIRepository.interface_info_get_method if interface
                  else GIRepository.object_info_get_method)
        names.update(method(info, index).get_name() for index in range(count(info)))
        if not interface:
            for index in range(GIRepository.object_info_get_n_interfaces(info)):
                collect(GIRepository.object_info_get_interface(info, index))
            collect(GIRepository.object_info_get_parent(info))

    collect(info)
    return names


@pytest.mark.parametrize("receiver,type_name", [
    ("view", "TreeView"), ("renderer", "CellRenderer"), ("column", "TreeViewColumn"),
    ("tooltip", "Tooltip"), ("model", "TreeModel"), ("dialog", "Dialog"),
])
def test_shared_helper_uses_installed_gtk3_methods(receiver, type_name):
    tree = ast.parse(SOURCE.read_text())
    called = {node.func.attr for node in ast.walk(tree) if isinstance(node, ast.Call)
              and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name)
              and node.func.value.id == receiver}
    # connect is supplied by PyGObject's Object override, not the C typelib.
    called.discard("connect")
    assert called, receiver
    assert not (called - methods(type_name)), f"Unknown Gtk.{type_name} methods: {called - methods(type_name)}"
