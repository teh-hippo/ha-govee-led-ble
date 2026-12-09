"""Studio documents under concurrent writers."""

import asyncio

from custom_components.ha_govee_led_ble.effects.content import Item
from custom_components.ha_govee_led_ble.storage import Document
from custom_components.ha_govee_led_ble.studio.store import LIBRARY, STORES, Library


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
