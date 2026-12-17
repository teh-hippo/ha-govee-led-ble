"""What leaving an effect writes back follows what this identity can be told."""

from dataclasses import replace

from custom_components.ha_govee_led_ble.models.vocab import Capability, Model, Music, MusicMode, Writers, resolve
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import (
    Colour,
    ColourTemp,
    MusicIntent,
    Power,
    PutBack,
    SegmentBrightness,
    SegmentColour,
    SegmentColourTemp,
    Snapshot,
    VideoIntent,
    frames,
    put_back,
    restore,
    steps,
)
from custom_components.ha_govee_led_ble.runtime.state import DeviceState
from custom_components.ha_govee_led_ble.runtime.status import InlineMusicObservation
from tests.lamps import HVIDEO as VIDEO_MODEL
from tests.lamps import NATIVE as CEILING_MODEL

RED = (255, 0, 0)


def _state(model: Model) -> DeviceState:
    state = DeviceState(lambda: model, retained_palette=True)
    state.observe({"power": True, "brightness": 60})
    return state


def test_a_whole_colour_lamp_restores_its_one_colour() -> None:
    model = resolve(CEILING_MODEL, "1.00.41", "1.04.03", (1, 1))
    state = _state(model)
    before = state.baseline
    state.observe({("colour", 1): RED})
    after = state.baseline
    assert before is None and after is not None
    assert restore(model, after) == [Colour(RED)]


def test_sections_without_section_brightness_restore_colours_only() -> None:
    for model in (resolve(CEILING_MODEL, "1.00.41", "1.04.03"), resolve(VIDEO_MODEL, "1.05.00", "1.00.05", (1, 1))):
        state = _state(model)
        state.observe({("colour", n): RED for n in range(1, model.segments + 1)})
        assert state.baseline is not None, model.sku
        intents = restore(model, state.baseline)
        assert intents and all(isinstance(i, SegmentColour) for i in intents)
        assert not any(isinstance(i, SegmentBrightness) for i in intents)


def test_baseline_needs_neither_power_nor_brightness() -> None:
    model = resolve(CEILING_MODEL, "1.00.41", "1.04.03")
    state = DeviceState(lambda: model, retained_palette=True)
    before = state.baseline
    expected = {("colour", n): RED for n in range(1, model.segments + 1)}
    state.observe(expected)
    after = state.baseline
    assert before is None and after == expected
    assert restore(model, after) == [SegmentColour(((tuple(range(1, model.segments + 1)), RED),))]


def test_one_kelvin_goes_back_as_whole_lamp_kelvin_where_sections_take_no_kelvin() -> None:
    model = resolve(CEILING_MODEL, "1.00.41", "1.04.03", (1, 2))
    state = _state(model)
    state.observe({("colour", n): RED for n in range(1, model.segments + 1)})
    state.observe({("level", n): 100 for n in range(1, model.segments + 1)})
    state.delivered({("colour", n): 4000 for n in range(1, model.segments + 1)})
    baseline = state.baseline
    assert baseline is not None
    restored = restore(model, baseline)
    assert restored[0] == ColourTemp(4000) and not any(isinstance(i, SegmentColourTemp) for i in restored)


def test_a_whole_lamp_kelvin_report_stays_kelvin() -> None:
    model = resolve(CEILING_MODEL, "1.00.41", "1.04.03", (1, 1))
    state = _state(model)
    state.observe({("colour", 1): 4000})
    baseline = state.baseline
    assert baseline is not None
    assert restore(model, baseline) == [ColourTemp(4000)]


def test_mixed_kelvin_and_rgb_restore_as_groups_when_only_whole_lamp_kelvin_is_available() -> None:
    model = resolve(CEILING_MODEL, "1.00.41", "1.04.03", (1, 2))
    white = model.commands.kelvin(4000)[1]
    restored = restore(model, {("colour", 1): 4000, ("colour", 2): RED, ("colour", 3): white})
    assert restored == [SegmentColour((((1, 3), white),)), SegmentColour((((2,), RED),))]


def test_direct_and_music_power_follow_the_resolved_writer() -> None:
    model = resolve(VIDEO_MODEL, "1.05.00", "1.00.05", (1, 1))
    commands = model.commands
    standard = commands.writers.power
    writers = replace(commands.writers, power=lambda on: standard(not on))
    alternate = replace(model, commands=replace(commands, writers=writers))
    for on in (True, False):
        assert frames(alternate, Power(on)) == [standard(not on)]
    music = MusicIntent("rhythm")
    assert frames(alternate, music) == [standard(False), *frames(model, music)[1:]]
    assert frames(alternate, replace(music, power_on=False)) == frames(model, music)[1:]


def test_put_back_music_does_not_turn_the_light_on() -> None:
    model = resolve(VIDEO_MODEL, "1.05.00", "1.00.05", (1, 1))
    snapshot = Snapshot(None, MusicIntent("rhythm"))

    restored = MusicIntent("rhythm", power_on=False)
    assert put_back(model, snapshot, lambda _key: None) == [restored]
    assert frames(model, restored) == frames(model, MusicIntent("rhythm"))[1:]

    def changed_default(_intent):
        return MusicIntent("rhythm", sensitivity=10, colour=RED)

    assert steps(model, PutBack(snapshot), lambda _key: None, changed_default) == (restored,)


def test_video_settings_go_back_before_the_snapshot_when_video_is_no_longer_running() -> None:
    model = resolve(VIDEO_MODEL, "1.10.04", "3.02.01", (4, 1), wifi_firmware="1.00.30", wifi_hardware="1.03.00")
    assert model.video is not None
    snapshot = Snapshot(None, MusicIntent("rhythm"), {"video_saturation": 70})

    def reported(key: object) -> object:
        return ("music", 3) if key == "mode" else 10 if key == "video_saturation" else None

    assert put_back(model, snapshot, reported) == [
        VideoIntent(model.video.modes[0].slug, saturation=70),
        MusicIntent("rhythm", power_on=False),
    ]


def test_inline_music_detail_belongs_to_one_mode_observation_and_resolved_identity() -> None:
    model = resolve(CEILING_MODEL, "1.00.41", "1.04.03")
    state = DeviceState(lambda: model, retained_palette=False)
    observed = InlineMusicObservation(37, RED)
    mode = {"mode": ("music", 0)}
    state.observe(mode, observed)
    state.observe({"brightness": 60})

    def current_detail() -> InlineMusicObservation | None:
        return state.inline_music

    assert current_detail() == observed
    state.request(mode)
    assert current_detail() is None
    state.observe(mode, observed)
    assert current_detail() == observed
    state.observe(mode)
    assert current_detail() is None
    state.observe(mode, observed)
    model = resolve(CEILING_MODEL, "1.00.42", "1.04.03")
    assert current_detail() is None
    assert not state.mode_current
    state.observe(mode)
    assert state.mode_current


def test_styled_music_snapshot_requires_inline_settings(hass) -> None:
    model = replace(
        CEILING_MODEL,
        rules=(),
        capabilities=CEILING_MODEL.capabilities | {Capability.MUSIC},
        commands=replace(CEILING_MODEL.commands, writers=Writers()),
        status=replace(CEILING_MODEL.status, inline_music_snapshot=True),
        music=Music(modes=(MusicMode("dynamic", 0), MusicMode("soft", 1))),
    )
    device = Device(hass, "AA:BB:CC:DD:EE:FF", model)
    mode = {"mode": ("music", 1)}
    device.state.observe(mode, InlineMusicObservation(37, None))
    snapshot = device.snapshot()
    assert snapshot is not None
    assert snapshot.effect == MusicIntent("soft", sensitivity=37, auto_colour=True)
    device.state.observe(mode)
    assert device.snapshot() is None
