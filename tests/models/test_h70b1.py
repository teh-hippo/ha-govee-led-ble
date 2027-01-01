"""Single-curtain catalogue playback."""

import base64
import io
import json
import os
import struct
import zlib
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.content import PALETTE_KIND, content_document
from custom_components.ha_govee_led_ble.models import h70b1
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.h70b1 import gif
from custom_components.ha_govee_led_ble.models.h70b1.scenes import upload
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.transport import uploads
from custom_components.ha_govee_led_ble.protocol.writers.drawing import png
from custom_components.ha_govee_led_ble.runtime.intents import ColourTemp, Scene, frames
from custom_components.ha_govee_led_ble.studio.projection import catalogue
from tests.fake_lamp import frame
from tests.identified import resolve_for


@pytest.mark.parametrize("protocol", ["1/1", "2/1"])
def test_curtain_picker_supplies_the_kelvin_colour(protocol) -> None:
    model = resolve_for(MODELS["H70B1"], firmware="1.00.28", hardware="3.04.01", protocol=protocol)
    assert frames(model, ColourTemp(5500)) == [frame(*bytes.fromhex("33 05 0d ff ee de 15 7c ff ee de"))]


@pytest.mark.parametrize(
    ("protocol", "key", "prefix", "selector"),
    [
        ("1/1", "rainbow swirl", "0c 53 db e4 ee 64 00 02", "33 05 04 32 1e"),
        ("2/1", "fire", "0c 54 0b 00 01 03 4e 01", "33 05 04 34 1d"),
    ],
)
def test_curtain_scene_names_its_panel_kind_in_place_of_the_catalogue_marker(protocol, key, prefix, selector) -> None:
    model = resolve_for(MODELS["H70B1"], firmware="1.00.28", hardware="3.04.01", protocol=protocol)
    sent = frames(model, Scene(key))
    [(_, envelope)] = uploads(sent)
    assert envelope[2:].startswith(bytes.fromhex(prefix))
    assert sent[-1].startswith(bytes.fromhex(selector))


def test_empty_curtain_scene_is_refused() -> None:
    with pytest.raises(ValueError, match="empty curtain scene"):
        upload(b"\x01")


_RAINBOW = [[255, 0, 0], [255, 127, 0], [255, 255, 0], [0, 255, 0], [0, 0, 255], [0, 255, 255], [139, 0, 255]]


@pytest.mark.parametrize(
    ("style", "speed", "body"),
    [
        (2, 50, "1b 00 07 02 32 01 02 07"),
        (1, 92, "19 00 07 01 5c 07"),
    ],
)
def test_smudge_uploads_the_body_of_the_matching_catalogue_scene(style, speed, body) -> None:
    model = resolve_for(MODELS["H70B1"], firmware="1.00.28", hardware="3.04.01", protocol="1/1")
    content = {"kind": PALETTE_KIND, "family": 7, "style": style, "speed": speed, "palette": _RAINBOW}
    sent = frames(model, compile_content(model, content, diy_code=37).intent)
    [(_, envelope)] = uploads(sent)
    colours = bytes(value for colour in _RAINBOW for value in colour)
    assert envelope[2:].rstrip(b"\0") == b"\x54" + bytes.fromhex(body) + colours
    assert sent[-1][:5] == bytes.fromhex("33 05 0a 25 00")


def test_smudge_graffiti_has_no_cover_settings() -> None:
    model = resolve_for(MODELS["H70B1"], protocol="1/1")
    content = {"kind": PALETTE_KIND, "family": 7, "style": 1, "speed": 50, "palette": _RAINBOW, "direction": 1}
    with pytest.raises(EffectError, match="no direction"):
        compile_content(model, content, diy_code=37)


def _catalogue_body(name: str) -> bytes:
    catalogue = json.loads((Path(h70b1.__file__).parent / "scenes.json").read_text())
    [param] = [base64.b64decode(effect["param"]) for effect in catalogue["effects"] if effect["name"] == name]
    return param[1:]


def _uploaded(content: dict[str, Any]) -> bytes:
    model = resolve_for(MODELS["H70B1"], firmware="1.00.28", hardware="3.04.01", protocol="1/1")
    compiled = compile_content(model, {"kind": PALETTE_KIND, **content}, diy_code=37)
    [(_, envelope)] = uploads(frames(model, compiled.intent))
    return envelope[2:]


@pytest.mark.parametrize(
    ("scene", "content"),
    [
        ("Fire", {"family": 1, "style": 3, "speed": 78, "direction": 1}),
        ("Alternate", {"family": 1, "style": 4, "speed": 45, "frequency": 4, "trail": 2}),
        ("Lollipop", {"family": 6, "style": 1, "speed": 50, "portions": 5}),
        ("Greedy Snake", {"family": 3, "style": 3, "speed": 50, "bean_quantity": 15}),
        ("Candy Crush", {"family": 3, "style": 4, "speed": 78, "rectangle_size": 0}),
        ("Reverse", {"family": 5, "style": 5, "speed": 100, "block_length": 5, "direction": 0}),
    ],
)
def test_curtain_effect_uploads_the_body_of_the_matching_catalogue_scene(scene, content) -> None:
    body = _catalogue_body(scene)
    colours = body[6 + len(content) - 3 :]
    palette = [list(colours[index : index + 3]) for index in range(0, len(colours), 3)]
    sent = _uploaded({**content, "palette": palette})
    assert sent[: len(body) + 1] == b"\x54" + body
    assert not sent[len(body) + 1 :].strip(b"\0")


@pytest.mark.parametrize(
    ("content", "settings"),
    [
        ({"family": 1, "style": 1}, "01 00 05 01 1a 03 01"),
        ({"family": 1, "style": 1, "start_x": 20, "start_y": 6, "end_y": 16}, "01 14 05 06 10 03 01"),
        ({"family": 1, "style": 2}, "1a 03 00"),
        ({"family": 1, "style": 2, "max_point": 10, "frequency": 1, "same_colour": 1}, "0a 01 01"),
        ({"family": 1, "style": 4}, "04 02"),
        ({"family": 6, "style": 2}, "03 0a 0d"),
        ({"family": 6, "style": 2, "portions": 4, "centre": 0}, "04 00 19"),
        ({"family": 6, "style": 2, "centre": 4}, "03 13 00"),
        ({"family": 2, "style": 1}, "01 0b 00 0a 0d"),
        ({"family": 2, "style": 2, "direction": 5, "point": 0, "point_shape": 2}, "02 0e 02 00 19 01"),
        ({"family": 2, "style": 3, "circuit": 0, "direction": 3, "gradient": 0}, "00 04 00"),
        ({"family": 2, "style": 4, "middle_direction": 2}, "0b 00 0a 0d 01"),
        ({"family": 3, "style": 1}, "03 01"),
        ({"family": 4, "style": 2, "direction": 4}, "02 0d 00 0a 0d 01"),
        ({"family": 4, "style": 4, "block_length": 5, "same_colour": 1, "gradient": 0}, "05 01 0e 00 0a 0d 00"),
        ({"family": 5, "style": 1}, "0a 0f 01"),
        ({"family": 5, "style": 2, "block_length": 3, "same_colour": 1, "direction": 1}, "1e 01 10 00"),
        ({"family": 5, "style": 4, "direction": 7}, "01 16"),
        ({"family": 3, "style": 2, "bloom_quantity": 4, "brightness": 15}, "03 01 04 00 01 01 01 0f"),
        ({"family": 3, "style": 6, "shapes": 2, "shape_2": 2, "radius_2": 6}, "02 00 03 02 06 01"),
    ],
)
def test_curtain_effect_writes_each_style_setting(content, settings) -> None:
    head = bytes([content["family"], content["style"], 50])
    expected = head + bytes.fromhex(settings) + bytes([2]) + bytes(range(1, 7))
    sent = _uploaded({**content, "speed": 50, "palette": [[1, 2, 3], [4, 5, 6]]})
    assert sent[1 : 3 + len(expected)] == len(expected).to_bytes(2, "little") + expected


def test_individual_rhythm_writes_each_group_with_its_own_colours() -> None:
    content = {"family": 1, "style": 1, "speed": 50, "grouping": 2, "second_start_x": 5, "second_end_y": 20}
    sent = _uploaded({**content, "palette": [[1, 2, 3]], "secondary": [[4, 5, 6], [7, 8, 9]]})
    expected = bytes.fromhex("01 01 32 02 00 03 01 1a 01 00 01 010203 05 03 01 14 01 00 02 040506 070809")
    assert sent[1 : 3 + len(expected)] == len(expected).to_bytes(2, "little") + expected


def test_rhythm_offers_each_grouping_its_own_start() -> None:
    model = resolve_for(MODELS["H70B1"], firmware="1.00.28", hardware="3.04.01", protocol="2/1")
    undulate = next(family for family in catalogue(model)["palette"]["effects"] if family["label"] == "Undulate")
    starts = {
        (setting["name"], setting.get("when", {}).get("value")): setting["default"] for setting in undulate["settings"]
    }
    assert [starts[name, grouping] for grouping in (1, 2) for name in ("block_length", "frequency", "same_colour")] == [
        5,
        3,
        1,
        3,
        1,
        0,
    ]


@pytest.mark.parametrize(
    ("content", "error"),
    [
        ({"block_length": 6, "start_y": 6, "end_y": 16}, "Rhythm's Y-axis range must span"),
        ({"grouping": 2, "second_end_y": 10, "secondary": [[4, 5, 6]]}, "group 2's Y-axis range must span"),
        ({"second_start_x": 5}, "unified Rhythm has no second_start_x"),
        ({"secondary": [[4, 5, 6]]}, "no secondary colours"),
        ({"grouping": 2}, "requires 1 to 8 secondary colours"),
    ],
)
def test_rhythm_refuses_settings_its_groups_cannot_play(content, error) -> None:
    with pytest.raises(EffectError, match=error):
        _uploaded({"family": 1, "style": 1, "speed": 50, "palette": [[1, 2, 3]], **content})


def test_flow_carries_the_point_its_direction_moves_around() -> None:
    body = _catalogue_body("Ripple")
    palette = [list(body[index : index + 3]) for index in range(11, len(body), 3)]
    content = {"family": 2, "style": 1, "speed": 9, "middle_direction": 2, "point": 7, "palette": palette}
    assert _uploaded(content)[: len(body) + 1] == b"\x54" + body


def test_fireworks_has_no_speed_and_a_dark_background_unless_one_is_chosen() -> None:
    sent = _uploaded({"family": 3, "style": 5, "speed": 50, "palette": [[1, 2, 3]]})
    assert sent[1:13] == bytes.fromhex("09 00 03 05 01 01 01 01 01 02 03 00")
    sent = _uploaded({"family": 3, "style": 5, "speed": 50, "palette": [[1, 2, 3]], "secondary": [[7, 8, 9]]})
    assert sent[1:13] == bytes.fromhex("09 00 03 05 07 08 09 01 01 02 03 00")


@pytest.mark.parametrize(
    ("content", "error"),
    [
        ({"family": 3, "style": 3}, "no secondary colours"),
        ({"family": 3, "style": 2, "secondary": [[1, 1, 1], [2, 2, 2]]}, "requires 1 to 1 secondary colours"),
    ],
)
def test_random_takes_a_background_colour_only_where_it_has_one(content, error) -> None:
    with pytest.raises(EffectError, match=error):
        _uploaded({"speed": 50, "palette": [[1, 2, 3]], "secondary": [[0, 0, 0]], **content})


@pytest.mark.parametrize("setting", ["portions", "centre"])
def test_one_colour_windmill_keeps_the_basic_pages_portions_and_centre(setting) -> None:
    windmill = {"family": 6, "style": 2, "speed": 50, "palette": [[1, 2, 3]]}
    assert _uploaded(windmill)[6:9] == bytes.fromhex("03 0a 0d")
    with pytest.raises(EffectError, match=f"1 colour.*no {setting}"):
        _uploaded({**windmill, setting: 3})


@pytest.mark.parametrize(
    ("content", "setting", "position", "names"),
    [
        (
            {"family": 4, "style": 1},
            "direction",
            7,
            {1: "Up", 2: "Down", 3: "Left", 4: "Right", 13: "Gather", 14: "Diffuse"},
        ),
        (
            {"family": 2, "style": 4},
            "middle_direction",
            6,
            {9: "Up-and-down Gathering", 10: "Left-and-right Gathering", 11: "Gathering/Diffusion"},
        ),
        ({"family": 4, "style": 1}, "point_shape", 8, {0: "Round", 1: "Rectangle", 2: "Rhomb"}),
        ({"family": 3, "style": 1}, "trail", 7, {0: "None", 1: "Weak", 2: "Strong"}),
    ],
)
def test_each_setting_word_sends_the_number_the_reference_gives_it(content, setting, position, names) -> None:
    model = resolve_for(MODELS["H70B1"], firmware="1.00.28", hardware="3.04.01", protocol="1/1")
    family = next(family for family in catalogue(model)["palette"]["effects"] if family["family"] == content["family"])
    spec = next(spec for spec in family["settings"] if spec["name"] == setting)
    sent = {
        _uploaded({**content, "speed": 50, "palette": [[1, 2, 3]], setting: value})[position]: name
        for value, name in enumerate(spec["options"], spec["min"])
    }
    assert sent == names


def _png(*colours: tuple[int, int, int]) -> str:
    return base64.b64encode(png(list(colours), 20)).decode()


def _gif_upload(*frames_in: tuple[str, int]) -> tuple[list[bytes], list[tuple[int, Image.Image]]]:
    model = resolve_for(MODELS["H70B1"], firmware="1.00.28", hardware="3.04.01", protocol="1/1")
    content = {"kind": "gif", "frames": [{"image": image, "duration": duration} for image, duration in frames_in]}
    sent = frames(model, compile_content(model, content, diy_code=37).intent)
    batches = [envelope for _, envelope in uploads(sent)]
    assert {envelope[2] for envelope in batches} == {0x5C}
    assert [envelope[3:5] for envelope in batches] == [bytes([len(batches), n]) for n in range(1, len(batches) + 1)]
    body = b"".join(envelope[13:] for envelope in batches)
    pictures = []
    position = 1
    for _ in range(body[0]):
        duration, size = struct.unpack_from("<HH", body, position)
        pictures.append((duration, Image.open(io.BytesIO(body[position + 4 : position + 4 + size])).convert("RGB")))
        position += 4 + size
    assert not body[position:].strip(b"\0")
    return sent, pictures


@pytest.mark.parametrize("protocol", ["1/1", "2/1"])
def test_gif_import_is_offered_on_every_protocol(protocol) -> None:
    assert "gif" in resolve_for(MODELS["H70B1"], protocol=protocol).effects


def test_gif_frames_keep_their_pictures_and_timing() -> None:
    red, blue = (255, 0, 0), (0, 0, 255)
    sent, pictures = _gif_upload((_png(*[red] * 520), 300), (_png(*[blue] * 520), 10), (_png(blue, *[red] * 519), 50))
    assert [duration for duration, _ in pictures] == [30, 1, 5]
    assert {pictures[0][1].getpixel((column, row)) for column in range(20) for row in range(26)} == {(255, 0, 0)}
    assert pictures[2][1].getpixel((0, 0)) == (0, 0, 255) and pictures[2][1].getpixel((1, 0)) == (255, 0, 0)
    assert sent[-1][:5] == bytes.fromhex("33 05 0a 25 00")


def test_a_two_frame_gif_plays_both_frames_in_the_first_like_the_app() -> None:
    _, pictures = _gif_upload((_png(*[(255, 0, 0)] * 520), 300), (_png(*[(0, 0, 255)] * 520), 10))
    assert [duration for duration, _ in pictures] == [31, 0]


def _noisy(count: int) -> list[str]:
    return [_png(*(tuple(os.urandom(3)) for _ in range(520))) for _ in range(count)]


def test_a_one_frame_gif_keeps_its_picture_and_timing() -> None:
    _, pictures = _gif_upload((_noisy(1)[0], 700))
    assert [duration for duration, _ in pictures] == [70]


def test_a_gif_too_large_for_the_curtain_keeps_evenly_spread_frames_for_its_whole_length() -> None:
    _, pictures = _gif_upload(*((image, 100) for image in _noisy(9)))
    assert 1 < len(pictures) < 9
    assert sum(duration for duration, _ in pictures) == 90


def test_each_frame_head_counts_so_a_gif_never_takes_a_fourth_batch(monkeypatch) -> None:
    monkeypatch.setattr(gif, "png", lambda *_: bytes(106))  # 45 of these fit three batches only without their heads
    model = resolve_for(MODELS["H70B1"], firmware="1.00.28", hardware="3.04.01", protocol="1/1")
    content = {"kind": "gif", "frames": [{"image": _png(*[(0, 0, 0)] * 520), "duration": 100}] * 45}
    batches = [envelope for _, envelope in uploads(frames(model, compile_content(model, content, diy_code=37).intent))]
    assert len(batches) == 3
    assert [envelope[0] for envelope in batches] == [2, 2, 2]
    assert batches[0][13] == 44


def test_the_most_frames_that_fit_one_upload_all_play_and_save_within_the_document_limit() -> None:
    black = _png(*[(0, 0, 0)] * 520)
    fitting = 4907 // (len(base64.b64decode(black)) + 4)
    content = content_document({"kind": "gif", "frames": [{"image": black, "duration": 100}] * fitting})
    assert len(_gif_upload(*((frame["image"], frame["duration"]) for frame in content["frames"]))[1]) == fitting
    assert len(_gif_upload(*[(black, 100)] * (fitting + 1))[1]) < fitting + 1


_RGB = base64.b64decode(_png(*[(0, 0, 0)] * 520))
_ROWS = zlib.compress(bytes([1] + [0] * 60) * 26)  # each row says it is stored as differences
_FILTERED = _RGB[:33] + struct.pack(">I", len(_ROWS)) + b"IDAT" + _ROWS + bytes(4)
_GREY = _RGB.replace(_RGB[8:33], _RGB[8:24] + bytes([8, 0, 0, 0, 0]) + _RGB[29:33])


@pytest.mark.parametrize(
    ("frames_in", "error"),
    [
        ([], "1 to 255 frames"),
        ([{"image": _png(*[(0, 0, 0)] * 520), "duration": 100}] * 256, "1 to 255 frames"),
        ([{"image": base64.b64encode(png([(0, 0, 0)] * 20, 20)).decode(), "duration": 100}], "20 by 26 RGB PNG"),
        ([{"image": base64.b64encode(_GREY).decode(), "duration": 100}], "20 by 26 RGB PNG"),
        ([{"image": "not a picture", "duration": 100}], "20 by 26 RGB PNG"),
        ([{"image": base64.b64encode(b"GIF89a").decode(), "duration": 100}], "20 by 26 RGB PNG"),
        ([{"image": base64.b64encode(_FILTERED).decode(), "duration": 100}], "20 by 26 RGB PNG"),
        (["not a frame"], "only image and duration"),
        ([{"image": base64.b64encode(_RGB[:-20]).decode(), "duration": 100}], "20 by 26 RGB PNG"),
        ([{"image": _png(*[(0, 0, 0)] * 520)}], "only image and duration"),
    ],
)
def test_gif_import_refuses_frames_that_do_not_fit_the_curtain(frames_in, error) -> None:
    model = resolve_for(MODELS["H70B1"], protocol="2/1")
    with pytest.raises(EffectError, match=error):
        compile_content(model, {"kind": "gif", "frames": frames_in}, diy_code=37)
