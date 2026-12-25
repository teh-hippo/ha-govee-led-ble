"""One-shot configuration actions."""

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import GoveeConfigEntry
from .coordinator import GoveeCoordinator
from .entity import GoveeEntity
from .runtime.intents import (
    CalibrateHdr,
    CalibrateWhiteBalance,
    DisconnectSpeaker,
    InitialiseProjector,
    RefreshInstallation,
)

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: GoveeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    variants = coordinator.model.variants
    if any(model.calibrate_white_balance for model in variants):
        async_add_entities([GoveeWhiteBalanceCalibration(coordinator)])
    if any(model.calibrate_hdr for model in variants):
        async_add_entities([GoveeHdrCalibration(coordinator)])
    if any(model.disconnect_speaker for model in variants):
        async_add_entities([GoveeDisconnectSpeaker(coordinator)])
    if any(model.refresh_installation for model in variants):
        async_add_entities([GoveeRefreshInstallation(coordinator)])
    if any(model.action("initialise_projection") for model in variants):
        async_add_entities([GoveeInitialiseProjector(coordinator)])


class GoveeInitialiseProjector(GoveeEntity, ButtonEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "initialise_projector"

    def __init__(self, coordinator: GoveeCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{self.addr}_initialise_projector"

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.resolved.action("initialise_projection") is not None

    async def async_press(self) -> None:
        await self._submit(InitialiseProjector())


class GoveeRefreshInstallation(GoveeEntity, ButtonEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "refresh_installation"

    def __init__(self, coordinator: GoveeCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{self.addr}_refresh_installation"

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.resolved.refresh_installation

    async def async_press(self) -> None:
        await self._submit(RefreshInstallation())


class GoveeWhiteBalanceCalibration(GoveeEntity, ButtonEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "calibrate_white_balance"

    def __init__(self, coordinator: GoveeCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{self.addr}_calibrate_white_balance"

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.resolved.calibrate_white_balance

    async def async_press(self) -> None:
        await self._submit(CalibrateWhiteBalance())


class GoveeHdrCalibration(GoveeEntity, ButtonEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "calibrate_hdr"

    def __init__(self, coordinator: GoveeCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{self.addr}_calibrate_hdr"

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.resolved.calibrate_hdr

    async def async_press(self) -> None:
        await self._submit(CalibrateHdr())


class GoveeDisconnectSpeaker(GoveeEntity, ButtonEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_entity_registry_visible_default = False
    _attr_translation_key = "disconnect_speaker"

    def __init__(self, coordinator: GoveeCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{self.addr}_disconnect_speaker"

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.resolved.disconnect_speaker

    async def async_press(self) -> None:
        await self._submit(DisconnectSpeaker())
