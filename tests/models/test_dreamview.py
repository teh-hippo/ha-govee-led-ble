"""Which DreamView value means Game or Movie, and how many members a group holds, differ by lamp."""

from collections.abc import Callable

import pytest

from custom_components.ha_govee_led_ble.models.dreamview import DreamView
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import Read
from custom_components.ha_govee_led_ble.runtime import intents
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests.fake_lamp import Domain, frame, lamp_for
from tests.identified import protocol_ids, resolve_for

VIDEO_LAMPS = [
    sku for sku in sorted(MODELS) if (group := lamp_for(sku).model.dreamview) is not None and group.commands.sample
]

MUSIC_GROUPS = {
    "H1771": 10,
    "H1AB2": 5,
    "H6020": 10,
    "H6053": 5,
    "H6072": 5,
    "H6076": 5,
    "H607C": 10,
    "H60B0": 5,
    "H60B2": 10,
    "H61E5": 5,
    "H61F5": 10,
    "H705F": 10,
    "H70C2": 10,
}


def _group(sku: str) -> DreamView:
    group = lamp_for(sku).model.dreamview
    assert group is not None
    return group


def test_member_limits() -> None:
    assert {sku: _group(sku).max_members for sku in VIDEO_LAMPS} == {
        "H605C": 7,
        "H6097": 7,
        "H6099": 7,
        "H6199": 5,
        "H66A0": 10,
        "H8604": 10,
    }


@pytest.mark.parametrize("lamp", VIDEO_LAMPS, indirect=True)
async def test_game_and_movie_use_each_lamps_own_values(lamp, setup_entry) -> None:
    sku = lamp.speaks.model.sku
    values = {"movie": 0, "game": 1} if sku in {"H6097", "H6099"} else {"game": 0, "movie": 1}
    device = (await setup_entry(sku)).runtime_data.device
    for content, value in values.items():
        (written,) = intents.frames(lamp.speaks.model, intents.DreamviewSample("part", content))
        payload = written[3:5] if _group(sku).commands.ack_names_setting else written[2:4]
        assert payload == bytes([1, value])
        assert await device.submit(intents.DreamviewSample("part", content))
        assert await device.submit(intents.Query(Read.DREAMVIEW_SAMPLE))
        assert device.state.reported(Read.DREAMVIEW_SAMPLE.value) == ("part", content)


@pytest.mark.parametrize(
    ("firmware", "hardware", "same"),
    [("1.09.00", "3.02.01", True), ("1.08.99", "3.02.01", False), ("bad", "3.02.01", True), ("1.08.99", "bad", True)],
)
def test_h6199_offers_same_brightness_unless_both_versions_say_it_is_too_old(firmware, hardware, same) -> None:
    model = resolve_for(MODELS["H6199"], protocol="2/1", firmware=firmware, hardware=hardware)
    assert model.dreamview is not None and (model.dreamview.same_brightness_is_on is not None) is same


def test_music_group_limits() -> None:
    groups = {
        sku: group.max_members
        for sku in MODELS
        for model in MODELS[sku].variants
        if (group := model.dreamview) is not None and group.commands.sample is None and group.same_brightness_is_on
    }
    assert groups == MUSIC_GROUPS
    assert all(resolve_for(MODELS["H6076"], protocol=protocol).dreamview for protocol in ("1/1", "2/1"))


@pytest.mark.parametrize("lamp", MUSIC_GROUPS, indirect=True)
async def test_a_music_group_is_switched_and_read(lamp, setup_entry) -> None:
    device = (await setup_entry(lamp.speaks.model.sku)).runtime_data.device
    assert await device.submit(intents.DreamviewSwitch(True))
    assert lamp.dreamview[Domain.dreamview] == b"\x01"
    assert device.state.reported(Read.DREAMVIEW.value) is True
    reply = decode(lamp.speaks.model, frame(0xEE, 0x60, 1, 0))
    assert isinstance(reply, Reply)
    assert reply.fields == {Read.DREAMVIEW.value: False}
    assert await device.submit(intents.DreamviewSameBrightness(True))


@pytest.mark.parametrize("sku", MUSIC_GROUPS)
def test_a_group_switch_reads_as_on_only_for_the_values_the_lamp_states(sku) -> None:
    for protocol in {str(each) for each in protocol_ids(MODELS[sku])}:
        model = resolve_for(MODELS[sku], protocol=protocol)
        answered, announced = decode(model, frame(0xAA, 0x60, 1, 2)), decode(model, frame(0xEE, 0x60, 1, 2))
        any_value = sku in ("H6053", "H6072") or (sku, protocol) == ("H6076", "1/1")
        assert isinstance(answered, Reply) and answered.fields == {Read.DREAMVIEW.value: any_value}, protocol
        assert isinstance(announced, Reply) and announced.fields == {Read.DREAMVIEW.value: False}


@pytest.mark.parametrize("lamp", ["H66A0", "H8604", *MUSIC_GROUPS], indirect=True)
async def test_the_last_member_can_be_dimmed_and_disconnected(lamp, setup_entry) -> None:
    device = (await setup_entry(lamp.speaks.model.sku)).runtime_data.device
    limit = lamp.speaks.model.dreamview.max_members
    assert await device.submit(intents.DreamviewMemberBrightness(limit, 40))
    assert await device.submit(intents.DreamviewMemberConnection(limit - 1, False))
    lamp.dreamview[Domain.dreamview_members] = bytes([1, 0] * 5)
    assert await device.submit(intents.Query(Read.DREAMVIEW_MEMBERS))
    assert device.state.reported(Read.DREAMVIEW_MEMBERS.value) == (1, 0) * 5
    assert Read.DREAMVIEW_MEMBERS in lamp.speaks.model.setting_reads
    for refused in (intents.DreamviewMemberBrightness(limit + 1, 40), intents.DreamviewMemberConnection(limit, True)):
        with pytest.raises(ValueError, match="member"):
            await device.submit(refused)


def test_h605c_protocol_1_2_leads_a_module_group_of_seven() -> None:
    model = resolve_for(MODELS["H605C"], protocol="1/2")
    assert model.dreamview is not None
    assert model.dreamview.max_members == 7
    (switch,) = intents.frames(model, intents.DreamviewSwitch(True))
    assert switch[:5] == bytes([0x33, 0x60, 0x01, 0x01, 0x01])
    (sample,) = intents.frames(model, intents.DreamviewSample("part", "movie"))
    assert sample[:5] == bytes([0x33, 0x60, 0x0A, 0x01, 0x01])
    intents.frames(model, intents.DreamviewMemberBrightness(7, 40))
    with pytest.raises(ValueError, match="member"):
        intents.frames(model, intents.DreamviewMemberBrightness(8, 40))
    reply = decode(model, frame(0xAA, 0x60, 0x05, *[1, 0] * 5))
    assert isinstance(reply, Reply)
    assert reply.fields == {Read.DREAMVIEW_MEMBERS.value: (1, 0) * 5}
    dreamview = resolve_for(MODELS["H605C"], protocol="1/1").dreamview
    assert dreamview is not None
    assert dreamview.max_members == 5


GROUP_LAMPS = sorted({*VIDEO_LAMPS, *MUSIC_GROUPS})


def test_every_group_lamp_is_covered() -> None:
    assert [sku for sku in sorted(MODELS) if lamp_for(sku).model.dreamview] == GROUP_LAMPS


@pytest.mark.parametrize("sku", GROUP_LAMPS)
def test_group_levels_run_from_1_to_100(sku: str) -> None:
    for protocol in sorted({str(each) for each in protocol_ids(MODELS[sku])}):
        model = resolve_for(MODELS[sku], protocol=protocol)
        if (group := model.dreamview) is None:
            continue
        settings: list[tuple[str, Callable[[int], intents.Intent]]] = [
            ("brightness", lambda level: intents.DreamviewMemberBrightness(1, level))
        ]
        if group.commands.saturation:
            settings.append(("saturation", intents.DreamviewSaturation))
        if group.commands.sound:
            settings.append(("softness", lambda level: intents.DreamviewSound(True, level)))
        for name, intent in settings:
            for level in (1, 100):
                intents.frames(model, intent(level))
            for level in (0, 101):
                with pytest.raises(ValueError, match=name):
                    intents.frames(model, intent(level))


def test_a_reported_saturation_of_zero_is_still_read() -> None:
    reply = decode(resolve_for(MODELS["H66A0"], protocol="1/1"), frame(0xAA, 0x60, 9, 0))
    assert isinstance(reply, Reply) and reply.fields == {Read.DREAMVIEW_SATURATION.value: 0}
