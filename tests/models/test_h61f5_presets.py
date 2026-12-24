"""H61F5 controller inventory, edits and invalid replies."""

import pytest
from kaitaistruct import ValidationFailedError

from custom_components.ha_govee_led_ble.models.catalogue import Scene, SceneType
from custom_components.ha_govee_led_ble.models.lamp_presets import LampPreset, PresetEdit, SegmentColours
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.converters import KelvinRange
from custom_components.ha_govee_led_ble.protocol.transport import fragment_byte_indexed

MODEL = MODELS["H61F5"].resolve()
assert MODEL.device_presets is not None
PRESETS = MODEL.device_presets
WHITE = KelvinRange(2700, 6500)
RGB = (1, 2, 3)
STRIP = SegmentColours((RGB, (4, 5, 6), RGB))
COLOUR = bytes.fromhex("00 04 00 01 02 03")


def _edit(edit: PresetEdit, current: tuple[LampPreset, ...] = ()) -> tuple[tuple[LampPreset, ...], list[bytes]]:
    return edit.prepare(PRESETS, current, WHITE, 3, MODEL.scenes)


@pytest.mark.parametrize(
    ("edit", "reply", "upload", "identifier"),
    [
        (PresetEdit(colour=RGB), "00 04 00 01 02 03", "00 00 01 02 03", "00 00 01 02 03"),
        (PresetEdit(colour=2700), "00 04 01 0a 8c 00", "00 01 0a 8c 00", "00 01 0a 8c"),
        (PresetEdit(scene="RAINBOW"), "01 04 16 00 00 00", "01 16 00 00 00 ff", "01 16 00"),
        (
            PresetEdit(colour=STRIP),
            "02 0e 02 00 02 01 02 03 00 02 00 01 04 05 06 01",
            "02 0e 02 00 02 01 02 03 00 02 00 01 04 05 06 01",
            "02 01",
        ),
    ],
)
def test_add_read_and_remove_second_preset(edit: PresetEdit, reply: str, upload: str, identifier: str) -> None:
    current = PRESETS.decode(bytes.fromhex("00 04 01 19 64 00"))
    updated, frames = _edit(edit, current)
    assert frames == fragment_byte_indexed(11, bytes.fromhex("03 " + upload))
    assert updated == (*current, *PRESETS.decode(bytes.fromhex(reply)))
    remaining, deletion = _edit(PresetEdit(remove=2), updated)
    assert remaining == current
    (packet,) = deletion
    assert packet[:-1] == bytes.fromhex("33 7c " + identifier).ljust(19, b"\0")


def test_layered_scene_upload_includes_data_only_when_added() -> None:
    assert MODEL.scenes is not None
    scene = MODEL.scenes.by_name["aurora"]
    updated, frames = _edit(PresetEdit(scene="Aurora"))
    assert frames == fragment_byte_indexed(11, bytes.fromhex("03 01 48 2f 00 00 02 22 00") + scene.param)
    assert updated == PRESETS.decode(bytes.fromhex("01 04 48 2f 00 00"))
    with pytest.raises(ValueError, match="Unsupported lamp preset scene format"):
        PRESETS.add(Scene("Palette", 1, SceneType.PALETTE, b""))


def test_reorder_preserves_segment_tail_but_uses_only_scene_selector() -> None:
    assert PRESETS.inventory() == bytes.fromhex("ac 04") + bytes(17) + b"\xa8"
    assert PRESETS.decode(b"") == ()
    groups = bytes.fromhex("02 0d 02 00 01 01 02 03 01 01 02 32 00 02 fe")
    current = PRESETS.decode(bytes.fromhex("01 04 34 12 07 00") + groups)
    scene, strip = current
    assert scene.description == {"type": "scene", "scene_code": 0x1234, "music_code": 7}
    assert strip.description == {
        "type": "segment_colours",
        "groups": [{"segments": [2], "rgb_color": [1, 2, 3]}, {"segments": [1, 3], "brightness": 50}],
    }
    assert _edit(PresetEdit(order=(1, 2)), current) == (current, [])
    with pytest.raises(ValueError, match="every preset position"):
        _edit(PresetEdit(order=(1, 1)), current)
    updated, frames = _edit(PresetEdit(order=(2, 1)), current)
    assert updated == (strip, scene)
    assert frames == fragment_byte_indexed(11, b"\x04\x02" + groups + bytes.fromhex("01 34 12"))


@pytest.mark.parametrize(
    ("edit", "message"),
    [
        (PresetEdit(), "Choose one"),
        (PresetEdit(remove=1, colour=RGB), "Choose one"),
        (PresetEdit(remove=0), "Unknown lamp preset position"),
        (PresetEdit(order=(1, 2)), "every preset position"),
        (PresetEdit(scene="Missing scene"), "Unknown lamp scene"),
        (PresetEdit(colour=6501), "White temperature"),
        (PresetEdit(colour=SegmentColours((RGB,))), "one colour per installed segment"),
        (PresetEdit(colour=RGB), "already exists"),
    ],
)
def test_invalid_edit(edit: PresetEdit, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        _edit(edit, PRESETS.decode(COLOUR))


def test_full_inventory_still_allows_removal() -> None:
    current = PRESETS.decode(b"".join(COLOUR[:-1] + bytes([blue]) for blue in range(6)))
    with pytest.raises(ValueError, match="inventory is full"):
        _edit(PresetEdit(colour=3000), current)
    remaining, _ = _edit(PresetEdit(remove=1), current)
    assert remaining == current[1:]


@pytest.mark.parametrize("invalid", ["03 04 00 00 00 00", "00 03 00 01 02", "01 02 16 00", "02 00"])
def test_invalid_record_rejects_whole_inventory(invalid: str) -> None:
    with pytest.raises(ValidationFailedError):
        PRESETS.decode(COLOUR + bytes.fromhex(invalid))


@pytest.mark.parametrize("truncated", ["01 04 16 00", "02 05 01 01 02 32 00"])
def test_truncated_record_rejects_whole_inventory(truncated: str) -> None:
    with pytest.raises(EOFError):
        PRESETS.decode(COLOUR + bytes.fromhex(truncated))
