"""View-only row metadata without changing the public TreeStore column contract."""
import json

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


def renderer_environment(view, cell, path):
    from ..theme.loader import get_theme_manager
    from ..theme.tokens import environment_style

    row = view.environment_row(path)
    scope = json.loads(row.env_scope)[0] if row is not None and row.env_scope else ""
    cell.environment_badge = row.env_badge if row is not None and scope in {"", "tag", "favorite"} else ""
    cell.environment_style = None
    if row is None or not row.env_color:
        return
    key = (row.env_color, get_theme_manager().is_dark)
    styles = view._environment_styles
    if key not in styles:
        styles[key] = environment_style(*key)
    cell.environment_style = styles[key]
    if row.kind is RowKind.ENVIRONMENT:
        cell.set_property("color", styles[key].dot)


def row_values(row, host_value):
    """Stable TreeStore column order shared by real and projected rows."""
    return [row.icon, row.text, row.kind.value, row.parent, row.child, row.alias,
            host_value, row.search, row.color, row.status, int(row.count or 0),
            row.tooltip, bool(row.read_only), bool(row.file_backed)]
