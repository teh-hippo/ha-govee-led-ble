"""Saved-effect content that would set protocol bits outside its own fields, or settings its model lacks, is refused."""

from collections.abc import Callable
from dataclasses import replace
from functools import partial
from typing import cast

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.content import PALETTE_KIND
from custom_components.ha_govee_led_ble.effects.layers import preset_layer_content
from custom_components.ha_govee_led_ble.effects.templates import music_template, video_template
from custom_components.ha_govee_led_ble.models.authoring import (
    PaletteSpec,
    resolve_palette,
)
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.geometry import capped_or_normal
from custom_components.ha_govee_led_ble.models.layered_presets import LayerCounts
from custom_components.ha_govee_led_ble.models.music import (
    BY_LAMP,
    KEPT,
    NO_EFFECT,
    RED,
    CarryOver,
    MusicCode,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
)
from custom_components.ha_govee_led_ble.models.music_replies import described_music
from custom_components.ha_govee_led_ble.models.product import (
    Menus,
    Operations,
    Product,
    Reports,
    Resolved,
    Specification,
    as_picked,
)
from custom_components.ha_govee_led_ble.models.status import Read, exactly_one
from custom_components.ha_govee_led_ble.models.video import (
    VideoControl,
    VideoNumber,
    WhiteBalanceScale,
)
from custom_components.ha_govee_led_ble.models.vocab import (
    BlankScreenPolicy,
    CountedPaletteMusic,
    EffectKind,
    Music,
    SectionLayout,
    Span,
    Transfer,
    VideoSetting,
    counted_palette,
)
from custom_components.ha_govee_led_ble.protocol.writers import effect_bodies
from custom_components.ha_govee_led_ble.protocol.writers.counted_palette_music import music_body
from custom_components.ha_govee_led_ble.protocol.writers.counted_palette_music import selector as start_command
from custom_components.ha_govee_led_ble.protocol.writers.effect_bodies import FIXED_DIY_DESTINATION
from custom_components.ha_govee_led_ble.runtime.intents import (
    BlackBorder,
    BlankScreen,
    MusicIntent,
    PaletteDiy,
    SegmentColour,
    VideoIntent,
    VideoRegister,
    WhiteBalance,
    complete,
    frames,
)
from custom_components.ha_govee_led_ble.studio import projection
from tests import lamps
from tests.fake_lamp import frame
from tests.identified import resolve_for
from tests.lamps import HRGBIC, choices
from tests.lamps.choices import PALETTE as STRIP_PALETTE
from tests.lamps.colour import SECTIONED
from tests.lamps.layered import BLANK_LAYER, FILL_PATTERNS, MOVE_DISTANCE, twinkles
from tests.lamps.music import STANDARD_MUSIC_MODES, strip_music
from tests.lamps.picture import CAPTURE_REGION_VIDEO, NAMES, SAME_TONE_DETECTION
from tests.lamps.recipes import LONG_STRIP, MUSIC_PALETTE, day_and_night_mode, fountain_mode, piano_mode

DIY_SLOTS = (1, 240)

type Menu = tuple[MusicMode, ...] | Callable[[int], tuple[MusicMode, ...]]


def _music_product(
    music: Menu,
    *,
    sku: str = HRGBIC.sku,
    sections: SectionLayout | int = 15,
    lights: int | None = 15,
    from_threshold: Menu | None = None,
    threshold: str = "2.00.00",
) -> Product:
    def describe(unit, spec, via, read):
        yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
        selected = from_threshold if from_threshold is not None and unit.firmware.at_least(threshold) else music
        yield spec.light(
            power=via.power,
            brightness=via.percent(confirm=read.brightness),
            rgb=SECTIONED,
            confirm_rgb=read.ack,
            confirm_white=None,
            confirm_power=read.power,
            power_is_on=exactly_one,
        )
        if lights is not None:
            yield spec.layout(
                lights=read.installed_lights(nominal=lights, physical_limit=0x7FFF, odd_count=capped_or_normal)
            )
        yield spec.brush(RED)
        yield spec.sections(
            sections,
            rgb=SECTIONED,
            confirm=Read.SEGMENTS,
            confirm_brightness=None,
            white_reach=as_picked,
            brightness_reach=as_picked,
            lowest_brightness=None,
            unlit=(0, 0, 0),
            every_section=via.one_by_one,
        )
        yield spec.layer_limits(
            effects=LayerCounts(layers=5, colours=6, brightness_patterns=3),
            scenes=LayerCounts(layers=5, colours=6, brightness_patterns=3),
            fewest_colours=1,
            blank=BLANK_LAYER,
            fill_patterns=FILL_PATTERNS,
            editor_lights=15,
            brightness_orders=(
                "Brightest to Darkest",
                "Brightest, Darkest, Brightest",
                "Darkest to Brightest",
                "Darkest, Brightest, Darkest",
            ),
            movement_directions=("Forward", "Forward and Back", "Backward", "Back and Forward"),
            brightness_types=("Unified", "Gradient"),
            distributions=(
                ("Unified", ()),
                ("By IC", ("Forward", "Backward")),
                ("By Segment", ("Forward", "Backward")),
                ("By Segment with Gradient", ("Forward", "Backward")),
            ),
            move_distance=MOVE_DISTANCE,
        )
        yield spec.design(
            unit.menu.layers(twinkles),
            via.upload_then_start_as_scene(
                default=402,
                upload_reply="status",
                write_start=via.diy_selector,
                numbered=False,
                confirm_start=False,
                before_write_interval=0.0,
                authored_before_write_interval=0.0,
            ),
            confirm=read.mode,
        )
        yield spec.reports(read.music(described_music))
        modes = selected(15) if callable(selected) else selected
        start = choices.music_start("both_bars_selector") if sku == "HPAIR" else via.music
        yield spec.music(
            selected,
            start if any(mode.starts == BY_LAMP for mode in modes) else None,
            sensitivity=Span(0, 99, 99),
            confirm=read.mode,
            carry=CarryOver(
                sensitivity=KEPT,
                style=NO_EFFECT,
                colour_mode=NO_EFFECT,
                colour=NO_EFFECT,
                colour_under_automatic=False,
            ),
            start_mode=modes[0].slug,
            upload_reply="status",
            before_write_interval=0.0,
        )
        yield spec.reports(read.mode)

    return replace(HRGBIC, sku=sku, describe=describe)


CHOICE = MusicMode(
    "aimed",
    MusicCode.sprawl,
    MusicPreset(MUSIC_PALETTE, {"start_point": "out"}),
    parameters={
        "start_point": MusicParameterSpec(
            "select",
            "out",
            options=("up", "out", "down"),
            labels={"up": "Up", "out": "Out", "down": "Down"},
            allow_none=False,
            label="Setting",
        )
    },
    colour_modes=(),
    default_colour_mode=None,
    style_labels=None,
    label="Aimed",
    palette_range=(1, 8),
    default_calm=False,
    sensitivity_alone=False,
    starts=BY_LAMP,
    upload=effect_bodies.music_body,
)


def _music_with_sprawl(lights: int) -> tuple[MusicMode, ...]:
    return *strip_music(lights), CHOICE


def _music_model(music: Menu, *, sku: str = HRGBIC.sku, lights: int | None = 15) -> Resolved:
    return resolve_for(_music_product(music, sku=sku, lights=lights))


def _video_model(base: Resolved, **settings) -> Resolved:
    assert base.video_spec is not None
    return replace(
        base,
        declarations=tuple(
            replace(item, **settings) if item is base.video_spec else item for item in base.declarations
        ),
    )


MODEL = resolve_for(HRGBIC, firmware="1.06.00", hardware="1.00.03", protocol="10/1")
VIDEO_MODEL = resolve_for(
    lamps.HVIDEO,
    protocol="2/1",
    firmware="1.10.04",
    hardware="3.02.01",
    wifi_firmware="1.00.30",
    wifi_hardware="1.03.00",
)
BORDER_VIDEO = resolve_for(lamps.BORDER_VIDEO)
DIRECT_VIDEO = resolve_for(lamps.DIRECT_VIDEO)
PAIRED_MUSIC = _music_model(
    (
        MusicMode(
            "rhythm",
            3,
            colour_targets={"left": 1, "right": 2},
            colour_target_labels={"left": "Left", "right": "Right"},
            colour_modes=("auto", "specified"),
            default_colour_mode="auto",
            style_labels=None,
            label="Rhythm",
            default_calm=False,
            sensitivity_alone=False,
            default_colour=RED,
            starts=BY_LAMP,
        ),
    ),
    sku="HPAIR",
)

FIXED_CODE = 7

ADVANCED = "template:native-diy:501"


_CONTRAST = VideoControl(
    "hdr_contrast",
    "HDR contrast",
    (VideoNumber("hdr_contrast", "HDR contrast", 1, 1, 4),),
    lambda position: frame(0x33, 0xA9, 0x11, 2, 1, position),
    partial=True,
    evidence="hdr_contrast",
)


def test_hdr_positions_are_optional_and_independent_of_saturation() -> None:
    assert BORDER_VIDEO.video is not None
    model = _video_model(BORDER_VIDEO, controls=(_CONTRAST,), border=None, blank_screen=None)
    template = video_template(model, "movie")
    assert template["hdr_contrast"] is None
    for position in range(1, 5):
        intent = compile_content(model, {**template, "hdr_contrast": position}).intent
        assert isinstance(intent, VideoIntent) and intent.settings == (VideoRegister("hdr_contrast", position),)
        assert frames(model, intent.settings[0])[0][:6] == bytes([0x33, 0xA9, 0x11, 2, 1, position])
    for invalid in (False, 0, 5, 50):
        with pytest.raises(EffectError, match="hdr_contrast"):
            compile_content(model, {**template, "hdr_contrast": invalid})
    omitted = compile_content(model, template).intent
    assert isinstance(omitted, VideoIntent)
    assert not complete(
        omitted, lambda _: None, lambda _: VideoIntent("movie", settings=(VideoRegister("hdr_contrast", 2),))
    ).settings


def test_black_border_profile_is_optional_typed_and_admitted_by_wifi_firmware() -> None:
    template = video_template(BORDER_VIDEO, "movie")
    assert template["black_border"] is None
    descriptor = next(
        setting
        for setting in projection.catalogue(BORDER_VIDEO)["video"]["settings"]
        if setting["id"] == "black_border"
    )
    assert descriptor["fields"][0]["control"] == {"kind": "switch", "default": False}
    for enabled in (False, True):
        intent = compile_content(BORDER_VIDEO, {"kind": "video", "mode": "movie", "black_border": enabled}).intent
        assert isinstance(intent, VideoIntent)
        assert intent.settings == (BlackBorder(enabled),)
        assert frames(BORDER_VIDEO, intent.settings[0])[0][:5] == bytes([0x33, 0xA9, 0x0B, 1, enabled])
    for omitted in ({}, {"black_border": None}):
        intent = compile_content(BORDER_VIDEO, {"kind": "video", "mode": "movie", **omitted}).intent
        assert isinstance(intent, VideoIntent)
        assert not complete(
            intent, lambda _key: None, lambda _intent: VideoIntent("movie", settings=(BlackBorder(True),))
        ).settings
    with pytest.raises(EffectError, match="true or false"):
        compile_content(BORDER_VIDEO, {"kind": "video", "mode": "movie", "black_border": 1})

    def describe(unit, spec, via, read):
        yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
        yield spec.light(
            power=via.power,
            confirm_rgb=None,
            confirm_white=None,
            brightness=via.percent(confirm=read.ack),
            confirm_power=read.power,
            power_is_on=exactly_one,
        )
        yield spec.video(
            (("movie", "Movie"), ("game", "Game")),
            CAPTURE_REGION_VIDEO,
            border=via.black_border(is_on=exactly_one, evidence=Read.BLACK_BORDER, start=False)
            if unit.wifi_firmware.at_least("1.00.11")
            else None,
            sound=False,
            names=NAMES,
            confirm=read.mode,
            mode_settings=frozenset({VideoSetting.CAPTURE_REGION, VideoSetting.SATURATION}),
        )
        yield spec.reports(read.mode, read.video)

    gated = replace(lamps.BORDER_VIDEO, describe=describe)
    for firmware, admitted in ((None, False), ("1.00.10", False), ("1.00.11", True)):
        model = resolve_for(gated, protocol="2/1", wifi_firmware=firmware)
        assert (VideoSetting.BLACK_BORDER in model.video_settings) is admitted
        if admitted:
            assert frames(model, BlackBorder(False))
        else:
            with pytest.raises(ValueError, match="black_border"):
                frames(model, BlackBorder(False))


def test_direct_white_balance_uses_one_scale_without_gains_or_an_assumed_position() -> None:
    assert video_template(DIRECT_VIDEO, "movie")["white_balance_position"] is None
    descriptor = next(
        setting
        for setting in projection.catalogue(DIRECT_VIDEO)["video"]["settings"]
        if setting["id"] == "white_balance"
    )
    assert descriptor["fields"][0]["control"] == {"kind": "number", "default": None, "min": 1, "max": 100}
    for position in (1, 50, 100):
        compiled = compile_content(DIRECT_VIDEO, {"kind": "video", "mode": "movie", "white_balance_position": position})
        assert isinstance(compiled.intent, VideoIntent)
        assert compiled.intent.settings == (WhiteBalance(position),)
        assert frames(DIRECT_VIDEO, compiled.intent.settings[0])[0][:5] == bytes([0x33, 0xA9, 6, 1, position])
    for invalid_position in (0, 101, -1, True, 1.5):
        with pytest.raises(EffectError):
            compile_content(
                DIRECT_VIDEO, {"kind": "video", "mode": "movie", "white_balance_position": invalid_position}
            )
        with pytest.raises(ValueError, match="white balance must be a position"):
            frames(DIRECT_VIDEO, WhiteBalance(cast(int, invalid_position)))
    for omitted in ({}, {"white_balance_position": None}):
        intent = compile_content(DIRECT_VIDEO, {"kind": "video", "mode": "movie", **omitted}).intent
        assert isinstance(intent, VideoIntent)

        def default(_intent):
            return VideoIntent("movie", settings=(WhiteBalance(50),))

        for model in (DIRECT_VIDEO, VIDEO_MODEL):
            assert complete(intent, lambda _key: None, default, model=model).settings == ()
    assert DIRECT_VIDEO.video is not None
    assert isinstance(DIRECT_VIDEO.video.white_balance, WhiteBalanceScale)


@pytest.mark.parametrize("code", [0x4A, 0x71])
def test_counted_palette_style_edit_uploads_before_selecting(code: int) -> None:
    mode = MusicMode(
        "styled",
        CountedPaletteMusic.OutdoorMode(code),
        MusicPreset(((1, 2, 3),), {"direction": CountedPaletteMusic.Rotation.clockwise}),
        parameters={
            "direction": MusicParameterSpec.choice(
                CountedPaletteMusic.Rotation.clockwise,
                *CountedPaletteMusic.Rotation,
                labels={item.name: item.name for item in CountedPaletteMusic.Rotation},
                label="Setting",
            )
        },
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label="Styled",
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        starts=BY_LAMP,
        upload=effect_bodies.music_body,
    )
    model = _music_model(counted_palette(mode, upload=music_body, starts=start_command), sku="MUSICCOUNTED")
    content = music_template(model, mode.slug)
    content["parameters"]["direction"] = "counterclockwise"
    intent = compile_content(model, content).intent
    assert isinstance(intent, MusicIntent)
    upload, _, selector = frames(model, replace(intent, sensitivity=50))
    assert upload[4:11] == bytes((0x41, code, 1, 1, 2, 3, 1))
    assert selector[:5] == bytes((0x33, 5, 0x13, code, 50))
    assert frames(model, replace(intent, sensitivity=50, sensitivity_only=True)) == [selector]


def test_counted_palette_mode_without_preset_starts_with_just_the_selector() -> None:
    mode = MusicMode(
        "plain",
        5,
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label="Plain",
        default_calm=False,
        sensitivity_alone=True,
        starts=BY_LAMP,
    )
    model = _music_model(counted_palette(mode, upload=music_body, starts=start_command), sku="MUSICCOUNTED")
    [selector] = frames(model, MusicIntent("plain", 40))
    assert selector[:5] == bytes.fromhex("3305130528")
    with pytest.raises(ValueError, match="has no fixed colour"):
        frames(model, MusicIntent("plain", 40, colour=(1, 2, 3)))


@pytest.mark.parametrize(
    "mode",
    [
        MusicMode(
            "plain",
            5,
            colour_modes=("auto", "specified"),
            default_colour_mode="auto",
            style_labels=None,
            label="Plain",
            default_calm=False,
            sensitivity_alone=True,
            default_colour=RED,
            starts=BY_LAMP,
        ),
        MusicMode(
            "plain",
            5,
            colour_modes=("auto",),
            default_colour_mode=None,
            style_labels=None,
            label="Plain",
            default_calm=False,
            sensitivity_alone=True,
            starts=BY_LAMP,
        ),
        MusicMode(
            "plain",
            5,
            colour_modes=(),
            default_colour_mode="auto",
            style_labels=None,
            label="Plain",
            default_calm=False,
            sensitivity_alone=True,
            starts=BY_LAMP,
        ),
        MusicMode(
            "plain",
            5,
            colour_modes=(),
            default_colour_mode=None,
            style_labels=("Dynamic", "Soft"),
            label="Plain",
            default_calm=False,
            sensitivity_alone=True,
            starts=BY_LAMP,
        ),
        MusicMode(
            "plain",
            5,
            colour_modes=(),
            default_colour_mode=None,
            parameters={
                "style": MusicParameterSpec(
                    "switch",
                    False,
                    allow_none=False,
                    label="Setting",
                )
            },
            style_labels=None,
            label="Plain",
            default_calm=False,
            sensitivity_alone=True,
            starts=BY_LAMP,
        ),
        MusicMode(
            "styled",
            5,
            MusicPreset(((1, 2, 3),), {"background": (4, 5, 6)}),
            parameters={
                "background": MusicParameterSpec(
                    "colour",
                    (4, 5, 6),
                    allow_none=True,
                    label="Setting",
                )
            },
            colour_modes=(),
            default_colour_mode=None,
            style_labels=None,
            label="Styled",
            palette_range=(1, 8),
            default_calm=False,
            sensitivity_alone=True,
            starts=BY_LAMP,
            upload=effect_bodies.music_body,
        ),
        MusicMode(
            "styled",
            5,
            MusicPreset(((1, 2, 3),), {"background": 0, "brightness": 15}),
            parameters={
                "background": MusicParameterSpec(
                    "colour",
                    (0, 0, 0),
                    allow_none=False,
                    label="Setting",
                )
            },
            colour_modes=(),
            default_colour_mode=None,
            style_labels=None,
            label="Styled",
            palette_range=(1, 8),
            default_calm=False,
            sensitivity_alone=True,
            starts=BY_LAMP,
            upload=effect_bodies.music_body,
        ),
    ],
)
def test_counted_palette_selector_rejects_unwritable_settings(mode: MusicMode) -> None:
    with pytest.raises(ValueError, match="counted-palette music"):
        counted_palette(mode, upload=music_body, starts=start_command)


def test_counted_palette_colour_and_brightness_keep_their_declared_order() -> None:
    mode = MusicMode(
        "background",
        CountedPaletteMusic.OutdoorMode.hopping,
        MusicPreset(((1, 2, 3),), {"background": (0, 0, 0), "relative_brightness": 15}),
        parameters={
            "background": MusicParameterSpec(
                "colour",
                (0, 0, 0),
                allow_none=False,
                label="Setting",
            ),
            "relative_brightness": MusicParameterSpec(
                "number",
                15,
                minimum=0,
                maximum=50,
                counted=False,
                allow_none=False,
                label="Setting",
            ),
        },
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label="Background",
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        starts=BY_LAMP,
        upload=effect_bodies.music_body,
    )
    model = _music_model(counted_palette(mode, upload=music_body, starts=start_command), sku="MUSICCOUNTED")
    content = music_template(model, mode.slug)
    content.update(parameters={"relative_brightness": 30, "background": [4, 5, 6]}, palette=[[7, 8, 9]])
    intent = compile_content(model, content).intent
    assert isinstance(intent, MusicIntent)
    upload, _, selector = frames(model, intent)
    assert upload[4:14] == bytes.fromhex("4148010708090405061e")
    assert selector[:5] == bytes.fromhex("3305134863")


def test_counted_palette_music_uses_mode_specific_palette_limits() -> None:
    mode = MusicMode(
        "hopping",
        CountedPaletteMusic.OutdoorMode.hopping,
        MusicPreset(((1, 2, 3), (4, 5, 6)), {"background": (0, 0, 0), "relative_brightness": 25}),
        parameters={
            "relative_brightness": MusicParameterSpec(
                "number",
                25,
                minimum=0,
                maximum=50,
                counted=False,
                allow_none=False,
                label="Setting",
            )
        },
        palette_range=(2, 3),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label="Hopping",
        default_calm=False,
        sensitivity_alone=True,
        starts=BY_LAMP,
        upload=effect_bodies.music_body,
    )
    model = _music_model(counted_palette(mode, upload=music_body, starts=start_command), sku="MUSICCOUNTED")
    limits = projection.catalogue(model)["music"]["settings"]["hopping"]["palette"]
    assert (limits["min"], limits["max"]) == (2, 3)
    content = {"kind": "music", "mode": "hopping", "sensitivity": 50, "palette": [[1, 2, 3]], "parameters": {}}
    with pytest.raises(EffectError, match="palette"):
        compile_content(model, content)
    content["palette"] = [[1, 2, 3], [4, 5, 6]]
    content["parameters"] = {"relative_brightness": 30}
    compiled = compile_content(model, content)
    assert isinstance(compiled.intent, MusicIntent)
    sent = frames(model, compiled.intent)
    assert sent[0][4:17] == bytes.fromhex("4148020102030405060000001e")
    assert sent[-1][:5] == bytes.fromhex("3305134832")
    with pytest.raises(ValueError, match="2 to 3"):
        frames(model, MusicIntent("hopping", palette=((1, 2, 3),)))


def test_music_select_parameter_uses_its_declared_wire_value() -> None:
    mode = MusicMode(
        "directional",
        CountedPaletteMusic.OutdoorMode.jumping,
        MusicPreset(((1, 2, 3),), {"direction": 0}),
        parameters={
            "direction": MusicParameterSpec(
                "select",
                "up",
                options=("up", "down"),
                wire_values=(0, 1),
                labels={"up": "Up", "down": "Down"},
                allow_none=False,
                label="Setting",
            )
        },
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label="Directional",
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=True,
        starts=BY_LAMP,
        upload=effect_bodies.music_body,
    )
    model = _music_model(counted_palette(mode, upload=music_body, starts=start_command), sku="MUSICCOUNTED")
    sent = frames(model, MusicIntent("directional", parameters=(("direction", "down"),)))
    assert sent[0][4:11] == bytes.fromhex("414a0101020301")
    with pytest.raises(ValueError, match="wire values"):
        MusicParameterSpec(
            "select",
            "up",
            options=("up", "down"),
            wire_values=(0,),
            labels={"up": "Up", "down": "Down"},
            allow_none=False,
            label="Setting",
        )


def test_music_body_format_follows_resolved_identity() -> None:
    compact = counted_palette(
        MusicMode(
            "hopping",
            CountedPaletteMusic.OutdoorMode.hopping,
            MusicPreset(((1, 2, 3),), {"background": (0, 0, 0), "relative_brightness": 25}),
            colour_modes=(),
            default_colour_mode=None,
            style_labels=None,
            label="Hopping",
            palette_range=(1, 8),
            default_calm=False,
            sensitivity_alone=False,
            starts=BY_LAMP,
            upload=effect_bodies.music_body,
        ),
        upload=music_body,
        starts=start_command,
    )
    model = _music_product(strip_music, from_threshold=compact)
    standard = resolve_for(model, firmware="1.00.00")
    resolved_compact = resolve_for(replace(model, sku="MUSICCOUNTED"), firmware="2.00.00")
    intent = MusicIntent("hopping", sensitivity=50)
    assert frames(standard, intent) != frames(resolved_compact, intent)
    assert frames(resolved_compact, intent)[0][4:14] == bytes.fromhex("41480101020300000019")


@pytest.mark.parametrize("field", ["brightness_algorithm", "unknown_type_high", "unknown_type_low"])
def test_named_layer_flags_are_range_checked(field: str) -> None:
    content = {"kind": "layered", "layers": [{**preset_layer_content(BLANK_LAYER), field: 16}]}

    with pytest.raises(EffectError):
        compile_content(MODEL, content, diy_code=0)


@pytest.mark.parametrize(("gradient", "low", "bits"), [(True, 0, 0b10), (False, 1, 0b01), (True, 1, 0b11)])
def test_a_layer_s_brightness_type_is_sent_as_stored(gradient: bool, low: int, bits: int) -> None:
    def sent(**brightness_type: object) -> bytes:
        layer = {**preset_layer_content(BLANK_LAYER), **brightness_type}
        intent = compile_content(MODEL, {"kind": "layered", "layers": [layer]}, diy_code=1).intent
        return b"".join(frames(MODEL, intent))

    even = sent(brightness_gradient=False, unknown_type_low=0)
    other = sent(brightness_gradient=gradient, unknown_type_low=low)
    flags, _checksum = [(before, after) for before, after in zip(even, other, strict=True) if before != after]
    assert flags == (BLANK_LAYER.brightness_algorithm << 4, BLANK_LAYER.brightness_algorithm << 4 | bits)


def test_a_layered_effect_is_sent_as_stored_and_refuses_what_does_not_fit() -> None:
    layer = preset_layer_content(BLANK_LAYER)
    stored = {"type": 1, "param_1": 0xFF, "param_2": 0xFE}  # more ICs than the lamp has

    def compiled(selection: dict[str, int]) -> list[bytes]:
        content = {"kind": "layered", "layers": [{**layer, "selection": selection}]}
        return frames(MODEL, compile_content(MODEL, content, diy_code=1).intent)

    assert bytes(stored.values()) in b"".join(compiled(stored))
    with pytest.raises(EffectError):
        compiled({**stored, "param_2": 0x100})


MOVIE = video_template(VIDEO_MODEL, "movie")


def test_a_blank_screen_delay_outside_what_the_lamp_is_sent_is_replaced() -> None:
    sent = frames(BORDER_VIDEO, BlankScreen(True, BlankScreenPolicy(1, 1000, 60)))
    assert sent == frames(BORDER_VIDEO, BlankScreen(True, BlankScreenPolicy(1, 10, 300)))
    assert sent != frames(BORDER_VIDEO, BlankScreen(True, BlankScreenPolicy(1, 240, 240)))


def test_saved_paint_cannot_assume_the_destination_has_the_same_styles() -> None:
    draft = {"kind": "painted", "speed": 50, "effect": "withdrawn"}
    with pytest.raises(EffectError, match="unknown painted effect"):
        compile_content(MODEL, draft, diy_code=24)
    with pytest.raises(EffectError, match="cannot run painted effects"):
        compile_content(_music_model(STANDARD_MUSIC_MODES), draft, diy_code=24)


def test_video_template_omits_settings_without_runtime_registers() -> None:
    movie = video_template(resolve_for(lamps.HVIDEO, protocol="2/1"), "movie")
    assert movie["white_balance_position"] is None
    assert movie["relative_brightness"] is None
    assert movie["blank_screen"] is None


@pytest.mark.parametrize(
    ("change", "refusal"),
    [
        pytest.param({"hdmi_input": 1}, "no video setting hdmi_input", id="another-lamp-setting"),
        pytest.param({"white_balance_position": 21}, "white_balance_position", id="off-the-scale"),
        pytest.param({"relative_brightness": {"left": 0}}, "left", id="unlit-edge"),
        ({"relative_brightness": [100]}, "each zone"),
        ({"capture_mode": "smooth"}, "no video capture mode"),
        pytest.param({"blank_screen": None, "blank_screen_detection": 1}, "needs blank_screen", id="orphan-policy"),
        pytest.param({"sound_effects": 1}, "true or false", id="not-a-flag"),
    ],
)
def test_a_video_profile_outside_the_model_is_refused(change: dict[str, object], refusal: str) -> None:
    with pytest.raises(EffectError, match=refusal):
        compile_content(VIDEO_MODEL, {**MOVIE, **change})


def test_a_video_profile_keeps_its_own_blank_screen_policy() -> None:
    policy = {
        "blank_screen_detection": 1,
        "blank_screen_low_brightness_duration_seconds": 5,
        "blank_screen_same_tone_duration_seconds": 180,
    }
    intent = compile_content(VIDEO_MODEL, {**MOVIE, "blank_screen": True, **policy}).intent
    assert isinstance(intent, VideoIntent)
    assert BlankScreen(True, BlankScreenPolicy(1, 5, 180)) in intent.settings


@pytest.mark.parametrize(
    ("low", "same", "offered"),
    [
        (5, 120, True),
        (59, 1800, True),
        (60, 180, True),
        (300, 240, True),
        (4, 120, False),
        (61, 120, False),
        (301, 120, False),
        (300, 119, False),
        (300, 121, False),
        (300, 1801, False),
    ],
)
def test_explicit_blank_screen_timer_choices(low: int, same: int, offered: bool) -> None:
    assert VIDEO_MODEL.video is not None
    model = BORDER_VIDEO
    content = {
        **MOVIE,
        "blank_screen": True,
        "blank_screen_detection": 2,
        "blank_screen_low_brightness_duration_seconds": low,
        "blank_screen_same_tone_duration_seconds": same,
    }
    if offered:
        intent = compile_content(model, content).intent
        assert isinstance(intent, VideoIntent)
        assert BlankScreen(True, BlankScreenPolicy(2, low, same)) in intent.settings
    else:
        with pytest.raises(EffectError, match="not an offered duration"):
            compile_content(model, content)


def test_only_the_lamps_blank_screen_detections_compile() -> None:
    video = BORDER_VIDEO.video_spec
    assert video and video.blank_screen and video.blank_screen.timers
    timers = video.blank_screen.timers._replace(detections=(SAME_TONE_DETECTION,))
    offered = replace(video, blank_screen=replace(video.blank_screen, timers=timers))
    declarations = tuple(offered if each is video else each for each in BORDER_VIDEO.declarations)
    model = replace(BORDER_VIDEO, declarations=declarations)
    content = {
        **MOVIE,
        "blank_screen": True,
        "blank_screen_detection": 2,
        "blank_screen_low_brightness_duration_seconds": timers.low_brightness[0],
        "blank_screen_same_tone_duration_seconds": timers.same_tone[0],
    }
    assert isinstance(compile_content(model, content).intent, VideoIntent)
    with pytest.raises(EffectError, match="blank_screen_detection"):
        compile_content(model, {**content, "blank_screen_detection": 1})


def test_a_route_that_fixes_its_start_code_is_what_the_record_expects() -> None:
    protocol_1_1 = resolve_for(
        lamps.HVIDEO,
        firmware="1.06.01",
        hardware="1.00.05",
        protocol="1/1",
        wifi_firmware="1.00.30",
        wifi_hardware="1.03.00",
    )
    palette = next(item for item in protocol_1_1.designs if EffectKind.PALETTE in item.kinds)
    model = replace(
        protocol_1_1,
        declarations=tuple(
            replace(
                item,
                apply=Operations.upload_then_start(
                    fixed=FIXED_CODE,
                    upload_reply="status",
                    write_start=Operations.diy_selector,
                    numbered=False,
                    confirm_start=False,
                    before_write_interval=0.0,
                ),
            )
            if item is palette
            else item
            for item in protocol_1_1.declarations
        ),
    )
    fixed = model.effects[EffectKind.PALETTE]
    template = {
        "kind": PALETTE_KIND,
        "family": 0,
        "style": 0,
        "speed": 50,
        "palette": [[0, 0, 255]],
    }

    with pytest.raises(EffectError, match="only from code"):
        compile_content(model, template, diy_code=FIXED_CODE + 1)

    assert compile_content(model, template).signature == f"{fixed.start.value}:{FIXED_CODE}"
    assert compile_content(model, template, diy_code=0).signature == f"{fixed.start.value}:{FIXED_CODE}"


def test_palette_shape_uses_its_kind_route() -> None:
    single = {
        "kind": PALETTE_KIND,
        "family": 0,
        "style": 0,
        "speed": 50,
        "palette": [[0, 0, 255]],
    }
    with pytest.raises(EffectError, match="do not take an effects list"):
        compile_content(MODEL, {**single, "effects": [single]}, diy_code=24)
    with pytest.raises(EffectError, match="effects sequence"):
        compile_content(MODEL, {"kind": "palette_combined", "speed": 50, "palette": [[0, 0, 255]]}, diy_code=24)
    with pytest.raises(EffectError, match="Multi must contain"):
        compile_content(MODEL, {"kind": "palette_combined", "speed": 50, "effects": []}, diy_code=24)
    with pytest.raises(EffectError, match="DIY destination"):
        compile_content(MODEL, single, diy_code=True)


def _palette_model(monkeypatch, palette: PaletteSpec) -> Resolved:
    model = resolve_for(HRGBIC)
    monkeypatch.setitem(vars(model), "editors", replace(model.editors, palette=resolve_palette(palette)))
    return model


@pytest.mark.parametrize("combined", [False, True])
def test_selected_palette_family_bounds_reach_compiler_runtime_and_studio(combined: bool, monkeypatch) -> None:
    first, second = STRIP_PALETTE.families[:2]
    families = (replace(first, palette_max=3), replace(second, palette_min=2))
    model = _palette_model(monkeypatch, replace(STRIP_PALETTE, families=families))
    catalogue = projection.catalogue(model)["palette"]
    assert [family["palette_min"] for family in catalogue["effects"]] == [1, 2]
    pair = {"family": second.code, "style": second.substyles[0].code}
    selection = (
        {"kind": "palette_combined", "effects": [{"family": first.code, "style": first.substyles[0].code}, pair]}
        if combined
        else {"kind": PALETTE_KIND, **pair}
    )
    content = {**selection, "speed": 50, "palette": [[255, 0, 0]] * 2}
    compiled = compile_content(model, content, diy_code=24)
    assert isinstance(compiled.intent, PaletteDiy)
    assert frames(model, compiled.intent)
    for count in (1, 4 if combined else 9):
        with pytest.raises(EffectError, match="palette must contain 2"):
            compile_content(model, {**content, "palette": [[255, 0, 0]] * count}, diy_code=24)
        with pytest.raises(ValueError, match="palette must contain 2"):
            frames(model, replace(compiled.intent, palette=((255, 0, 0),) * count))


@pytest.mark.parametrize(
    ("palette", "message"),
    [
        (replace(STRIP_PALETTE, families=()), "valid records"),
        (replace(STRIP_PALETTE, families=(replace(STRIP_PALETTE.families[0], palette_min=0),)), "valid records"),
        (replace(STRIP_PALETTE, families=(replace(STRIP_PALETTE.families[0], palette_min=9),)), "valid records"),
        (replace(STRIP_PALETTE, families=(replace(STRIP_PALETTE.families[0], palette_max=86),)), "valid records"),
        (replace(STRIP_PALETTE, families=(None,)), "valid records"),
        (
            replace(STRIP_PALETTE, families=(replace(STRIP_PALETTE.families[0], code=256),)),
            "valid records",
        ),
        (
            replace(STRIP_PALETTE, families=(replace(STRIP_PALETTE.families[0], key=""),)),
            "valid records",
        ),
        (
            replace(STRIP_PALETTE, families=(replace(STRIP_PALETTE.families[0], supports_multi=1),)),
            "valid records",
        ),
        (
            replace(STRIP_PALETTE, families=(STRIP_PALETTE.families[0],) * 2),
            "codes must be unique",
        ),
    ],
)
def test_palette_admission_rejects_invalid_raw_profiles(palette: PaletteSpec, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        resolve_palette(palette)


def test_combined_palettes_are_offered_only_where_the_lamp_lists_them() -> None:
    single = Specification.design(
        Menus.palettes(STRIP_PALETTE, combined=False),
        Operations.counted_upload_then_start(
            slots=DIY_SLOTS,
            upload_reply="status",
            write_start=Operations.diy_selector,
            numbered=False,
            body_destination=FIXED_DIY_DESTINATION,
            confirm_start=False,
            before_write_interval=0.0,
        ),
        confirm=Reports.mode,
    )
    model = replace(MODEL, declarations=(MODEL.light, single))
    assert model.effects[EffectKind.PALETTE].transfer is Transfer.COUNTED
    assert EffectKind.PALETTE_COMBINED not in model.effects
    assert MODEL.effects[EffectKind.PALETTE_COMBINED].transfer is Transfer.BYTE_INDEX


@pytest.mark.parametrize("firmware", ["1.02.02", "1.02.03"])
def test_firmware_decides_combined_palettes_without_changing_music(firmware: str) -> None:
    def describe(unit, spec, via, read):
        yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
        yield spec.light(
            power=via.power,
            confirm_rgb=None,
            confirm_white=None,
            brightness=via.percent(confirm=read.ack),
            confirm_power=read.power,
            power_is_on=exactly_one,
        )
        yield spec.reports(read.music(described_music))
        yield spec.music(
            STANDARD_MUSIC_MODES,
            via.music,
            sensitivity=Span(0, 99, 99),
            confirm=read.mode,
            carry=CarryOver(
                sensitivity=KEPT,
                style=NO_EFFECT,
                colour_mode=NO_EFFECT,
                colour=NO_EFFECT,
                colour_under_automatic=False,
            ),
            start_mode=STANDARD_MUSIC_MODES[0].slug,
            upload_reply=None,
            before_write_interval=0.0,
        )
        yield spec.design(
            unit.menu.palettes(STRIP_PALETTE, combined=unit.firmware.at_least("1.02.03")),
            via.upload_then_start(
                slots=DIY_SLOTS,
                upload_reply="status",
                write_start=via.diy_selector,
                numbered=False,
                confirm_start=False,
                before_write_interval=0.0,
            ),
            confirm=read.mode,
        )

    model = replace(HRGBIC, describe=describe)
    assert {EffectKind.PALETTE_COMBINED in variant.effects for variant in model.variants} == {True, False}
    for target in (firmware, "1.02.03", "1.02.02", "1.02.03"):
        copied = resolve_for(model, firmware=target)
        admitted = EffectKind.PALETTE_COMBINED in copied.effects
        assert admitted is (target == "1.02.03")
        compiled = compile_content(copied, {"kind": "music", "mode": "energetic", "sensitivity": 50})
        assert compiled.mode == ("music", 5)
        assert frames(copied, compiled.intent)[-1][:4] == bytes((0x33, 0x05, 0x13, 5))


def test_a_named_choice_reaches_the_upload() -> None:
    model = _music_model((*strip_music(MODEL.lights or 20), CHOICE))
    compiled = compile_content(
        model,
        {
            "kind": "music",
            "mode": CHOICE.slug,
            "sensitivity": 50,
            "palette": [[255, 0, 0], [0, 0, 255]],
            "parameters": {"start_point": "down"},
        },
    )

    uploaded = frames(model, compiled.intent)

    assert uploaded[0][4:14] == bytes.fromhex("417c02ff00000000ff02")


def test_static_rgb_groups_scaled_segments_from_one() -> None:
    content = {
        "kind": "static_rgb",
        "segments": [[255, 0, 0], [255, 0, 0], *([None] * (MODEL.segments - 2))],
        "rgb_scale": 50,
    }
    compiled = compile_content(MODEL, content)
    assert compiled.mode == ("static", None)
    assert compiled.signature == "static"
    assert compiled.intent == SegmentColour((((1, 2), (128, 0, 0)),))
    without_segments = replace(
        MODEL,
        declarations=tuple(replace(item, rgb=None) if item is MODEL.sections else item for item in MODEL.declarations),
    )
    with pytest.raises(EffectError, match="cannot render"):
        compile_content(without_segments, content)
    with pytest.raises(EffectError, match="segments"):
        compile_content(MODEL, {**content, "segments": [[255, 0, 0]]})
    with pytest.raises(EffectError, match="at least one"):
        compile_content(MODEL, {**content, "segments": [None] * MODEL.segments})


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"calm": 0}, "calm must"),
        ({"palette": "red"}, "sequence of colours"),
        ({"parameters": []}, "mapping"),
        ({"part_palettes": {}}, "separate parts"),
        ({"colour": [255, 0, 0]}, "no fixed colour"),
    ],
)
def test_music_rejects_incompatible_saved_controls(changes, reason) -> None:
    mode = MusicMode(
        "rhythm",
        3,
        colour_modes=("auto",),
        default_colour_mode="auto",
        style_labels=None,
        label="Rhythm",
        default_calm=False,
        sensitivity_alone=False,
        starts=BY_LAMP,
    )
    model = _music_model((mode,))
    with pytest.raises(EffectError, match=reason):
        compile_content(model, {**music_template(model, "rhythm"), **changes})


def test_partial_music_intent_keeps_each_saved_attribute() -> None:
    assert MODEL.music is not None
    mode = next(mode for mode in MODEL.music.modes if mode.slug == "piano_keys")
    assert mode.preset is not None
    saved = MusicIntent(
        mode.slug,
        70,
        True,
        (1, 2, 3),
        tuple(reversed(mode.preset.palette)),
        (("gradient", True), ("key_count", 9)),
    )
    edited = MusicIntent(mode.slug, palette=mode.preset.palette, parameters=(("gradient", False),))

    completed = complete(edited, lambda _key: None, lambda _intent: saved)

    assert completed == MusicIntent(
        mode.slug,
        70,
        True,
        (1, 2, 3),
        mode.preset.palette,
        (("gradient", False), ("key_count", 9)),
    )


def test_authored_automatic_music_colour_overrides_a_fixed_colour_default() -> None:
    assert MODEL.music is not None
    mode = next(mode for mode in MODEL.music.modes if "specified" in mode.colour_modes)
    saved = MusicIntent(mode.slug, colour=(1, 2, 3))
    authored = compile_content(
        MODEL,
        {
            "kind": "music",
            "mode": mode.slug,
            "sensitivity": 50,
            "colour": None,
            "calm": None,
            "parameters": {},
        },
    ).intent

    assert isinstance(authored, MusicIntent)
    assert complete(authored, lambda _key: None, lambda _intent: saved).colour is None


def test_music_target_defaults_can_be_overridden_by_whole_light_or_automatic() -> None:
    saved = MusicIntent("rhythm", colour=(1, 2, 3), colour_target="left")
    inherit = complete(MusicIntent("rhythm"), lambda _key: None, lambda _intent: saved)
    whole = complete(MusicIntent("rhythm", whole_colour=True), lambda _key: None, lambda _intent: saved)
    automatic = complete(MusicIntent("rhythm", auto_colour=True), lambda _key: None, lambda _intent: saved)
    assert inherit.colour_target == "left"
    assert whole.colour_target is None and whole.colour is None
    assert automatic.colour_target is None and automatic.colour is None
    with pytest.raises(ValueError, match="needs a fixed colour"):
        complete(MusicIntent("rhythm", colour_target="right"), lambda _key: None, lambda _intent: saved)
    profile = compile_content(MODEL, {"kind": "music", "mode": "rhythm", "sensitivity": 50, "colour": [4, 5, 6]}).intent
    result = complete(profile, lambda _key: None, lambda _intent: saved)
    assert isinstance(result, MusicIntent) and result.colour_target is None
    missing_colour = compile_content(MODEL, {"kind": "music", "mode": "rhythm", "sensitivity": 50}).intent
    result = complete(missing_colour, lambda _key: None, lambda _intent: saved)
    assert isinstance(result, MusicIntent) and result.colour is None and result.colour_target is None


def test_music_targets_are_mode_and_identity_specific() -> None:
    model = _music_model(
        (
            MusicMode(
                "rhythm",
                3,
                colour_targets={"left": 1},
                colour_target_labels={"left": "Left"},
                colour_modes=("auto", "specified"),
                default_colour_mode="auto",
                style_labels=None,
                label="Rhythm",
                default_calm=False,
                sensitivity_alone=False,
                default_colour=RED,
                starts=BY_LAMP,
            ),
            MusicMode(
                "other",
                1,
                colour_modes=("auto", "specified"),
                default_colour_mode="auto",
                style_labels=None,
                label="Other",
                default_calm=False,
                sensitivity_alone=False,
                default_colour=RED,
                starts=BY_LAMP,
            ),
        ),
        sku="HPAIR",
    )
    base = {"kind": "music", "mode": "rhythm", "sensitivity": 30, "colour": [1, 2, 3]}
    for content in (
        {**base, "colour_target": "right"},
        {**base, "mode": "other", "colour_target": "left"},
        {**base, "colour": None, "colour_target": "left"},
    ):
        with pytest.raises(EffectError):
            compile_content(model, content)
    intent = compile_content(model, {**base, "colour_target": "left"}).intent
    other_identity = _music_model(
        (
            MusicMode(
                "rhythm",
                3,
                colour_modes=("auto", "specified"),
                default_colour_mode="auto",
                style_labels=None,
                label="Rhythm",
                default_calm=False,
                sensitivity_alone=False,
                default_colour=RED,
                starts=BY_LAMP,
            ),
        ),
        sku="HPAIR",
    )
    with pytest.raises(ValueError, match="no colour target"):
        frames(other_identity, intent)
    with pytest.raises(ValueError, match="fixed colour"):
        frames(model, MusicIntent("rhythm", colour_target="left"))


def test_targeted_music_cannot_use_a_selector_that_discards_the_target() -> None:
    intent = MusicIntent("rhythm", colour=(1, 2, 3), colour_target="left")
    with pytest.raises(ValueError, match="cannot target"):
        frames(PAIRED_MUSIC, replace(intent, sensitivity_only=True))


def test_music_target_projection_only_lists_declared_modes() -> None:
    targeted = projection.catalogue(PAIRED_MUSIC)["music"]["settings"]["rhythm"]
    assert targeted["colour_targets"] == [{"id": "left", "label": "Left"}, {"id": "right", "label": "Right"}]
    without_targets = _music_model(
        (
            MusicMode(
                "rhythm",
                3,
                colour_modes=("auto", "specified"),
                default_colour_mode="auto",
                style_labels=None,
                label="Rhythm",
                default_calm=False,
                sensitivity_alone=False,
                default_colour=RED,
                starts=BY_LAMP,
            ),
        ),
        sku="HPAIR",
    )
    assert "colour_targets" not in projection.catalogue(without_targets)["music"]["settings"]["rhythm"]


def test_music_target_compilation_cannot_mix_identity_capabilities() -> None:
    targeted = MusicMode(
        "rhythm",
        3,
        colour_targets={"left": 1},
        colour_target_labels={"left": "Left"},
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        style_labels=None,
        label="Rhythm",
        default_calm=False,
        sensitivity_alone=False,
        default_colour=RED,
        starts=BY_LAMP,
    )
    styled = MusicMode(
        "rhythm",
        3,
        style_labels=("Dynamic", "Soft"),
        colour_modes=("auto", "specified"),
        default_colour_mode="auto",
        label="Rhythm",
        default_calm=False,
        sensitivity_alone=False,
        default_colour=RED,
        starts=BY_LAMP,
    )
    product = _music_product((styled,), from_threshold=(targeted,), sku="HPAIR")
    model = resolve_for(product)
    content = {"kind": "music", "mode": "rhythm", "sensitivity": 30, "colour": [1, 2, 3], "colour_target": "left"}
    with pytest.raises(EffectError):
        compile_content(model, {**content, "calm": True})
    intent = compile_content(model, content).intent
    old = resolve_for(product, firmware="1.00.00")
    new = resolve_for(product, firmware="2.00.00")
    assert frames(new, intent)[0][7] == 1
    with pytest.raises(ValueError, match="no colour target"):
        frames(old, intent)


_LEVEL = MusicParameterSpec(
    "number",
    5,
    2,
    8,
    counted=False,
    allow_none=False,
    label="Setting",
)


@pytest.mark.parametrize(
    ("spec", "value", "refusal"),
    [
        pytest.param(_LEVEL, 1, "integer from 2 to 8", id="below-minimum"),
        pytest.param(_LEVEL, 9, "integer from 2 to 8", id="above-maximum"),
        pytest.param(_LEVEL, True, "integer from 2 to 8", id="bool-is-not-number"),
        pytest.param(
            MusicParameterSpec(
                "switch",
                False,
                allow_none=False,
                label="Setting",
            ),
            1,
            "true or false",
            id="not-switch",
        ),
        pytest.param(
            MusicParameterSpec(
                "select",
                "one",
                options=("one", "two"),
                labels={"one": "One", "two": "Two"},
                allow_none=False,
                label="Setting",
            ),
            "three",
            "one of",
            id="not-option",
        ),
        pytest.param(
            MusicParameterSpec(
                "colour",
                (1, 2, 3),
                allow_none=False,
                label="Setting",
            ),
            None,
            "cannot be null",
            id="colour-null",
        ),
        pytest.param(
            MusicParameterSpec(
                "colour",
                (1, 2, 3),
                allow_none=False,
                label="Setting",
            ),
            [1, 2],
            "an RGB colour",
            id="colour-too-short",
        ),
        pytest.param(
            MusicParameterSpec(
                "colour",
                (1, 2, 3),
                allow_none=False,
                label="Setting",
            ),
            [1, 2, 256],
            "an RGB colour",
            id="colour-too-high",
        ),
    ],
)
def test_music_parameters_follow_their_specs(spec: MusicParameterSpec, value: object, refusal: str) -> None:
    assert MODEL.music is not None
    mode = next(mode for mode in MODEL.music.modes if mode.slug == "rhythm")
    model = _music_model((replace(mode, parameters={"value": spec}),))
    content = {
        "kind": "music",
        "mode": mode.slug,
        "sensitivity": 50,
        "colour": None,
        "calm": None,
        "parameters": {"value": value},
    }

    with pytest.raises(EffectError, match=refusal):
        compile_content(model, content)


def test_music_colour_parameter_allows_none_only_when_its_spec_allows_it() -> None:
    assert MODEL.music is not None
    mode = next(mode for mode in MODEL.music.modes if mode.slug == "rhythm")
    spec = MusicParameterSpec(
        "colour",
        None,
        allow_none=True,
        label="Setting",
    )
    model = _music_model((replace(mode, parameters={"value": spec}),))
    content = {
        "kind": "music",
        "mode": mode.slug,
        "sensitivity": 50,
        "colour": None,
        "calm": None,
        "parameters": {"value": None},
    }

    intent = compile_content(model, content).intent

    assert isinstance(intent, MusicIntent)
    assert intent.parameters == (("value", None),)


@pytest.mark.parametrize(
    ("code", "slug", "minimum"), [(0x51, "fireflies", 4), (0x51, "shiny_palette", 1), (0x85, "spring", 2)]
)
def test_mode_palette_bounds_are_shared_by_studio_compiler_and_runtime(code: int, slug: str, minimum: int) -> None:
    mode = MusicMode(
        slug,
        code,
        MusicPreset(MUSIC_PALETTE, {}),
        palette_range=(minimum, 8),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label="Choice",
        default_calm=False,
        sensitivity_alone=False,
        starts=BY_LAMP,
        upload=effect_bodies.music_body,
    )
    model = _music_model((mode,))
    template = music_template(model, slug)
    settings = projection.catalogue(model)["music"]["settings"][slug]
    assert settings["palette"]["min"] == minimum
    assert settings["palette"]["max"] == 8
    colours = [[255, 0, 0]] * minimum
    assert frames(model, compile_content(model, {**template, "palette": colours}).intent)
    with pytest.raises(EffectError, match=f"{minimum} to 8 colours"):
        compile_content(model, {**template, "palette": colours[:-1]})
    with pytest.raises(ValueError, match=f"{minimum} to 8 colours"):
        frames(model, MusicIntent(slug, palette=((255, 0, 0),) * (minimum - 1)))


def test_music_compilation_accepts_palette_for_any_identity_but_runtime_checks_the_current_one() -> None:
    wide = MusicMode(
        "palette",
        0x51,
        MusicPreset(MUSIC_PALETTE, {}),
        palette_range=(1, 8),
        colour_modes=(),
        default_colour_mode=None,
        style_labels=None,
        label="Palette",
        default_calm=False,
        sensitivity_alone=False,
        starts=BY_LAMP,
        upload=effect_bodies.music_body,
    )
    narrow = replace(wide, palette_range=(4, 8))
    model = _music_product((narrow,), from_threshold=(wide,))
    content = {"kind": "music", "mode": "palette", "sensitivity": 50, "palette": [[255, 0, 0]]}
    intent = compile_content(resolve_for(model), content).intent
    assert frames(resolve_for(model, firmware="2.00.00"), intent)
    with pytest.raises(ValueError, match="4 to 8 colours"):
        frames(resolve_for(model, firmware="1.00.00"), intent)


def _day_and_night(lights: int) -> MusicMode:
    """Long strips start with more pieces the longer they are."""
    pieces = (lights * 7 + 49) // 50 if lights >= LONG_STRIP else lights // 2
    most = (lights + 4) // 5 if lights >= LONG_STRIP else lights // 2
    count = Span(low=min(pieces, 1), high=most, start=min(pieces, most))
    speed = Span(1, 50, 20 if lights >= LONG_STRIP else 10)
    return day_and_night_mode(pieces, count=count, speed=speed)


def _piano_keys(lights: int) -> MusicMode:
    """Long strips start with more keys the longer they are."""
    if lights >= LONG_STRIP:
        keys = Span(low=9, high=(lights * 3 + 4) // 5, start=(lights * 3 + 9) // 10)
    else:
        keys = Span(low=(lights + 1) // 2, high=lights, start=(lights * 3 + 3) // 4)
    speed = 35 if lights >= LONG_STRIP else 10
    return piano_mode(lights, keys=keys, speed=speed)


def test_long_strips_can_scale_their_piano_keys_and_day_and_night() -> None:
    strip = _music_product(
        lambda lights: (replace(_piano_keys(lights), code=0x07), _day_and_night(lights)),
        sections=SectionLayout(2, 100, round_up=True, fewest=1),
        lights=20,
    )
    for count, keys, speed, off_min, off_max, segments, day_speed in (
        (20, 15, 10, 5, 7, 10, 10),
        (30, 9, 35, 1, 4, 5, 20),
        (31, 10, 35, 1, 5, 5, 20),
        (45, 14, 35, 1, 7, 7, 20),
        (200, 60, 35, 1, 30, 28, 20),
    ):
        model = resolve_for(strip, lights=count)
        assert model.music is not None
        piano = next(mode for mode in model.music.modes if mode.slug == "piano_keys")
        day = next(mode for mode in model.music.modes if mode.slug == "day_and_night")
        assert piano.code == 0x07 and day.parameters["speed"].maximum == 50
        assert bytes([0, keys, speed, off_min, off_max]) in b"".join(frames(model, MusicIntent("piano_keys")))
        assert bytes([segments, day_speed, 0]) in b"".join(frames(model, MusicIntent("day_and_night")))
    model = resolve_for(strip, lights=200)
    edited = MusicIntent("piano_keys", parameters=(("key_count", 12),))
    assert bytes([0, 12, 35, 1, 6]) in b"".join(frames(model, edited))
    day_content = music_template(model, "day_and_night")
    with pytest.raises(EffectError, match="from 1 to 50"):
        compile_content(model, {**day_content, "parameters": {**day_content["parameters"], "speed": 51}})


def _strip_piano_keys(lights: int) -> MusicMode:
    """Long strips all start with the same number of keys."""
    if lights >= LONG_STRIP:
        keys = Span(low=9, high=(lights * 3 + 4) // 5, start=15)
    else:
        keys = Span(low=(lights + 1) // 2, high=lights, start=lights * 3 // 4)
    speed = 35 if lights > LONG_STRIP else 10
    return piano_mode(lights, keys=keys, speed=speed)


def test_a_one_light_strip_starts_its_piano_at_no_keys_but_only_offers_one() -> None:
    strip = _music_product(
        lambda lights: (_strip_piano_keys(lights),), sections=SectionLayout(2, 100, round_up=True, fewest=1), lights=1
    )
    model = resolve_for(strip, lights=1)
    assert model.music is not None
    piano = next(mode for mode in model.music.modes if mode.slug == "piano_keys")
    count = piano.parameters["key_count"]
    assert (count.default, count.minimum, count.maximum) == (0, 1, 1)
    assert bytes([0, 0, 10]) in b"".join(frames(model, MusicIntent("piano_keys")))


def _strip_day_and_night(lights: int) -> MusicMode:
    """The piece count is fixed by the strip and sets the starting speed, which alone can be changed."""
    pieces = max(1, (lights * 7 + 49) // 50 if lights >= LONG_STRIP else lights // 2)
    most = (lights + 4) // 5 if lights >= LONG_STRIP else lights // 2
    fastest = min(max(1, most), 50)
    speed = Span(1, fastest, min(pieces, fastest))
    return day_and_night_mode(pieces, count=None, speed=speed)


@pytest.mark.parametrize(("lights", "pieces", "speed"), [(29, 14, 14), (30, 5, 5), (60, 9, 9), (300, 42, 42)])
def test_day_and_night_speed_can_follow_the_piece_count(lights, pieces, speed) -> None:
    strip = _music_product(
        lambda count: (_strip_day_and_night(count),),
        sections=SectionLayout(2, 150, round_up=True, fewest=1),
        lights=lights,
    )
    model = resolve_for(strip, lights=lights)
    template = music_template(model, "day_and_night")
    assert template["parameters"] == {"speed": speed, "gradient": False}
    assert frames(model, MusicIntent("day_and_night"))[-2][11:14] == bytes((pieces, speed, 0))
    for changes, sent, gradient in (({}, speed, 0), ({"gradient": True}, speed, 1), ({"speed": 1}, 1, 0)):
        intent = compile_content(model, {**template, "parameters": template["parameters"] | changes}).intent
        assert frames(model, intent)[-2][11:14] == bytes((pieces, sent, gradient))


def test_a_lamp_can_give_a_standard_effect_a_fixed_colour() -> None:
    model = _music_model(
        (
            MusicMode(
                "energetic",
                STANDARD_MUSIC_MODES[0].code,
                colour_modes=("auto", "specified"),
                default_colour_mode="auto",
                style_labels=None,
                label="Energetic",
                default_calm=False,
                sensitivity_alone=False,
                default_colour=RED,
                starts=BY_LAMP,
            ),
        )
    )
    content = {**music_template(model, "energetic"), "colour": [1, 2, 3]}
    assert projection.catalogue(model)["music"]["settings"]["energetic"]["colour"] is True
    assert frames(model, compile_content(model, content).intent)[-1][1:11] == bytes(
        [0x05, 0x13, 0x05, 99, 0, 1, 1, 2, 3, 0]
    )
    assert "specified" not in STANDARD_MUSIC_MODES[0].colour_modes


def test_a_lamp_can_renumber_effects_by_identity_across_rebuilds() -> None:
    def menu(energetic: int, rhythm: int, lights: int) -> tuple[MusicMode, ...]:
        _energetic, standard_rhythm, *others = STANDARD_MUSIC_MODES
        piano = replace(_piano_keys(lights), code=0x07)
        return (
            MusicMode(
                "energetic",
                energetic,
                colour_modes=("auto", "specified"),
                default_colour_mode="auto",
                style_labels=None,
                label="Energetic",
                default_calm=False,
                sensitivity_alone=False,
                default_colour=RED,
                starts=BY_LAMP,
            ),
            replace(standard_rhythm, code=rhythm),
            *others,
            piano,
        )

    strip = _music_product(
        partial(menu, 0x05, 0x03),
        from_threshold=partial(menu, 0x03, 0x05),
        sections=SectionLayout(2, 25, round_up=True, fewest=1),
        lights=20,
    )
    model = resolve_for(strip, firmware="2.00.00", lights=30)
    assert model.music is not None
    modes = {mode.slug: mode for mode in model.music.modes}
    assert [modes[mode.slug].code for mode in STANDARD_MUSIC_MODES] == [0x03, 0x05, 0x04, 0x06]
    assert modes["energetic"].colour_modes == ("auto", "specified")
    assert modes["piano_keys"].code == 0x07
    assert b"\x00\x09\x23\x01\x04" in b"".join(frames(model, MusicIntent("piano_keys")))
    resized = resolve_for(strip, firmware="2.00.00", lights=31)
    assert resized.music is not None
    assert next(mode for mode in resized.music.modes if mode.slug == "energetic").code == 0x03
    assert b"\x00\x0a\x23\x01\x05" in b"".join(frames(resized, MusicIntent("piano_keys")))


@pytest.mark.parametrize("changes", [{"code": 3}, {"slug": "rhythm"}])
def test_music_slugs_and_codes_must_be_unique(changes) -> None:
    energetic, *others = STANDARD_MUSIC_MODES
    with pytest.raises(ValueError, match="slugs and codes must be unique"):
        _ = _music_model((replace(energetic, **changes), *others)).music


def test_an_effect_without_its_own_start_command_needs_the_lamps() -> None:
    model = _music_model(STANDARD_MUSIC_MODES)
    assert model.music_spec is not None
    startless = replace(
        model,
        declarations=tuple(replace(d, start=None) if d is model.music_spec else d for d in model.declarations),
    )
    with pytest.raises(ValueError, match="states a start command"):
        _ = startless.music


@pytest.mark.parametrize(("lights", "speed"), [(20, 10), (30, 10), (31, 35)])
def test_piano_key_edit_keeps_the_speed_for_the_light_count(lights: int, speed: int) -> None:
    model = _music_model((_strip_piano_keys(lights),), lights=lights)
    edited = MusicIntent("piano_keys", parameters=(("key_count", 12),))
    assert bytes([0, 12, speed, 1 if lights >= 30 else 5, 6]) in b"".join(frames(model, edited))


def test_only_a_fountain_direction_edit_recalculates_its_pieces() -> None:
    model = _music_model(
        (fountain_mode(30),),
        lights=30,
    )
    recoloured = MusicIntent("fountain", palette=((1, 2, 3), (4, 5, 6)))
    assert bytes((1, 2, 3, 85)) in b"".join(frames(model, recoloured))
    direction = MusicIntent("fountain", parameters=(("direction", "clockwise"),))
    assert bytes((0, 3, 5, 85)) in b"".join(frames(model, direction))


def test_rgbic_music_scales_bounds_and_wire_tails_across_light_counts() -> None:
    strip = _music_product(strip_music, sections=SectionLayout(2, 15, round_up=True, fewest=1), lights=20)
    at_15 = resolve_for(strip, lights=15)
    at_30 = resolve_for(strip, lights=30)
    at_45 = resolve_for(strip, lights=45)

    for candidate, piano_bounds, seg_max in ((at_15, (8, 15), 7), (at_30, (9, 18), 6), (at_45, (9, 27), 9)):
        assert candidate.music is not None
        modes = {mode.slug: mode for mode in candidate.music.modes}
        assert (modes["separation"].parameters["point"].minimum, modes["separation"].parameters["point"].maximum) == (
            1,
            5,
        )
        piano = modes["piano_keys"].parameters["key_count"]
        assert (piano.minimum, piano.maximum) == piano_bounds
        segments = modes["day_and_night"].parameters["segment_count"]
        assert (segments.minimum, segments.maximum) == (1, seg_max)

    # Unedited companion presets refresh with the reported physical IC count (`20 -> 15` and `20 -> 45`).
    assert b"\x03\x00\x61" in b"".join(frames(at_15, MusicIntent("separation")))
    assert b"\x03\x00\x63" in b"".join(frames(at_45, MusicIntent("separation")))
    assert b"\x00\x0b\x0a\x04\x05" in b"".join(frames(at_15, MusicIntent("piano_keys")))
    assert b"\x00\x0f\x23\x01\x07" in b"".join(frames(at_45, MusicIntent("piano_keys")))
    assert b"\x01\x02\x05\x55" in b"".join(frames(at_45, MusicIntent("fountain")))
    assert b"\x01\x03\x06" in b"".join(frames(at_45, MusicIntent("hopping")))

    # Separation gradient speed switches between <30 (94/97) and >=30 (98/99).
    sep_30 = b"".join(frames(at_30, MusicIntent("separation", parameters=(("gradient", True),))))
    assert b"\x03\x01\x62" in sep_30

    # Piano keys speed uses strict >30 (10 at 30 lights, 35 at 45 lights).
    piano_30 = b"".join(frames(at_30, MusicIntent("piano_keys", parameters=(("key_count", 12),))))
    piano_45 = b"".join(frames(at_45, MusicIntent("piano_keys", parameters=(("key_count", 12),))))
    assert b"\x00\x0c\x0a\x01\x06" in piano_30
    assert b"\x00\x0c\x23\x01\x06" in piano_45

    at_29 = resolve_for(strip, lights=29)
    for candidate, two, one in (
        (resolve_for(strip, lights=1), b"\x01\x01\x01\x50", b"\x00\x01\x01\x50"),
        (resolve_for(strip, lights=3), b"\x01\x01\x01\x50", b"\x00\x01\x01\x50"),
        (at_29, b"\x01\x01\x07\x50", b"\x00\x01\x09\x50"),
        (at_30, b"\x01\x02\x03\x55", b"\x00\x03\x05\x55"),
    ):
        default = frames(candidate, MusicIntent("fountain"))
        assert default == frames(candidate, MusicIntent("fountain", parameters=(("direction", "two_way"),)))
        assert two in b"".join(default)
        assert one in b"".join(frames(candidate, MusicIntent("fountain", parameters=(("direction", "clockwise"),))))

    fountain_45 = b"".join(frames(at_45, MusicIntent("fountain", parameters=(("direction", "clockwise"),))))
    assert b"\x00\x03\x08\x55" in fountain_45

    # At 30 lights, unedited day_and_night sends piece_count=7 while Studio's picker maximum (6) sends 6.
    unedited_30 = b"".join(frames(at_30, MusicIntent("day_and_night")))
    authored_30 = b"".join(frames(at_30, compile_content(at_30, music_template(at_30, "day_and_night")).intent))
    assert b"\x07\x14\x00" in unedited_30
    assert b"\x06\x14\x00" in authored_30


@pytest.mark.parametrize("sections", [SectionLayout(per_section=2, max_sections=15, round_up=True, fewest=1), 14])
def test_reported_count_sets_music_and_segment_bounds(sections) -> None:
    strip = _music_product(strip_music, sections=sections, lights=20)
    reported = resolve_for(strip, lights=13)

    assert reported.music == Music(
        strip_music(13),
        sensitivity_min=0,
        sensitivity_max=99,
        sensitivity_start=99,
        carry=CarryOver(
            sensitivity=KEPT,
            style=NO_EFFECT,
            colour_mode=NO_EFFECT,
            colour=NO_EFFECT,
            colour_under_automatic=False,
        ),
        start_mode="energetic",
        upload_reply="status",
    )
    assert reported.segments == (7 if isinstance(sections, SectionLayout) else sections)
    # At 13 lights day_and_night allows at most 6 segments, not 10.
    content = music_template(reported, "day_and_night")
    assert compile_content(reported, {**content, "parameters": {**content["parameters"], "segment_count": 6}})
    with pytest.raises(EffectError, match="from 1 to 6"):
        compile_content(reported, {**content, "parameters": {**content["parameters"], "segment_count": 7}})


@pytest.mark.parametrize("sections", [SectionLayout(per_section=2, max_sections=25, round_up=True, fewest=1), 14])
def test_rule_music_modes_survive_a_reported_light_count_change(sections) -> None:
    strip = _music_product(
        strip_music,
        sections=sections,
        lights=50,
        from_threshold=_music_with_sprawl,
        threshold="1.00.09",
    )
    at_13 = resolve_for(strip, firmware="1.06.00", lights=13)
    at_45 = resolve_for(strip, firmware="1.06.00", lights=45)

    assert at_13.music is not None and at_45.music is not None
    assert at_13.music.modes == _music_with_sprawl(13)
    assert at_45.music.modes == _music_with_sprawl(45)
    sprawl = compile_content(
        at_13,
        {
            "kind": "music",
            "mode": CHOICE.slug,
            "sensitivity": 50,
            "palette": [[255, 0, 0], [0, 0, 255]],
            "parameters": {"start_point": "down"},
        },
    )
    assert frames(at_13, sprawl.intent)
    returned = resolve_for(at_45.product, firmware="1.06.00", lights=13)
    assert returned.music == at_13.music
    assert returned.layered_presets == at_13.layered_presets
    assert returned == at_13
    day_13 = music_template(at_13, "day_and_night")
    with pytest.raises(EffectError, match="from 1 to 6"):
        compile_content(at_13, {**day_13, "parameters": {**day_13["parameters"], "segment_count": 7}})
    day_45 = music_template(at_45, "day_and_night")
    assert compile_content(at_45, {**day_45, "parameters": {**day_45["parameters"], "segment_count": 9}})


def test_music_resolution_is_idempotent() -> None:
    strip = _music_product(
        _music_with_sprawl,
        sections=SectionLayout(2, 15, round_up=True, fewest=1),
        lights=20,
    )
    resolved = resolve_for(strip, lights=13)
    assert resolved.music == resolve_for(resolved.product, lights=13).music


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"palette_range": (2, 3)}, "a palette range when it has a preset, and only then"),
        ({"preset": MusicPreset(MUSIC_PALETTE, {})}, "a palette range when it has a preset, and only then"),
        ({"preset": MusicPreset(MUSIC_PALETTE, {}), "palette_range": (3, 2)}, "invalid music palette range"),
        ({"preset": MusicPreset((), {}), "palette_range": (1, 8)}, "outside its mode's range"),
        (
            {"preset": MusicPreset(MUSIC_PALETTE, {}), "palette_range": (1, 8), "colour_modes": ("auto",)},
            "offers no colour choice",
        ),
        (
            {"preset": MusicPreset(MUSIC_PALETTE, {}), "palette_range": (1, 8), "default_colour_mode": "auto"},
            "offers no colour choice",
        ),
    ],
)
def test_music_effects_reject_impossible_colour_choices(changes, message) -> None:
    with pytest.raises(ValueError, match=message):
        MusicMode(
            "made_up",
            1,
            **{"colour_modes": (), "default_colour_mode": None, "style_labels": None, **changes},
            label="Made Up",
            default_calm=False,
            starts=BY_LAMP,
            upload=effect_bodies.music_body if "preset" in changes else None,
            sensitivity_alone=False,
        )


_VERTICAL = {"up": "Up", "down": "Down"}
