"""Real authoring data for made-up lamps, found by what it is for rather than by model."""

from collections.abc import Iterator

from custom_components.ha_govee_led_ble.models.design_routes import Choices
from custom_components.ha_govee_led_ble.models.product import Music as MusicSpec
from custom_components.ha_govee_led_ble.models.product import Resolved
from custom_components.ha_govee_led_ble.models.product import Video as VideoSpec
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import Music


def _shipped() -> Iterator[Resolved]:
    for product in MODELS.values():
        for protocol in sorted(map(str, product.identity.protocol_ids)):
            yield product.resolve(protocol=protocol)


def editor(name: str) -> Choices:
    return next(
        design.editor.choices
        for model in _shipped()
        for design in model.designs
        if design.editor.name == name and design.editor.choices
    )


def music(start: str, mode: str) -> MusicSpec:
    return next(
        spec
        for model in _shipped()
        if (spec := model.music_spec)
        and spec.start.name == start
        and isinstance(spec.programmes, Music)
        and any(item.slug == mode for item in spec.programmes.modes)
    )


def video(start: str) -> VideoSpec:
    return next(spec for model in _shipped() if (spec := model.video_spec) and spec.start.name == start)
