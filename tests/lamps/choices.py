"""Real authoring data for made-up lamps, found by what it is for rather than by model."""

from collections.abc import Callable, Iterator
from typing import Any

from custom_components.ha_govee_led_ble.models.authoring import (
    PAINT_BREATHE,
    PAINT_CLOCKWISE,
    PAINT_COUNTER_CLOCKWISE,
    PAINT_CYCLE,
    PAINT_GRADIENT,
    PAINT_TWINKLE,
    PALETTE_BLINKING,
    PALETTE_CHASE,
    PALETTE_FADE,
    PALETTE_FLOW,
    PALETTE_JUMPING,
    PALETTE_MARQUEE,
    PALETTE_MUSIC,
    PALETTE_STREAM,
    SAME_FAMILIES,
    PaintSpec,
    PaletteSpec,
    Slider,
)
from custom_components.ha_govee_led_ble.models.design_routes import Choices
from custom_components.ha_govee_led_ble.models.editing import Editor
from custom_components.ha_govee_led_ble.models.product import Music as MusicSpec
from custom_components.ha_govee_led_ble.models.product import Resolved
from custom_components.ha_govee_led_ble.models.product import Video as VideoSpec
from custom_components.ha_govee_led_ble.models.registry import MODELS
from tests.identified import resolve_for
from tests.lamps.recipes import MUSIC_PALETTE

PALETTE = PaletteSpec(
    families=(
        PALETTE_FADE.offer(
            "whole",
            "sections",
            "cycle",
            speed_min=1,
            speed_max=100,
            colours=(1, 8),
            combines=True,
            speed_default=50,
            start="whole",
            style_label="Style",
        ),
        PALETTE_JUMPING.offer(
            "whole",
            "cycle",
            speed_min=1,
            speed_max=100,
            colours=(1, 8),
            combines=True,
            speed_default=50,
            start="whole",
            style_label="Style",
        ),
        PALETTE_BLINKING.offer(
            "whole",
            "sections",
            "cycle",
            speed_min=1,
            speed_max=100,
            colours=(1, 8),
            combines=True,
            speed_default=50,
            start="whole",
            style_label="Style",
        ),
        PALETTE_MARQUEE.offer(
            "all",
            "gathered",
            "dispersive",
            speed_min=1,
            speed_max=100,
            colours=(1, 8),
            combines=True,
            speed_default=50,
            start="all",
            style_label="Style",
        ),
        PALETTE_MUSIC.offer(
            "rhythm",
            "spectrum",
            "rolling",
            speed_min=1,
            speed_max=100,
            colours=(1, 8),
            combines=False,
            speed_default=50,
            start="rhythm",
            style_label="Style",
        ),
        PALETTE_STREAM.offer(
            "clockwise",
            "counter_clockwise",
            speed_min=1,
            speed_max=100,
            colours=(1, 8),
            combines=True,
            speed_default=50,
            start="clockwise",
            style_label="Style",
        ),
        PALETTE_FLOW.offer(
            "clockwise",
            "counter_clockwise",
            speed_min=1,
            speed_max=100,
            colours=(1, 8),
            combines=True,
            speed_default=50,
            start="clockwise",
            style_label="Style",
        ),
        PALETTE_CHASE.offer(
            "default",
            speed_min=1,
            speed_max=100,
            colours=(1, 3),
            combines=False,
            speed_default=50,
            start="default",
            style_label="Style",
        ),
    ),
    combined_speed_min=0,
    combined_speed_max=100,
    combined_max=4,
    default_colours=MUSIC_PALETTE,
    start_effect=PALETTE_FADE.code,
    combined_families=SAME_FAMILIES,
)


def _shipped() -> Iterator[Resolved]:
    for product in MODELS.values():
        for protocol in sorted(product.protocols):
            yield resolve_for(product, protocol=protocol)


def editor(name: str) -> Choices:
    return next(
        design.editor.choices
        for model in _shipped()
        for design in model.designs
        if design.editor.name == name and design.editor.choices
    )


def paint() -> PaintSpec:
    return PaintSpec(
        background=(255, 255, 255),
        styles=(PAINT_CLOCKWISE, PAINT_COUNTER_CLOCKWISE, PAINT_CYCLE, PAINT_GRADIENT, PAINT_TWINKLE, PAINT_BREATHE),
        default_style="clockwise",
        speed=Slider(0, 100, 50),
        brightness=Slider(1, 100, 100),
        background_brightness=None,
        wire_indices=(),
        body=None,
        counts_wrap=False,
    )


def music_start(name: str) -> Callable[..., bytes]:
    """The shipped music start command of that name, as some lamp states it."""
    return next(
        spec.start
        for model in _shipped()
        if (spec := model.music_spec) and spec.start is not None and spec.start.__name__ == name
    )


def music(mode: str, *, start: Callable[..., bytes] | None) -> MusicSpec:
    return next(
        spec
        for model in _shipped()
        if (spec := model.music_spec)
        and spec.start is start
        and isinstance(spec.programmes, tuple)
        and any(item.slug == mode for item in spec.programmes)
    )


def camera() -> VideoSpec:
    return next(
        spec for model in _shipped() if (spec := model.video_spec) and spec.contract.compose and not spec.controls
    )


def own_editor(name: str, *, cells: bool = False) -> Editor:
    """A shipped lamp's own editor; `cells` asks for a canvas with fewer cells than its grid."""
    editors = (design.editor.editor for model in _shipped() for design in model.designs if design.editor.name == name)
    return next(item for item in editors if item and (not cells or item.studio()[name]["cells"]))


def drawing() -> dict[str, Any]:
    """A drawing a bulb group can hold."""
    content: dict[str, Any] = own_editor("drawing", cells=True).studio()["drawing"]["content"]
    return content


def scene_speeds() -> Callable[[bytes, Any], bytes]:
    """How a lamp applies a speed the user picks from a range to its own scenes."""
    return next(
        model.scenes.native_speeds
        for model in _shipped()
        if model.scenes
        and model.scenes.native_speeds
        and any(scene.speed_range for scene in model.scenes.by_name.values())
    )
