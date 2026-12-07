"""Effect Studio as the panel and services reach it, for tests of any model."""

from typing import Any

from custom_components.ha_govee_led_ble.const import DOMAIN
from tests.fake_lamp import DEFAULT_SKU

ENTITY = f"light.govee_{DEFAULT_SKU.lower()}"
SESSION = "00000000-0000-4000-8000-00000000000a"


async def ws(client: Any, command: str, **fields: Any) -> Any:
    await client.send_json_auto_id({"type": f"{DOMAIN}/editor/{command}", **fields})
    return await client.receive_json()


async def live(
    client: Any, entry: Any, sequence: int, content: dict[str, Any], session: str = SESSION, **fields: Any
) -> Any:
    return await ws(
        client,
        "preview/apply_snapshot",
        session_id=session,
        sequence=sequence,
        config_entry_id=entry.entry_id,
        updated_at="2026-12-01T00:00:00+00:00",
        name="Draft",
        content=content,
        **fields,
    )


async def cancel(client: Any, session: str = SESSION) -> list[dict[str, Any]]:
    """The per-lamp outcomes of Cancel."""
    result = await ws(client, "preview/cancel", session_id=session)
    devices: list[dict[str, Any]] = result["result"]["devices"]
    return devices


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
