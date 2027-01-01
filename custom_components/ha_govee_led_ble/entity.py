"""Shared base entity: availability, device info and command error translation."""

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import replace

from homeassistant.const import EntityCategory
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .command_errors import command_error_key
from .const import DOMAIN, address_id
from .coordinator import GoveeCoordinator
from .models.actions import Option
from .models.appearance import Appearance, AppearanceControl, SettingEdit
from .models.editing import RefusedValueError
from .models.status import Read
from .models.vocab import ControlSpec
from .runtime.commands import CompiledSubmission, DeviceCommandError
from .runtime.intents import Intent, SegmentBrightness, SegmentColour, SegmentColourTemp
from .runtime.refusals import BlockedError
from .runtime.status import FieldKey


class GoveeEntity(CoordinatorEntity[GoveeCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: GoveeCoordinator) -> None:
        super().__init__(coordinator)
        model = coordinator.model
        identity = coordinator.device.identity
        # The Bluetooth connection links the device into HA's Bluetooth views, as HA's BLE integrations do.
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.address)},
            connections={(CONNECTION_BLUETOOTH, coordinator.address)},
            name=f"Govee {model.sku}",
            manufacturer="Govee",
            model=model.sku,
            model_id=model.sku,
            sw_version=identity.firmware,
            hw_version=identity.hardware,
        )

    @property
    def addr(self) -> str:
        return address_id(self.coordinator.address)

    @property
    def available(self) -> bool:
        return self.coordinator.available and super().available

    def _value(self, key: FieldKey) -> object:
        return self.coordinator.device.state.value(key)

    async def _submit_segments(self, *intents: Intent | None) -> None:
        """Bind part numbering across reconnects, but let installed lengths resolve live."""
        resolved = self.coordinator.resolved
        colour = next((step for step in intents if isinstance(step, SegmentColour | SegmentColourTemp)), None)
        if any(isinstance(step, SegmentBrightness) and self._white_bar(step.segments, colour) for step in intents):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="white_bar_brightness")
        submission = CompiledSubmission(resolved) if resolved.parts else None
        reached = [self._reach(step) for step in intents]
        await self._submit(*reached, invalid="invalid_segments", submission=submission)

    def _white_bar(self, segments: Iterable[int], colour: Intent | None = None) -> bool:
        """Whether any of these sections is on a bar that is white once `colour` is sent, so has no level."""
        model = self.coordinator.resolved
        if model.white_bars and isinstance(colour, SegmentColourTemp):
            return True
        if model.white_bars and isinstance(colour, SegmentColour):
            return any(
                not isinstance(rgb[0], tuple) and model.settable_colour.white_of(rgb, len(painted)) is not None
                for painted, rgb in colour.groups
            )
        return any(not set(segments).isdisjoint(bar) for bar, _ in self.coordinator.device.state.white_bars())

    def _reach(self, step: Intent | None) -> Intent | None:
        """Address every section the lamp's own controls would; putting an appearance back names them exactly."""
        sections = self.coordinator.resolved.sections
        if sections is None or not isinstance(step, SegmentColourTemp | SegmentBrightness):
            return step
        reach = sections.white_reach if isinstance(step, SegmentColourTemp) else sections.brightness_reach
        return replace(step, segments=reach(step.segments, lambda section: self._value(("colour", section))))

    async def _submit(
        self,
        *intents: Intent | None,
        invalid: str = "invalid_control_request",
        submission: CompiledSubmission | None = None,
        more: bool = False,
    ) -> None:
        """Send intents in order, once every one of them is built, so a refused one sends nothing; refused input and
        device failures become HA errors. `more` says the caller has further commands for the same action."""
        sent = [intent for intent in intents if intent is not None]
        try:
            self.coordinator.device.allow(*sent)
            if len(sent) > 1:
                for intent in sent:
                    self.coordinator.device.check(intent)
            for intent in sent:
                await self.coordinator.submit(intent, submission=submission, more=more or intent is not sent[-1])
        except RefusedValueError as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="refused_value",
                translation_placeholders={"reason": str(err)},
            ) from err
        except BlockedError as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="blocked", translation_placeholders={"reason": str(err)}
            ) from err
        except ValueError as err:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key=invalid) from err
        except DeviceCommandError as err:
            raise command_error(err) from err


def action_options(coordinator: GoveeCoordinator, *, switches: bool) -> list[Option]:
    """Each option of the lamp's actions once, as one entity serves every action that takes it."""
    found = {
        option.name: option
        for model in coordinator.model.variants
        for action in model.actions
        for option in action.options
        if (option.bounds is None) is switches
    }
    return list(found.values())


class GoveeActionOption(GoveeEntity):
    """A value the next press of an action's button uses."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: GoveeCoordinator, option: Option) -> None:
        super().__init__(coordinator)
        self._option = option
        self._attr_translation_key = option.name
        self._attr_unique_id = f"{self.addr}_{option.name}"

    @property
    def available(self) -> bool:
        actions = self.coordinator.resolved.actions
        return super().available and any(self._option in action.options for action in actions)

    @property
    def _chosen(self) -> int:
        return self.coordinator.chosen.get(self._option.name, self._option.default)

    def _keep(self, value: int) -> None:
        self.coordinator.chosen[self._option.name] = value
        self.async_write_ha_state()


def command_error(err: DeviceCommandError, fallback: str = "device_command_failed") -> HomeAssistantError:
    return HomeAssistantError(translation_domain=DOMAIN, translation_key=command_error_key(err, fallback))


class GoveeAppearanceEntity(GoveeEntity):
    """Part of the lamp's stored look: usable only while that look can be edited."""

    def _value(self, key: FieldKey) -> object:
        return self.coordinator.device.state.reported(key)

    def _shown_when(self, appearance: Appearance) -> Mapping[str, object] | None:
        """What this part needs beside an editable look; None where this identity does not have it."""
        raise NotImplementedError

    @property
    def available(self) -> bool:
        appearance = self.coordinator.resolved.appearance
        if not super().available or appearance is None or (shown := self._shown_when(appearance)) is None:
            return False
        required = {**appearance.editable, **shown}
        return all(self._value(key) == value for key, value in required.items()) and isinstance(
            self._value(Read.APPEARANCE.value), bytes
        )


class GoveeAppearanceControl(GoveeAppearanceEntity):
    """A control of the stored look, shown by the platform of its kind."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: GoveeCoordinator, name: str, control: AppearanceControl) -> None:
        super().__init__(coordinator)
        self._name = name
        self._attr_translation_key = name
        self._attr_unique_id = f"{self.addr}_{name}"

    def _shown_when(self, appearance: Appearance) -> Mapping[str, object] | None:
        return control.shown_when if (control := appearance.controls.get(self._name)) else None

    async def _edit(self, value: int) -> None:
        await self._submit(SettingEdit(self._name, value))


def appearance_controls[Spec: ControlSpec](
    coordinator: GoveeCoordinator, kind: type[Spec]
) -> Iterator[tuple[str, AppearanceControl, Spec]]:
    if appearance := coordinator.resolved.appearance:
        for name, control in appearance.controls.items():
            if isinstance(control.spec, kind):
                yield name, control, control.spec
