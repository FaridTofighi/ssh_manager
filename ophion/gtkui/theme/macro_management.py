"""Macros tool styling within the shared Sidebar and Relay palette."""
from __future__ import annotations

from .density import DensityTokens


def stylesheet(tokens: DensityTokens) -> str:
    s = tokens.space
    return f"""
.sm-window .macro-management {{ background-color: @sm_bg_surface; color: @sm_text_primary; }}
.sm-window .macro-management-header {{ padding-bottom: {s.S}px; }}
.sm-window .macro-management-header .title {{ font-weight: 600; }}
.sm-window .macro-management-status {{ color: @sm_text_secondary; }}
.sm-window .macro-management-record {{ border-color: @sm_accent_soft_border; }}
.sm-window .macro-management-actions {{ padding-top: {s.S}px; }}
.sm-window .macro-management treeview.view,
.sm-window .macro-management treeview.view.cell {{
    background-color: @sm_bg_surface; background-image: none; color: @sm_text_primary;
}}
.sm-window .macro-management treeview.view:hover {{ background-color: @sm_bg_hover; }}
.sm-window .macro-management treeview.view:selected,
.sm-window .macro-management treeview.view:selected:focus,
.sm-window .macro-management treeview.view:selected:backdrop {{
    background-color: @sm_accent_tint; color: @sm_accent_text;
}}
.sm-window .macro-management treeview.view:focus {{ outline-color: @sm_focus_ring; }}
.sm-window .macro-management treeview.view header button {{
    background-color: @sm_bg_surface; background-image: none; color: @sm_text_secondary;
    border: none; border-bottom: 1px solid @sm_border_subtle; box-shadow: none;
    padding: {s.S}px; font-weight: 500;
}}
.sm-window .activity-rail .recording-active .activity-recording-indicator {{
    color: @sm_danger; background-color: @sm_bg_canvas; font-weight: 600;
}}
.sm-window .activity-rail .recording-pending .activity-recording-indicator {{
    color: @sm_warning; background-color: @sm_bg_canvas; font-weight: 600;
}}
"""
