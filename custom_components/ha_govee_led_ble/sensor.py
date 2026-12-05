"""Whether the camera of a lamp with camera controls is connected and usable."""

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import GoveeConfigEntry
from .coordinator import GoveeCoordinator
from .entity import GoveeEntity
from .models.vocab import Read, outcomes
from .runtime.status import CAMERA_UNKNOWN

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: GoveeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    if any(model.camera_controls for model in outcomes(coordinator.model)):  # every identity's entities
        async_add_entities([GoveeCameraStatus(coordinator)])


class GoveeCameraStatus(GoveeEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_translation_key = "camera_status"

    def __init__(self, coordinator: GoveeCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{self.addr}_camera_status"
        self._attr_options = ["absent", "healthy", "incompatible", CAMERA_UNKNOWN]

    @property
    def available(self) -> bool:
        """Only this lamp's identity has camera controls to read and write."""
        return super().available and self.coordinator.resolved.camera_controls

    @property
    def native_value(self) -> str:
        """The last reply's status: a poll without one keeps it, as the camera has not changed."""
        observed = self.coordinator.device.state.field(Read.CAMERA_STATUS.value).observed
        return observed if isinstance(observed, str) else CAMERA_UNKNOWN
