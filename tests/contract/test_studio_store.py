"""Studio documents under concurrent writers."""

import asyncio

from custom_components.ha_govee_led_ble.storage import Document
from custom_components.ha_govee_led_ble.studio.store import DEPLOYMENTS, STORES, Deployments


async def test_concurrent_deployment_writes_keep_every_record(hass) -> None:
    document = Document(hass, DEPLOYMENTS, STORES[DEPLOYMENTS])
    await document.load()
    deployments = Deployments(document)
    save = document.store.async_save

    async def slow_save(data):  # a real save yields to the event loop while the file is written
        await asyncio.sleep(0)
        await save(data)

    document.store.async_save = slow_save  # type: ignore[method-assign]
    records = [{"operation_id": str(n), "updated_at": f"2026-01-01T00:00:0{n}+00:00"} for n in range(3)]

    await asyncio.gather(*(deployments.write(record) for record in records))

    assert set(document.data["records"]) == {"0", "1", "2"}
    assert document.data["version"] == 3
