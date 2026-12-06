"""Effect Studio as the panel and services reach it, for tests of any model."""

from typing import Any

from custom_components.ha_govee_led_ble.const import DOMAIN
from tests.fake_lamp import DEFAULT_SKU

ENTITY = f"light.govee_{DEFAULT_SKU.lower()}"


async def ws(client: Any, command: str, **fields: Any) -> Any:
    await client.send_json_auto_id({"type": f"{DOMAIN}/editor/{command}", **fields})
    return await client.receive_json()


async def saved(client: Any, name: str, content: dict[str, Any]) -> dict[str, Any]:
    result = await ws(client, "library/create", name=name, content=content)
    item: dict[str, Any] = result["result"]["item"]
    return item


async def apply_custom_effect(hass: Any, entity: str = ENTITY, **data: Any) -> dict[str, Any]:
    response = await hass.services.async_call(
        DOMAIN, "apply_custom_effect", {"entity_id": entity, **data}, blocking=True, return_response=True
    )
    record: dict[str, Any] = response[entity]
    return record
