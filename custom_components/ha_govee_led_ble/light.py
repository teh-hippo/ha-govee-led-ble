"""The main light, and a light for each part of a lamp built from separate lights. Optimistic until the model's
declared evidence confirms, with HA restore-state."""

from collections.abc import Mapping
from contextlib import suppress
from dataclasses import dataclass
from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_MODE,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_EFFECT,
    ATTR_RGB_COLOR,
    ColorMode,
    LightEntity,
    LightEntityFeature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import ExtraStoredData, RestoreEntity
from homeassistant.util.color import brightness_to_value
from kaitaistruct import KaitaiStructError

from . import GoveeConfigEntry
from .const import DOMAIN, EFFECT_CUSTOM, EFFECT_OFF
from .coordinator import GoveeCoordinator
from .effect_names import Entry, resolve, supported_categories
from .effects.compiler import content_route
from .entity import GoveeAppearanceEntity, GoveeEntity, command_error
from .models.appearance import Appearance, LightSource, PlayLook, SourceEdit
from .models.editing import EffectError, RefusedValueError
from .models.lamp_presets import PresetEdit, SegmentColours
from .models.product import Part
from .models.vocab import Capability, EffectKind, Read, Start
from .protocol.converters import PERCENT_MAX, KelvinRange, Rgb
from .runtime import intents
from .runtime.commands import APPEARANCE_EDITS, CompiledSubmission, DeviceCommandError
from .runtime.intents import Intent
from .runtime.status import DAY_SYNC, UNKNOWN_MODE, is_static_mode
from .storage import StorageError
from .studio import get_studio, public_record, source
from .studio.saved import SourceKind
from .studio.store import LimitError

PARALLEL_UPDATES = 0
_HA_BRIGHTNESS_MAX = 255
_COLOUR_MODES = {Capability.RGB: ColorMode.RGB, Capability.COLOUR_TEMP: ColorMode.COLOR_TEMP}


def _colour_modes(capabilities: frozenset[Capability], dimming: Capability) -> set[ColorMode]:
    """Each colour mode the light takes; one that dims without colour is a dimmer, else on and off."""
    modes = {mode for capability, mode in _COLOUR_MODES.items() if capability in capabilities}
    return modes or {ColorMode.BRIGHTNESS if dimming in capabilities else ColorMode.ONOFF}


_UNCONFIRMED_NAMES = {
    "power": "is_on",
    "brightness": "brightness_pct",
    "mode": "color_mode",
}


def _unconfirmed_name(key: object) -> str:
    if not isinstance(key, str):
        return "color"
    return "video_settings" if key.startswith("video_") else _UNCONFIRMED_NAMES.get(key, "color")


async def async_setup_entry(
    hass: HomeAssistant, entry: GoveeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    main = GoveeLight(coordinator)
    async_add_entities([main, *(GoveePartLight(coordinator, part, main) for part in coordinator.parts)])
    if appearance := coordinator.resolved.appearance:
        async_add_entities([GoveeSourceLight(coordinator, main, source) for source in appearance.sources])


@dataclass(frozen=True)
class _KeptAppearance(ExtraStoredData):
    body: bytes
    edits: int

    def as_dict(self) -> dict[str, Any]:
        return {"appearance": self.body.hex(), APPEARANCE_EDITS: self.edits}


class _Whites:
    """The white ranges of a light that has white control."""

    coordinator: GoveeCoordinator

    @property
    def _kelvin(self) -> KelvinRange:
        return self.coordinator.resolved.status.reported_kelvin

    @property
    def _write_kelvin(self) -> KelvinRange:
        return self.coordinator.resolved.commands.kelvin


class GoveeSourceLight(GoveeAppearanceEntity, RestoreEntity, LightEntity):
    """An independently editable source of the lamp's stored look."""

    def __init__(self, coordinator: GoveeCoordinator, main: GoveeLight, source: LightSource) -> None:
        super().__init__(coordinator)
        self.device_light = main
        self._source = source
        self._attr_translation_key = source.key
        self._attr_unique_id = f"{self.addr}_{self._attr_translation_key}"
        self._attr_color_mode = ColorMode.RGB if source.colour else ColorMode.BRIGHTNESS
        self._attr_supported_color_modes = {self._attr_color_mode}

    def _shown_when(self, appearance: Appearance) -> Mapping[str, object] | None:
        return next((source.shown_when for source in appearance.sources if source.key == self._source.key), None)

    @property
    def extra_restore_state_data(self) -> ExtraStoredData | None:
        body = self._value(Read.APPEARANCE.value)
        edits = self.coordinator.device.state.remembered.get(APPEARANCE_EDITS, 0)
        kept = self.coordinator.resolved.appearance
        if kept and kept.remembered and isinstance(body, bytes) and isinstance(edits, int):
            return _KeptAppearance(body, edits)
        return None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        state = self.coordinator.device.state
        if (kept := self.coordinator.resolved.appearance) is None or kept.remembered is None:
            return
        # Each source saves the copy; a source disabled for a while saved an older one.
        extra = await self.async_get_last_extra_data()
        saved = extra.as_dict() if extra is not None else {}
        newest = state.remembered.get(APPEARANCE_EDITS, -1)
        body, edits = saved.get("appearance"), saved.get(APPEARANCE_EDITS)
        if isinstance(body, str) and type(edits) is int and isinstance(newest, int) and edits > newest:
            with suppress(ValueError, EOFError, KaitaiStructError):
                state.remembered.update(kept.observe(bytes.fromhex(body)))
                state.remembered[APPEARANCE_EDITS] = edits
        if Read.APPEARANCE.value not in state.remembered:
            state.remembered.update(kept.observe(kept.remembered()))
            state.remembered[APPEARANCE_EDITS] = 0
        self.coordinator.async_update_listeners()  # the look's other controls may have loaded first

    @property
    def is_on(self) -> bool:
        return bool(self._value(self._source.key))

    @property
    def brightness(self) -> int | None:
        level = self._value(self._source.brightness)
        return round(level * _HA_BRIGHTNESS_MAX / PERCENT_MAX) if isinstance(level, int) else None

    @property
    def rgb_color(self) -> Rgb | None:
        colour = self._value(self._source.colour) if self._source.colour else None
        return colour if isinstance(colour, tuple) else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        brightness = kwargs.get(ATTR_BRIGHTNESS)
        level = round(brightness_to_value((1, PERCENT_MAX), brightness)) if brightness is not None else None
        await self._submit(SourceEdit(self._source.key, True, level, kwargs.get(ATTR_RGB_COLOR)))

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._submit(SourceEdit(self._source.key, False))


_VIDEO = "video"  # the lamp's last reported video settings, which it reports only while a video mode runs
_COMMAND_KELVIN = "command_kelvin"


@dataclass(frozen=True)
class _Restored(ExtraStoredData):
    color_mode: ColorMode | None = None
    rgb_color: Rgb | None = None
    color_temp_kelvin: int | None = None
    command_kelvin: int | None = None
    video: dict[str, object] | None = None
    source_colours: list[object] | None = None

    def as_dict(self) -> dict[str, Any]:
        colour: dict[str, Any] = (
            {}
            if self.color_mode is None
            else {
                ATTR_COLOR_MODE: self.color_mode.value,
                ATTR_RGB_COLOR: list(self.rgb_color) if self.rgb_color is not None else None,
                ATTR_COLOR_TEMP_KELVIN: self.color_temp_kelvin,
            }
        )
        if self.command_kelvin is not None:
            colour[_COMMAND_KELVIN] = self.command_kelvin
        if self.source_colours is not None:
            colour["source_colours"] = self.source_colours
        return colour | ({_VIDEO: self.video} if self.video else {})


class GoveeLight(_Whites, GoveeEntity, RestoreEntity, LightEntity):
    _attr_name = None
    _attr_color_mode: ColorMode | None = None

    def __init__(self, coordinator: GoveeCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = self.addr
        model = coordinator.resolved  # entities are created once setup has the identity values it needs
        if (whites := model.commands.whites) is not None:
            self._attr_min_color_temp_kelvin, self._attr_max_color_temp_kelvin = whites.display_bounds
        self._dims = Capability.BRIGHTNESS in model.capabilities
        self._attr_supported_color_modes = _colour_modes(model.capabilities, Capability.BRIGHTNESS)
        self._kelvin_hint: int | None = None  # Kelvin intent whose rendering a uniform RGB readback shows

    @property
    def _segments(self) -> range:
        return range(1, self.coordinator.resolved.segments + 1)

    def _unconfirmed(self) -> list[str]:
        names = {
            _unconfirmed_name(key) for key, item in self.coordinator.device.state.fields.items() if not item.confirmed
        }
        return sorted(names)

    @property
    def _mode(self) -> tuple[str, int | None] | None:
        mode = self._value("mode")
        return mode if isinstance(mode, tuple) else None

    @property
    def _effect_active(self) -> bool:
        mode, look = self._mode, self.coordinator.resolved.appearance
        return mode is not None and not is_static_mode(mode) and not (look and mode == look.mode)

    def _colours(self) -> list[object]:
        return [self._value(("colour", n)) for n in self._segments]

    def _rgb(self, value: object) -> list[int] | None:
        if isinstance(value, int):
            return list(self._kelvin(value)[1])
        return list(value) if isinstance(value, tuple) else None

    @property
    def assumed_state(self) -> bool:
        return any(not item.confirmed for item in self.coordinator.device.state.fields.values())

    @property
    def is_on(self) -> bool | None:
        value = self._value("power")
        return value if isinstance(value, bool) else None

    @property
    def brightness(self) -> int | None:
        value = self._value("brightness")
        return round(value * _HA_BRIGHTNESS_MAX / PERCENT_MAX) if self._dims and isinstance(value, int) else None

    @property
    def color_mode(self) -> ColorMode:
        supported = self._attr_supported_color_modes or set()
        if not supported & set(_COLOUR_MODES.values()):
            return next(iter(supported))
        if self._effect_active:  # colour attributes are hidden while an effect runs
            return ColorMode.BRIGHTNESS if self.effect not in (None, EFFECT_OFF) else ColorMode.UNKNOWN
        colours = self._colours()
        if not colours or None in colours:
            return ColorMode.UNKNOWN
        first = colours[0]
        if colours.count(first) == len(colours) and (
            isinstance(first, int) or (self._kelvin_hint is not None and self._kelvin(self._kelvin_hint)[1] == first)
        ):
            return ColorMode.COLOR_TEMP if ColorMode.COLOR_TEMP in supported else ColorMode.RGB
        return ColorMode.RGB if ColorMode.RGB in supported else ColorMode.UNKNOWN

    @property
    def rgb_color(self) -> Rgb | None:
        if self.color_mode != ColorMode.RGB:
            return None
        first, *rest = self._colours()
        return first if isinstance(first, tuple) and rest.count(first) == len(rest) else None

    def _command_kelvin(self) -> int | None:
        if self.color_mode != ColorMode.COLOR_TEMP:
            return None
        first = self._colours()[0]
        return first if isinstance(first, int) else self._kelvin_hint

    @property
    def color_temp_kelvin(self) -> int | None:
        command = self._command_kelvin()
        return self._kelvin.to_display(command) if command is not None else None

    @property
    def effect_list(self) -> list[str]:
        if not supported_categories(self.coordinator.resolved):  # this lamp's identity runs no effects
            return []
        listed = self.coordinator.effect_entries()
        custom = [EFFECT_CUSTOM] if self.effect == EFFECT_CUSTOM else []
        if not listed and not self.coordinator.effect_categories and not custom:
            return []
        return [EFFECT_OFF, *custom, *(entry.display_label for entry in listed)]

    @property
    def supported_features(self) -> LightEntityFeature:
        return LightEntityFeature.EFFECT if self.effect_list else LightEntityFeature(0)

    @property
    def effect(self) -> str | None:
        if not supported_categories(self.coordinator.resolved):
            return None
        if (mode := self._mode) in (UNKNOWN_MODE, DAY_SYNC):
            return None
        listed = self.coordinator.effect_entries()
        applied = self._applied(mode) if mode is not None else None
        fallback = EFFECT_CUSTOM if applied == EFFECT_CUSTOM else EFFECT_OFF
        if not listed and not self.coordinator.effect_categories and applied != EFFECT_CUSTOM:
            return None
        if applied not in (None, EFFECT_CUSTOM):
            return next((e.display_label for e in listed if e.source == "saved" and e.value == applied), EFFECT_OFF)
        if mode is None or is_static_mode(mode):
            return fallback
        state = self.coordinator.device.state
        running = intents.resumed(self.coordinator.resolved, mode, state.reported)
        if mode[0] == Start.DIY or (
            running is None
            and mode[0] == Start.SCENE
            and mode[1] is not None
            and (route := self.coordinator.resolved.effects.get(EffectKind.LAYERED)) is not None
            and route.start is Start.SCENE
            and mode[1] in (route.default_code, route.fixed_code)
        ):
            return EFFECT_CUSTOM
        name = running.key if isinstance(running, intents.Scene) else getattr(running, "mode", None)
        return next((e.display_label for e in listed if e.source == mode[0] and e.value == name), fallback)

    def _applied(self, mode: tuple[str, int | None]) -> str | None:
        studio, entry = get_studio(self.hass), self.coordinator.config_entry
        return None if studio is None or entry is None else studio.view.current_effect(entry, mode)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        attrs: dict[str, Any] = {}
        if unconfirmed := self._unconfirmed():
            attrs["unconfirmed_state_fields"] = unconfirmed
        mode = self._mode
        if mode is not None and mode[0] == Start.SCENE and self.effect == EFFECT_OFF:
            attrs["unknown_scene_code"] = mode[1]
        colours = self._colours()
        levels = [self._value(("level", n)) for n in self._segments]
        known = None not in colours and not self._effect_active
        attrs["segment_colors"] = [self._rgb(value) for value in colours] if known else None
        attrs["segment_brightness"] = levels if known and None not in levels else None
        attrs["segment_state_source"] = (
            "unknown" if not known else "optimistic" if "color" in unconfirmed else "observed"
        )
        return attrs

    @property
    def extra_restore_state_data(self) -> ExtraStoredData | None:
        video = {
            name: value for name in intents.VIDEO_MODE_FIELDS if (value := self._value(f"video_{name}")) is not None
        }
        restored = _Restored(video=video)
        if not self._effect_active and "color" not in self._unconfirmed():
            if (command := self._command_kelvin()) is not None:
                restored = _Restored(
                    ColorMode.COLOR_TEMP,
                    color_temp_kelvin=self._kelvin.to_display(command),
                    command_kelvin=command if self._kelvin.relabelled else None,
                    video=video,
                )
            elif self.color_mode == ColorMode.RGB:
                restored = _Restored(ColorMode.RGB, rgb_color=self.rgb_color, video=video)
        if (
            not self._effect_active
            and self.coordinator.device.identity.unresolved() is None
            and (colours := self.coordinator.device.state.confirmed_colours())
        ):
            restored = _Restored(video=video, source_colours=colours)
        return restored if restored.as_dict() else None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (studio := get_studio(self.hass)) is not None:  # saved effects join effect_list and effect
            studio.library.listeners.add(self._studio_changed)
            studio.device_listeners.add(self._studio_changed)
            self.async_on_remove(lambda: studio.library.listeners.discard(self._studio_changed))
            self.async_on_remove(lambda: studio.device_listeners.discard(self._studio_changed))
        extra = await self.async_get_last_extra_data()
        saved = extra.as_dict() if extra is not None else {}
        if isinstance(video := saved.pop(_VIDEO, None), dict):
            self.coordinator.device.state.remembered.update(
                (f"video_{name}", video[name]) for name in intents.VIDEO_MODE_FIELDS if name in video
            )
        # Setup has read the lamp already; only the Kelvin asked for is not readable (the lamp reports its RGB).
        last = await self.async_get_last_state()
        if last is None or last.attributes.get(ATTR_EFFECT) not in (None, EFFECT_OFF):
            return
        self.coordinator.device.state.restore_colours(saved.get("source_colours"))
        attrs = dict(last.attributes)
        if attrs.get(ATTR_COLOR_MODE) is None:
            attrs |= saved
        kelvin = attrs.get(ATTR_COLOR_TEMP_KELVIN)
        restores_white = ColorMode.COLOR_TEMP in (self._attr_supported_color_modes or set())
        if restores_white and attrs.get(ATTR_COLOR_MODE) == ColorMode.COLOR_TEMP and type(kelvin) is int:
            # Several command values can round to the same displayed temperature.
            command = saved.get(_COMMAND_KELVIN)
            if type(command) is not int or self._kelvin.to_display(command) != kelvin:
                command = self._kelvin.from_display(kelvin)
            self._kelvin_hint = self._kelvin(command)[0]

    @callback
    def _studio_changed(self, *_: object) -> None:
        self.async_write_ha_state()

    @callback
    def async_entity_id_changed(self, old_entity_id: str) -> None:
        """Nothing here is keyed on the entity_id, so HA may rename this entity in place."""

    async def async_turn_on(self, **kwargs: Any) -> None:
        if str(kwargs.get(ATTR_EFFECT)).strip().casefold() == EFFECT_CUSTOM.casefold() and self.effect == EFFECT_CUSTOM:
            del kwargs[ATTR_EFFECT]
        colour: Intent | None = None
        if ATTR_RGB_COLOR in kwargs:
            colour = intents.Colour(tuple(kwargs[ATTR_RGB_COLOR]))
        elif ATTR_COLOR_TEMP_KELVIN in kwargs:
            colour = intents.ColourTemp(self._write_kelvin.from_display(kwargs[ATTR_COLOR_TEMP_KELVIN]))
        chosen = self._effect_entry(str(kwargs[ATTR_EFFECT])) if ATTR_EFFECT in kwargs else None
        level = None
        if ATTR_BRIGHTNESS in kwargs:
            level = intents.Brightness(max(1, round(brightness_to_value((1, PERCENT_MAX), kwargs[ATTR_BRIGHTNESS]))))
        enable_all = not kwargs and self.coordinator.resolved.status.part_status.individual
        needs_power = enable_all or not self.is_on or not self.coordinator.device.state.field("power").confirmed
        power = intents.Power(True) if needs_power else None
        if colour is not None:
            self._kelvin_hint = colour.kelvin if isinstance(colour, intents.ColourTemp) else None
        if chosen is not None and chosen.source == "saved":
            await self._apply_saved(power, level, colour, effect_id=chosen.value)
            return
        effect = self._effect_intent(chosen, colour, level) if ATTR_EFFECT in kwargs else None
        if isinstance(effect, intents.PutBack | PlayLook):
            level = None  # the look carries it
        submission = CompiledSubmission(self.coordinator.resolved) if isinstance(effect, intents.PutBack) else None
        await self._submit(power, level, colour, effect, submission=submission)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._submit(intents.Power(False))

    def _effect_intent(
        self, entry: Entry | None, colour: Intent | None, level: intents.Brightness | None
    ) -> Intent | None:
        if entry is None:  # effect off: a colour asked for leaves the effect itself
            return self._put_back(level) if self._effect_active and colour is None else None
        match entry.source:
            case Start.SCENE:
                return intents.Scene(entry.value)
            case "video":
                return intents.VideoIntent(entry.value)
        return intents.MusicIntent(entry.value)

    def _effect_entry(self, name: str) -> Entry | None:
        """The named effect; None is off."""
        if name.strip().casefold() == EFFECT_OFF:
            return None
        try:
            entry = resolve(self.coordinator.effect_entries(), name)
        except ValueError:
            entry = None
        if entry is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="unknown_effect", translation_placeholders={"effect": name}
            )
        return entry

    def _put_back(self, level: intents.Brightness | None) -> Intent:
        """Leave an effect by playing the lamp's stored look, or the last steady look.  A brightness asked for with it
        replaces the look's."""
        asked = None if level is None else level.percent
        if self.coordinator.resolved.appearance:
            return PlayLook(asked)
        if (snapshot := self.coordinator.device.static_snapshot()) is None:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recovery_not_ready")
        return intents.PutBack(snapshot, asked)

    async def async_paint_segments(self, groups: list[dict[str, Any]], rgb_scale: int = PERCENT_MAX) -> None:
        painted = tuple((tuple(group["segments"]), _scaled(group["rgb_color"], rgb_scale)) for group in groups)
        self._kelvin_hint = None
        await self._submit_segments(intents.SegmentColour(painted))

    async def async_set_segment_color(self, segments: list[int], color: Rgb) -> None:
        await self.async_paint_segments([{"segments": segments, "rgb_color": color}])

    async def async_set_segment_color_temp(self, segments: list[int], color_temp_kelvin: int) -> None:
        if Capability.SEGMENT_COLOUR_TEMP not in self.coordinator.resolved.capabilities:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="invalid_control_request")
        low, high = self._write_kelvin.display_bounds
        if not low <= color_temp_kelvin <= high:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="kelvin_out_of_range",
                translation_placeholders={"minimum": str(low), "maximum": str(high)},
            )
        command = self._write_kelvin.from_display(color_temp_kelvin)
        await self._submit_segments(intents.SegmentColourTemp(tuple(segments), command))

    async def async_set_segment_brightness(self, segments: list[int], brightness: int) -> None:
        await self._submit_segments(intents.SegmentBrightness(tuple(segments), brightness))

    async def async_set_logo(self, color: Rgb | None = None, brightness: int | None = None) -> None:
        await self._submit(intents.SetOwn("logo", {"colour": color, "brightness": brightness}))

    async def async_start_breathing(
        self,
        programme: str,
        inhale_color: Rgb | None = None,
        hold_color: Rgb | None = None,
        exhale_color: Rgb | None = None,
        second_hold_color: Rgb | None = None,
        duration: int | None = None,
        brightness: int | None = None,
        light_off: bool | None = None,
    ) -> None:
        given = {
            "inhale_color": inhale_color,
            "hold_color": hold_color,
            "exhale_color": exhale_color,
            "second_hold_color": second_hold_color,
            "breathing_duration": duration,
            "breathing_brightness": brightness,
            "breathing_light_off": None if light_off is None else int(light_off),
        }
        chosen = self.coordinator.chosen | {name: value for name, value in given.items() if value is not None}
        await self._submit(
            None if brightness is None else intents.Brightness(brightness),
            intents.RunAction(f"start_{programme}_breathing", chosen),
        )

    async def async_start_game(self, game: str, **fields: Any) -> None:
        await self._submit(intents.SetOwn("game", {"game": game, **fields}))

    async def async_start_game_round(self) -> None:
        await self._submit(intents.SetOwn("game_round", {"status": "start"}))

    async def async_stop_game_round(self) -> None:
        await self._submit(intents.SetOwn("game_round", {"status": "stop"}))

    async def async_get_lamp_presets(self) -> dict[str, Any]:
        return await self._lamp_presets(None)

    async def async_edit_lamp_presets(
        self,
        rgb_color: Rgb | None = None,
        color_temp_kelvin: int | None = None,
        segment_colors: list[Rgb] | None = None,
        scene: str | None = None,
        order: list[int] | None = None,
        remove: int | None = None,
    ) -> dict[str, Any]:
        return await self._lamp_presets(
            PresetEdit(
                SegmentColours(tuple(segment_colors)) if segment_colors else rgb_color or color_temp_kelvin,
                tuple(order) if order else None,
                remove,
                scene,
            )
        )

    async def _lamp_presets(self, edit: PresetEdit | None) -> dict[str, Any]:
        try:
            return {"presets": await self.coordinator.lamp_presets(edit)}
        except RefusedValueError as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="refused_value",
                translation_placeholders={"reason": str(err)},
            ) from err
        except ValueError as err:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="invalid_control_request") from err
        except DeviceCommandError as err:
            raise command_error(err) from err

    async def async_swap_light_bars(self) -> None:
        self._kelvin_hint = None
        await self._submit(intents.RunAction("swap_bars"))

    async def async_set_dreamview_switch(self, enabled: bool) -> None:
        await self._submit(intents.DreamviewSwitch(enabled))

    async def async_set_dreamview_saturation(self, saturation: int) -> None:
        await self._submit(intents.DreamviewSaturation(saturation))

    async def async_set_dreamview_video_settings(self, apply_area: str, content_mode: str) -> None:
        await self._submit(intents.DreamviewSample(apply_area, content_mode))

    async def async_set_dreamview_sound_effects(self, enabled: bool, softness: int) -> None:
        await self._submit(intents.DreamviewSound(enabled, softness))

    async def async_set_dreamview_same_brightness(self, enabled: bool) -> None:
        await self._submit(intents.DreamviewSameBrightness(enabled))

    async def async_set_dreamview_member_brightness(self, index: int, level: int) -> None:
        await self._submit(intents.DreamviewMemberBrightness(index, level))

    async def async_set_dreamview_member_connect(self, index: int, connected: bool) -> None:
        await self._submit(intents.DreamviewMemberConnection(index, connected))

    async def async_apply_custom_effect(
        self,
        effect: str | None = None,
        effect_id: str | None = None,
        diy_code: int | None = None,
        diy_destination: int | None = None,
        *,
        overwrite_confirmed: bool = False,
    ) -> dict[str, Any]:
        """Apply a saved effect by name or id; responds with the deployment record."""
        if None not in (diy_code, diy_destination) and diy_code != diy_destination:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="invalid_custom_effect")
        return await self._apply_saved(
            effect=effect,
            effect_id=effect_id,
            code=diy_destination if diy_destination is not None else diy_code,
        )

    async def _apply_saved(
        self,
        *prelude: Intent | None,
        effect: str | None = None,
        effect_id: str | None = None,
        code: int | None = None,
    ) -> dict[str, Any]:
        studio = get_studio(self.hass)
        entry = self.coordinator.config_entry
        if studio is None or entry is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="effect_storage_unavailable")
        invalid = ServiceValidationError(translation_domain=DOMAIN, translation_key="invalid_custom_effect")
        if (effect is None) == (effect_id is None):
            raise invalid
        if (item := studio.saved.saved_item(entry, effect, effect_id)) is None:
            raise invalid
        content = item.content
        route = content_route(entry.runtime_data.resolved, content)
        metadata = source(item, SourceKind.SAVED_EFFECT)
        try:
            if prelude:
                if code is None:
                    code = await studio.saved.destination(entry, content, item.id, item.version)
                await self._submit(*prelude, more=True)
                if content_route(entry.runtime_data.resolved, content) != route:
                    raise invalid
            record = await studio.apply(entry, content, metadata, diy_code=code)
        except (EffectError, ValueError) as err:
            raise invalid from err
        except DeviceCommandError as err:
            raise command_error(err, "effect_apply_failed") from err
        except LimitError as err:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="effect_slots_full") from err
        except StorageError as err:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="effect_result_unsaved") from err
        return public_record(record)


def _scaled(rgb: Rgb, percent: int) -> Rgb:
    """A colour scaled by a percentage, each channel rounding half up."""
    red, green, blue = ((channel * percent + PERCENT_MAX // 2) // PERCENT_MAX for channel in rgb)
    return red, green, blue


class GoveePartLight(_Whites, GoveeEntity, LightEntity):
    """One part of the lamp: on while the lamp and the part are both on; its colour and brightness are its segments'."""

    def __init__(self, coordinator: GoveeCoordinator, part: Part, main: GoveeLight) -> None:
        super().__init__(coordinator)
        self._part = part
        self.device_light = main  # light services act on the whole device, through the main light
        self._attr_translation_key = part.title
        self._attr_unique_id = f"{self.addr}_{part.key}"
        if (whites := coordinator.resolved.commands.whites) is not None:
            self._attr_min_color_temp_kelvin, self._attr_max_color_temp_kelvin = whites.display_bounds
        self._attr_supported_color_modes = _colour_modes(part.capabilities, Capability.SEGMENT_BRIGHTNESS)

    @property
    def available(self) -> bool:
        """Only an identity with this part has it."""
        return super().available and any(part.key == self._part.key for part in self.coordinator.resolved.parts)

    def _keys(self) -> list[Any]:
        part = self._part
        level = [("level", n) for n in part.segments] if Capability.SEGMENT_BRIGHTNESS in part.capabilities else []
        own = [(name, part.enable) for name in (part.level_setting, part.white_setting) if name]
        return ["power", ("part", part.enable), *own, *(("colour", n) for n in part.segments), *level]

    @property
    def assumed_state(self) -> bool:
        fields = self.coordinator.device.state.fields
        return any(not item.confirmed for key in self._keys() if (item := fields.get(key)) is not None)

    @property
    def is_on(self) -> bool | None:
        power, enabled = self._value("power"), self._value(("part", self._part.enable))
        if not isinstance(power, bool) or not isinstance(enabled, bool):
            return None
        return power and enabled

    def _uniform(self, kind: str) -> object:
        part = self._part
        if not part.segments:
            own = part.white_setting if kind == "colour" else part.level_setting
            return self._value((own, part.enable)) if own else None
        values = [self._value((kind, n)) for n in part.segments]
        return values[0] if values.count(values[0]) == len(values) else None

    def _colour(self) -> object:
        """A white shows as its colour on a part that offers no temperature."""
        colour = self._uniform("colour")
        if isinstance(colour, int) and ColorMode.COLOR_TEMP not in (self.supported_color_modes or ()):
            return self._kelvin(colour)[1]
        return colour

    @property
    def brightness(self) -> int | None:
        if Capability.SEGMENT_BRIGHTNESS not in self._part.capabilities:
            return None
        value = PERCENT_MAX if self._white_bar(self._part.segments) else self._uniform("level")
        return round(value * _HA_BRIGHTNESS_MAX / PERCENT_MAX) if isinstance(value, int) else None

    @property
    def color_mode(self) -> ColorMode:
        supported = self.supported_color_modes or set()
        if not supported & set(_COLOUR_MODES.values()):
            return next(iter(supported))
        colour = self._colour()
        if isinstance(colour, int) and ColorMode.COLOR_TEMP in supported:
            return ColorMode.COLOR_TEMP
        if isinstance(colour, tuple) and ColorMode.RGB in supported:
            return ColorMode.RGB
        return ColorMode.UNKNOWN

    @property
    def rgb_color(self) -> Rgb | None:
        colour = self._colour()
        return colour if self.color_mode == ColorMode.RGB and isinstance(colour, tuple) else None

    @property
    def color_temp_kelvin(self) -> int | None:
        colour = self._colour()
        return (
            self._kelvin.to_display(colour)
            if self.color_mode == ColorMode.COLOR_TEMP and isinstance(colour, int)
            else None
        )

    async def async_turn_on(self, **kwargs: Any) -> None:
        part, segments = self._part, self._part.segments
        if ATTR_BRIGHTNESS in kwargs and Capability.SEGMENT_BRIGHTNESS not in part.capabilities:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="part_has_no_brightness")
        wakes_alone = self.coordinator.resolved.status.part_status.wakes_alone
        off = self._value("power") is not True
        power = intents.Power(True) if off and not wakes_alone else None
        enable = (
            intents.PartPower(part.key, True)
            if (wakes_alone and off) or self._value(("part", part.enable)) is not True
            else None
        )
        colour: Intent | None = None
        if ATTR_RGB_COLOR in kwargs:
            colour = intents.SegmentColour(((segments, tuple(kwargs[ATTR_RGB_COLOR])),))
        elif ATTR_COLOR_TEMP_KELVIN in kwargs:
            kelvin = self._write_kelvin.from_display(kwargs[ATTR_COLOR_TEMP_KELVIN])
            colour = (
                intents.SetOwn(part.white_setting, {"value": kelvin})
                if part.white_setting
                else intents.SegmentColourTemp(segments, kelvin)
            )
        level: Intent | None = None
        if ATTR_BRIGHTNESS in kwargs:
            percent = max(1, round(brightness_to_value((1, PERCENT_MAX), kwargs[ATTR_BRIGHTNESS])))
            if percent < PERCENT_MAX or not self._white_bar(segments, colour):
                level = intents.SegmentBrightness(segments, percent)
            if part.level_setting:
                level = intents.SetOwn(part.level_setting, {"value": percent})
        await self._submit_segments(power, enable, colour, level)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._submit(intents.PartPower(self._part.key, False))
