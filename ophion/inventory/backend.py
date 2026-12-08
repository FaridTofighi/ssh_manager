"""The inventory backend contract the GTK layer relies on (``typing.Protocol``; nothing here runs).

Derived from the members the UI uses on ``win.manager`` (``tools/backend_usage.py``; the table and the semantic
notes are in ``docs/refactor/backend-contract.md``):

* :class:`InventoryBackend` — what **both** implementations have: the app store
  (:class:`ophion.inventory.manager.StoreConfigManager`) and the legacy folder inventory
  (:class:`ophion.config.ConfigManager`, ``--base-dir``). Mutators return ``(ok, message)`` and never raise.
* :class:`StoreBackedInventory` — the store's extra members. The UI reaches them only when the manager has a
  store (``getattr(manager, "store", None)``, ``allows_display_names is True`` or ``getattr(manager, …)``);
  new code asks :func:`has_store`.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any, ContextManager, Dict, Iterable, List, Optional, Protocol, Sequence, Set, Tuple
from typing import runtime_checkable

if TYPE_CHECKING:
    from ..config import GroupConfig, HostEntry
    from .store import InventoryStore

Result = Tuple[bool, str]


@runtime_checkable
class InventoryBackend(Protocol):
    """The members shared by the store and the folder inventory."""

    tree: Dict[str, Dict[str, "GroupConfig"]]  # {top-level group: {child path: GroupConfig}}
    base_dir: Path
    allows_display_names: bool

    @property
    def read_only(self) -> bool: ...

    def refresh(self) -> None: ...

    def create_parent_group(self, name: str) -> Result: ...

    def rename_parent_group(self, old_name: str, new_name: str) -> Result: ...

    def duplicate_parent_group(self, source: str, target: str) -> Result: ...

    def delete_parent_group(self, name: str) -> Result: ...

    def create_child_group(self, parent_name: str, child_name: str) -> Result: ...

    def rename_child_group(self, parent_name: str, old_name: str, new_name: str) -> Result: ...

    def duplicate_child_group(self, parent_name: str, child_name: str, new_name: str) -> Result: ...

    def delete_child_group(self, parent_name: str, child_name: str) -> Result: ...

    def move_child_group(self, parent_name: str, child_name: str, target_parent: str,
                         target_child_name: Optional[str] = None) -> Result: ...

    def add_host(self, parent_name: str, child_name: str, host: "HostEntry") -> Result: ...

    def update_host(self, parent_name: str, child_name: str, original_alias: str, host: "HostEntry") -> Result: ...

    def delete_host(self, parent_name: str, child_name: str, alias: str) -> Result: ...

    def move_hosts(self, host_keys: Iterable[Tuple[str, str, str]], target_parent: str, target_child: str,
                   create_child: bool = False) -> Result: ...


@runtime_checkable
class StoreBackedInventory(InventoryBackend, Protocol):
    """The store's members beyond the shared contract (stable ids, transactions, backups)."""

    store: "InventoryStore"
    last_duplicate_map: Dict[str, str]  # old host id → new host id of the last duplicate

    @property
    def read_only_reason(self) -> str: ...

    def changed_externally(self) -> bool: ...

    def transaction(self) -> ContextManager["InventoryStore"]: ...

    def group_id(self, parent: str, child: str = "") -> Optional[str]: ...

    def host_id(self, parent: str, child: str, alias: str) -> Optional[str]: ...

    def all_host_ids(self) -> Set[str]: ...

    def backup_before(self, reason: str, group_id: Optional[str] = None) -> None: ...

    def child_host_count(self, parent_name: str, child_name: str = "") -> int: ...

    def create_group_path(self, parent: str, child_path: str = "") -> str: ...

    def add_hosts_bulk(self, items: Sequence[Tuple[str, "HostEntry"]]) -> List["HostEntry"]: ...


def has_store(manager: Any) -> bool:
    """True when ``manager`` is backed by the app store (the test the UI spells ``getattr(manager, "store", None)``)."""

    return getattr(manager, "store", None) is not None
