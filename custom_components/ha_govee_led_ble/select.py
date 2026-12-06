"""Installation selects and power-on behaviour."""

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import GoveeConfigEntry
from .coordinator import GoveeCoordinator
from .entity import GoveeEntity
from .models.vocab import CameraControl, Register, outcomes
from .runtime.intents import SetRegister

PARALLEL_UPDATES = 0
# Option names are what automations compare; each one's position is the value the lamp takes.
OPTIONS = {
    CameraControl.STRIP_DIRECTION: ["clockwise", "anticlockwise"],
    CameraControl.CAMERA_POSITION: ["top", "bottom"],
    CameraControl.GRADIENT: ["off", "on"],
}


async def async_setup_entry(
    hass: HomeAssistant, entry: GoveeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    if any(model.power_on_behaviour for model in outcomes(coordinator.model)):
        async_add_entities([GoveePowerOnSelect(coordinator)])
    if any(model.camera_controls for model in outcomes(coordinator.model)):  # every identity's entities
        async_add_entities(GoveeCameraSelect(coordinator, control) for control in CameraControl)


class GoveeCameraSelect(GoveeEntity, SelectEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator: GoveeCoordinator, control: CameraControl) -> None:
        super().__init__(coordinator)
        self._control = control
        self._attr_translation_key = control.value
        self._attr_unique_id = f"{self.addr}_{control.value}"
        self._attr_options = OPTIONS[control]

    @property
    def available(self) -> bool:
        """Only this lamp's identity has camera controls to read and write."""
        return super().available and self.coordinator.resolved.camera_controls

    @property
    def current_option(self) -> str | None:
        value = self._value(self._control.register.value)
        return self.options[value] if isinstance(value, int) and 0 <= value < len(self.options) else None

    async def async_select_option(self, option: str) -> None:
        await self._submit(SetRegister(self._control.register, self.options.index(option)))


class GoveePowerOnSelect(GoveeEntity, SelectEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_entity_registry_visible_default = False
    _attr_translation_key = "power_on_behaviour"

    def __init__(self, coordinator: GoveeCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{self.addr}_power_on_behaviour"
        self._attr_options = ["previous", "on", "off"]

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.resolved.power_on_behaviour

    @property
    def current_option(self) -> str | None:
        value = self._value(Register.POWER_ON_BEHAVIOUR.value)
        return self.options[value] if isinstance(value, int) and 0 <= value < len(self.options) else None

    async def async_select_option(self, option: str) -> None:
        await self._submit(SetRegister(Register.POWER_ON_BEHAVIOUR, self.options.index(option)))
