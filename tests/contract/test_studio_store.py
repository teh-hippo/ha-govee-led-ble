"""Studio service and storage contracts."""

import asyncio
from dataclasses import replace
from hashlib import sha256
from typing import Any

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.content import EffectError, Item
from custom_components.ha_govee_led_ble.models.vocab import Recipe, resolve
from custom_components.ha_govee_led_ble.protocol.writers import standard_commands
from custom_components.ha_govee_led_ble.runtime.intents import (
    HdrContrast,
    Snapshot,
    VideoIntent,
    WholeRelativeBrightness,
    frames,
)
from custom_components.ha_govee_led_ble.storage import Document
from custom_components.ha_govee_led_ble.studio import Studio
from custom_components.ha_govee_led_ble.studio.recovery import restores_settings
from custom_components.ha_govee_led_ble.studio.store import LIBRARY, STORES, Library
from tests.lamps import HRGBIC, HVIDEO


def test_video_cancel_needs_each_changed_setting() -> None:
    assert HVIDEO.video is not None
    model = replace(HVIDEO, video=replace(HVIDEO.video, mode_brightness=True))
    edit = VideoIntent("game", brightness=40, settings=(HdrContrast(2), WholeRelativeBrightness(80)))
    original = {"video_brightness": 10, "hdr_contrast": 1, "whole_relative_brightness": 20}
    assert restores_settings(model, edit, Snapshot(None, settings=original))
    for missing in original:
        partial = {key: value for key, value in original.items() if key != missing}
        assert not restores_settings(model, edit, Snapshot(None, settings=partial))


async def test_removing_a_device_forgets_only_its_music(hass) -> None:
    studio = Studio(hass)
    await studio.load()
    studio.live.retained_music.update({("first", "rhythm"): {}, ("second", "rhythm"): {}})
    await studio.forget_entry("first")
    assert set(studio.live.retained_music) == {("second", "rhythm")}


async def test_offline_grouped_create_and_update_reopen_as_expanded_records(hass) -> None:
    studio = Studio(hass)
    await studio.load()
    draft: dict[str, Any] = {
        "kind": "layered",
        "preset_id": 19,
        "layers": [],
        "grouped": {
            "recipe": "grouped_meteors",
            "lights": 81,
            "value": 253,
            "palettes": [[[1, 0, 0], [0, 2, 0], [0, 0, 3]]],
        },
        "editor": {},
    }
    item = await studio.saved.create("Rain", draft, None)
    draft["grouped"]["value"] = 211
    updated = await studio.saved.update(item.id, item.name, draft, item.version, item.updated_at, None)
    reopened = Studio(hass)
    await reopened.load()
    content = reopened.library.get(item.id).content
    assert content == updated.content != item.content
    assert set(content) == {"kind", "preset_id", "layers"}
    assert content["preset_id"] == 19
    assert [layer["overall_movement"]["speed"] for layer in content["layers"]] == [211] * 3
    assert [layer["selection"]["param_2"] for layer in content["layers"]] == [16] * 3
    resized = resolve(replace(HRGBIC, layered_recipe=Recipe.GROUPED_METEORS), None, None, lights=90)
    replay = frames(resized, compile_content(resized, content).intent)
    assert replay[-1] == standard_commands.scene_selector(504)
    original = b"".join(replay[:-1]) + standard_commands.scene_selector(2002)
    assert sha256(original).hexdigest() == "2752a6c97f079ae8bbba839ea9468c37a543fe5af42572131f74a49b8d155821"
    with pytest.raises(EffectError, match="fresh"):
        await studio.saved.create("Ambiguous", {**draft, "layers": content["layers"]}, None)


async def test_concurrent_library_writes_keep_every_item(hass) -> None:
    document = Document(hass, LIBRARY, STORES[LIBRARY])
    await document.load()
    library = Library(document)
    save = document.store.async_save

    async def slow_save(data):  # a real save yields to the event loop while the file is written
        await asyncio.sleep(0)
        await save(data)

    document.store.async_save = slow_save  # type: ignore[method-assign]
    items = [
        Item.new("Paint", {"kind": "static_rgb", "segments": [[index, 0, 0]], "rgb_scale": 100}) for index in range(3)
    ]

    await asyncio.gather(*(library.put(item, new=True) for item in items))

    assert set(document.data["items"]) == {item.id for item in items}
    assert document.data["generation"] == 3
