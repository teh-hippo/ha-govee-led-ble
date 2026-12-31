"""A lamp that puts a fourth section in a page its folder reads as three."""

from dataclasses import replace

import pytest
from pytest_homeassistant.components.diagnostics import get_diagnostics_for_config_entry

from custom_components.ha_govee_led_ble.const import DOMAIN
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.runtime.intents import Colour, SegmentColour, as_sent
from custom_components.ha_govee_led_ble.runtime.operations import requested_fields
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode, unlit_as_black
from tests.conftest import call, setup_loaded
from tests.fake_lamp import Domain, Speaks
from tests.frames import frame
from tests.identified import resolve_for
from tests.studio_client import apply_custom_effect, saved

LOGGER = "custom_components.ha_govee_led_ble.runtime.commands"
SECTIONS = [(n * 5, (n, 2 * n, 3 * n)) for n in range(1, 16)]
DARK = [(0, (0, 0, 0))] * 15
H618A = resolve_for(MODELS["H618A"], protocol="3/1", firmware="1.00.12", hardware="3.08.01")
SENDS_FOUR = Speaks(H618A, "ihoment_H618A_EEFF", b"1.00.12", b"3.08.01", "segments", 4)
SENDS_THREE = replace(SENDS_FOUR, group_size=3)
KNOWN_FOUR = replace(
    SENDS_FOUR,
    model=resolve_for(MODELS["H618A"], protocol="3/1", firmware="1.00.11", hardware="3.08.01"),
    firmware=b"1.00.11",
)
H617A = Speaks(
    resolve_for(MODELS["H617A"], protocol="10/1", firmware="1.00.12", hardware="3.08.01"),
    "ihoment_H617A_EEFF",
    b"1.00.12",
    b"3.08.01",
    "segments",
    4,
)


def asked(lamp) -> list[int]:
    return [data[2] for data in lamp.written if data[0] == 0xAA and data[1] == Domain.segments]


def warnings(caplog) -> list[str]:
    return [record.getMessage() for record in caplog.records if record.name == LOGGER]


def light(hass) -> str:
    return next(state.entity_id for state in hass.states.async_all("light") if "segment_colors" in state.attributes)


async def start(hass, setup_entry, lamp, sku="H618A", sections=SECTIONS):
    lamp.power, lamp.segments = True, list(sections)
    await setup_loaded(setup_entry, MODELS[sku])
    return hass.config_entries.async_entries(DOMAIN)[0]


@pytest.mark.parametrize("lamp", [SENDS_FOUR], indirect=True)
async def test_h618a_switches_to_four_and_says_so_once(hass, setup_entry, hass_client, lamp, caplog) -> None:
    entry = await start(hass, setup_entry, lamp)
    assert asked(lamp) == [1, 2, 3, 4, 5, 1, 2, 3, 4]
    assert hass.states.get(light(hass)).attributes["segment_colors"] == [list(rgb) for _level, rgb in SECTIONS]

    lamp.written.clear()
    state = await call(hass, light(hass), "set_segment_color", domain=DOMAIN, segments=["7"], color=[9, 8, 7])
    assert state.attributes["segment_colors"][6] == [9, 8, 7] and "unconfirmed_state_fields" not in state.attributes
    assert set(asked(lamp)) == {2}

    (warning,) = warnings(caplog)
    assert warning.startswith(
        "H618A (protocol 3/1, hardware 3.08.01, firmware 1.00.12) sent more than 3 sections in a message. "
        "Now reading 4. Please report this. Message: aaa50105010203"
    )
    seen = (await get_diagnostics_for_config_entry(hass, hass_client, entry))["coordinator"]["extra_sections"]
    assert (seen["expected"], seen["reading"]) == (3, 4) and warning.endswith(seen["message"])


@pytest.mark.parametrize("lamp", [SENDS_FOUR], indirect=True)
async def test_other_versions_start_again_at_three(hass, setup_entry, lamp) -> None:
    identity = (await start(hass, setup_entry, lamp)).runtime_data.device.identity
    assert identity.current.status.page_size == 4
    identity.firmware = "1.00.13"
    assert identity.current.status.page_size == 3


@pytest.mark.parametrize(("lamp", "pages"), [(SENDS_THREE, 5), (KNOWN_FOUR, 4)], indirect=["lamp"])
async def test_h618a_reading_the_right_number_changes_nothing(hass, setup_entry, lamp, pages, caplog) -> None:
    await start(hass, setup_entry, lamp)
    assert asked(lamp) == list(range(1, pages + 1))
    assert hass.states.get(light(hass)).attributes["segment_colors"] == [list(rgb) for _level, rgb in SECTIONS]
    assert not warnings(caplog)


@pytest.mark.parametrize("lamp", [SENDS_FOUR], indirect=True)
async def test_an_empty_fourth_space_proves_nothing(hass, setup_entry, lamp, caplog) -> None:
    dark = [(0, (0, 0, 0)) if n % 4 == 0 else section for n, section in enumerate(SECTIONS, 1)]
    await start(hass, setup_entry, lamp, sections=dark)
    assert asked(lamp) == [1, 2, 3, 4, 5]
    assert not warnings(caplog)


@pytest.mark.parametrize("lamp", [SENDS_FOUR], indirect=True)
async def test_h618a_switches_after_setup_without_reloading(hass, setup_entry, lamp, caplog) -> None:
    entry = await start(hass, setup_entry, lamp, sections=DARK)
    device = entry.runtime_data.device
    lamp.segments = list(SECTIONS)
    lamp.clients[-1].lost(lamp.clients[-1])
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert entry.runtime_data.device is device and device.identity.current.status.page_size == 4
    assert hass.states.get(light(hass)).attributes["segment_colors"] == [list(rgb) for _level, rgb in SECTIONS]
    assert len(warnings(caplog)) == 1


@pytest.mark.parametrize("lamp", [SENDS_FOUR], indirect=True)
async def test_a_command_never_changes_the_pages_it_was_built_for(hass, setup_entry, lamp, caplog) -> None:
    entry = await start(hass, setup_entry, lamp, sections=DARK)
    lamp.written.clear()
    groups = [{"segments": [n], "rgb_color": rgb} for n, (_level, rgb) in enumerate(SECTIONS, 1)]
    await hass.services.async_call(
        DOMAIN, "paint_segments", {"entity_id": light(hass), "groups": groups}, blocking=True
    )
    assert entry.runtime_data.device.identity.current.status.page_size == 3
    assert 5 <= len(asked(lamp)) <= 10
    assert not warnings(caplog)


@pytest.mark.parametrize("lamp", [SENDS_FOUR], indirect=True)
async def test_colours_on_the_fifth_page_settle_it_at_three(hass, setup_entry, lamp, caplog) -> None:
    entry = await start(hass, setup_entry, lamp, sections=[(50, (n, n, n)) for n in range(1, 21)])
    lamp.segments = list(SECTIONS)
    lamp.clients[-1].lost(lamp.clients[-1])
    await entry.runtime_data.async_refresh()
    assert entry.runtime_data.device.identity.current.status.page_size == 3
    assert len(warnings(caplog)) == 1


@pytest.mark.parametrize(("lamp", "sku", "count"), [(SENDS_FOUR, "H618A", 20), (H617A, "H617A", 15)], indirect=["lamp"])
async def test_a_lamp_that_may_not_switch_only_reports(hass, setup_entry, lamp, sku, count, caplog) -> None:
    """Colours on H618A's fifth page say it is not a lamp that sends four; H617A is never read as four."""
    entry = await start(hass, setup_entry, lamp, sku, [(50, (n, n, n)) for n in range(1, count + 1)])
    await entry.runtime_data.device.refresh()
    assert entry.runtime_data.device.identity.current.status.page_size == 3
    assert asked(lamp)[:5] == [1, 2, 3, 4, 5]
    (warning,) = warnings(caplog)
    assert warning.startswith(sku) and "Still reading 3." in warning


@pytest.mark.parametrize("lamp", [KNOWN_FOUR], indirect=True)
async def test_a_section_picked_black_is_sent_as_no_colour(hass, setup_entry, lamp) -> None:
    await start(hass, setup_entry, lamp)
    lamp.written.clear()
    state = await call(hass, light(hass), "set_segment_color", domain=DOMAIN, segments=["4"], color=[0, 0, 0])
    assert lamp.segments[3][1] == (1, 1, 1) and state.attributes["segment_colors"][3] == [0, 0, 0]
    assert any(data.startswith(bytes.fromhex("33051501010101")) for data in lamp.written)
    assert "unconfirmed_state_fields" not in state.attributes


@pytest.mark.parametrize("lamp", [KNOWN_FOUR], indirect=True)
async def test_effect_off_puts_an_unlit_section_back(hass, setup_entry, lamp) -> None:
    await start(hass, setup_entry, lamp)
    await call(hass, light(hass), "set_segment_color", domain=DOMAIN, segments=["4"], color=[0, 0, 0])
    before = [rgb for _level, rgb in lamp.segments]
    await call(hass, light(hass), "turn_on", effect="Afternoon")
    await call(hass, light(hass), "turn_on", effect="off")
    assert [rgb for _level, rgb in lamp.segments] == before and before[3] == (1, 1, 1)


def test_each_lamp_states_what_black_is_sent_as() -> None:
    for sku, product in MODELS.items():
        for model in product.variants:
            if model.sections is None:
                continue
            raw = sku in ("H60A1", "H60A4") or (sku == "H60A6" and model.unit.protocol == "1/2")
            unlit = (0, 0, 0) if raw else (1, 1, 1)
            assert as_sent(model, SegmentColour((((1,), (0, 0, 0)),))).groups == (((1,), unlit),), sku


def test_an_unlit_section_is_shown_as_black_however_the_lamp_reports_it() -> None:
    """A real H618A sent 1, 1, 1 reports zeroes."""
    reported = bytes((50, 1, 1, 1, 50, 0, 0, 0, 50, 1, 1, 2, 0, 0, 0, 0))
    reply = decode(H618A, frame(0xAA, 0xA5, 1, reported))
    assert isinstance(reply, Reply)
    assert [reply.fields["colour", n] for n in (1, 2, 3)] == [(0, 0, 0), (0, 0, 0), (1, 1, 2)]


def test_every_section_colour_a_lamp_reports_or_is_asked_for_shows_unlit_as_black() -> None:
    """Also where a colour comes from the lamp's own replies or covers the whole lamp."""
    for product in MODELS.values():
        for model in product.variants:
            if model.sections is None:
                continue
            unlit, lit = model.sections.unlit, (1, 1, 2)
            shown = unlit_as_black(
                model, {("colour", 1): unlit, ("colour", 2): lit, ("gradient", 1): (unlit, lit, lit)}
            )
            assert shown == {("colour", 1): (0, 0, 0), ("colour", 2): lit, ("gradient", 1): ((0, 0, 0), lit, lit)}


def test_h6053_and_h60b0_expect_what_their_replies_show() -> None:
    two_bars = next(model for model in MODELS["H6053"].variants if model.sections and model.segments == 2)
    for picked in ((0, 0, 0), (1, 1, 1)):
        assert requested_fields(two_bars, SegmentColour((((1,), picked),))) == {("colour", 1): (0, 0, 0)}
    h60b0 = next(model for model in MODELS["H60B0"].variants if model.sections)
    assert set(requested_fields(h60b0, Colour((1, 1, 1))).values()) == {(0, 0, 0)}


@pytest.mark.parametrize("lamp", [KNOWN_FOUR], indirect=True)
async def test_a_canvas_with_black_sections_keeps_its_name(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    await setup_entry("H618A")
    client = await hass_ws_client(hass)
    content = {"kind": "static_rgb", "segments": [[255, 0, 0]] + [[0, 0, 0]] * 14, "rgb_scale": 100}
    item = await saved(client, "Static corner", content)

    await apply_custom_effect(hass, light(hass), effect_id=item["id"])
    assert lamp.segments[1][1] == (1, 1, 1)
    assert hass.states.get(light(hass)).attributes["effect"] == "Static corner"
