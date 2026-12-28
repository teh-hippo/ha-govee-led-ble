"""Studio editors with their matching upload and selector routes."""

import json
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

from custom_components.ha_govee_led_ble.models.product import (
    Declaration,
    Operations,
    Reports,
    Specification,
    Unit,
)
from custom_components.ha_govee_led_ble.models.scenes import SceneMenu
from custom_components.ha_govee_led_ble.models.status import Connection, Pacing
from custom_components.ha_govee_led_ble.models.vocab import (
    BLOOM,
    SHINY,
    STANDARD_MUSIC_MODES,
    MusicMode,
    capped_piano_keys,
    day_and_night_by_speed,
    fountain,
    hopping,
    sensitivity_alone,
    separation,
)
from tests.lamps import HRGBIC, choices
from tests.lamps.colour import SECTIONED
from tests.lamps.layered import twinkles
from tests.lamps.music import ENERGETIC_WITH_PALETTE, strip_music


def _forest_menu() -> SceneMenu:
    models = Path(__file__).parents[2] / "custom_components" / "ha_govee_led_ble" / "models"
    for path in sorted(models.glob("*/scenes.json")):
        scenes = json.loads(path.read_text(encoding="utf-8"))["effects"]
        if any(scene.get("scene_id") == 1013 and scene.get("effect_id") == 11836 for scene in scenes):
            return SceneMenu(path.parent.name)
    raise RuntimeError("Missing Forest test catalogue")


_FOREST = _forest_menu()
_COMPACT_MUSIC = choices.music("meteor", start=None).programmes
_COUNTED_MUSIC = choices.music("combined", start=None).programmes
_ACCUMULATION = choices.editor("accumulation")


def _music_by_speed(lights: int) -> tuple[MusicMode, ...]:
    _energetic, *inline = STANDARD_MUSIC_MODES
    return (
        *sensitivity_alone(ENERGETIC_WITH_PALETTE),
        *inline,
        *sensitivity_alone(
            separation(lights),
            hopping(lights),
            capped_piano_keys(lights),
            fountain(lights, fewest_pieces=1),
            day_and_night_by_speed(lights),
            BLOOM,
            SHINY,
        ),
    )


def _studio(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    white = via.kelvin(2000, 9000)
    yield spec.layout(lights=15)
    yield spec.light(power=via.power, brightness=via.percent, rgb=SECTIONED, white=white)
    yield spec.sections(15, rgb=SECTIONED, white=white, brightness=via.set_section_levels)
    yield spec.scenes(
        _FOREST,
        via.select_or_upload if unit.firmware.at_least("1.06.00") else via.layered_scenes(any_scene_format=False),
    )
    yield spec.music(strip_music, via.music, sensitivity=(0, 99))
    yield spec.design(unit.menu.palettes(choices.PALETTE, combined=True), via.upload_then_start)
    yield spec.design(unit.menu.paint(15, choices.paint()), via.upload_then_start(fixed=800))
    yield spec.design(unit.menu.layers(twinkles), via.upload_then_start_as_scene)
    yield spec.reports(read.mode, read.sections(3))


def _compact(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.light(power=via.power, brightness=via.percent, rgb=SECTIONED)
    yield spec.music(_COMPACT_MUSIC, sensitivity=(0, 99))
    yield spec.reports(read.mode)


def _counted(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.light(power=via.power, brightness=via.percent, rgb=SECTIONED)
    yield spec.music(_COUNTED_MUSIC, sensitivity=(0, 99))
    yield spec.reports(read.mode)


def _standard(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.layout(lights=15)
    yield spec.light(power=via.power, brightness=via.percent, rgb=SECTIONED)
    yield spec.music(
        _music_by_speed,
        via.music,
        sensitivity=(0, 99),
    )
    yield spec.reports(read.mode)


def _accumulation(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.light(power=via.power, brightness=via.percent, rgb=SECTIONED)
    yield spec.design(unit.menu.accumulation(_ACCUMULATION), via.upload_then_start("a3", fixed=254))
    yield spec.reports(read.mode)


_LIVE = Connection(
    section_pages_report_static_appearance_in_any_mode=False,
    pacing=Pacing(reply=0.05, read=0.1, state_poll=0, segment_poll=0),
)
COMPACT = replace(HRGBIC, sku="HZCOMPACT", describe=_compact, connection=_LIVE)
COUNTED = replace(HRGBIC, describe=_counted, connection=_LIVE)
STUDIO = replace(HRGBIC, describe=_studio)
STANDARD = replace(HRGBIC, describe=_standard, connection=_LIVE)
PRESET = replace(
    HRGBIC, describe=_accumulation, connection=Connection(section_pages_report_static_appearance_in_any_mode=False)
)
