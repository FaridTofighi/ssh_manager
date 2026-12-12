"""Scoped management and operations surfaces using existing Relay tokens."""

from __future__ import annotations

from .density import DensityTokens


def stylesheet(tokens: DensityTokens) -> str:
    return """
.management-window .management-header {
    padding: SPACEpx; border-bottom: 1px solid @sm_border_subtle;
    background-color: @sm_bg_surface;
}
.management-window .management-actions { padding: SMALLpx; }
.management-window .management-actions flowboxchild { padding: SMALLpx; }
.management-window .management-table.view,
.management-window .management-table.view.cell {
    background-color: @sm_bg_surface; color: @sm_text_primary;
}
.management-window .management-table.view:hover { background-color: @sm_bg_hover; }
.management-window .management-table.view:selected,
.management-window .management-table.view:selected:focus {
    background-color: @sm_accent_tint; color: @sm_accent_text;
}
.management-window .management-table header button {
    background-image: none; background-color: @sm_bg_surface_raised;
    border: 0; border-bottom: 1px solid @sm_border_subtle;
    border-radius: 0; color: @sm_text_secondary; font-weight: 600;
}
.management-window .management-details { background-color: @sm_bg_surface_raised; }
.management-window .operations-status { color: @sm_text_secondary; }
.management-window paned > separator { background-color: @sm_border_subtle; }
/* Opt-in resource lists retain compact chrome without changing card dialogs. */
.compact-management-window .management-actions,
.compact-management-window .management-actions flowboxchild { padding: 0; }
.compact-management-window .settings-footer { padding: SMALLpx; }
/* The command workspace owns scrollable panes, not Settings cards. */
.multirun-window .management-actions,
.multirun-window .management-actions flowboxchild { padding: 0; }
.multirun-window .settings-footer { padding: SMALLpx; }
.multirun-window .multirun-workspace > separator { margin: SMALLpx 0; }
""".replace("SPACE", str(tokens.space.M)).replace("SMALL", str(tokens.space.XS))
