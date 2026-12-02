"""Exact-profile music parameter semantics, independent of native selectors."""

from __future__ import annotations

import copy
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from math import ceil
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Literal, Self

from .protocol_imports import load_generated_class

if TYPE_CHECKING:
    from .const import ModelProfile


@dataclass(frozen=True, slots=True)
class MusicZone:
    id: str
    mode: str
    parameters: Mapping[str, Any] = field(default_factory=dict)
    palette: tuple[tuple[int, int, int], ...] | None = None
    body: bytes | None = None
    calm: bool | None = None

    def __post_init__(self) -> None:
        if isinstance(self.parameters, Mapping):
            object.__setattr__(self, "parameters", MappingProxyType(copy.deepcopy(dict(self.parameters))))

    def __deepcopy__(self, memo: dict[int, Any]) -> Self:
        return replace(self, parameters=copy.deepcopy(dict(self.parameters), memo))


@dataclass(frozen=True)
class MusicParamSpec:
    key: str
    profile_key: str
    wire_field: str
    kind: Literal["number", "switch", "select"]
    default: int | bool | str
    min_value: int = 0
    max_value: int = 0
    options: tuple[str, ...] = ()
    requires_physical_ic_count: bool = False
    optional: bool = False


@dataclass(frozen=True)
class MusicVariant:
    mode_code: int
    evidence: str
    layout: str | None = None
    template: bytes = b""
    parameters: tuple[MusicParamSpec, ...] = ()
    selector_parameters: tuple[MusicParamSpec, ...] = ()
    supports_style: bool = False
    calm_default: bool = False
    requires_physical_ic_count: bool = False
    uses_physical_ic_geometry: bool = False
    # Semantics are qualified independently of the structural tail type.
    gradient_companions: tuple[int, int] | None = None
    style_companions: tuple[int, int] | None = None
    style_field: str | None = None
    style_values: tuple[int, int] | None = None
    piano_derived_half: bool = False
    direction_values: tuple[tuple[str, int, int], ...] = ()
    palette_bounds: tuple[int, int] | None = None
    supports_fixed_colour: bool = True
    fixed_colour_default: tuple[int, int, int] | None = None
    physical_defaults: str | None = None
    daynight_speed_default: int | None = None


# Layouts whose A3 companion carries the effect's parameters; their selectors omit style and fixed colour.
COMPANION_MUSIC_LAYOUTS = frozenset(
    {
        "music_body",
        "h6076_music_body",
        "h6072_music_body",
        "h607c_music_body",
        "h6099_music_parameters",
        "h6097_music_parameters",
        "h66a0_music_parameters",
        "h1a42_music_parameters",
        "h1ab2_music_parameters",
        "h61f5_music_parameters",
        "h6022_music_body",
        "h7025_music_body",
        "h705a_music_body",
        "h6046_music_body",
        "h1771_music_body",
        "h60b0_music_body",
        "h60b2_music_body",
        "h6181_music_body",
    }
)

H705A_MUSIC_VARIANTS = (
    MusicVariant(5, "H705A selector-only onboard response", supports_fixed_colour=False),
    *(
        MusicVariant(
            code,
            "H705A candidate onboard palette and companion contract",
            "h705a_music_body",
            bytes.fromhex(f"{code:02x}07ff0000ff7f00ffff0000ff000000ff00ffff8b00ff{tail}"),
            (
                MusicParamSpec(
                    "music_direction",
                    "direction",
                    "direction",
                    "select",
                    "clockwise",
                    options=("clockwise", "counterclockwise"),
                ),
            )
            if code in (74, 113)
            else (
                MusicParamSpec("music_hopping_background", "background", "background", "number", 0, 0, 0xFFFFFF),
                MusicParamSpec(
                    "music_hopping_brightness", "relative_brightness", "rel_brightness", "number", 15, 0, 50
                ),
            )
            if code == 72
            else (),
            palette_bounds=bounds,
            supports_fixed_colour=False,
        )
        for code, bounds, tail in (
            (49, (1, 8), "0a6408"),
            (74, (2, 8), "00"),
            (72, (1, 8), "0000000f"),
            (81, (4, 8), ""),
            (113, (1, 8), "00"),
        )
    ),
)

H6139_MUSIC_VARIANTS = (
    MusicVariant(0, "H6139 revision-qualified dynamic selector"),
    MusicVariant(1, "H6139 revision-qualified soft selector"),
    MusicVariant(
        48,
        "H6139 onboard Bloom palette",
        "h6181_music_body",
        bytes.fromhex("3001ff00000a50"),
        supports_style=True,
        style_companions=(80, 20),
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        49,
        "H6139 onboard Radiant palette",
        "h6181_music_body",
        bytes.fromhex("3101ff000005640a"),
        supports_style=True,
        style_companions=(0x0564, 0x1446),
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
)

H6159_MUSIC_VARIANTS = (
    MusicVariant(0, "H6159 revision-qualified dynamic selector"),
    MusicVariant(1, "H6159 revision-qualified soft selector"),
    MusicVariant(
        48,
        "H6159 onboard Bloom palette",
        "h6181_music_body",
        bytes.fromhex("3001ff00000a50"),
        supports_style=True,
        style_companions=(80, 20),
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        49,
        "H6159 onboard Radiant palette",
        "h6181_music_body",
        bytes.fromhex("3101ff000005640a"),
        supports_style=True,
        style_companions=(0x0564, 0x1446),
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
)

H6181_MUSIC_VARIANTS = (
    MusicVariant(0, "H6181 later-revision dynamic selector"),
    MusicVariant(1, "H6181 later-revision soft selector"),
    MusicVariant(
        48,
        "H6181 revision-qualified Bloom palette",
        "h6181_music_body",
        bytes.fromhex("3001ff00000a50"),
        supports_style=True,
        style_companions=(80, 20),
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        49,
        "H6181 revision-qualified Radiant palette",
        "h6181_music_body",
        bytes.fromhex("3101ff000005640a"),
        supports_style=True,
        style_companions=(0x0564, 0x1446),
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
)

H6182_MUSIC_VARIANTS = (
    MusicVariant(0, "H6182 onboard sound response"),
    MusicVariant(1, "H6182 later-controller soft selector"),
    MusicVariant(
        48,
        "H6182 revision-qualified Bloom palette",
        "h6181_music_body",
        bytes.fromhex("3001ff00000a50"),
        supports_style=True,
        style_companions=(80, 20),
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        49,
        "H6182 revision-qualified Radiant palette",
        "h6181_music_body",
        bytes.fromhex("3101ff000005640a"),
        supports_style=True,
        style_companions=(0x0564, 0x1446),
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
)

_H60B2_PALETTE = "07ff0000ff7f00ffff0000ff000000ff00ffff8b00ff"
H60B2_MUSIC_VARIANTS = tuple(
    MusicVariant(
        code,
        "H60B2 candidate onboard palette and companion controls",
        "h60b2_music_body",
        bytes.fromhex(f"{code:02x}{_H60B2_PALETTE}" + ("00" if code in (75, 67) else "00000019" if code == 72 else "")),
        (
            MusicParamSpec("music_hopping_background", "background", "background", "number", 0, 0, 0xFFFFFF),
            MusicParamSpec(
                "music_hopping_brightness", "relative_brightness", "relative_brightness", "number", 25, 1, 100
            ),
        )
        if code == 72
        else (),
        supports_style=code in (75, 67),
        palette_bounds=bounds,
        supports_fixed_colour=False,
    )
    for code, bounds in (
        (131, (1, 8)),
        (75, (1, 8)),
        (72, (1, 8)),
        (99, (2, 8)),
        (81, (4, 8)),
        (73, (1, 8)),
        (67, (2, 8)),
    )
)

_H60B0_PALETTE = "07ff0000ff7f00ffff0000ff000000ff00ffff8b00ff"
H60B0_ZONE_MUSIC_MODES = (
    ("side", ("stippling", "hopping", "flowing_light", "luminous", "vortex", "bloom", "rhythm", "shiny", "disabled")),
    ("ripple", ("bloom", "rhythm", "shiny", "stippling", "disabled")),
)
H60B0_MUSIC_VARIANTS = (
    MusicVariant(
        0,
        "H60B0 disabled custom source",
        "h60b0_music_body",
        bytes.fromhex(f"00{_H60B0_PALETTE}"),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        80,
        "H60B0 custom side palette",
        "h60b0_music_body",
        bytes.fromhex(f"50{_H60B0_PALETTE}"),
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    *(
        MusicVariant(
            code,
            "H60B0 exact-model onboard palette and style",
            "h60b0_music_body",
            bytes.fromhex(f"{code:02x}{_H60B0_PALETTE}" + ("01" if code in (48, 49, 114) else "")),
            supports_style=code in (48, 49),
            calm_default=code in (48, 49),
            palette_bounds=bounds,
            supports_fixed_colour=False,
        )
        for code, bounds in ((131, (1, 8)), (83, (2, 8)), (81, (4, 8)), (48, (2, 8)), (114, (1, 8)), (49, (1, 8)))
    ),
    MusicVariant(
        51,
        "H60B0 physical-IC-qualified Hopping companion",
        "h60b0_music_body",
        bytes.fromhex(f"33{_H60B0_PALETTE}000000196201030614"),
        (
            MusicParamSpec("music_hopping_background", "background", "background", "number", 0, 0, 0xFFFFFF),
            MusicParamSpec(
                "music_hopping_brightness", "relative_brightness", "relative_brightness", "number", 25, 0, 50
            ),
        ),
        requires_physical_ic_count=True,
        physical_defaults="h60b0_hopping",
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        130,
        "H60B0 independent side and ripple music",
        "h60b0_music_body",
        bytes.fromhex(f"823017{_H60B0_PALETTE}018316{_H60B0_PALETTE}"),
        supports_fixed_colour=False,
    ),
)

_H6046_BAR_COLOURS = (
    MusicParamSpec("music_fixed_colour", "fixed_colour", "fixed_colour", "switch", False, optional=True),
    *tuple(
        MusicParamSpec(
            f"music_{bar}_colour", f"{bar}_colour", f"{bar}_colour", "number", 0xFF0000, 0, 0xFFFFFF, optional=True
        )
        for bar in ("left", "right")
    ),
)
H1771_MUSIC_VARIANTS = tuple(
    MusicVariant(
        code,
        "H1771 candidate onboard music palette",
        "h1771_music_body",
        bytes.fromhex(f"{code:02x}07ff0000ff7f00ffff0000ff000000ff00ffff8b00ff" + ("00" if code == 4 else "")),
        supports_style=code == 4,
        calm_default=code == 4,
        palette_bounds=bounds,
        supports_fixed_colour=False,
    )
    for code, bounds in ((4, (1, 8)), (174, (1, 8)), (52, (2, 8)), (72, (1, 8)), (81, (2, 8)), (73, (1, 8)))
)
H6046_MUSIC_VARIANTS = (
    *(
        MusicVariant(
            code,
            "H6046 audited prospective per-bar music selector",
            selector_parameters=_H6046_BAR_COLOURS,
            supports_style=code == 3,
        )
        for code in (5, 3, 8, 9)
    ),
    *(
        MusicVariant(
            code,
            "H6046 audited prospective palette companion",
            "h6046_music_body",
            bytes.fromhex(f"{code:02x}" + palette + "00"),
            palette_bounds=bounds,
            supports_fixed_colour=False,
        )
        for code, palette, bounds in (
            (0x49, "03ff000000ff000000ff", (2, 8)),
            (0x50, "07ff0000ff7f00ffff0000ff000000ff00ffff8b00ff", (1, 8)),
            (0x51, "07ff0000ff7f00ffff0000ff000000ff00ffff8b00ff", (6, 8)),
            (0x52, "07ff0000ff7f00ffff0000ff000000ff00ffff8b00ff", (1, 8)),
        )
    ),
)

H6053_MUSIC_VARIANTS = (
    *(
        MusicVariant(
            code,
            "H6053 independent-bar music selector",
            selector_parameters=_H6046_BAR_COLOURS,
            supports_style=code == 3,
        )
        for code in (5, 3, 8, 9)
    ),
    *(
        MusicVariant(
            code,
            "H6053 onboard music palette",
            "h6046_music_body",
            bytes.fromhex(f"{code:02x}" + palette + "00"),
            palette_bounds=bounds,
            supports_fixed_colour=False,
        )
        for code, palette, bounds in (
            (0x49, "03ff000000ff000000ff", (2, 8)),
            (0x50, "07ff0000ff7f00ffff0000ff000000ff00ffff8b00ff", (1, 8)),
            (0x51, "07ff0000ff7f00ffff0000ff000000ff00ffff8b00ff", (6, 8)),
            (0x52, "07ff0000ff7f00ffff0000ff000000ff00ffff8b00ff", (1, 8)),
        )
    ),
)

# Observed values, not values calculated from logical colour zones or guessed IC counts.
H617A_MUSIC_VARIANTS = (
    MusicVariant(0x03, "H617A qualified selector style", supports_style=True),
    MusicVariant(0x04, "H617A fixed-colour register readback"),
    MusicVariant(0x05, "H617A Energetic has no editor", supports_fixed_colour=False),
    MusicVariant(0x06, "H617A fixed-colour register readback"),
    MusicVariant(
        0x30,
        "H617A Bloom companion",
        "music_body",
        bytes.fromhex("3007ff0000ff7f00ffff0000ff000000ff00ffff8b00ff0a50000000000000"),
        supports_style=True,
        style_companions=(0x50, 0x14),
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x31,
        "H617A Shiny companion",
        "music_body",
        bytes.fromhex("3105ff0000ff7f00ffff0000ff000000ff05640a0000000000000000000000"),
        supports_style=True,
        style_companions=(0x0564, 0x1446),
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x32,
        "H617A qualified Separation presets",
        "music_body",
        bytes.fromhex("3205ff7f00ff0000ffff000000ff00ff0001015e0000000000000000000000"),
        (
            MusicParamSpec("music_separation_point", "point", "point", "number", 1, 1, 5),
            MusicParamSpec(
                "music_separation_gradient", "gradient", "gradient", "switch", True, requires_physical_ic_count=True
            ),
        ),
        gradient_companions=(0x61, 0x5E),
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x33,
        "H617A qualified Hopping presets",
        "music_body",
        bytes.fromhex(
            "3307ff0000ff7f00ffff0000ff000000ff00ffff8b00ffff000032620103020600000000000000000000000000000000"
        ),
        (
            MusicParamSpec("music_hopping_background", "background", "background", "number", 0xFF0000, 0, 0xFFFFFF),
            MusicParamSpec("music_hopping_brightness", "relative_brightness", "rel_brightness", "number", 50, 0, 50),
        ),
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x34,
        "H617A Piano preset; GangQinJian gradient and physical-IC key bounds",
        "music_body",
        bytes.fromhex("3407ff0000ff7f00ffff0000ff000000ff00ffff8b00ff000f0a0407000000"),
        (
            MusicParamSpec(
                "music_piano_key_count", "key_count", "key_count", "number", 15, 8, 15, requires_physical_ic_count=True
            ),
            MusicParamSpec("music_piano_gradient", "gradient", "gradient", "switch", False),
        ),
        piano_derived_half=True,
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x35,
        "H617A qualified Fountain presets; speed pinned to 0x50",
        "music_body",
        bytes.fromhex("3507ff0000ff7f00ffff0000ff000000ff00ffff8b00ff0001055000000000"),
        (
            MusicParamSpec(
                "music_fountain_direction",
                "direction",
                "piece_num",
                "select",
                "clockwise",
                options=("clockwise", "counterclockwise", "two_way"),
                requires_physical_ic_count=True,
            ),
        ),
        direction_values=(("clockwise", 0, 5), ("counterclockwise", 2, 5), ("two_way", 1, 3)),
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x37,
        "H617A qualified Day and Night presets",
        "music_body",
        bytes.fromhex("3707ff0000ff7f00ffff0000ff000000ff00ffff8b00ff010a000000000000"),
        (
            MusicParamSpec(
                "music_daynight_segments",
                "segment_count",
                "piece_count",
                "number",
                1,
                1,
                7,
                requires_physical_ic_count=True,
            ),
            MusicParamSpec("music_daynight_speed", "speed", "speed", "number", 10, 1, 50),
            MusicParamSpec("music_daynight_gradient", "gradient", "gradient", "switch", False),
        ),
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
)


# H617E's pre-R5/R6 qualified presets retain their independent parameter shape.
H617E_MUSIC_VARIANTS = (
    MusicVariant(0x03, "H617E owner-qualified shared music semantics", supports_style=True),
    MusicVariant(
        0x30,
        "H617E owner-qualified shared music semantics",
        "music_body",
        bytes.fromhex("3007ff0000ff7f00ffff0000ff000000ff00ffff8b00ff0a50000000000000"),
        supports_style=True,
        style_companions=(0x50, 0x14),
    ),
    MusicVariant(
        0x31,
        "H617E owner-qualified shared music semantics",
        "music_body",
        bytes.fromhex("3105ff0000ff7f00ffff0000ff000000ff05640a0000000000000000000000"),
        supports_style=True,
        style_companions=(0x0564, 0x1446),
    ),
    MusicVariant(
        0x32,
        "H617E owner-qualified shared music semantics",
        "music_body",
        bytes.fromhex("3205ff7f00ff0000ffff000000ff00ff0001015e0000000000000000000000"),
        (
            MusicParamSpec("music_separation_point", "point", "point", "number", 1, 1, 5),
            MusicParamSpec(
                "music_separation_gradient",
                "gradient",
                "gradient",
                "switch",
                True,
                requires_physical_ic_count=True,
            ),
        ),
        requires_physical_ic_count=True,
        gradient_companions=(0x61, 0x5E),
    ),
    MusicVariant(
        0x33,
        "H617E owner-qualified shared music semantics",
        "music_body",
        bytes.fromhex(
            "3307ff0000ff7f00ffff0000ff000000ff00ffff8b00ffff000032620103020600000000000000000000000000000000"
        ),
        (MusicParamSpec("music_hopping_brightness", "relative_brightness", "rel_brightness", "number", 50, 0, 50),),
        requires_physical_ic_count=True,
    ),
    MusicVariant(
        0x34,
        "H617E owner-qualified shared music semantics",
        "music_body",
        bytes.fromhex("3407ff0000ff7f00ffff0000ff000000ff00ffff8b00ff000f0a0407000000"),
        (
            MusicParamSpec(
                "music_piano_key_count",
                "key_count",
                "key_count",
                "number",
                15,
                8,
                15,
                requires_physical_ic_count=True,
            ),
        ),
        requires_physical_ic_count=True,
        piano_derived_half=True,
    ),
    MusicVariant(
        0x35,
        "H617E owner-qualified shared music semantics",
        "music_body",
        bytes.fromhex("3507ff0000ff7f00ffff0000ff000000ff00ffff8b00ff0001055000000000"),
        (
            MusicParamSpec(
                "music_fountain_direction",
                "direction",
                "piece_num",
                "select",
                "clockwise",
                options=("clockwise", "counterclockwise", "two_way"),
                requires_physical_ic_count=True,
            ),
        ),
        requires_physical_ic_count=True,
        direction_values=(("clockwise", 0, 5), ("counterclockwise", 2, 5), ("two_way", 1, 3)),
    ),
    MusicVariant(
        0x37,
        "H617E owner-qualified shared music semantics",
        "music_body",
        bytes.fromhex("3707ff0000ff7f00ffff0000ff000000ff00ffff8b00ff010a000000000000"),
        (
            MusicParamSpec(
                "music_daynight_segments",
                "segment_count",
                "piece_count",
                "number",
                1,
                1,
                7,
                requires_physical_ic_count=True,
            ),
            MusicParamSpec("music_daynight_speed", "speed", "speed", "number", 10, 1, 50),
            MusicParamSpec("music_daynight_gradient", "gradient", "gradient", "switch", False),
        ),
        requires_physical_ic_count=True,
    ),
)

H617F_MUSIC_VARIANTS = tuple(
    replace(
        variant,
        evidence=variant.evidence.replace("H617A ", "H617F "),
        requires_physical_ic_count=True,
    )
    if variant.mode_code in (0x32, 0x33, 0x34, 0x35, 0x37)
    else replace(variant, evidence=variant.evidence.replace("H617A ", "H617F "))
    for variant in H617A_MUSIC_VARIANTS
)


# H6099 music bodies: unpadded, not H617A templates.
_H6099_PALETTE = "07ff0000ff7f00ffff0000ff000000ff00ffff8b00ff"
H6099_MUSIC_VARIANTS = (
    MusicVariant(3, "H6099 Rhythm legacy selector", supports_style=True),
    MusicVariant(4, "H6099 Spectrum legacy selector"),
    MusicVariant(5, "H6099 legacy Energetic selector; new-detail upload path unresolved"),
    MusicVariant(6, "H6099 Rolling legacy selector"),
    MusicVariant(
        0x30,
        "H6099 ZhanFang music mode",
        "h6099_music_parameters",
        bytes.fromhex("30" + _H6099_PALETTE + "0a50"),
        supports_style=True,
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x31,
        "H6099 CuiCan music mode",
        "h6099_music_parameters",
        bytes.fromhex("31" + _H6099_PALETTE + "05640a"),
        supports_style=True,
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x32,
        "H6099 FenLi music mode",
        "h6099_music_parameters",
        bytes.fromhex("32" + _H6099_PALETTE + "030061"),
        (
            MusicParamSpec("music_separation_point", "point", "point", "number", 3, 1, 5),
            MusicParamSpec("music_separation_gradient", "gradient", "gradient", "switch", False),
        ),
        requires_physical_ic_count=True,
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x33,
        "H6099 YueDong music mode; the no-colour marker is RGB 1,1,1",
        "h6099_music_parameters",
        bytes.fromhex("33" + _H6099_PALETTE + "010101196201030000"),
        (
            MusicParamSpec("music_hopping_background", "background", "background", "number", 0x010101, 0, 0xFFFFFF),
            MusicParamSpec("music_hopping_brightness", "relative_brightness", "rel_brightness", "number", 25, 0, 50),
        ),
        requires_physical_ic_count=True,
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x34,
        "H6099 GangQinJian music mode",
        "h6099_music_parameters",
        bytes.fromhex("34" + _H6099_PALETTE + "0000000000"),
        (
            MusicParamSpec("music_piano_key_count", "key_count", "key_count", "number", 0),
            MusicParamSpec("music_piano_gradient", "gradient", "gradient", "switch", False),
        ),
        requires_physical_ic_count=True,
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x35,
        "H6099 DuiJi music mode",
        "h6099_music_parameters",
        bytes.fromhex("35" + _H6099_PALETTE + "01000000"),
        (
            MusicParamSpec(
                "music_fountain_direction",
                "direction",
                "start_point",
                "select",
                "two_way",
                options=("clockwise", "counterclockwise", "two_way"),
            ),
        ),
        requires_physical_ic_count=True,
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x37,
        "H6099 case 55: default piece retained, UI indices 0/1 used as speed/fade",
        "h6099_music_parameters",
        bytes.fromhex("37" + _H6099_PALETTE + "000000"),
        # The piece is never set and UI index 2 is ignored. Do not advertise those controls.
        requires_physical_ic_count=True,
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
)

_H6097_PALETTE = "07ff0000ff7f00ffff0000ff000000ff00ffff8b00ff"
H6097_MUSIC_VARIANTS = (
    MusicVariant(3, "H6097 candidate classic Rhythm selector", supports_style=True),
    MusicVariant(4, "H6097 candidate classic Spectrum selector"),
    MusicVariant(
        5,
        "H6097 candidate Energetic companion; parameter meaning unqualified",
        "h6097_music_parameters",
        bytes.fromhex("05" + _H6097_PALETTE + "0100"),
        supports_fixed_colour=False,
    ),
    MusicVariant(6, "H6097 candidate classic Rolling selector"),
    MusicVariant(
        0x30,
        "H6097 candidate Bloom companion",
        "h6097_music_parameters",
        bytes.fromhex("30" + _H6097_PALETTE + "0a50"),
        supports_style=True,
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x31,
        "H6097 candidate Shiny companion",
        "h6097_music_parameters",
        bytes.fromhex("31" + _H6097_PALETTE + "05640a"),
        supports_style=True,
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x32,
        "H6097 candidate Separation companion",
        "h6097_music_parameters",
        bytes.fromhex("32" + _H6097_PALETTE + "030061"),
        (
            MusicParamSpec("music_separation_point", "point", "point", "number", 3, 1, 5),
            MusicParamSpec("music_separation_gradient", "gradient", "gradient", "switch", False),
        ),
        requires_physical_ic_count=True,
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x33,
        "H6097 candidate Hopping companion",
        "h6097_music_parameters",
        bytes.fromhex("33" + _H6097_PALETTE + "010101196201030000"),
        (
            MusicParamSpec("music_hopping_background", "background", "background", "number", 0x010101, 0, 0xFFFFFF),
            MusicParamSpec("music_hopping_brightness", "relative_brightness", "rel_brightness", "number", 25, 0, 50),
        ),
        requires_physical_ic_count=True,
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x34,
        "H6097 candidate Piano Keys companion",
        "h6097_music_parameters",
        bytes.fromhex("34" + _H6097_PALETTE + "0000000000"),
        (
            MusicParamSpec("music_piano_key_count", "key_count", "key_count", "number", 0),
            MusicParamSpec("music_piano_gradient", "gradient", "gradient", "switch", False),
        ),
        requires_physical_ic_count=True,
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x35,
        "H6097 candidate Fountain companion",
        "h6097_music_parameters",
        bytes.fromhex("35" + _H6097_PALETTE + "01000000"),
        (
            MusicParamSpec(
                "music_fountain_direction",
                "direction",
                "start_point",
                "select",
                "two_way",
                options=("clockwise", "counterclockwise", "two_way"),
            ),
        ),
        requires_physical_ic_count=True,
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x37,
        "H6097 candidate Day and Night companion; conflicting editor indices are not exposed",
        "h6097_music_parameters",
        bytes.fromhex("37" + _H6097_PALETTE + "000000"),
        requires_physical_ic_count=True,
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
)

# H66A0 music modes.
H66A0_MUSIC_VARIANTS = (
    *(
        replace(
            variant,
            evidence=variant.evidence.replace("H6099 ", "H66A0 "),
            layout="h66a0_music_parameters" if variant.layout == "h6099_music_parameters" else variant.layout,
        )
        for variant in H6099_MUSIC_VARIANTS
        if variant.mode_code in (3, 4, 5, 6, 0x30, 0x32, 0x33, 0x34, 0x35)
    ),
    MusicVariant(
        0x37,
        "H66A0 ZhouYe music mode",
        "h66a0_music_parameters",
        bytes.fromhex("37" + _H6099_PALETTE + "0d1400"),
        (
            MusicParamSpec(
                "music_daynight_segments",
                "segment_count",
                "piece_count",
                "number",
                13,
                1,
                18,
                requires_physical_ic_count=True,
            ),
            MusicParamSpec("music_daynight_speed", "speed", "speed", "number", 20, 1, 50),
            MusicParamSpec("music_daynight_gradient", "gradient", "gradient", "switch", False),
        ),
        requires_physical_ic_count=True,
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x84,
        "H66A0 ShuiHua music mode",
        "h66a0_music_parameters",
        bytes.fromhex("84" + _H6099_PALETTE),
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x85,
        "H66A0 music mode",
        "h66a0_music_parameters",
        bytes.fromhex("85" + _H6099_PALETTE),
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x55,
        "H66A0 Caihui music mode",
        "h66a0_music_parameters",
        bytes.fromhex("55" + _H6099_PALETTE + "01"),
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0xA9,
        "H66A0 JiePai music mode",
        "h66a0_music_parameters",
        bytes.fromhex("a9" + _H6099_PALETTE + "0100"),
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x78,
        "H66A0 Windmill music mode",
        "h66a0_music_parameters",
        bytes.fromhex("78" + _H6099_PALETTE),
        palette_bounds=(2, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x53,
        "H66A0 FlowingLight music mode",
        "h66a0_music_parameters",
        bytes.fromhex("53" + _H6099_PALETTE + "01"),
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
)

# H1A42 music modes, hardware sweep.
H1A42_MUSIC_VARIANTS = (
    *(
        replace(
            variant,
            evidence=variant.evidence.replace("H6099 ", "H1A42 "),
        )
        for variant in H6099_MUSIC_VARIANTS
        if variant.mode_code in (3, 4, 5, 6)
    ),
    MusicVariant(
        0x30,
        "H1A42 Bloom companion",
        "h1a42_music_parameters",
        bytes.fromhex("30" + _H6099_PALETTE + "0a50"),
        supports_style=True,
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x31,
        "H1A42 Shiny companion",
        "h1a42_music_parameters",
        bytes.fromhex("31" + _H6099_PALETTE + "05640a"),
        supports_style=True,
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x32,
        "H1A42 Separation companion",
        "h1a42_music_parameters",
        bytes.fromhex("32" + _H6099_PALETTE + "030061"),
        (
            MusicParamSpec("music_separation_point", "point", "point", "number", 3, 1, 5),
            MusicParamSpec(
                "music_separation_gradient",
                "gradient",
                "gradient",
                "switch",
                False,
                requires_physical_ic_count=True,
            ),
        ),
        requires_physical_ic_count=True,
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x33,
        "H1A42 Hopping companion",
        "h1a42_music_parameters",
        bytes.fromhex("33" + _H6099_PALETTE + "010101196201030205"),
        (
            MusicParamSpec("music_hopping_background", "background", "background", "number", 0x010101, 0, 0xFFFFFF),
            MusicParamSpec("music_hopping_brightness", "relative_brightness", "rel_brightness", "number", 25, 0, 50),
        ),
        requires_physical_ic_count=True,
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x07,
        "H1A42 Piano companion",
        "h1a42_music_parameters",
        bytes.fromhex("07" + _H6099_PALETTE + "00090a0304"),
        (
            MusicParamSpec(
                "music_piano_key_count",
                "key_count",
                "key_count",
                "number",
                9,
                6,
                12,
                requires_physical_ic_count=True,
            ),
            MusicParamSpec("music_piano_gradient", "gradient", "gradient", "switch", False),
        ),
        requires_physical_ic_count=True,
        piano_derived_half=True,
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x35,
        "H1A42 Fountain companion",
        "h1a42_music_parameters",
        bytes.fromhex("35" + _H6099_PALETTE + "01010350"),
        (
            MusicParamSpec(
                "music_fountain_direction",
                "direction",
                "start_point",
                "select",
                "two_way",
                options=("clockwise", "counterclockwise", "two_way"),
                requires_physical_ic_count=True,
            ),
        ),
        requires_physical_ic_count=True,
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x37,
        "H1A42 Day and Night companion",
        "h1a42_music_parameters",
        bytes.fromhex("37" + _H6099_PALETTE + "060a00"),
        (
            MusicParamSpec(
                "music_daynight_segments",
                "segment_count",
                "piece_count",
                "number",
                6,
                1,
                6,
                requires_physical_ic_count=True,
            ),
            MusicParamSpec("music_daynight_speed", "speed", "speed", "number", 10, 1, 50),
            MusicParamSpec("music_daynight_gradient", "gradient", "gradient", "switch", False),
        ),
        requires_physical_ic_count=True,
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x84,
        "H1A42 ShuiHua music mode",
        "h1a42_music_parameters",
        bytes.fromhex("84" + _H6099_PALETTE),
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x85,
        "H1A42 TanHuang music mode",
        "h1a42_music_parameters",
        bytes.fromhex("85" + _H6099_PALETTE),
        palette_bounds=(2, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x92,
        "H1A42 FeiDieUFO music mode",
        "h1a42_music_parameters",
        bytes.fromhex("92" + _H6099_PALETTE),
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0xA3,
        "H1A42 YouDong music mode",
        "h1a42_music_parameters",
        bytes.fromhex("a3" + _H6099_PALETTE),
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x51,
        "H1A42 Meteor music mode",
        "h1a42_music_parameters",
        bytes.fromhex("51" + _H6099_PALETTE),
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
)

H1AB2_MUSIC_VARIANTS = (
    MusicVariant(3, "H1AB2 Rhythm selector", supports_style=True),
    MusicVariant(4, "H1AB2 Spectrum selector"),
    MusicVariant(5, "H1AB2 Energetic selector"),
    MusicVariant(6, "H1AB2 Rolling selector"),
    MusicVariant(
        0x30,
        "H1AB2 Bloom counted palette and dynamic/calm speeds",
        "h1ab2_music_parameters",
        bytes.fromhex("30" + _H6099_PALETTE + "0a50"),
        supports_style=True,
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x31,
        "H1AB2 Shiny counted palette and dynamic/calm levels",
        "h1ab2_music_parameters",
        bytes.fromhex("31" + _H6099_PALETTE + "05640a"),
        supports_style=True,
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x32,
        "H1AB2 Separation point, gradient and geometry companion",
        "h1ab2_music_parameters",
        bytes.fromhex("32" + _H6099_PALETTE + "030063"),
        (
            MusicParamSpec("music_separation_point", "point", "point", "number", 3, 1, 5),
            MusicParamSpec("music_separation_gradient", "gradient", "gradient", "switch", False),
        ),
        requires_physical_ic_count=True,
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x33,
        "H1AB2 Hopping background, relative level and installed-IC geometry",
        "h1ab2_music_parameters",
        bytes.fromhex("33" + _H6099_PALETTE + "010101196201030000"),
        (
            MusicParamSpec("music_hopping_background", "background", "background", "number", 0x010101, 0, 0xFFFFFF),
            MusicParamSpec("music_hopping_brightness", "relative_brightness", "rel_brightness", "number", 25, 0, 50),
        ),
        requires_physical_ic_count=True,
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x07,
        "H1AB2 Piano Keys uses selector 07 with counted palette and native key geometry",
        "h1ab2_music_parameters",
        bytes.fromhex("07" + _H6099_PALETTE + "0000000000"),
        (
            MusicParamSpec("music_piano_key_count", "key_count", "key_count", "number", 0),
            MusicParamSpec("music_piano_gradient", "gradient", "gradient", "switch", False),
        ),
        requires_physical_ic_count=True,
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x35,
        "H1AB2 Fountain direction and installed-IC geometry",
        "h1ab2_music_parameters",
        bytes.fromhex("35" + _H6099_PALETTE + "01000000"),
        (
            MusicParamSpec(
                "music_fountain_direction",
                "direction",
                "start_point",
                "select",
                "two_way",
                options=("clockwise", "counterclockwise", "two_way"),
            ),
        ),
        requires_physical_ic_count=True,
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x37,
        "H1AB2 Day and Night piece count, speed and gradient",
        "h1ab2_music_parameters",
        bytes.fromhex("37" + _H6099_PALETTE + "073200"),
        (
            MusicParamSpec(
                "music_daynight_segments",
                "segment_count",
                "piece_count",
                "number",
                7,
                1,
                10,
                requires_physical_ic_count=True,
            ),
            MusicParamSpec("music_daynight_speed", "speed", "speed", "number", 50, 1, 100),
            MusicParamSpec("music_daynight_gradient", "gradient", "gradient", "switch", False),
        ),
        requires_physical_ic_count=True,
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
        daynight_speed_default=50,
    ),
    *(
        MusicVariant(
            code,
            f"H1AB2 {name} counted palette",
            "h1ab2_music_parameters",
            bytes.fromhex(f"{code:02x}" + _H6099_PALETTE),
            palette_bounds=(1, 8),
            supports_fixed_colour=False,
        )
        for code, name in ((0x84, "Splash"), (0xA3, "Orbit"), (0x92, "Ripple"), (0x85, "Spring"), (0x51, "Meteor"))
    ),
)

# H61F5 music modes, hardware sweep.
H61F5_MUSIC_VARIANTS = (
    *(
        replace(
            variant,
            evidence=(
                "H61F5 Energetic legacy selector"
                if variant.mode_code == 5
                else variant.evidence.replace("H6099 ", "H61F5 ")
            ),
            layout="h61f5_music_parameters" if variant.layout == "h6099_music_parameters" else variant.layout,
        )
        for variant in H6099_MUSIC_VARIANTS
        if variant.mode_code in (3, 4, 5, 6, 0x30, 0x31, 0x32, 0x33, 0x34, 0x35)
    ),
    MusicVariant(
        0x37,
        "H61F5 ZhouYe music mode",
        "h61f5_music_parameters",
        bytes.fromhex("37" + _H6099_PALETTE + "071400"),
        (
            MusicParamSpec(
                "music_daynight_segments",
                "segment_count",
                "piece_count",
                "number",
                7,
                1,
                10,
                requires_physical_ic_count=True,
            ),
            MusicParamSpec("music_daynight_speed", "speed", "speed", "number", 20, 1, 50),
            MusicParamSpec("music_daynight_gradient", "gradient", "gradient", "switch", False),
        ),
        requires_physical_ic_count=True,
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x84,
        "H61F5 ShuiHua music mode",
        "h61f5_music_parameters",
        bytes.fromhex("84" + _H6099_PALETTE),
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x85,
        "H61F5 TanHuang music mode",
        "h61f5_music_parameters",
        bytes.fromhex("85" + _H6099_PALETTE),
        palette_bounds=(2, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x8B,
        "H61F5 LiuYing music mode",
        "h61f5_music_parameters",
        bytes.fromhex("8b" + _H6099_PALETTE),
        palette_bounds=(4, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x92,
        "H61F5 FeiDieUFO music mode",
        "h61f5_music_parameters",
        bytes.fromhex("92" + _H6099_PALETTE),
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0xA3,
        "H61F5 YouDong music mode",
        "h61f5_music_parameters",
        bytes.fromhex("a3" + _H6099_PALETTE),
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
)

H61E5_MUSIC_VARIANTS = tuple(
    replace(variant, evidence=variant.evidence.replace("H61F5 ", "H61E5 ")) for variant in H61F5_MUSIC_VARIANTS[:11]
)

# The RGBIC music modes share these named palette/tail encodings;
# its Day/Night indices and Piano defaults differ from H6099 and are explicit.
H6102_MUSIC_VARIANTS = (
    MusicVariant(5, "RGBIC basic Energetic", supports_fixed_colour=False),
    MusicVariant(3, "RGBIC basic Rhythm", supports_style=True),
    MusicVariant(4, "RGBIC basic Spectrum"),
    MusicVariant(6, "RGBIC basic Rolling"),
    *(
        replace(
            variant,
            evidence="H6102 RGBIC music mode, palette/tail shared with H6099",
            physical_defaults="rgbic",
            parameters=tuple(
                replace(
                    spec,
                    requires_physical_ic_count=(variant.mode_code, spec.profile_key)
                    in {(0x32, "gradient"), (0x34, "key_count"), (0x35, "direction")},
                )
                for spec in variant.parameters
            ),
        )
        for variant in H6099_MUSIC_VARIANTS
        if variant.mode_code in (0x30, 0x31, 0x32, 0x33, 0x34, 0x35)
    ),
    MusicVariant(
        0x37,
        "H6102 RGBIC music mode",
        "music_body",
        bytes.fromhex("37" + _H6099_PALETTE + "071400"),
        (
            MusicParamSpec(
                "music_daynight_segments",
                "segment_count",
                "piece_count",
                "number",
                7,
                1,
                7,
                requires_physical_ic_count=True,
            ),
            MusicParamSpec("music_daynight_speed", "speed", "speed", "number", 20, 1, 100),
            MusicParamSpec("music_daynight_gradient", "gradient", "gradient", "switch", False),
        ),
        requires_physical_ic_count=True,
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
        physical_defaults="rgbic",
    ),
)

# H6125 pact 1 reaches the same RGBIC music encodings as H6102 through the
# DreamColor route; only the selector submode differs, and the transform owns that.
H6125_MUSIC_VARIANTS = H6102_MUSIC_VARIANTS
H6127_MUSIC_VARIANTS = tuple(
    replace(variant, evidence="H6127 revision-qualified RGBIC onboard music") for variant in H6102_MUSIC_VARIANTS
)
H6117_MUSIC_VARIANTS = tuple(
    replace(variant, evidence="H6117 RGBIC compatibility hypothesis") for variant in H6102_MUSIC_VARIANTS
)


# H617C uses the same RGBIC music encodings through music_body so legacy
# zero-padded H617C recovery bodies and newly authored bodies both validate.
def _dreamcolor_music_variants(model: str) -> tuple[MusicVariant, ...]:
    return tuple(
        replace(
            variant,
            evidence=f"{model} RGBIC palette and physical-IC parameter contract",
            layout="music_body" if variant.layout == "h6099_music_parameters" else variant.layout,
            style_companions=(0x50, 0x14)
            if variant.mode_code == 0x30
            else (0x0564, 0x1446)
            if variant.mode_code == 0x31
            else variant.style_companions,
            gradient_companions=(99, 98) if variant.mode_code == 0x32 else variant.gradient_companions,
            piano_derived_half=True if variant.mode_code == 0x34 else variant.piano_derived_half,
            direction_values=(("clockwise", 0, 5), ("counterclockwise", 2, 5), ("two_way", 1, 3))
            if variant.mode_code == 0x35
            else variant.direction_values,
            parameters=tuple(
                replace(spec, wire_field="piece_num")
                if variant.mode_code == 0x35 and spec.profile_key == "direction"
                else spec
                for spec in variant.parameters
            ),
        )
        for variant in H6102_MUSIC_VARIANTS
    )


H617C_MUSIC_VARIANTS = _dreamcolor_music_variants("H617C")
_H6022_PALETTE = "07ff0000ff7f00ffff0000ff000000ff00ffff8b00ff"


def _h6022_music_parameters(code: int) -> tuple[MusicParamSpec, ...]:
    parameters = []
    if code in (84, 99, 85, 51, 100):
        parameters.append(MusicParamSpec("music_gradient", "gradient", "gradient", "switch", code != 51))
    if code in (99, 100, 101):
        horizontal = code == 101
        parameters.append(
            MusicParamSpec(
                "music_direction",
                "direction",
                "direction",
                "select",
                "left" if horizontal else "up",
                options=("left", "right") if horizontal else ("up", "down"),
            )
        )
    return tuple(parameters)


H6022_MUSIC_VARIANTS = tuple(
    MusicVariant(
        code,
        "H6022 exact onboard music mode",
        "h6022_music_body",
        bytes.fromhex(f"{code:02x}{_H6022_PALETTE}{tail}"),
        _h6022_music_parameters(code),
        palette_bounds=bounds,
        supports_style=code in (57, 56),
        calm_default=code in (57, 56),
        style_field="style" if code in (57, 56) else None,
        style_values=(0, 1) if code in (57, 56) else None,
        supports_fixed_colour=False,
    )
    for code, bounds, tail in (
        (57, (1, 8), "0100"),
        (56, (1, 8), "0100"),
        (84, (3, 8), "0100"),
        (99, (2, 8), "010000"),
        (85, (2, 8), "0100"),
        (51, (1, 8), "0019"),
        (100, (2, 8), "010000"),
        (101, (1, 8), "00"),
    )
)
H618A_MUSIC_VARIANTS = tuple(
    replace(
        variant,
        parameters=tuple(
            replace(spec, default=10) if variant.mode_code == 0x37 and spec.profile_key == "speed" else spec
            for spec in variant.parameters
        ),
    )
    for variant in _dreamcolor_music_variants("H618A")
)
H619A_MUSIC_VARIANTS = tuple(
    replace(
        variant,
        parameters=tuple(
            replace(spec, default=10) if variant.mode_code == 0x37 and spec.profile_key == "speed" else spec
            for spec in variant.parameters
        ),
    )
    for variant in _dreamcolor_music_variants("H619A")
)

_H6076_MODE = load_generated_class("h6076_music_write", "H6076MusicWrite").MusicMode
# The default seven-colour palette; the evidence-backed Torch body carries it unchanged.
_H6076_PALETTE = "ff0000ff7f00ffff0000ff000000ff00ffff8b00ff"


def _h6076_body(mode: int, tail: str = "") -> bytes:
    return bytes((mode, 7)) + bytes.fromhex(_H6076_PALETTE + tail)


# Pre-1.02.00 firmware (legacy music mode) supports the 6 selector-only modes; Energetic is auto-colour only.
H6076_LEGACY_MUSIC_VARIANTS = (
    MusicVariant(int(_H6076_MODE.energetic), "H6076 legacy Energetic: auto-colour only", supports_fixed_colour=False),
    *(
        MusicVariant(int(mode), f"H6076 {mode.name}: fixed-colour flag and RGB in the selector; {evidence}")
        for mode, evidence in (
            (_H6076_MODE.bounce, "evidence and reconstruction"),
            (_H6076_MODE.hopping, "evidence and reconstruction"),
            (_H6076_MODE.beat, "evidence and reconstruction"),
            (_H6076_MODE.spray, "evidence and reconstruction"),
        )
    ),
    MusicVariant(int(_H6076_MODE.rhythm), "H6076 evidence and reconstruction: Dynamic/Calm byte", supports_style=True),
)

# Legacy selectors keep their parameters in the selector; companion-backed effects upload an A3 body first.
H6076_MUSIC_VARIANTS = (
    *(
        MusicVariant(int(mode), f"H6076 {mode.name}: fixed-colour flag and RGB in the selector; {evidence}")
        for mode, evidence in (
            (_H6076_MODE.energetic, "evidence-backed"),
            (_H6076_MODE.bounce, "evidence and reconstruction"),
            (_H6076_MODE.hopping, "evidence and reconstruction"),
            (_H6076_MODE.beat, "evidence and reconstruction"),
            (_H6076_MODE.spray, "evidence and reconstruction"),
        )
    ),
    MusicVariant(int(_H6076_MODE.rhythm), "H6076 evidence and reconstruction: Dynamic/Calm byte", supports_style=True),
    MusicVariant(
        int(_H6076_MODE.separation),
        "H6076 evidence: default Separation companion, point 2 and gradient off",
        "h6076_music_body",
        _h6076_body(int(_H6076_MODE.separation), "020061"),
        (
            MusicParamSpec("music_separation_point", "point", "point", "number", 2, 1, 3),
            MusicParamSpec(
                "music_separation_gradient",
                "gradient",
                "gradient",
                "switch",
                False,
                requires_physical_ic_count=True,
            ),
        ),
        palette_bounds=(2, 8),
        gradient_companions=(0x61, 0x5E),
        supports_fixed_colour=False,
        uses_physical_ic_geometry=True,
    ),
    *(
        MusicVariant(
            int(mode),
            f"H6076 {mode.name} default companion; {evidence}",
            "h6076_music_body",
            _h6076_body(int(mode)),
            palette_bounds=bounds,
            supports_fixed_colour=False,
        )
        for mode, bounds, evidence in (
            (_H6076_MODE.torch, (1, 8), "evidence-backed"),
            (_H6076_MODE.skittles, (2, 8), "reconstruction and reporter LAN replay"),
            (_H6076_MODE.candy_crush, (3, 8), "reconstruction and reporter LAN replay"),
            (_H6076_MODE.fusion, (2, 8), "reconstruction and reporter LAN replay"),
            (_H6076_MODE.shiny, (4, 8), "reconstruction and reporter LAN replay"),
        )
    ),
)

H6072_LEGACY_MUSIC_VARIANTS = tuple(
    replace(variant, evidence="H6072 candidate legacy selector parameters") for variant in H6076_LEGACY_MUSIC_VARIANTS
)

H6072_MUSIC_VARIANTS = tuple(
    replace(
        variant,
        evidence="H6072 candidate onboard music parameters",
        layout="h6072_music_body" if variant.layout else None,
        template=_h6076_body(variant.mode_code, "020063")
        if variant.mode_code == int(_H6076_MODE.separation)
        else variant.template,
        gradient_companions=(0x63, 0x62)
        if variant.mode_code == int(_H6076_MODE.separation)
        else variant.gradient_companions,
    )
    for variant in H6076_MUSIC_VARIANTS
)


def h607c_music_variants(main_ic_count: int, base_ic_count: int) -> tuple[MusicVariant, ...]:
    from .h607c_effects import music_template
    from .protocol_core import H607cMusicWrite

    mode = H607cMusicWrite.MusicMode
    palette = ((255, 0, 0), (255, 127, 0), (255, 255, 0), (0, 255, 0), (0, 0, 255), (0, 255, 255), (139, 0, 255))
    variants = [
        MusicVariant(
            int(code),
            "H607C candidate native palette and preserved parameters",
            "h607c_music_body",
            music_template(code, palette, unknown, ic_count=main_ic_count),
            palette_bounds=bounds,
            supports_fixed_colour=False,
        )
        for code, bounds, unknown in (
            (mode.touching, (2, 8), b"\x01"),
            (mode.rhythm, (2, 8), b"\x00\x01\x00"),
            (mode.fusion, (2, 8), b""),
            (mode.luminous, (4, 8), b"\x03\x00"),
            (mode.fantasy, (1, 8), b""),
            (mode.stippling, (1, 8), b""),
            (mode.splash, (1, 8), b""),
            (mode.spring, (2, 8), b""),
        )
    ]
    variants.append(
        MusicVariant(
            int(mode.hopping),
            "H607C candidate physical-zone Hopping parameters",
            "h607c_music_body",
            music_template(mode.hopping, palette, ic_count=main_ic_count),
            parameters=(
                MusicParamSpec("music_background", "background", "background", "number", 0, 0, 0xFFFFFF),
                MusicParamSpec(
                    "music_background_brightness", "relative_brightness", "background_brightness", "number", 25, 0, 50
                ),
            ),
            requires_physical_ic_count=True,
            palette_bounds=(1, 8),
            supports_fixed_colour=False,
        )
    )
    variants.append(
        MusicVariant(
            int(mode.paired),
            "H607C candidate independent pole/base music",
            "h607c_music_body",
            music_template(
                mode.paired,
                zones=(
                    (mode.hopping, palette, b"", main_ic_count),
                    (mode.rhythm, palette, b"\x00\x01\x00", base_ic_count),
                ),
            ),
            supports_fixed_colour=False,
        )
    )
    return tuple(variants)


H7020_MUSIC_VARIANTS = (
    MusicVariant(
        0x03,
        "H7020 qualified Rhythm selector response",
        selector_parameters=(
            MusicParamSpec(
                "music_rhythm_response",
                "response",
                "rhythm_response",
                "select",
                "soft",
                options=("dynamic", "soft"),
            ),
        ),
    ),
    MusicVariant(0x04, "H7020 qualified Spectrum selector"),
    MusicVariant(0x05, "H7020 qualified Energetic selector"),
    MusicVariant(0x06, "H7020 qualified Rolling selector"),
)


_H7025_PALETTE = "ff0000ff7f00ffff0000ff000000ff00ffff8b00ff"

H7025_MUSIC_VARIANTS = (
    MusicVariant(0x03, "H7025 explicit Rhythm selector, calm flag and one optional fixed RGB", supports_style=True),
    *(
        MusicVariant(
            mode,
            "H7025 colour-only music producer; three trailing body bytes",
            "h7025_music_body",
            bytes.fromhex(f"{mode:02x}07{_H7025_PALETTE}000000"),
            palette_bounds=(1, 8),
            supports_fixed_colour=False,
        )
        for mode in (0x8E, 0x8F)
    ),
    MusicVariant(
        0x59,
        "H7025 Flow: direction, 1..3 groups and five ICs per group",
        "h7025_music_body",
        bytes.fromhex(f"5907{_H7025_PALETTE}000205"),
        (
            MusicParamSpec(
                "music_flow_direction",
                "direction",
                "direction",
                "select",
                "clockwise",
                options=("clockwise", "counterclockwise"),
            ),
            MusicParamSpec("music_flow_groups", "group_count", "group_count", "number", 2, 1, 3),
        ),
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x98,
        "H7025 Star: background RGB; final distance byte preserved without a brightness interpretation",
        "h7025_music_body",
        bytes.fromhex(f"9807{_H7025_PALETTE}0000ff03"),
        (MusicParamSpec("music_star_background", "background", "background", "number", 0x0000FF, 0, 0xFFFFFF),),
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x48,
        "H7025 Hopping producer and background/brightness replay",
        "h7025_music_body",
        bytes.fromhex(f"4807{_H7025_PALETTE}010101030000"),
        (
            MusicParamSpec("music_hopping_background", "background", "background", "number", 0x010101, 0, 0xFFFFFF),
            MusicParamSpec("music_hopping_brightness", "relative_brightness", "rel_brightness", "number", 3, 1, 50),
        ),
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x5A,
        "H7025 Rolling direction choices; not a speed parameter",
        "h7025_music_body",
        bytes.fromhex(f"5a07{_H7025_PALETTE}080000"),
        (
            MusicParamSpec(
                "music_rolling_direction",
                "direction",
                "direction",
                "select",
                "spread",
                options=("left", "right", "spread"),
            ),
        ),
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x37,
        "H7025 Day and Night: 1..3 pieces; reported default 03 0a 00",
        "h7025_music_body",
        bytes.fromhex(f"3707{_H7025_PALETTE}030a00"),
        (MusicParamSpec("music_daynight_segments", "segment_count", "piece_count", "number", 3, 1, 3),),
        palette_bounds=(1, 8),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x34,
        "H7025 Piano tail 00 05 0a 04 04; palette is limited to five and gradient stays off",
        "h7025_music_body",
        bytes.fromhex("3405ff0000ff7f00ffff0000ff000000ff00050a0404"),
        palette_bounds=(1, 5),
        supports_fixed_colour=False,
    ),
    MusicVariant(
        0x5D,
        "H7025 Separation direction choices and two trailing body bytes",
        "h7025_music_body",
        bytes.fromhex(f"5d07{_H7025_PALETTE}080000"),
        (
            MusicParamSpec(
                "music_separation_direction",
                "direction",
                "direction",
                "select",
                "spread",
                options=("left", "right", "spread", "gather"),
            ),
        ),
        palette_bounds=(2, 8),
        supports_fixed_colour=False,
    ),
)


def music_variant(profile: ModelProfile, mode_code: int) -> MusicVariant | None:
    variant = next((variant for variant in profile.music_variants if variant.mode_code == mode_code), None)
    ic = profile.physical_ic_count
    if (
        variant
        and any(spec.profile_key == "key_count" for spec in variant.parameters)
        and ic is not None
        and (variant.requires_physical_ic_count or any(spec.requires_physical_ic_count for spec in variant.parameters))
    ):
        minimum, maximum = (ceil(ic / 2), ic) if ic < 30 else (9, max(9, ceil(ic * 3 / 5)))
        default = ceil(ic * 3 / 4) if ic < 30 else ceil(ic * 3 / 10)
        if variant.physical_defaults == "rgbic":
            default = ic * 3 // 4 if ic < 30 else 15
        if variant.physical_defaults != "rgbic" and (
            variant.layout == "music_body" or int(variant.parameters[0].default) > 0
        ):
            default = max(minimum, min(maximum, int(variant.parameters[0].default)))
        variant = replace(
            variant,
            parameters=(
                replace(variant.parameters[0], default=default, min_value=minimum, max_value=maximum),
                *variant.parameters[1:],
            ),
        )
    if variant and mode_code == 0x37 and variant.requires_physical_ic_count and variant.parameters and ic is not None:
        max_value = max(1, ic // 2) if ic < 30 else ceil(ic / 5)
        default = max(1, ic // 2) if ic < 30 else ceil(ic * 7 / 50)
        speed_default = variant.daynight_speed_default or (10 if ic < 30 else 20)
        variant = replace(
            variant,
            parameters=(
                replace(variant.parameters[0], default=min(max_value, default), max_value=max_value),
                *(
                    (replace(variant.parameters[1], default=speed_default), *variant.parameters[2:])
                    if len(variant.parameters) > 1
                    else variant.parameters[1:]
                ),
            ),
        )
    if (
        variant
        and (variant.layout == "music_body" or variant.uses_physical_ic_geometry)
        and ic is not None
        and any(spec.requires_physical_ic_count for spec in variant.parameters)
    ):
        if mode_code == 0x32:
            variant = replace(variant, gradient_companions=(99, 98) if ic >= 30 else (97, 94))
        elif mode_code == 0x35:
            pieces = ic // 3 if ic < 30 else ceil(ic * 4 / 25)
            two_way = ic // 4 if ic < 30 else ceil(ic / 10)
            variant = replace(
                variant,
                direction_values=(("clockwise", 0, pieces), ("counterclockwise", 2, pieces), ("two_way", 1, two_way)),
            )
        elif mode_code == 0x37:
            max_value = ic // 2 if ic < 30 else ceil(ic / 5)
            variant = replace(
                variant,
                parameters=(
                    replace(
                        variant.parameters[0],
                        max_value=max_value,
                        default=min(max_value, ic // 2 if ic < 30 else 7)
                        if variant.physical_defaults == "rgbic"
                        else variant.parameters[0].default,
                    ),
                    *variant.parameters[1:],
                ),
            )
    return variant


def music_parameters_available(profile: ModelProfile, variant: MusicVariant) -> bool:
    return not variant.requires_physical_ic_count or profile.physical_ic_count is not None


def retained_music_profile(profile: ModelProfile, mode_code: int) -> ModelProfile:
    """Retained RGBIC geometry permits editing only independently qualified fields."""
    return replace(
        profile,
        music_variants=tuple(
            replace(variant, requires_physical_ic_count=False)
            if variant.mode_code == mode_code and variant.physical_defaults == "rgbic"
            else variant
            for variant in profile.music_variants
        ),
    )


def music_parameters_depend_on_ic(variant: MusicVariant | None, parameters: Mapping[str, Any]) -> bool:
    """Check the actual request, including compiled defaults, not every possible control."""
    return bool(
        variant
        and (
            variant.requires_physical_ic_count
            or any(spec.requires_physical_ic_count and spec.profile_key in parameters for spec in variant.parameters)
        )
    )


def music_selector_params_for_mode(mode_code: int, profile: ModelProfile) -> tuple[MusicParamSpec, ...]:
    variant = music_variant(profile, mode_code)
    return variant.selector_parameters if variant is not None else ()


def music_body_params_for_mode(mode_code: int, profile: ModelProfile) -> tuple[MusicParamSpec, ...]:
    variant = music_variant(profile, mode_code)
    if variant is None:
        return ()
    return (
        tuple(
            spec
            for spec in variant.parameters
            if not spec.requires_physical_ic_count or profile.physical_ic_count is not None
        )
        if variant.layout in COMPANION_MUSIC_LAYOUTS and music_parameters_available(profile, variant)
        else ()
    )


def music_params_for_mode(mode_code: int, profile: ModelProfile) -> tuple[MusicParamSpec, ...]:
    return (*music_selector_params_for_mode(mode_code, profile), *music_body_params_for_mode(mode_code, profile))


def compile_music_parameters(
    raw: Mapping[str, Any], mode_code: int, profile: ModelProfile
) -> dict[str, int | bool | str]:
    relevant = music_params_for_mode(mode_code, profile)
    unsupported = sorted(set(raw).difference(spec.profile_key for spec in relevant))
    if unsupported:
        raise ValueError(f"music mode does not support parameter {unsupported[0]} (unqualified or unavailable)")
    compiled: dict[str, int | bool | str] = {}
    for spec in relevant:
        if spec.optional and spec.profile_key not in raw:
            continue
        value = raw.get(spec.profile_key, spec.default)
        if spec.kind == "number":
            if type(value) is not int or not spec.min_value <= value <= spec.max_value:
                raise ValueError(f"{spec.profile_key} must be an integer from {spec.min_value} to {spec.max_value}")
        elif spec.kind == "switch":
            if not isinstance(value, bool):
                raise ValueError(f"{spec.profile_key} must be a boolean")
        elif not isinstance(value, str) or value not in spec.options:
            raise ValueError(f"{spec.profile_key} must be one of {', '.join(spec.options)}")
        compiled[spec.profile_key] = value
    return compiled


def encode_music_selector_parameters(
    parameters: Mapping[str, int | bool | str], mode_code: int, profile: ModelProfile
) -> dict[str, int]:
    encoded: dict[str, int] = {}
    for spec in music_selector_params_for_mode(mode_code, profile):
        if spec.profile_key not in parameters:
            continue
        value = parameters[spec.profile_key]
        if spec.kind == "select":
            assert isinstance(value, str)
            encoded[spec.wire_field] = spec.options.index(value)
        else:
            encoded[spec.wire_field] = int(value)
    return encoded


def retained_music_selector_parameters(
    source: object, mode_code: int, profile: ModelProfile
) -> dict[str, int | bool | str]:
    return {
        spec.profile_key: value
        for spec in music_selector_params_for_mode(mode_code, profile)
        if (value := getattr(source, spec.key, None)) is not None
    }


def capture_music_parameters(source: object, profile: ModelProfile, mode: str) -> dict[str, int | bool | str]:
    """New snapshots always carry a mapping; only legacy persisted snapshots omit it."""
    from .music_protocol import music_codebook

    if mode not in profile.music_modes:
        return {}
    mode_code = music_codebook(profile).get(mode)
    if mode_code is None:
        return {}
    selector_parameters = retained_music_selector_parameters(source, mode_code, profile)
    body_parameters = {
        spec.profile_key: getattr(source, spec.key, spec.default)
        for spec in music_body_params_for_mode(mode_code, profile)
    }
    return {**selector_parameters, **body_parameters}
