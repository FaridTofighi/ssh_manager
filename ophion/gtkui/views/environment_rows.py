"""View-only row metadata without changing the public TreeStore column contract."""
from ..constants import RowKind, TreeColumn
from ..controllers.env_grouping import inventory_key, view_key


def model_key(view, tree_iter):
    model = view.store
    row = getattr(view, "_environment_rows", {}).get(model.get_path(tree_iter).to_string())
    if row is not None:
        return view_key(row)
    return tuple(model.get_value(tree_iter, column) or "" for column in
                 (TreeColumn.KIND, TreeColumn.PARENT, TreeColumn.CHILD))


def matches_key(actual, requested):
    # Existing actions still address real inventory paths; explicit scoped keys
    # distinguish repeated folders for expansion and path lookup.
    return actual == requested or inventory_key(actual) == requested


def selection_data(view, tree_iter, data):
    key = model_key(view, tree_iter)
    if key[0] != RowKind.HOST.value and key != inventory_key(key):
        data["view_parent"] = key[1]
    return data
