"""The main light: optimistic until the model's declared evidence confirms, with HA restore-state."""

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

from . import GoveeConfigEntry
from .const import DOMAIN, EFFECT_OFF
from .effect_names import Entry, normalise, resolve
from .effects.content import EffectError
from .entity import GoveeEntity
from .models.catalogue import scenes
from .models.vocab import Read
from .protocol.converters import Rgb
from .runtime import intents
from .runtime.intents import Intent
from .runtime.status import FieldKey
from .studio import DEVICE_FAILURES, get_studio, public_record, source
from .studio.store import DEVICE_CACHE

PARALLEL_UPDATES = 0
_UNCONFIRMED_NAMES = {"power": "is_on", "brightness": "brightness_pct", "mode": "color_mode"}


async def async_setup_entry(
    hass: HomeAssistant, entry: GoveeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([GoveeLight(entry.runtime_data)])


@dataclass(frozen=True)
class _StaticColour(ExtraStoredData):
    color_mode: ColorMode
    rgb_color: Rgb | None = None
    color_temp_kelvin: int | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            ATTR_COLOR_MODE: self.color_mode.value,
            ATTR_RGB_COLOR: list(self.rgb_color) if self.rgb_color is not None else None,
            ATTR_COLOR_TEMP_KELVIN: self.color_temp_kelvin,
        }


class GoveeLight(GoveeEntity, RestoreEntity, LightEntity):
    _attr_name = None
    _attr_color_mode: ColorMode | None = None

    def __init__(self, coordinator: Any) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = self.addr
        model = coordinator.model
        self._segments = range(1, model.commands.segments + 1)
        self._kelvin = model.commands.kelvin
        self._attr_min_color_temp_kelvin = self._kelvin.low
        self._attr_max_color_temp_kelvin = self._kelvin.high
        self._attr_supported_color_modes = {ColorMode.RGB, ColorMode.COLOR_TEMP}
        self._kelvin_hint: int | None = None  # Kelvin intent whose rendering a uniform RGB readback shows
        self._restored: dict[FieldKey, object] = {}  # last saved state, shown until the device reports

    # --- state -------------------------------------------------------------------------------------

    def _value(self, key: FieldKey) -> object:
        """The requested value until confirmed and observed since; a confirmed Kelvin keeps its intent."""
        item = self.coordinator.device.state.fields.get(key)
        if item is not None and item.requested is not None:
            observed = item.observed
            if not item.confirmed or observed is None or item.stale:
                return item.requested
            if self.coordinator.device.state.matches(key, item.requested, observed):
                return item.requested
        if item is not None and item.observed is not None:
            return item.observed
        return self._restored.get(key)

    def _unconfirmed(self) -> list[str]:
        names = {
            _UNCONFIRMED_NAMES.get(key, "color") if isinstance(key, str) else "color"
            for key, item in self.coordinator.device.state.fields.items()
            if not item.confirmed
        }
        return sorted(names)

    @property
    def _mode(self) -> tuple[str, int | None] | None:
        mode = self._value("mode")
        return mode if isinstance(mode, tuple) else None

    @property
    def _effect_active(self) -> bool:
        return self._mode is not None and self._mode[0] != "static"

    def _colours(self) -> list[object]:
        return [self._value(("colour", n)) for n in self._segments]

    def _rgb(self, value: object) -> list[int] | None:
        if isinstance(value, int):
            return list(self._kelvin(value)[1])
        return list(value) if isinstance(value, tuple) else None

    @property
    def assumed_state(self) -> bool:
        state = self.coordinator.device.state
        unconfirmed = any(not item.confirmed for item in state.fields.values())
        return unconfirmed or any(state.fields.get(key) is None for key in self._restored)

    @property
    def is_on(self) -> bool | None:
        value = self._value("power")
        return value if isinstance(value, bool) else None

    @property
    def brightness(self) -> int | None:
        value = self._value("brightness")
        return round(value * 255 / 100) if isinstance(value, int) else None

    @property
    def color_mode(self) -> ColorMode:
        if self._effect_active:  # colour attributes are hidden while an effect runs
            return ColorMode.BRIGHTNESS if self.effect not in (None, EFFECT_OFF) else ColorMode.UNKNOWN
        colours = self._colours()
        if None in colours:
            return ColorMode.UNKNOWN
        first = colours[0]
        if colours.count(first) == len(colours) and (
            isinstance(first, int) or self._kelvin_hint is not None and self._kelvin(self._kelvin_hint)[1] == first
        ):
            return ColorMode.COLOR_TEMP
        return ColorMode.RGB

    @property
    def rgb_color(self) -> Rgb | None:
        colours = self._colours()
        uniform = colours[0] if colours.count(colours[0]) == len(colours) else None
        return uniform if self.color_mode == ColorMode.RGB and isinstance(uniform, tuple) else None

    @property
    def color_temp_kelvin(self) -> int | None:
        if self.color_mode != ColorMode.COLOR_TEMP:
            return None
        first = self._colours()[0]
        return first if isinstance(first, int) else self._kelvin_hint

    @property
    def effect_list(self) -> list[str]:
        listed = self.coordinator.effect_entries()
        if not listed and not self.coordinator.effect_categories:
            return []
        return [EFFECT_OFF, *(entry.display_label for entry in listed)]

    @property
    def supported_features(self) -> LightEntityFeature:
        return LightEntityFeature.EFFECT if self.effect_list else LightEntityFeature(0)

    @property
    def effect(self) -> str | None:
        if not self.effect_list:
            return None
        mode = self._mode
        if mode is None or mode[0] == "static":
            return EFFECT_OFF
        listed = self.coordinator.effect_entries()
        if (item_id := self._active_saved(mode)) is not None:  # a saved effect wins over a scene sharing its code
            return next((e.display_label for e in listed if e.source == "saved" and e.value == item_id), EFFECT_OFF)
        model = self.coordinator.device.identity.resolved
        for entry in listed:
            if entry.source == "scene" and mode[0] == "scene" and model.scenes is not None:
                if scenes(model.scenes.catalogue)[entry.value].code == mode[1]:
                    return entry.display_label
            elif entry.source == "music" and mode[0] == "music" and model.music is not None:
                if any(m.slug == entry.value and m.code == mode[1] for m in model.music.modes):
                    return entry.display_label
        return EFFECT_OFF

    def _active_saved(self, mode: tuple[str, int | None]) -> str | None:
        """The saved item Studio last applied, while the device still runs it unedited."""
        studio, entry = get_studio(self.hass), self.coordinator.config_entry
        if studio is None or entry is None:
            return None
        device = studio.docs[DEVICE_CACHE].data["devices"].get(entry.entry_id) or {}
        active = device.get("active_effect") or {}
        item_id = active.get("item_id")
        if active.get("source_kind") != "saved_effect" or active.get("observable_signature") != f"{mode[0]}:{mode[1]}":
            return None
        stored = studio.library.document.data["items"].get(item_id) or {}  # read on every state write: no parsing
        applied = active.get("content_hash")
        return item_id if applied is not None and stored.get("content_hash") == applied else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        attrs: dict[str, Any] = {}
        if unconfirmed := self._unconfirmed():
            attrs["unconfirmed_state_fields"] = unconfirmed
        mode = self._mode
        if mode is not None and mode[0] == "scene" and self.effect == EFFECT_OFF:
            attrs["unknown_scene_code"] = mode[1]
        colours = self._colours()
        levels = [self._value(("level", n)) for n in self._segments]
        known = None not in colours and not self._effect_active
        attrs["segment_colors"] = [self._rgb(value) for value in colours] if known else None
        attrs["segment_brightness"] = levels if known and None not in levels else None
        fields = self.coordinator.device.state.fields
        attrs["segment_state_source"] = (
            "unknown"
            if not known
            else "restored"
            if any(fields.get(("colour", n)) is None for n in self._segments)
            else "optimistic"
            if "color" in unconfirmed
            else "observed"
        )
        return attrs

    @property
    def extra_restore_state_data(self) -> ExtraStoredData | None:
        if self._effect_active or "color" in self._unconfirmed():
            return None
        if (kelvin := self.color_temp_kelvin) is not None:
            return _StaticColour(ColorMode.COLOR_TEMP, color_temp_kelvin=kelvin)
        if self.color_mode == ColorMode.RGB:
            return _StaticColour(ColorMode.RGB, rgb_color=self.rgb_color)
        return None

    # --- lifecycle ---------------------------------------------------------------------------------

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (studio := get_studio(self.hass)) is not None:  # saved effects join effect_list and effect
            studio.library.listeners.add(self._studio_changed)
            studio.device_listeners.add(self._studio_changed)
            self.async_on_remove(lambda: studio.library.listeners.discard(self._studio_changed))
            self.async_on_remove(lambda: studio.device_listeners.discard(self._studio_changed))
        last = await self.async_get_last_state()
        if last is None or last.attributes.get(ATTR_EFFECT) not in (None, EFFECT_OFF):
            return
        attrs = dict(last.attributes)
        unconfirmed = attrs.get("unconfirmed_state_fields")
        if isinstance(unconfirmed, list | tuple) and {"color", "color_mode"} & set(unconfirmed):
            return
        if attrs.get(ATTR_COLOR_MODE) is None and (extra := await self.async_get_last_extra_data()) is not None:
            attrs |= extra.as_dict()
        mode, kelvin = attrs.get(ATTR_COLOR_MODE), attrs.get(ATTR_COLOR_TEMP_KELVIN)
        if mode == ColorMode.COLOR_TEMP and type(kelvin) is int:
            self._kelvin_hint = self._kelvin(kelvin)[0]
        colours, levels = attrs.get("segment_colors"), attrs.get("segment_brightness")
        if _valid(colours, len(self._segments), 3) and _valid(levels, len(self._segments), None):
            for n, rgb, level in zip(self._segments, colours or (), levels or (), strict=True):
                self._restored["colour", n] = tuple(rgb)
                self._restored["level", n] = level
        elif mode == ColorMode.RGB and _valid([attrs.get(ATTR_RGB_COLOR)], 1, 3):
            self._restored |= {("colour", n): tuple(attrs[ATTR_RGB_COLOR]) for n in self._segments}
        if type(level := attrs.get(ATTR_BRIGHTNESS)) is int:
            self._restored["brightness"] = round(brightness_to_value((1, 100), level))

    @callback
    def _studio_changed(self, *_: object) -> None:
        self.async_write_ha_state()

    @callback
    def async_entity_id_changed(self, old_entity_id: str) -> None:
        """Nothing here is keyed on the entity_id, so HA may rename this entity in place."""

    # --- commands ----------------------------------------------------------------------------------

    async def async_turn_on(self, **kwargs: Any) -> None:
        colour: Intent | None = None
        if ATTR_RGB_COLOR in kwargs:
            colour = intents.Colour(tuple(kwargs[ATTR_RGB_COLOR]))
        elif ATTR_COLOR_TEMP_KELVIN in kwargs:
            colour = intents.ColourTemp(kwargs[ATTR_COLOR_TEMP_KELVIN])
        chosen = self._effect_entry(str(kwargs[ATTR_EFFECT])) if ATTR_EFFECT in kwargs else None
        effect = self._effect_intents(chosen) if ATTR_EFFECT in kwargs else []
        level = None
        if ATTR_BRIGHTNESS in kwargs:
            level = intents.Brightness(max(1, round(brightness_to_value((1, 100), kwargs[ATTR_BRIGHTNESS]))))
        power = None if self.is_on and not self.assumed_state else intents.Power(True)
        self._kelvin_hint = kwargs.get(ATTR_COLOR_TEMP_KELVIN) if colour is not None else self._kelvin_hint
        await self._submit(power, level, colour, *effect)
        if chosen is not None and chosen.source == "saved":  # through Studio's Apply, as apply_custom_effect
            await self.async_apply_custom_effect(effect_id=chosen.value)
        if colour is not None or effect and not isinstance(effect[-1], intents.Scene | intents.MusicIntent):
            await self._read_mode()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._submit(intents.Power(False))

    def _effect_intents(self, entry: Entry | None) -> list[Intent]:
        if entry is None:
            return self._restore_static() if self._effect_active else []
        if entry.source == "saved":
            return []
        return [intents.Scene(entry.value) if entry.source == "scene" else intents.MusicIntent(entry.value)]

    def _effect_entry(self, name: str) -> Entry | None:
        """The named effect; None is off."""
        if name.strip().casefold() == EFFECT_OFF:
            return None
        try:
            entry = resolve(self.coordinator.effect_entries(), name) or resolve(
                self.coordinator.effect_entries(ceiling=True), name
            )
        except ValueError:
            entry = None
        if entry is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="unknown_effect", translation_placeholders={"effect": name}
            )
        return entry

    def _restore_static(self) -> list[Intent]:
        """Leave an effect by writing back the last complete static appearance."""
        baseline = self.coordinator.device.state.baseline
        if baseline is None:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recovery_not_ready")
        return intents.restore(baseline)

    async def _read_mode(self, *also: Read) -> None:
        """A static write leaves any effect; read the mode (and what else it may change) when it is readable."""
        reads = self.coordinator.model.status.reads
        wanted = [*also, *([Read.COLOUR_MODE] if self._effect_active else [])]
        await self._submit(*(intents.Query(read) for read in wanted if read in reads))

    # --- entity services ---------------------------------------------------------------------------

    async def async_paint_segments(self, groups: list[dict[str, Any]], rgb_scale: int = 100) -> None:
        painted = tuple(
            (tuple(group["segments"]), tuple((channel * rgb_scale + 50) // 100 for channel in group["rgb_color"]))
            for group in groups
        )
        self._kelvin_hint = None
        await self._submit(intents.SegmentColour(painted), invalid="invalid_segments")
        # A non-zero paint may switch the strip on natively.
        await self._read_mode(*([Read.POWER] if rgb_scale else []))

    async def async_set_segment_color(self, segments: list[int], color: Rgb) -> None:
        await self.async_paint_segments([{"segments": segments, "rgb_color": color}])

    async def async_set_segment_color_temp(self, segments: list[int], color_temp_kelvin: int) -> None:
        low, high = self._kelvin.low, self._kelvin.high
        if not low <= color_temp_kelvin <= high:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="kelvin_out_of_range",
                translation_placeholders={"minimum": str(low), "maximum": str(high)},
            )
        await self._submit(intents.SegmentColourTemp(tuple(segments), color_temp_kelvin), invalid="invalid_segments")
        await self._read_mode(Read.POWER)

    async def async_set_segment_brightness(self, segments: list[int], brightness: int) -> None:
        await self._submit(intents.SegmentBrightness(tuple(segments), brightness), invalid="invalid_segments")
        await self._read_mode(Read.POWER)

    async def async_apply_custom_effect(
        self,
        effect: str | None = None,
        effect_id: str | None = None,
        diy_code: int | None = None,
        diy_destination: int | None = None,
        overwrite_confirmed: bool = False,
    ) -> dict[str, Any]:
        """Apply a saved effect by name or id; responds with the deployment record."""
        studio = get_studio(self.hass)
        entry = self.coordinator.config_entry
        if studio is None or entry is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="effect_storage_unavailable")
        invalid = ServiceValidationError(translation_domain=DOMAIN, translation_key="invalid_custom_effect")
        if (
            (effect is None) == (effect_id is None)
            or None not in (diy_code, diy_destination)
            and diy_code != diy_destination
        ):
            raise invalid
        if effect is not None:
            compatible = studio.compatibilities(entry)
            items = [i for i in studio.library.items() if compatible[i.id]["state"] == "compatible"]
            named = [i for i in items if normalise(i.name) == normalise(effect)]
            item = named[0] if len(named) == 1 else None
        else:
            item = next((i for i in studio.library.items() if i.id == str(effect_id).lower()), None)
        if item is None:
            raise invalid
        code = diy_destination if diy_destination is not None else diy_code
        try:
            record = await studio.apply(entry, item.content, source(item, "saved_effect"), diy_code=code)
        except (EffectError, ValueError) as err:
            raise invalid from err
        except DEVICE_FAILURES as err:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="effect_apply_failed") from err
        return public_record(record)


def _valid(values: object, count: int, width: int | None) -> bool:
    if not isinstance(values, list | tuple) or len(values) != count:
        return False
    if width is None:
        return all(type(value) is int and 0 <= value <= 100 for value in values)
    return all(
        isinstance(value, list | tuple) and len(value) == width and all(type(c) is int and 0 <= c <= 255 for c in value)
        for value in values
    )
