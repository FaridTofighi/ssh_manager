"""Scoped File Transfer surfaces using the shared Relay palette and density."""
from __future__ import annotations

from .density import DensityTokens


def stylesheet(tokens: DensityTokens) -> str:
    s, r = tokens.space, tokens.radius
    return f"""
/* File Transfer: one native table per pane, never global TreeView styling. */
.sm-window .file-browser, .sm-window .file-pane {{
    background-color: @sm_bg_canvas; color: @sm_text_primary;
}}
.sm-window .file-browser-header {{
    background-color: @sm_bg_canvas;
}}
.sm-window .file-protocol-badge {{
    background-color: @sm_chip_bg; color: @sm_text_secondary;
    border-radius: {r.SMALL}px; padding: {s.XS}px {s.S}px; font-weight: 600;
}}
.sm-window .file-security-label {{ color: @sm_text_secondary; }}
.sm-window .file-security-label.level-warning {{ color: @sm_warning; }}
.sm-window .file-pane-identity {{
    background-color: @sm_bg_surface; border-bottom: 1px solid @sm_border_subtle;
}}
.sm-window .file-pane-title {{ color: @sm_text_primary; font-weight: 600; }}
.sm-window .file-pane-subtitle, .sm-window .file-pane-footer {{ color: @sm_text_secondary; }}
.sm-window .file-pane-navigation, .sm-window .file-pane-management {{
    background-color: @sm_bg_canvas;
}}
.sm-window .file-pane button.toolbar-icon {{ padding: {s.XS}px; }}
.sm-window .file-pane-location {{
    background-color: @sm_bg_input; border: 1px solid @sm_border_input;
    border-radius: {r.INPUT}px;
}}
.sm-window .file-pane-location button {{
    background-color: transparent; border-color: transparent; box-shadow: none;
    padding-left: {s.S}px; padding-right: {s.S}px;
}}
.sm-window .file-pane-location button:hover {{ background-color: @sm_bg_hover; }}
.sm-window .file-pane-location button:focus {{ border-color: @sm_focus_ring; }}
.sm-window .file-pane treeview.file-list,
.sm-window .file-pane treeview.file-list:backdrop {{
    background-color: @sm_bg_canvas; background-image: none; color: @sm_text_primary;
    border: none;
}}
.sm-window .file-pane treeview.file-list:hover {{ background-color: @sm_bg_hover; }}
.sm-window .file-pane treeview.file-list:selected,
.sm-window .file-pane treeview.file-list:selected:backdrop {{
    background-color: @sm_accent_tint; color: @sm_accent_text;
}}
.sm-window .file-pane treeview.file-list:focus {{ outline-color: @sm_focus_ring; }}
.sm-window .file-pane treeview.file-list header button {{
    background-color: @sm_bg_surface; background-image: none;
    color: @sm_text_secondary; font-weight: 500; border-radius: 0;
    border: none; border-bottom: 1px solid @sm_border_subtle; box-shadow: none;
    padding: {s.S}px {s.M}px;
}}
.sm-window .file-pane treeview.file-list header button:hover {{ background-color: @sm_bg_hover; }}
.sm-window .file-pane treeview.file-list header button:focus {{ outline-color: @sm_focus_ring; }}
.sm-window .file-browser paned.file-browser-split > separator {{
    background-color: @sm_border_subtle; background-image: none;
    min-width: {s.S}px; border: none;
}}
.sm-window .file-browser paned.file-browser-split > separator:hover {{ background-color: @sm_accent_soft_border; }}
.sm-window .file-pane-footer {{
    border-top: 1px solid @sm_border_subtle; padding: {s.XS}px 0;
}}
.sm-window .file-browser-log {{
    border-top: 1px solid @sm_border_subtle; padding-top: {s.S}px;
}}
.sm-window .transfer-panel {{
    background-color: @sm_bg_surface; border-top: 1px solid @sm_border_subtle;
}}
.sm-window .transfer-toolbar {{ padding: {s.S}px; }}
.sm-window .transfer-job {{
    background-color: @sm_bg_surface; border-bottom: 1px solid @sm_border_subtle;
}}
.sm-window .transfer-job-title {{ color: @sm_text_primary; font-weight: 600; }}
.sm-window .transfer-job-detail {{ color: @sm_text_secondary; }}
.sm-window .transfer-job.is-failed .transfer-job-detail {{ color: @sm_danger; }}
.sm-window .transfer-job.is-done .transfer-job-detail {{ color: @sm_success; }}
.sm-window .transfer-progress trough {{ background-color: @sm_bg_input; }}
.sm-dialog.transfer-dialog .transfer-property-value {{ color: @sm_text_primary; }}
.sm-dialog.transfer-dialog .transfer-comparison,
.sm-dialog.transfer-dialog .transfer-permissions {{ color: @sm_text_primary; }}
"""
