"""Installation selects and power-on behaviour."""

from collections.abc import Callable
from operator import attrgetter

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import GoveeConfigEntry
from .coordinator import GoveeCoordinator
from .entity import GoveeEntity
from .models.vocab import CameraControl, Model, Register, any_identity
from .runtime.intents import SetRegister

PARALLEL_UPDATES = 0
# Option names are what automations compare; each one's position is the value the lamp takes.
OPTIONS = {
    CameraControl.STRIP_DIRECTION: ["clockwise", "anticlockwise"],
    CameraControl.CAMERA_POSITION: ["top", "bottom"],
    CameraControl.GRADIENT: ["off", "on"],
}
POWER_ON = ["previous", "on", "off"]


async def async_setup_entry(
    hass: HomeAssistant, entry: GoveeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    widest = any_identity(coordinator.model)  # every identity's entities
    if widest.power_on_behaviour:
        async_add_entities([GoveePowerOnSelect(coordinator)])
    if widest.camera_controls:
        async_add_entities(GoveeCameraSelect(coordinator, control) for control in CameraControl)


class GoveeRegisterSelect(GoveeEntity, SelectEntity):
    """A register shown as a select, on identities that show it."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        coordinator: GoveeCoordinator,
        key: str,
        register: Register,
        options: list[str],
        shown: Callable[[Model], bool],
    ) -> None:
        super().__init__(coordinator)
        self._register, self._shown = register, shown
        self._attr_translation_key = key
        self._attr_unique_id = f"{self.addr}_{key}"
        self._attr_options = options

    @property
    def available(self) -> bool:
        return super().available and self._shown(self.coordinator.resolved)

    @property
    def current_option(self) -> str | None:
        value = self._value(self._register.value)
        return self.options[value] if isinstance(value, int) and 0 <= value < len(self.options) else None

    async def async_select_option(self, option: str) -> None:
        await self._submit(SetRegister(self._register, self.options.index(option)))


class GoveePowerOnSelect(GoveeRegisterSelect):
    _attr_entity_registry_visible_default = False

    def __init__(self, coordinator: GoveeCoordinator) -> None:
        shown = attrgetter("power_on_behaviour")
        super().__init__(coordinator, "power_on_behaviour", Register.POWER_ON_BEHAVIOUR, POWER_ON, shown)


class GoveeCameraSelect(GoveeRegisterSelect):
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator: GoveeCoordinator, control: CameraControl) -> None:
        shown = attrgetter("camera_controls")
        super().__init__(coordinator, control.value, control.register, OPTIONS[control], shown)
