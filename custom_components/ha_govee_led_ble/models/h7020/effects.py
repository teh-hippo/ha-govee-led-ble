"""Palette and layered effects for the bulb string."""

from ..vocab import BULB_RIBBON, STANDARD_PALETTE, STRIP_NON_MUSIC_FAMILIES, LayeredPreset, bulb_spin_layers, replace

PALETTE = replace(STANDARD_PALETTE, families=STRIP_NON_MUSIC_FAMILIES, combined_speed_min=1)
LAYERS = (
    LayeredPreset(17, "Spin 1", "advanced", bulb_spin_layers((3, 1, 3, 1, 3)), scene_code=508),
    LayeredPreset(18, "Spin 2", "advanced", bulb_spin_layers((1, 3, 1, 3, 1)), scene_code=508),
    LayeredPreset(19, "Ribbon", "advanced", BULB_RIBBON, scene_code=509),
)
