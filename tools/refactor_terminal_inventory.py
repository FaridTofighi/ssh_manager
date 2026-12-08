#!/usr/bin/env python3
"""docs/refactor/terminal-inventory.md: every method and attribute of TerminalTab / TerminalNotebook (phase 3.0).

    tools/refactor_terminal_inventory.py COVERAGE.json > docs/refactor/terminal-inventory.md

COVERAGE.json is ``tools/line_coverage.py`` output of a full suite run. Per method: its line and size, the
component it moves to (``COMPONENTS`` below; ``other`` stays on the class), the lines the suite ran, the test
files that name it, whether a test patches or replaces it (it must stay reachable at its old name, R6), the
signals it handles, and the modules outside ``gtk_terminal`` that call it. Per instance attribute: the components
whose methods use it (more than one = state shared across components) and the test files and other modules that
read or write it. The broadcast area of §2.4.4 is the ``broadcast`` component.
"""

from __future__ import annotations

import ast
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Set

ROOT = Path(__file__).resolve().parents[1]
FILE = "ophion/gtkui/gtk_terminal.py"
CLASSES = ("TerminalTab", "TerminalNotebook")

COMPONENTS: Dict[str, Dict[str, List[str]]] = {
    "TerminalTab": {
        "stats": ["_reset_stats_labels", "set_stats_visible", "_start_stats_updates", "_stop_stats_updates",
                  "_update_stats", "_fetch_stats_thread", "_fetch_stats_via_paramiko", "_stored_stats_password",
                  "_fetch_stats_via_ssh_command", "_show_stats_once", "_stats_host_key_changed",
                  "_stats_host_key_untrusted", "_apply_stats_result"],
        "spawn": ["_ssh_arguments", "_spawn", "_spawn_command", "_start_child", "_spawn_secondary",
                  "_terminate_current_child", "attach_session", "_stop_paramiko_bridge", "_on_paramiko_remote_closed",
                  "_duplicate_pane_once", "_close_duplicate_pane", "_on_secondary_child_exited", "_center_divider"],
        "input": ["_connect_mouse", "_pointer_window", "_remember_text_cursor", "_mouse_reporting",
                  "_on_terminal_button_press", "_on_terminal_button_press_after", "_on_terminal_button_release",
                  "_perform_mouse_action", "_on_terminal_selection_changed", "select_all_terminal", "paste_primary",
                  "clear_scrollback", "reset_terminal", "show_terminal_menu", "terminal_menu_spec", "copy_clipboard",
                  "copy_as_plain_text", "paste_clipboard", "macro_send", "send_interrupt"],
        "broadcast": ["set_broadcast_highlight", "set_input_observer", "feed_input", "_on_terminal_key_press",
                      "_request_close", "_has_handler", "_request_close_ended", "_request_reconnect"],
        "hostkeys": ["_on_reconnect_clicked", "_on_banner_response", "_build_host_key_bar", "host_key_banner",
                     "_show_host_key_bar", "_hide_host_key_bar", "_host_key_names", "_check_host_key_changed",
                     "_on_host_key_output", "_check_host_key_prompt", "_on_host_key_response",
                     "_on_passphrase_output", "_check_passphrase_prompt", "remove_host_key", "_on_banner_destroy",
                     "_reveal_banner"],
        "auth": ["_credential_components", "_parent_window", "_ask_password", "_on_password_answer",
                 "_rejected_phrase", "_close_password_dialog", "_on_tab_destroyed", "_schedule_retry_prompt",
                 "_prompt_retry_after_failure", "_terminal_tail", "_auth_failure_output", "_observe_terminal_input",
                 "_on_terminal_commit", "_start_password_prompt_poll", "_stop_password_prompt_poll",
                 "_poll_password_change_output", "_handle_auth_failure_retry", "_stage_detected_password_change",
                 "_finalize_detected_password_change", "_clear_detected_password_change",
                 "_disconnect_input_commit_handler", "_save_password_secret", "_persist_detected_password_change",
                 "_begin_connect", "confirm_host_key", "_preflight_then_start", "_on_preflight", "_resolve_password",
                 "_reset_attempt_state", "_password_for_attempt", "_on_child_exited", "_failure_message",
                 "_on_auth_output", "_watch_authentication", "_check_marker_now", "_poll_marker", "_poll_heuristic",
                 "_on_authenticated", "offer_save_password", "_offer_save", "_show_save_dialog", "_on_save_decision",
                 "_stop_auth_sources"],
    },
    "TerminalNotebook": {
        "broadcast": ["broadcast_active", "set_broadcast_mode", "toggle_broadcast", "_terminal_tabs",
                      "_update_broadcast_ui", "_on_broadcast_include_toggled", "macro_targets", "macro_unreachable",
                      "_in_tab_order", "_on_tab_input", "ended_broadcast_peers", "close_with_broadcast_peers",
                      "reconnect_with_broadcast_peers", "_reconnect_peer", "_close_tab_after_idle"],
        "tiles": ["tile_mode", "set_tile_mode", "toggle_tile_mode", "_create_tile_wrapper", "_rebuild_tile_grid",
                  "_sync_tile_frames", "toggle_tile_zoom", "_focus_neighbor_tile", "_set_tile_mode",
                  "_focus_in_sessions", "_focus_after_layout", "activate_pane"],
        "labels": ["label_mode", "set_label_mode", "label_for", "labels", "_label_info", "_refresh_labels",
                   "tab_tooltip", "_tab_label_text", "_set_tab_label_text"],
        "toolbar": ["_build_toolbar", "_build_strip", "_on_strip_reorder", "_sync_strip", "_overflow_menu_spec",
                    "refresh_overflow_menu", "_show_tab_menu", "_on_tabs_menu_toggled", "_update_placeholder",
                    "_place_toolbar", "toolbar_in_strip", "_set_toggle", "_sync_toolbar", "_on_split_toggled",
                    "_on_tile_toggled", "_on_broadcast_toggled", "_on_stats_toggled", "_sync_toolbar_idle"],
        "pages": ["new_terminal", "add_page", "_append_tab_to_notebook", "close_tab", "close_others",
                  "close_to_right", "_detach_tab", "duplicate_tab", "rename_tab", "terminal_action", "_dock_statusbar",
                  "set_status_dock", "_on_tab_activated"],
    },
}


def component_of(cls: str, name: str) -> str:
    for component, names in COMPONENTS[cls].items():
        if name in names:
            return component
    return "other"


def files_text(paths) -> Dict[str, str]:
    return {str(p.relative_to(ROOT)): p.read_text(encoding="utf-8") for p in paths}


def main(argv) -> int:
    coverage = json.loads(Path(argv[0]).read_text(encoding="utf-8"))[FILE]["functions"] if argv else {}
    source = (ROOT / FILE).read_text(encoding="utf-8")
    tree = ast.parse(source)
    tests = files_text(sorted((ROOT / "tests").rglob("*.py")))
    others = files_text(p for p in sorted((ROOT / "ophion").rglob("*.py")) if str(p.relative_to(ROOT)) != FILE)
    handlers: Dict[str, Set[str]] = defaultdict(set)
    for match in re.finditer(r"connect(?:_after)?\(\s*\"([a-z-]+)\"\s*,\s*self\.([A-Za-z_]+)", source):
        handlers[match.group(2)].add(match.group(1))

    out = ["# Terminal inventory (phase 3.0)", "",
           "Generated by `tools/refactor_terminal_inventory.py` (from `tools/line_coverage.py` output of the full",
           "suite on the private X server). **Component**: where the method moves (`other` stays on the class).",
           "**Run**: lines the suite executed / executable lines. **Tests**: test files naming it. **Patched**: a",
           "test patches or replaces it, so it must stay reachable at its old name (R6: it stays as a delegator,",
           "and moved code calls it through the tab). **Handles**: signals connected to it in `gtk_terminal.py`.",
           "**Callers**: modules outside `gtk_terminal.py` that call it.", ""]
    for cls in (n for n in tree.body if isinstance(n, ast.ClassDef) and n.name in CLASSES):
        methods = [n for n in cls.body if isinstance(n, ast.FunctionDef)]
        out += [f"## {cls.name} ({cls.end_lineno - cls.lineno + 1} lines, {len(methods)} methods)", "",
                "| Method | Line | Lines | Component | Run | Tests | Patched | Handles | Callers |",
                "|---|---|---|---|---|---|---|---|---|"]
        attr_users: Dict[str, Set[str]] = defaultdict(set)
        for item in methods:
            name = item.name
            component = component_of(cls.name, name)
            for node in ast.walk(item):
                if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "self"):
                    attr_users[node.attr].add(component)
            word = re.compile(rf"\b{re.escape(name)}\b")
            test_files = sorted({path for path, text in tests.items() if word.search(text)})
            patched = any(re.search(rf"(patch(\.object)?\([^)]*[\"'.]{re.escape(name)}[\"']|\.{re.escape(name)}\s*=)",
                                    text) for text in tests.values())
            callers = sorted({path for path, text in others.items() if re.search(rf"\.{re.escape(name)}\(", text)})
            run = coverage.get(f"{cls.name}.{name}")
            run_text = f"{run[0]} / {run[1]}" if run else "—"
            if run and run[0] <= 1 < run[1]:
                run_text += " **untested**"
            out.append(f"| `{name}` | {item.lineno} | {item.end_lineno - item.lineno + 1} | {component} | {run_text} | "
                       f"{len(test_files)} | {'**yes**' if patched else ''} | {', '.join(sorted(handlers[name]))} | "
                       f"{', '.join(c.replace('ophion/', '') for c in callers)} |")
        assigned = sorted({node.attr for item in methods for node in ast.walk(item)
                           if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                           and node.value.id == "self" and isinstance(node.ctx, ast.Store)})
        out += ["", f"### {cls.name}: instance attributes ({len(assigned)})", "",
                "| Attribute | Used by components | Tests | Other modules |", "|---|---|---|---|"]
        for attr in assigned:
            word = re.compile(rf"\.{re.escape(attr)}\b")
            test_files = [p for p, text in tests.items() if word.search(text)]
            other_files = sorted(p.replace("ophion/", "") for p, text in others.items() if word.search(text))
            users = sorted(attr_users[attr])
            shared = " **shared**" if len([u for u in users if u != "other"]) > 1 or (
                "other" in users and len(users) > 1) else ""
            out.append(f"| `{attr}` | {', '.join(users)}{shared} | {len(test_files)} | {', '.join(other_files[:4])}"
                       f"{' …' if len(other_files) > 4 else ''} |")
        out.append("")
    out += ["## How the state is handled", "",
            "The components hold **no state**: every attribute above stays on the tab or notebook, and moved code",
            "reads and writes it as `self._tab.<attribute>`. Shared state (marked **shared**) is therefore never",
            "split between objects, and no forwarding properties are needed: tests and other modules keep reading",
            "and writing the same attributes of the same object.", ""]
    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
