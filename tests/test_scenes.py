import base64
from collections import Counter
from dataclasses import replace
from typing import cast
from uuid import uuid4

import pytest
from kaitaistruct import KaitaiStructError

from custom_components.ha_govee_led_ble.const import EFFECT_CATEGORY_SCENES, get_profile
from custom_components.ha_govee_led_ble.effect_compiler import require_native_scenes
from custom_components.ha_govee_led_ble.effect_domain import (
    LibraryItem,
    NativeEffect,
    effect_content_from_dict,
    effect_content_to_dict,
)
from custom_components.ha_govee_led_ble.effect_selector import effect_selector_entries
from custom_components.ha_govee_led_ble.generated_protocol.scene_body import SceneBody
from custom_components.ha_govee_led_ble.generated_protocol_adapter import (
    build_h617a_scene,
    build_scene_activation,
    parse_a3_effect_envelope,
    parse_scene_body_param,
    parse_scene_type1_body_param,
    require_profile_packet,
    serialize_scene_type1_body_param,
)
from custom_components.ha_govee_led_ble.layered_scene import CatalogueRef
from custom_components.ha_govee_led_ble.layered_scene_decoder import decode_layered_scene
from custom_components.ha_govee_led_ble.native_effect_codecs import native_effect_codec_for_target
from custom_components.ha_govee_led_ble.native_scenes import (
    apply_scene_speed,
    build_native_scene_packets,
)
from custom_components.ha_govee_led_ble.protocol_core import _check_tree, _write
from custom_components.ha_govee_led_ble.scenes import (
    MODEL_SCENE_ALIASES,
    MODEL_SCENES,
    SCENE_ENTRIES,
    SCENES,
    SceneEntry,
    ScenePage,
    SceneSpeed,
    _load_catalogue,
    _load_speed,
    scene_selector_code,
    scene_supported,
)
from custom_components.ha_govee_led_ble.transport import fragment_a3, reassemble_a3, reassemble_a4


def _decode_layered(payload: bytes):
    return decode_layered_scene(CatalogueRef("H617A", 0, 0), payload)


def test_h6020_stock_scenes_use_their_own_carriers_and_selectors():
    model = "H6020"
    profile = get_profile(model)
    representatives = {"Rainbow": (42, None), "Sunrise": (18750, 0xA4), "Fireworks": (19024, 0xA3)}
    for scene in SCENE_ENTRIES[model]:
        packets = build_native_scene_packets(model, scene, profile=profile)
        for packet in packets:
            require_profile_packet(packet, profile)
        assert packets[-1][:7] == b"\x33\x05\x04" + scene.code.to_bytes(2, "little") + b"\x00\x00"
        carrier = packets[0][0] if scene.param else None
        if scene.name in representatives:
            assert (scene.code, carrier) == representatives.pop(scene.name)
        if scene.scene_type == 0:
            assert len(packets) == 1
            continue
        raw = base64.b64decode(scene.param, validate=True)
        if scene.diy_effect_codes == (770,):
            assert carrier == 0xA4
            subtype, body = reassemble_a4(packets[:-1])
            assert subtype == 0x58
            expected = bytearray(raw[1:])
            offset = 8
            for _ in range(3):
                count = expected[offset]
                offset += 1
                for ordinal in range(1, count + 1):
                    size = int.from_bytes(expected[offset : offset + 2], "little")
                    offset += 2 + size
                    expected[offset - 5] = ordinal
            assert offset == len(expected) and body == expected
        else:
            assert scene.diy_effect_codes == (764,) and carrier == 0xA3
            envelope = reassemble_a3(packets[:-1])
            assert envelope[2:] == (b"\x58" + raw[1:]).ljust(len(envelope) - 2, b"\x00")
            parse_a3_effect_envelope(envelope, model, profile=profile)
    assert not representatives

    sunrise = MODEL_SCENES[model]["sunrise"]
    with pytest.raises(ValueError, match="catalogue family"):
        build_native_scene_packets(model, replace(sunrise, diy_effect_codes=(764,)), profile=profile)
    with pytest.raises(ValueError, match="Invalid native scene body"):
        build_native_scene_packets(model, sunrise, profile=profile, canonical_body=base64.b64decode(sunrise.param)[:-1])


def test_projector_catalogue_round_trips_native_optics_and_uses_its_own_scene_selectors():
    profile = get_profile("H6093")
    for scene in SCENE_ENTRIES["H6093"]:
        if scene.param:
            raw = base64.b64decode(scene.param, validate=True)
            codec = native_effect_codec_for_target("H6093")
            assert codec is not None
            content = codec.decode_scene_content(
                CatalogueRef("H6093", scene.scene_id, scene.effect_id), raw, scene.diy_effect_codes[0]
            )
            decoded = effect_content_from_dict(effect_content_to_dict(content))
            assert isinstance(decoded, NativeEffect)
            assert codec.encode(decoded) == raw
        packets = build_native_scene_packets("H6093", scene)
        for packet in packets:
            require_profile_packet(packet, profile)
        assert packets[-1][:5] == b"\x33\x05\x04" + scene.code.to_bytes(2, "little")
        if scene.param:
            assert reassemble_a3(packets[:-1])[2] == 0x58
    assert MODEL_SCENES["H6093"]["forest"].code != MODEL_SCENES["H600A"]["forest"].code
    assert MODEL_SCENES["H6093"]["rainbow"].code != MODEL_SCENES["H600A"]["rainbow"].code


def test_projector_combined_templates_preserve_independent_patterns():
    from custom_components.ha_govee_led_ble.effect_compiler import compile_native_effect
    from custom_components.ha_govee_led_ble.projector_protocol import decode_projector
    from custom_components.ha_govee_led_ble.projector_templates import projector_templates

    templates = projector_templates()
    compiled = {
        preset: compile_native_effect(
            LibraryItem(uuid4(), 1, "2026-11-20T00:00:00+00:00", "Pattern", templates[preset - 1].content),
            "H6093",
        )
        for preset in (10, 11, 12, 13)
    }
    assert len({value.upload_packets for value in compiled.values()}) == 4
    for preset, patterns in ((12, (1, 2)), (13, (2, 1))):
        raw = reassemble_a3(compiled[preset].upload_packets)
        layer = decode_projector(b"\x48" + raw[3:]).projector_layers[0]
        assert layer.fine is not None
        assert layer.coarse.enabled and layer.fine.enabled
        assert (layer.coarse.pattern, layer.fine.pattern) == patterns


def test_catalogue_valid():
    assert len(SCENES) == 83
    assert all(isinstance(e, SceneEntry) and k == k.lower() for k, e in SCENES.items())
    names = sorted(SCENES)
    assert names == sorted(names) and len(names) == len(SCENES)
    codes = [e.code for e in SCENES.values() if not e.param]
    assert len(codes) == len(set(codes))
    assert {scene.speed.option_count for scene in SCENES.values() if scene.speed is not None} == {3, 4}


_SIMPLE = ["sunrise", "sunset", "rainbow", "candlelight", "romantic", "movie", "energetic", "twinkle", "breathe"]
_COMPLEX = ["forest", "aurora", "fire", "christmas", "disco"]


def test_scene_type_examples():
    assert all(not SCENES[name].param for name in _SIMPLE)
    assert all(SCENES[name].param for name in _COMPLEX)


def test_known_codes():
    assert SCENES["forest"].code == 2163 and SCENES["rainbow"].code == 22
    assert SCENES["aurora b"].code == 16160


def test_scene_type_prefix():
    assert SCENES["halloween"].scene_type == 1 and SCENES["sweet"].scene_type == 1
    assert SCENES["forest"].scene_type == 2
    assert SCENES["sunrise"].scene_type == 0


def test_per_model_snapshots_preserve_vendor_identity():
    assert len(SCENE_ENTRIES["H6046"]) == 76
    assert len(SCENE_ENTRIES["H617A"]) == 83
    assert len(SCENE_ENTRIES["H617E"]) == 240
    assert len(SCENE_ENTRIES["H617C"]) == 240
    assert len(SCENE_ENTRIES["H617F"]) == 240
    assert sum(not scene.local_only for scene in SCENE_ENTRIES["H6125"]) == 240
    assert len(SCENE_ENTRIES["H6076"]) == 110
    assert len(SCENE_ENTRIES["H6179"]) == 83
    assert len(SCENE_ENTRIES["H6199"]) == 240
    assert len(SCENE_ENTRIES["H7025"]) == 114
    assert SCENE_ENTRIES["H617E"] is not SCENE_ENTRIES["H617A"]
    assert SCENE_ENTRIES["H617C"] is not SCENE_ENTRIES["H617F"]
    assert MODEL_SCENES["H617C"]["dracarys"].scene_id == 29884
    assert MODEL_SCENES["H617F"]["dracarys"].scene_id == 29884
    assert len(MODEL_SCENES["H617E"]) == 247
    assert all(key in MODEL_SCENES["H617E"] or key in MODEL_SCENE_ALIASES["H617E"] for key in MODEL_SCENES["H617A"])
    assert len({(scene.scene_id, scene.effect_id) for scene in SCENE_ENTRIES["H6199"]}) == 240
    assert MODEL_SCENES["H6199"]["dracarys"].category == "House of the Dragon"
    assert MODEL_SCENES["H6199"]["green reign"].code == 16183
    assert MODEL_SCENES["H6199"]["fire & blood"].code == 16184
    assert {"flash [emotion]", "flash [zootopia 2]"} <= MODEL_SCENES["H6199"].keys()


@pytest.mark.parametrize("model", ["H1A42", "H1A43"])
def test_h1a4x_excludes_device_rejected_scene_selectors(model):
    profile = get_profile(model)
    catalogue = SCENE_ENTRIES[model]
    rejected = {entry.name: entry for entry in catalogue if entry.code in {42, 43}}

    assert set(rejected) == {"White Light", "Illumination"}
    assert all(not scene_supported(entry, profile) for entry in rejected.values())
    admitted = [entry for entry in catalogue if scene_supported(entry, profile)]
    assert len(admitted) == 159
    for entry in admitted:
        packets = build_native_scene_packets(model, entry, profile=profile)
        assert packets[-1] == build_scene_activation(model, entry.code, profile=profile)
        for packet in packets:
            require_profile_packet(packet, profile)

    selectors = effect_selector_entries(
        model,
        frozenset({EFFECT_CATEGORY_SCENES}),
        (),
        prefix_effect_names=False,
        profile=profile,
    )
    assert len(selectors) == 159
    assert not {"white light", "illumination"} & {entry.value for entry in selectors}

    for entry in rejected.values():
        with pytest.raises(ValueError, match="not supported"):
            build_native_scene_packets(model, entry, profile=profile)
        with pytest.raises(ValueError, match="confirmed revision"):
            require_profile_packet(build_scene_activation(model, entry.code), profile)


def test_h6179_scene_catalogue_uses_unique_one_byte_selectors() -> None:
    entries = SCENE_ENTRIES["H6179"]
    selectors = [scene_selector_code("H6179", scene) for scene in entries]

    assert len(selectors) == len(set(selectors)) == 83
    assert all(scene.selector_only for scene in entries)
    assert all(
        build_native_scene_packets("H6179", scene) == [build_scene_activation("H6179", selector)]
        for scene, selector in zip(entries, selectors, strict=True)
    )
    require_native_scenes("H6179", get_profile("H6179"))


def test_h600a_complete_catalogue_uses_type1_uploads_and_16_bit_selectors():
    profile = get_profile("H600A")
    entries = SCENE_ENTRIES["H600A"]
    assert Counter(entry.scene_type for entry in entries) == {0: 4, 1: 59}
    for scene in entries:
        packets = build_native_scene_packets("H600A", scene)
        assert packets[-1] == build_scene_activation("H600A", scene.code)
        assert scene.speed is None
        for packet in packets:
            require_profile_packet(packet, profile)
        if scene.scene_type == 0:
            assert len(packets) == 1
        else:
            source = base64.b64decode(scene.param)
            parsed = parse_scene_type1_body_param(source)
            canonical = serialize_scene_type1_body_param(parsed)
            assert canonical.startswith(source) and not any(canonical[len(source) :])
            assert reassemble_a3(packets[:-1]).endswith(canonical)


def test_h617e_uses_its_exact_catalogue_with_the_shared_wire_adapter():
    selector = next(scene for scene in SCENE_ENTRIES["H617E"] if scene.scene_type == 0)
    uploaded = next(scene for scene in SCENE_ENTRIES["H617E"] if scene.scene_type == 2)

    assert build_native_scene_packets("H617E", selector) == [build_h617a_scene(selector.code)]
    assert build_native_scene_packets("H617E", uploaded)[-1] == build_h617a_scene(uploaded.code)


def test_aurora_b_native_packets():
    scene = SCENES["aurora b"]

    assert [packet.hex() for packet in build_native_scene_packets("H617A", scene)] == [
        "a3000109020423400000010201ff1903c20a03e2",
        "a30102e632040fff080b07ff07f8ffff06e9006b",
        "a30202f80100800023420000010001ff1803bbe4",
        "a3030a0382e73204ffd372cb85ff0d4bff52ff01",
        "a304991201cd0003e40023440000010001ff1887",
        "a30503bb0a0302e532040b07ff0fff08ff06e9dd",
        "a30607f8ff1001cc010080002646000001000199",
        "a307ff1803bb0a0302e5320507f8ff0b07ffff2e",
        "a3ff06e90fff08dcff111201dd01008000000036",
        "330504203f00000000000000000000000000002d",
    ]


def test_glacier_speed_default_rewrites_the_stale_param_bytes():
    """Glacier 2175 ships 0xff where its own option list says 250, and the client rewrites it."""
    scene = SCENES["glacier"]
    stored = base64.b64decode(scene.param)
    assert scene.speed is not None and scene.speed.default_index == 2

    uploaded = apply_scene_speed(stored, scene.speed, scene.speed.default_index)
    stored_scene = _decode_layered(stored)
    uploaded_scene = _decode_layered(uploaded)

    for page in scene.speed.pages:
        assert stored_scene.effect.layers[page.page].selected_movement.speed == 0xFF
        assert uploaded_scene.effect.layers[page.page].selected_movement.speed == 250
    assert sum(before != after for before, after in zip(stored, uploaded, strict=True)) == 2


def test_speed_default_position_reproduces_every_other_stored_param():
    differing = set()
    for name, scene in SCENES.items():
        if scene.speed is None:
            continue
        stored = base64.b64decode(scene.param)
        if apply_scene_speed(stored, scene.speed, scene.speed.default_index) != stored:
            differing.add(name)

    assert differing == {"glacier"}


def test_h6097_speed_metadata_defaults_preserve_stored_bodies():
    scenes = [scene for scene in SCENE_ENTRIES["H6097"] if scene.speed is not None]
    assert {scene.code for scene in scenes} == {11217, 12863}
    for scene in scenes:
        stored = base64.b64decode(scene.param)
        assert apply_scene_speed(stored, scene.speed, scene.speed.default_index) == stored
        assert apply_scene_speed(stored, scene.speed, 0) != stored


@pytest.mark.parametrize("index,expected", [(-1, 237), (0, 237), (1, 244), (2, 250), (7, 250)])
def test_speed_position_selects_the_option_list_value(index, expected):
    scene = SCENES["glacier"]
    stored = base64.b64decode(scene.param)
    uploaded = apply_scene_speed(stored, scene.speed, index)
    decoded = _decode_layered(uploaded)

    assert [decoded.effect.layers[page.page].selected_movement.speed for page in scene.speed.pages] == [
        expected,
        expected,
    ]


def test_speed_position_writes_the_overall_movement_byte():
    """Pages carrying moveAll write overall_movement.speed, two bytes from the record end."""
    scene = SCENES["lightning b"]
    stored = base64.b64decode(scene.param)
    uploaded = apply_scene_speed(stored, scene.speed, 0)
    original = _decode_layered(stored)
    decoded = _decode_layered(uploaded)

    assert [decoded.effect.layers[page.page].overall_movement.speed for page in scene.speed.pages] == [237, 242]
    assert [original.effect.layers[page.page].overall_movement.speed for page in scene.speed.pages] == [243, 248]


@pytest.mark.parametrize(
    "model,scenes",
    [
        pytest.param(
            model,
            tuple(scene for scene in scenes if scene.scene_type == 2 and scene.speed is not None),
            id=model,
        )
        for model, scenes in SCENE_ENTRIES.items()
        if any(scene.scene_type == 2 and scene.speed is not None for scene in scenes)
    ],
)
def test_catalogue_speed_positions_write_the_declared_fields(model, scenes):
    for scene in scenes:
        record = f"{model}-{scene.scene_id}-{scene.effect_id}"
        assert scene.speed is not None, record
        stored = base64.b64decode(scene.param, validate=True)
        template = CatalogueRef(model, scene.scene_id, scene.effect_id)
        for index in range(scene.speed.option_count):
            uploaded = apply_scene_speed(stored, scene.speed, index)
            decoded = decode_layered_scene(template, uploaded)
            for page in scene.speed.pages:
                layer = decoded.effect.layers[page.page]
                if page.move_in:
                    assert layer.selected_movement.speed == page.move_in[index], record
                if page.move_all:
                    assert layer.overall_movement.speed == page.move_all[index], record
                if page.colour_speed:
                    assert layer.colour_speed == page.colour_speed[index], record
                for brightness in page.brightness_speeds:
                    assert layer.brightness_patterns[brightness.block].change_speed == brightness.values[index], record


def test_speed_metadata_includes_colour_and_brightness_only_scenes():
    scene = SCENES["forest"]
    assert scene.speed is not None
    assert scene.speed.pages[0].colour_speed
    assert scene.speed.pages[0].brightness_speeds
    assert SCENES["mysterious"].speed is None
    assert SCENES["heartbeat"].speed is None


def test_native_scene_packets_upload_the_corrected_glacier_body():
    scene = SCENES["glacier"]

    verbatim = [*fragment_a3(scene.scene_type, base64.b64decode(scene.param)), build_h617a_scene(scene.code)]
    corrected = build_native_scene_packets("H617A", scene)

    assert corrected != verbatim
    assert len(corrected) == len(verbatim)
    assert corrected[-1] == verbatim[-1]  # the 33 05 04 activation is untouched


def test_apply_scene_speed_skips_a_page_with_no_matching_record():
    payload = base64.b64decode(SCENES["forest"].param)
    speed = SceneSpeed(0, (ScenePage(page=4, move_in=(99,)),))

    assert apply_scene_speed(payload, speed, 0) == payload


def test_scene_speed_capability_matches_physical_model_behaviour():
    glacier = SCENES["glacier"]
    assert glacier.speed is not None
    assert glacier.speed.pages[0].move_in == (237, 244, 250)
    assert all(entry.speed is None for entry in SCENE_ENTRIES["H6199"])


def test_native_scene_speed_loads_a_distinct_per_layer_shape():
    speed = _load_speed({"default_index": 1, "layer_speeds": [[74, 47], [85, 58], [93, 70]]})

    assert speed is not None
    assert speed.pages == ()
    assert speed.option_count == 3
    assert speed.layer_speeds[speed.default_index] == (85, 58)
    speed.validate_layer_count(2)
    with pytest.raises(ValueError, match="each contain 3 layer values"):
        speed.validate_layer_count(3)


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({"default_index": 0, "layer_speeds": [[65], [85, 85]]}, "disagree on layer count"),
        ({"default_index": 0, "layer_speeds": [[]]}, "contain no layers"),
        ({"default_index": 2, "layer_speeds": [[65], [85]]}, "default index 2"),
        (
            {"default_index": 0, "pages": [{"page": 0, "move_in": [65]}], "layer_speeds": [[65]]},
            "cannot combine",
        ),
    ],
)
def test_native_scene_speed_rejects_ambiguous_or_invalid_metadata(data, message):
    with pytest.raises(ValueError, match=message):
        _load_speed(data)


def test_h60a1_catalogue_keeps_page_speed_defaults_and_applies_them():
    scenes = _load_catalogue("H60A1")
    fire = next(scene for scene in scenes if scene.effect_id == 17051)
    assert fire.speed is not None
    assert fire.speed.default_index == 1
    assert fire.speed.pages[0].move_in == (244, 247, 249)
    assert fire.speed.layer_speeds == ()
    assert all(scene.scene_type == 2 and scene.speed.pages for scene in scenes if scene.speed is not None)
    stored = base64.b64decode(fire.param, validate=True)

    uploaded = apply_scene_speed(stored, fire.speed, fire.speed.default_index)
    decoded = _decode_layered(uploaded)

    assert uploaded != stored
    assert decoded.effect.layers[0].selected_movement.speed == 247
    assert decoded.effect.layers[1].selected_movement.speed == 247
    assert decoded.effect.layers[3].selected_movement.speed == 247


def test_h60a6_catalogue_preserves_native_family_identity():
    scenes = _load_catalogue("H60A6")
    halloween = next(scene for scene in scenes if scene.effect_id == 28629)
    paint = next(scene for scene in scenes if scene.diy_effect_codes == (798,))
    windy = next(scene for scene in scenes if scene.effect_id == 48027)

    assert halloween.name == "Halloween B"
    assert halloween.scene_type == paint.scene_type == 5
    assert halloween.diy_effect_codes == (797,)
    assert base64.b64decode(halloween.param, validate=True).startswith(b"\x50\x20")
    assert base64.b64decode(paint.param, validate=True).startswith(b"\x50\x20")
    assert halloween.speed is not None
    assert halloween.speed.default_index == 1
    assert halloween.speed.layer_speeds == ((65,), (86,), (100,))
    assert halloween.speed.pages == ()
    assert (windy.scene_id, windy.effect_id, windy.code) == (35702, 48027, 25070)
    assert windy.name == "Windy Day"
    assert windy.scene_type == 5 and windy.param and windy.diy_effect_codes == (797,)
    assert len({(scene.scene_id, scene.effect_id) for scene in scenes}) == len(scenes)


def test_generated_scene_body_parser_round_trips_type_2_catalogues():
    scene_counts: Counter[str] = Counter()
    record_count = 0

    for sku in ("H605C", "H6076", "H6125", "H617A", "H617C", "H617E", "H617F", "H6199"):
        entries = SCENE_ENTRIES[sku]
        for entry in entries:
            if entry.scene_type != int(SceneBody.SceneType.scene_v2):
                continue
            raw_param = base64.b64decode(entry.param, validate=True)
            parsed = parse_scene_body_param(raw_param)
            envelope = cast(bytes, parsed._io.to_byte_array())
            header_length = len(parsed.header.marker) + 1
            parameter_start = header_length + 1

            assert parsed.scene_type is SceneBody.SceneType.scene_v2
            assert len(parsed.records) == int(parsed.num_records)
            assert envelope[parameter_start : parameter_start + len(raw_param)] == raw_param
            assert not any(envelope[parameter_start + len(raw_param) :])
            _check_tree(parsed)
            assert _write(parsed, len(envelope)) == envelope

            scene_counts[sku] += 1
            record_count += len(parsed.records)

    assert scene_counts == {
        "H605C": 226,
        "H6076": 101,
        "H6125": 226,
        "H617A": 72,
        "H617C": 226,
        "H617E": 226,
        "H617F": 226,
        "H6199": 226,
    }
    assert record_count == 4492


@pytest.mark.parametrize("raw_param", [bytearray(b"\x00"), memoryview(b"\x00"), "\x00"])
def test_generated_scene_body_parser_requires_bytes(raw_param):
    with pytest.raises(TypeError, match="must be bytes"):
        parse_scene_body_param(raw_param)


@pytest.mark.parametrize("raw_param", [b"", b"\x01", b"\x01\x20"])
def test_generated_scene_body_parser_rejects_truncated_parameters(raw_param):
    with pytest.raises(KaitaiStructError):
        parse_scene_body_param(raw_param)
