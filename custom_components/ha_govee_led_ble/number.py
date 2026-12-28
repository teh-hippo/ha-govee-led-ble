"""Installation numbers, such as the light count of a cuttable strip."""

from collections.abc import Sequence

from homeassistant.components.number import NumberEntity, NumberMode, RestoreNumber
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import GoveeConfigEntry
from .coordinator import GoveeCoordinator
from .entity import (
    GoveeActionOption,
    GoveeAppearanceControl,
    GoveeEntity,
    action_options,
    appearance_controls,
)
from .models.actions import Option
from .models.appearance import AppearanceControl
from .models.vocab import ControlName, LevelSwitchSpec, NumberSpec
from .runtime.intents import Brightness, SetLightCount, SetOwn, SetRegister

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: GoveeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        [
            *(GoveeNumber(coordinator, control, spec) for control, spec in coordinator.model.control_specs(NumberSpec)),
            *(
                GoveeSwitchLevel(coordinator, control, spec)
                for control, spec in coordinator.model.control_specs(LevelSwitchSpec)
            ),
            *(
                GoveeAppearanceNumber(coordinator, name, control, spec)
                for name, control, spec in appearance_controls(coordinator, NumberSpec)
            ),
            *(GoveeOptionNumber(coordinator, option) for option in action_options(coordinator, switches=False)),
        ]
    )


class GoveeNumber(GoveeEntity, NumberEntity):
    """A numeric installation control, on identities that show it."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 1.0
    _attr_native_step = 1.0
    _attr_native_unit_of_measurement = None

    def __init__(self, coordinator: GoveeCoordinator, control: ControlName, spec: NumberSpec) -> None:
        super().__init__(coordinator)
        self._control = control
        self._register = spec.register
        self._bounds = spec.bounds
        if spec.bounds:
            self._attr_native_min_value = float(spec.bounds[0])
        self._attr_translation_key = control
        self._attr_unique_id = f"{self.addr}_{control}"
        self._attr_entity_registry_visible_default = spec.visible_default
        self._attr_entity_registry_enabled_default = spec.enabled_default

    @property
    def _counts(self) -> Sequence[int] | None:
        if self._register is not None or (installation := self.coordinator.resolved.installation) is None:
            return None
        return installation.counts

    @property
    def native_min_value(self) -> float:
        counts = self._counts
        return float(counts[0]) if counts else self._attr_native_min_value

    @property
    def native_step(self) -> float:
        counts = self._counts
        return float(counts.step) if isinstance(counts, range) else self._attr_native_step

    @property
    def native_max_value(self) -> float:
        if counts := self._counts:
            return float(counts[-1])
        if self._bounds:
            return float(self._bounds[1])
        capacity = self.coordinator.resolved.light_capacity
        if capacity is None:
            capacity = max(m.light_capacity for m in self.coordinator.model.variants if m.light_capacity is not None)
        return float(capacity)

    @property
    def available(self) -> bool:
        return super().available and self._control in self.coordinator.resolved.controls

    @property
    def native_value(self) -> float | None:
        if self._register is None:  # the count in use, which an odd reply does not change to what it said
            count = self.coordinator.device.identity.physical_ic_count
            return float(count) if count is not None else None
        value = self._value(self._register)
        return float(value) if isinstance(value, int) and not isinstance(value, bool) else None

    async def async_set_native_value(self, value: float) -> None:
        await self._submit(SetRegister(self._register, round(value)) if self._register else SetLightCount(round(value)))


class GoveeSwitchLevel(GoveeEntity, NumberEntity):
    """The level of a setting that is also a switch; choosing one switches it on."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.SLIDER
    _attr_native_step = 1.0
    _attr_native_unit_of_measurement = None

    def __init__(self, coordinator: GoveeCoordinator, control: ControlName, spec: LevelSwitchSpec) -> None:
        super().__init__(coordinator)
        self._control, self._spec = control, spec
        self._attr_translation_key = control
        self._attr_unique_id = f"{self.addr}_{control}"
        self._attr_native_min_value, self._attr_native_max_value = map(float, spec.bounds)

    @property
    def available(self) -> bool:
        return super().available and self._control in self.coordinator.resolved.controls

    @property
    def native_value(self) -> float | None:
        value = self._value(self._spec.level_field)
        return float(value) if isinstance(value, int) and not isinstance(value, bool) else None

    async def async_set_native_value(self, value: float) -> None:
        await self._submit(SetOwn(self._control, {"enabled": True, "level": round(value)}))


class GoveeAppearanceNumber(GoveeAppearanceControl, NumberEntity):
    _attr_mode = NumberMode.SLIDER
    _attr_native_step = 1.0

    def __init__(self, coordinator: GoveeCoordinator, name: str, control: AppearanceControl, spec: NumberSpec) -> None:
        super().__init__(coordinator, name, control)
        assert spec.bounds is not None
        self._attr_native_min_value, self._attr_native_max_value = map(float, spec.bounds)

    @property
    def native_value(self) -> float | None:
        value = self._value(self._name)
        return float(value) if isinstance(value, int) else None

    async def async_set_native_value(self, value: float) -> None:
        await self._edit(round(value))


class GoveeOptionNumber(GoveeActionOption, RestoreNumber):
    _attr_mode = NumberMode.SLIDER
    _attr_native_step = 1.0

    def __init__(self, coordinator: GoveeCoordinator, option: Option) -> None:
        super().__init__(coordinator, option)
        assert option.bounds is not None
        self._attr_native_min_value, self._attr_native_max_value = map(float, option.bounds)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_number_data()) is not None and last.native_value is not None:
            self.coordinator.chosen[self._option.name] = round(last.native_value)

    @property
    def native_value(self) -> float:
        return float(self._chosen)

    async def async_set_native_value(self, value: float) -> None:
        if self._option.sets_brightness:
            await self._submit(Brightness(round(value)))
        self._keep(round(value))
