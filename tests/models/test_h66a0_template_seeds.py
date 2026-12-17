"""Grouped template bodies, editor inputs and grants."""

import json
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.content import EffectError
from custom_components.ha_govee_led_ble.effects.grouped import materialise
from custom_components.ha_govee_led_ble.effects.templates import layered_template
from custom_components.ha_govee_led_ble.models.h66a0 import MODEL
from custom_components.ha_govee_led_ble.models.vocab import resolve
from custom_components.ha_govee_led_ble.protocol.writers import standard_commands
from custom_components.ha_govee_led_ble.protocol.writers.effect_bodies import layered_effect_body
from custom_components.ha_govee_led_ble.runtime.intents import LayeredEffect, frames


@pytest.mark.parametrize(
    ("ic_count", "digest"),
    [
        (90, "c56f52d842d8f9323e71714de54857bafde7d00316d77a224e53aa4ab87ed7dd"),
        (81, "3f1d5d5c43fbbb14911d8d8308c622f862b7b24499251d183598e79884f0496b"),
        (3, "d4553be8872f11ed651a83851c5019196ed01001005c62b4e4fa4c1705564972"),
    ],
)
def test_untouched_template_bodies(ic_count: int, digest: str) -> None:
    model = resolve(MODEL, None, None, lights=ic_count)
    seeds = model.layered_presets
    assert tuple(seed.preset_id for seed in seeds) == tuple(range(17, 26))
    bodies = []
    for seed in seeds:
        intent = compile_content(model, layered_template(model, seed.preset_id)).intent
        assert isinstance(intent, LayeredEffect)
        bodies.append(layered_effect_body(intent.layers, None))
    assert [len(body) for body in bodies] == [46, 46, 94, 94, 130, 130, 127, 79, 79]
    # Independent reference bytes after default updates, in menu order.
    assert sha256(b"".join(bodies)).hexdigest() == digest


def test_saved_grouped_presets_keep_upload_but_start_their_own_scene() -> None:
    model = resolve(MODEL, None, None)
    for preset, selector in enumerate((503, 503, 504, 504, 506, 506, 506, 507, 507), start=17):
        draft = layered_template(model, preset)
        preview = frames(model, compile_content(model, draft).intent)
        saved = frames(model, compile_content(model, materialise(draft)).intent)
        assert saved[:-1] == preview[:-1]
        assert preview[-1][:5] == bytes.fromhex("33 05 04 d2 07")
        assert saved[-1][:5] == bytes.fromhex("33 05 04") + selector.to_bytes(2, "little")


def test_edited_palettes_and_controls_reach_the_selected_layers() -> None:
    model = resolve(MODEL, None, None, lights=81)
    wire = bytearray()
    for preset in range(17, 26):
        draft = layered_template(model, preset)
        assert "directions" not in draft["editor"] and "direction" not in draft["grouped"]
        draft["grouped"].update(
            palettes=[[[group, i, 71] for i in range(5 + group)] for group in range(1 if preset <= 20 else 2)],
            value=211 if preset <= 20 else 99,
        )
        wire.extend(b"".join(frames(model, compile_content(model, draft).intent)))
    assert sha256(wire).hexdigest() == "c88a13571673f193dd24d42a64a61d894b511461acb6073ba7720100531adf55"


@pytest.mark.parametrize(
    ("preset", "patch"),
    [(19, {"palettes": [[[1, 2, 3]]]}), (21, {"direction": 1}), (24, {"value": 24})],
)
def test_invalid_grouped_fields_are_not_uploaded(preset, patch) -> None:
    model = resolve(MODEL, None, None)
    draft = layered_template(model, preset)
    draft["grouped"].update(patch)
    with pytest.raises(EffectError):
        compile_content(model, draft)


def test_fresh_grouped_input_requires_matching_geometry_and_grant() -> None:
    with pytest.raises(ValueError, match="two-byte IC count"):
        resolve(MODEL, None, None, lights=65536)
    model = resolve(MODEL, None, None, lights=81)
    draft = layered_template(model, 19)
    with pytest.raises(EffectError, match="geometry"):
        compile_content(resolve(MODEL, None, None, lights=90), draft)
    with pytest.raises(EffectError, match="recipe"):
        compile_content(replace(model, layered_recipe=None), draft)


def test_replay_pre_extraction_stored_layers() -> None:
    stored = json.loads((Path(__file__).parent / "fixtures" / "h66a0_saved_layered.json").read_text())
    model = resolve(MODEL, "1.06.10", "1.00.05", (10, 1))
    packets = frames(model, compile_content(model, stored).intent)
    assert packets[-1] == standard_commands.scene_selector(503)
    original = b"".join(packets[:-1]) + standard_commands.scene_selector(2002)
    assert sha256(original).hexdigest() == "c4bcfbdeee23fc18bfd898e1d885f03390453fa21348ab5cc9ac4fbdc936d7ea"
