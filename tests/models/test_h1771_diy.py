"""Two-section editor templates and acknowledgement before activation."""

import pytest

from custom_components.ha_govee_led_ble.defaults import catalogue_template
from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.h1771 import sections as dual_section
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.transport import uploads
from custom_components.ha_govee_led_ble.runtime.commands import RejectedError
from custom_components.ha_govee_led_ble.runtime.intents import frames
from custom_components.ha_govee_led_ble.studio.projection import catalogue
from tests.identified import resolve_for
from tests.studio_client import saved, ws

LAMP_SKU = "H1771"
MODEL = resolve_for(MODELS[LAMP_SKU])


@pytest.mark.parametrize(("template", "section"), [("0:0", "first"), ("1:0", "second")])
def test_temperature_brightness_starts_at_one(template, section) -> None:
    content = catalogue_template(MODEL, f"template:h1771:{template}")
    content[section]["parameter"] = 1
    compile_content(MODEL, content, diy_code=5)
    content[section]["parameter"] = 0
    with pytest.raises(EffectError, match="parameter"):
        compile_content(MODEL, content, diy_code=5)


def test_basic_derives_temperature_and_advanced_sections_stay_independent() -> None:
    basic = catalogue_template(MODEL, "template:h1771:1:0")
    basic["second"].update(speed=17, kelvin=4000, parameter=60)
    advanced = catalogue_template(MODEL, "template:h1771:0:1")
    advanced["second"] = basic["second"]
    for content, body in (
        (basic, "1000 0600 0101113ca00f 0600 010f113ca00f"),
        (advanced, "1400 0a00 01043202ff000000ff00 0600 010f113ca00f"),
        ({**advanced, "first": None}, "0b00 0100 00 0600 010f113ca00f"),
    ):
        packets = frames(MODEL, compile_content(MODEL, content, diy_code=5).intent)
        assert packets[-1][:5] == bytes.fromhex("33050a0500")
        [(_, data)] = uploads(packets)
        assert data[2:] == bytes.fromhex("58 " + body).ljust(len(data) - 2, b"\0")
    with pytest.raises(EffectError, match="section selection"):
        compile_content(MODEL, {**advanced, "basic": True})
    with pytest.raises(EffectError, match="effect or style"):
        compile_content(MODEL, {**advanced, "first": basic["second"]})
    with pytest.raises(EffectError, match="DIY destination"):
        compile_content(MODEL, basic)


async def test_studio_apply_obeys_upload_status_before_diy_selector(hass, setup_entry, lamp, hass_ws_client) -> None:
    entry = await setup_entry(LAMP_SKU)
    client = await hass_ws_client(hass)
    preset = next(row for row in catalogue(MODEL)["dual_sections"] if row["label"] == "Section 2 Fade 1")
    detail = await ws(client, "template/default/get", config_entry_id=entry.entry_id, template_id=preset["id"])
    assert detail["success"], detail
    content = detail["result"]["content"]
    item = await saved(client, "Two sections", content)
    lamp.written.clear()
    lamp.upload_ack_prefix = 0x97
    result = await ws(
        client,
        "apply",
        config_entry_id=entry.entry_id,
        item_id=item["id"],
        expected_version=item["version"],
        updated_at=item["updated_at"],
        diy_code=5,
    )
    assert result["success"], result
    assert result["result"]["deployment"]["phase"] == "confirmed"
    [(end, data)] = uploads(lamp.written)
    assert data[2:] == bytes.fromhex("58 1900 0a00 01043202ff000000ff00 0b00 0101320102ff000000ff00").ljust(
        len(data) - 2, b"\0"
    )
    assert lamp.written[end + 1][:5] == bytes.fromhex("33050a0500")
    lamp.upload_ack_prefix = 0
    lamp.uploads = "refused"
    lamp.written.clear()
    with pytest.raises(RejectedError):
        await entry.runtime_data.device.submit(compile_content(MODEL, content, diy_code=5).intent)
    assert not any(packet.startswith(bytes.fromhex("33050a")) for packet in lamp.written)


def test_dual_section_requires_an_unambiguous_selection_and_background() -> None:
    section = dual_section.Section(8, palette=((1, 2, 3), (4, 5, 6)))
    with pytest.raises(ValueError, match="at least one"):
        dual_section.DualBody(None, None)
    with pytest.raises(ValueError, match="derives its first"):
        dual_section.DualBody(section, section, basic=True)
    with pytest.raises(ValueError, match="needs a background"):
        dual_section.DualBody(None, section).encode()


@pytest.mark.parametrize(
    ("template", "change", "message"),
    [
        ("1:0", {"extra": 1}, "invalid section fields"),
        ("1:0", {"palette": [[1, 2, 3]]}, "cannot take a palette"),
        ("1:1", {"background": [1, 2, 3]}, "invalid section background"),
        ("1:1", {"palette": []}, "palette needs 1 to 8 colours"),
    ],
)
def test_section_fields_must_fit_the_selected_effect(template, change, message) -> None:
    content = catalogue_template(MODEL, f"template:h1771:{template}")
    content["second"].update(change)
    with pytest.raises(EffectError, match=message):
        compile_content(MODEL, content, diy_code=5)


def test_the_two_section_editor_starts_with_both_sections_at_1700_kelvin() -> None:
    content = catalogue_template(MODEL, "template:h1771:both")
    [(_, body)] = uploads(frames(MODEL, compile_content(MODEL, content, diy_code=1).intent))
    assert bytes.fromhex("1000060001013264a4060600010f3264a406") in bytes(body)
