"""Template bodies, editor settings and grants."""

import json
from hashlib import sha256
from pathlib import Path

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.templates import layered_template
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.h66a0.presets import layers
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.writers import standard_commands
from custom_components.ha_govee_led_ble.protocol.writers.effect_bodies import layered_effect_body
from custom_components.ha_govee_led_ble.runtime.intents import LayeredEffect, frames
from tests.identified import resolve_for

PRODUCT = MODELS["H66A0"]


@pytest.mark.parametrize(
    ("ic_count", "digest"),
    [
        (90, "c56f52d842d8f9323e71714de54857bafde7d00316d77a224e53aa4ab87ed7dd"),
        (81, "3f1d5d5c43fbbb14911d8d8308c622f862b7b24499251d183598e79884f0496b"),
        (3, "d4553be8872f11ed651a83851c5019196ed01001005c62b4e4fa4c1705564972"),
    ],
)
def test_untouched_template_bodies(ic_count: int, digest: str) -> None:
    model = resolve_for(PRODUCT, lights=ic_count)
    seeds = model.layered_presets
    assert tuple(seed.preset_id for seed in seeds) == tuple(range(17, 26))
    bodies = []
    for seed in seeds:
        intent = compile_content(model, layered_template(model, seed.preset_id)).intent
        assert isinstance(intent, LayeredEffect)
        bodies.append(layered_effect_body(intent.layers))
    assert [len(body) for body in bodies] == [46, 46, 94, 94, 130, 130, 127, 79, 79]
    # Independent reference bytes after default updates, in menu order.
    assert sha256(b"".join(bodies)).hexdigest() == digest


def test_templates_start_their_own_scene_and_another_while_edited() -> None:
    model = resolve_for(PRODUCT)
    for preset, selector in enumerate((503, 503, 504, 504, 506, 506, 506, 507, 507), start=17):
        draft = layered_template(model, preset)
        preview = frames(model, compile_content(model, draft, draft=True).intent)
        saved = frames(model, compile_content(model, draft).intent)
        assert saved[:-1] == preview[:-1]
        assert preview[-1][:5] == bytes.fromhex("33 05 04 d2 07")
        assert saved[-1][:5] == bytes.fromhex("33 05 04") + selector.to_bytes(2, "little")


def test_edited_palettes_and_controls_reach_the_selected_layers() -> None:
    model = resolve_for(PRODUCT, lights=81)
    wire = bytearray()
    for preset in range(17, 26):
        draft = layered_template(model, preset)
        settings = draft["template"]["settings"]
        *palettes, value = settings
        for group, label in enumerate(palettes):
            settings[label] = [[group, i, 71] for i in range(5 + group)]
        settings[value] = 211 if value == "Speed" else 99
        wire.extend(b"".join(frames(model, compile_content(model, draft, draft=True).intent)))
    assert sha256(wire).hexdigest() == "c88a13571673f193dd24d42a64a61d894b511461acb6073ba7720100531adf55"


@pytest.mark.parametrize(
    ("preset", "patch"),
    [(19, {"Colours": [[1, 2, 3]]}), (21, {"Direction": "Clockwise"}), (24, {"Brightness": 24})],
)
def test_invalid_settings_are_not_uploaded(preset, patch) -> None:
    model = resolve_for(PRODUCT)
    draft = layered_template(model, preset)
    draft["template"]["settings"].update(patch)
    with pytest.raises(EffectError):
        compile_content(model, draft)


def test_a_template_needs_a_usable_light_count_and_a_lamp_that_offers_it() -> None:
    with pytest.raises(ValueError, match="two-byte IC count"):
        layers(65536)
    draft = layered_template(resolve_for(PRODUCT, lights=81), 17)
    with pytest.raises(EffectError, match="H1AB2 does not offer this template"):
        compile_content(resolve_for(MODELS["H1AB2"]), draft)


def test_replay_pre_extraction_stored_layers() -> None:
    stored = json.loads((Path(__file__).parent / "fixtures" / "h66a0_saved_layered.json").read_text())
    model = resolve_for(PRODUCT, firmware="1.06.10", hardware="1.00.05", protocol="1/1")
    packets = frames(model, compile_content(model, stored).intent)
    assert packets[-1] == standard_commands.scene_selector(503)
    stored_upload = b"".join(packets[:-1]) + standard_commands.scene_selector(2002)
    assert sha256(stored_upload).hexdigest() == "c4bcfbdeee23fc18bfd898e1d885f03390453fa21348ab5cc9ac4fbdc936d7ea"
