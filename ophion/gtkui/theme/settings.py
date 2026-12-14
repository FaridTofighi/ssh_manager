"""Shared configuration-dialog Relay geometry and surfaces; no workspace selectors."""

from __future__ import annotations

from dataclasses import dataclass

from .density import Density, DensityTokens


@dataclass(frozen=True)
class SettingsGeometry:
    navigation: int
    page_padding: int
    section_padding: int
    gap: int
    control: int
    row: int


def geometry(tokens: DensityTokens) -> SettingsGeometry:
    if tokens.density == Density.COMPACT:
        return SettingsGeometry(220, 20, 16, 12, 32, 40)
    return SettingsGeometry(248, 28, 20, 16, 36, 48)


def stylesheet(tokens: DensityTokens) -> str:
    """Use the application palette, including the user's current accent."""
    g = geometry(tokens)
    return """
.settings-window { background-color: @sm_bg_surface; }
.settings-window .preferences-navigation { background-color: @sm_bg_window;
    border-right: 1px solid @sm_border_subtle; padding: 18px 12px; }
.settings-window .preferences-navigation list,
.settings-window .preferences-navigation viewport { background-color: transparent; }
.settings-window .preferences-navigation row { padding: 8px 10px; margin: 2px;
    border-radius: RADIUS_MEDIUMpx; border: 1px solid transparent; }
.settings-window .preferences-navigation row:selected { background-color: @sm_accent_tint;
    color: @sm_accent_text; border-left-color: @sm_accent; }
.settings-window .preferences-navigation row:hover { background-color: @sm_bg_hover; }
.settings-window .preferences-navigation row:focus { border-color: @sm_focus_ring; }
.settings-window .settings-eyebrow { color: @sm_text_secondary; font-weight: 600; font-size: 1em; }
.settings-window .settings-heading { font-size: 1.6em; font-weight: 600; }
.settings-window .settings-header { padding: 22px PAGEpx 18px;
    border-bottom: 1px solid @sm_border_subtle; }
.settings-window .settings-main, .settings-window .settings-main viewport {
    background-color: @sm_bg_surface; }
.settings-window .settings-card { background-color: @sm_bg_surface_raised;
    border: 1px solid @sm_border_subtle; border-radius: RADIUS_LARGEpx; padding: CARDpx; }
.settings-window .settings-card .form-help,
.settings-window .settings-card .section-description { color: @sm_text_secondary; font-size: 1em; }
.settings-window .settings-card .section-title { font-size: 1.08em; }
.settings-window .settings-card .settings-field-label { color: @sm_text_primary; }
.settings-window .settings-card checkbutton { min-height: ROWpx; padding: 4px 2px; }
.settings-window .settings-card radiobutton { min-height: ROWpx; padding: 8px;
    background-color: @sm_bg_input; border: 1px solid @sm_border_input; border-radius: RADIUS_INPUTpx; }
.settings-window .settings-card radiobutton:checked { background-color: @sm_accent_tint;
    border-color: @sm_accent_soft_border; }
.settings-window .settings-choice { min-height: ROWpx; border: 1px solid @sm_border_input;
    border-radius: RADIUS_INPUTpx; background-color: @sm_bg_input; padding: 6px 10px; }
.settings-window .settings-choice:checked { border-color: @sm_accent_soft_border;
    background-color: @sm_accent_tint; color: @sm_accent_text; }
.settings-window button.accent-swatch { min-height: 30px; min-width: 30px; margin: 2px; }
.settings-window entry, .settings-window combobox button,
.settings-window spinbutton, .settings-window .settings-footer button {
    min-height: CONTROLpx; }
.settings-window .settings-footer { padding: 12px PAGEpx;
    background-color: @sm_bg_window; border-top: 1px solid @sm_border_subtle; }
.settings-window .settings-preview { padding: 12px; border: 1px solid @sm_border_subtle;
    border-radius: RADIUS_INPUTpx; background-color: @sm_bg_input; }
.settings-window .settings-page-title { font-weight: 600; font-size: 1.15em; }
.settings-window .settings-status { color: @sm_text_secondary; }
.settings-window .inventory-destination-scroll {
    border: 1px solid @sm_border_subtle; border-radius: RADIUS_INPUTpx; }
.settings-window .inventory-destination-tree.view,
.settings-window .inventory-destination-tree.view.cell {
    background-color: @sm_bg_surface; color: @sm_text_primary; }
.settings-window .inventory-destination-tree.view:hover {
    background-color: @sm_bg_hover; }
.settings-window .inventory-destination-tree.view:selected,
.settings-window .inventory-destination-tree.view:selected:focus {
    background-color: @sm_accent_tint; color: @sm_accent_text; }
.credential-picker .credential-selected {
    background-color: @sm_accent_tint; color: @sm_accent_text;
    border: 1px solid @sm_accent_soft_border; border-radius: RADIUS_INPUTpx; padding: PICKERpx;
}
.credential-picker .credential-selected.hovered,
.credential-picker .credential-selected.focused { border-color: @sm_accent; }
.credential-picker .credential-clear { opacity: 0.7; }
.credential-picker .credential-selected.hovered .credential-clear,
.credential-picker .credential-clear:hover,
.credential-picker .credential-clear:focus { opacity: 1; }
.credential-picker treeview.view { background-color: @sm_bg_surface; color: @sm_text_primary; }
.credential-picker treeview.view:hover { background-color: @sm_bg_hover; }
.credential-picker treeview.view:selected { background-color: @sm_accent_tint; color: @sm_accent_text; }
""".replace("PAGE", str(g.page_padding)).replace("CARD", str(g.section_padding)).replace(
        "CONTROL", str(g.control)).replace("ROW", str(g.row)).replace(
        "RADIUS_MEDIUM", str(tokens.radius.MEDIUM)).replace("RADIUS_LARGE", str(tokens.radius.LARGE)).replace(
        "RADIUS_INPUT", str(tokens.radius.INPUT)).replace("PICKER", str(tokens.space.S))
