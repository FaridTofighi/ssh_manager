"""Pure display projection contracts; no GTK application or command execution."""

from dataclasses import FrozenInstanceError, asdict, fields

import pytest

from ophion.gtkui.macro_list import MacroListRow, project_rows


def test_display_schema_excludes_commands_descriptions_and_runtime_references():
    row = MacroListRow("stable-id", "Inspect status", "Ctrl+F12", 3)
    assert [field.name for field in fields(row)] == ["id", "name", "shortcut_label", "step_count"]
    assert asdict(row) == {"id": "stable-id", "name": "Inspect status",
                           "shortcut_label": "Ctrl+F12", "step_count": 3}
    with pytest.raises(FrozenInstanceError):
        row.name = "changed"


def test_casefold_sort_retains_store_creation_order_for_equal_names():
    older = MacroListRow("z-older", "alpha")
    newer = MacroListRow("a-newer", "ALPHA")
    other = MacroListRow("b", "beta")
    original = [other, older, newer]
    assert project_rows(original) == (older, newer, other)
    assert original == [other, older, newer]


def test_unicode_and_trimmed_name_search_preserves_exact_display_values():
    german = MacroListRow("g", "Straße", "F12", 5)
    persian = MacroListRow("p", "تولید", "F11", 0)
    assert project_rows([persian, german], " STRASSE ") == (german,)
    assert project_rows([persian, german], "تول") == (persian,)
    assert german.name == "Straße"


@pytest.mark.parametrize("query", ["opaque-secret-id", "Ctrl+F12", "42"])
def test_only_names_are_searchable(query):
    row = MacroListRow("opaque-secret-id", "Health check", "Ctrl+F12", 42)
    assert project_rows([row], query) == ()


def test_duplicate_names_keep_distinct_authoritative_ids():
    rows = (MacroListRow("old", "Inspect"), MacroListRow("new", "Inspect"))
    assert project_rows(rows) == rows
    assert project_rows(rows[1:]) == (rows[1],)


@pytest.mark.parametrize("rows", [
    [MacroListRow("", "Empty")],
    [MacroListRow("duplicate", "First"), MacroListRow("duplicate", "Second")],
    [MacroListRow("negative", "Negative", step_count=-1)],
    [MacroListRow("boolean", "Boolean", step_count=True)],
])
def test_invalid_hidden_rows_are_rejected_before_filtering(rows):
    with pytest.raises(ValueError):
        project_rows(rows, "no matches")


def test_empty_and_generator_inputs_are_supported_without_mutating_rows():
    assert project_rows([], "anything") == ()
    rows = [MacroListRow("b", "Beta"), MacroListRow("a", "Alpha")]
    assert project_rows(row for row in rows) == (rows[1], rows[0])


def test_rename_and_shortcut_refresh_keep_identity_and_exact_metadata():
    before = MacroListRow("original-id", "Before", "F10", 1)
    after = MacroListRow(before.id, "After", "Ctrl+Shift+F11", 5000)
    assert project_rows([after]) == (after,)
    assert after.id == before.id
    assert before.name == "Before"
