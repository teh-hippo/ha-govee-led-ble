"""Controls that several made-up lamps state."""

from custom_components.ha_govee_led_ble.models.vocab import NumberSpec, Read, Register, SelectSpec, SwitchSpec

GRADUAL = SwitchSpec(Register.GRADUAL, visible_default=True, reported_in=Register.GRADUAL)
POWER_ON = SelectSpec(
    Register.POWER_ON_BEHAVIOUR,
    (("previous", 0), ("on", 1), ("off", 2)),
    title="power_on_behaviour",
    visible_default=False,
    enabled_default=True,
    reported_in=Register.POWER_ON_BEHAVIOUR,
)
CURRENT_LIMIT = SwitchSpec(Register.CURRENT_LIMIT, visible_default=True, reported_in=Register.CURRENT_LIMIT)
LIGHT_COUNT = NumberSpec(Read.PHYSICAL_IC_COUNT, enabled_default=False)
