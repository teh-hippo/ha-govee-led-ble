"""A model under one whole identity, for tests that name it."""

from custom_components.ha_govee_led_ble.models.vocab import IdentityUnknownError, Model, ProtocolId, resolve


def apply_rules(
    model: Model,
    firmware: str | None,
    hardware: str | None,
    protocol_id: ProtocolId | None = None,
    *,
    advertised: bool = True,
    wifi_firmware: str | None = None,
    wifi_hardware: str | None = None,
) -> Model:
    """Every rule applied; IdentityUnknownError while one waits for a value."""
    resolution = resolve(
        model,
        firmware,
        hardware,
        protocol_id,
        advertised=advertised,
        wifi_firmware=wifi_firmware,
        wifi_hardware=wifi_hardware,
    )
    if resolution.pending:
        raise IdentityUnknownError(resolution.pending[0][1])
    return resolution.known
