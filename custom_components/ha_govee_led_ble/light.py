"""The main light, and a light for each part of a lamp built from separate lights. Optimistic until the model's
declared evidence confirms, with HA restore-state."""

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
from .coordinator import GoveeCoordinator
from .effect_names import Entry, normalise, resolve, supported_categories
from .effects.compiler import music_signature
from .effects.content import EffectError
from .entity import GoveeEntity
from .models.vocab import Cap, Part, Read, every_part
from .protocol.converters import PERCENT_MAX, Rgb
from .runtime import intents
from .runtime.intents import Intent
from .studio import DEVICE_FAILURES, get_studio, public_record, source
from .studio.store import DEVICE_CACHE

PARALLEL_UPDATES = 0
_HA_BRIGHTNESS_MAX = 255  # HA's brightness scale
_COLOUR_MODES = {Cap.RGB: ColorMode.RGB, Cap.COLOUR_TEMP: ColorMode.COLOR_TEMP}
# What dims a light: the whole lamp's brightness for the main light; a part also dims through its segments.
_MAIN_DIMMING = frozenset({Cap.BRIGHTNESS})
_PART_DIMMING = frozenset({Cap.BRIGHTNESS, Cap.SEGMENT_BRIGHTNESS})


def _colour_modes(caps: frozenset[Cap], dimming: frozenset[Cap]) -> set[ColorMode]:
    """Each colour mode the light takes; one that dims without colour is a dimmer, else on and off."""
    modes = {mode for cap, mode in _COLOUR_MODES.items() if cap in caps}
    return modes or {ColorMode.BRIGHTNESS if caps & dimming else ColorMode.ONOFF}


# What a part must take for each turn-on field; checked before anything is sent.
_PART_TAKES = {
    ATTR_RGB_COLOR: {Cap.RGB},
    ATTR_COLOR_TEMP_KELVIN: {Cap.COLOUR_TEMP},
    ATTR_BRIGHTNESS: {Cap.BRIGHTNESS, Cap.SEGMENT_BRIGHTNESS},
}
_UNCONFIRMED_NAMES = {"power": "is_on", "brightness": "brightness_pct", "mode": "color_mode"}


async def async_setup_entry(
    hass: HomeAssistant, entry: GoveeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    main = GoveeLight(coordinator)
    resolved = {part.key: part for part in coordinator.resolved.parts}
    every = every_part(coordinator.model) | resolved
    async_add_entities([main, *(GoveePartLight(coordinator, part, main) for part in every.values())])


_VIDEO = "video"  # the lamp's last reported video settings, which it reports only while a video mode runs


@dataclass(frozen=True)
class _Restored(ExtraStoredData):
    color_mode: ColorMode | None = None
    rgb_color: Rgb | None = None
    color_temp_kelvin: int | None = None
    video: dict[str, object] | None = None

    def as_dict(self) -> dict[str, Any]:
        colour = (
            {}
            if self.color_mode is None
            else {
                ATTR_COLOR_MODE: self.color_mode.value,
                ATTR_RGB_COLOR: list(self.rgb_color) if self.rgb_color is not None else None,
                ATTR_COLOR_TEMP_KELVIN: self.color_temp_kelvin,
            }
        )
        return colour | ({_VIDEO: self.video} if self.video else {})


class GoveeLight(GoveeEntity, RestoreEntity, LightEntity):
    _attr_name = None
    _attr_color_mode: ColorMode | None = None

    def __init__(self, coordinator: GoveeCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = self.addr
        model = coordinator.resolved  # entities are created once setup has the identity values it needs
        self._segments = range(1, model.commands.segments + 1)
        self._kelvin = model.commands.kelvin
        self._attr_min_color_temp_kelvin = self._kelvin.low
        self._attr_max_color_temp_kelvin = self._kelvin.high
        self._dims = Cap.BRIGHTNESS in model.caps
        self._attr_supported_color_modes = _colour_modes(model.caps, _MAIN_DIMMING)
        self._kelvin_hint: int | None = None  # Kelvin intent whose rendering a uniform RGB readback shows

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
        if None in colours:
            return ColorMode.UNKNOWN
        first = colours[0]
        if colours.count(first) == len(colours) and (
            isinstance(first, int) or (self._kelvin_hint is not None and self._kelvin(self._kelvin_hint)[1] == first)
        ):
            return ColorMode.COLOR_TEMP if ColorMode.COLOR_TEMP in supported else ColorMode.RGB
        return ColorMode.RGB if ColorMode.RGB in supported else ColorMode.UNKNOWN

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
        if not supported_categories(self.coordinator.resolved):  # this lamp's identity runs no effects
            return []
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
        model = self.coordinator.resolved
        catalogue = model.scenes.by_name.scenes if model.scenes is not None else {}
        modes = model.music.modes if model.music is not None else ()
        videos = model.video.modes if model.video is not None else ()
        # Some lamps run every uploaded scene of a type through one selector: the scene asked for is the one that runs.
        axis = model.scenes
        running = [
            e
            for e in listed
            if e.source == "scene" and axis is not None and axis.selector(catalogue[e.value]) == mode[1]
        ]
        if mode[0] == "scene" and len(running) > 1:
            asked = next((e for e in running if e.value == self.coordinator.device.state.scene), None)
            return asked.display_label if asked is not None else EFFECT_OFF
        for entry in listed:
            if entry.source != mode[0]:
                continue
            if entry in running:
                return entry.display_label
            if entry.source == "music" and any(m.slug == entry.value and m.code == mode[1] for m in modes):
                return entry.display_label
            if entry.source == "video" and any(v.slug == entry.value and v.source == mode[1] for v in videos):
                return entry.display_label
        return EFFECT_OFF

    def _signatures(self, mode: tuple[str, int | None]) -> set[str]:
        """How a record names what the lamp reports: music by the name of the mode this lamp reports by that code."""
        music = self.coordinator.resolved.music
        if mode[0] == "music" and music is not None:
            return {music_signature(m.slug) for m in music.modes if m.code == mode[1]}
        return {f"{mode[0]}:{mode[1]}"}

    def _active_saved(self, mode: tuple[str, int | None]) -> str | None:
        """The saved item Studio last applied, while the device still runs it unedited."""
        studio, entry = get_studio(self.hass), self.coordinator.config_entry
        if studio is None or entry is None:
            return None
        device = studio.docs[DEVICE_CACHE].data["devices"].get(entry.entry_id) or {}
        active = device.get("active_effect") or {}
        item_id = active.get("item_id")
        if active.get("source_kind") != "saved_effect" or active.get("observable_signature") not in self._signatures(
            mode
        ):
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
            if (kelvin := self.color_temp_kelvin) is not None:
                restored = _Restored(ColorMode.COLOR_TEMP, color_temp_kelvin=kelvin, video=video)
            elif self.color_mode == ColorMode.RGB:
                restored = _Restored(ColorMode.RGB, rgb_color=self.rgb_color, video=video)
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
        if isinstance(video := saved.pop(_VIDEO, None), dict):  # a video mode write keeps them, as the lamp had them
            self.coordinator.device.state.remembered.update(
                (f"video_{name}", video[name]) for name in intents.VIDEO_MODE_FIELDS if name in video
            )
        # Setup has read the lamp already; only the Kelvin asked for is not readable (the lamp reports its RGB).
        last = await self.async_get_last_state()
        if last is None or last.attributes.get(ATTR_EFFECT) not in (None, EFFECT_OFF):
            return
        attrs = dict(last.attributes)
        if attrs.get(ATTR_COLOR_MODE) is None:
            attrs |= saved
        kelvin = attrs.get(ATTR_COLOR_TEMP_KELVIN)
        if attrs.get(ATTR_COLOR_MODE) == ColorMode.COLOR_TEMP and type(kelvin) is int:
            self._kelvin_hint = self._kelvin(kelvin)[0]

    @callback
    def _studio_changed(self, *_: object) -> None:
        self.async_write_ha_state()

    @callback
    def async_entity_id_changed(self, old_entity_id: str) -> None:
        """Nothing here is keyed on the entity_id, so HA may rename this entity in place."""

    async def async_turn_on(self, **kwargs: Any) -> None:
        colour: Intent | None = None
        if ATTR_RGB_COLOR in kwargs:
            colour = intents.Colour(tuple(kwargs[ATTR_RGB_COLOR]))
        elif ATTR_COLOR_TEMP_KELVIN in kwargs:
            colour = intents.ColourTemp(kwargs[ATTR_COLOR_TEMP_KELVIN])
        chosen = self._effect_entry(str(kwargs[ATTR_EFFECT])) if ATTR_EFFECT in kwargs else None
        effect = self._effect_intents(chosen, colour) if ATTR_EFFECT in kwargs else []
        level = None
        if ATTR_BRIGHTNESS in kwargs:
            level = intents.Brightness(max(1, round(brightness_to_value((1, PERCENT_MAX), kwargs[ATTR_BRIGHTNESS]))))
        power = None if self.is_on and not self.assumed_state else intents.Power(True)
        self._kelvin_hint = kwargs.get(ATTR_COLOR_TEMP_KELVIN) if colour is not None else self._kelvin_hint
        await self._submit(power, level, colour, *effect)
        if chosen is not None and chosen.source == "saved":  # through Studio's Apply, as apply_custom_effect
            await self.async_apply_custom_effect(effect_id=chosen.value)
        elif chosen is not None and (studio := get_studio(self.hass)) is not None and self.coordinator.config_entry:
            await studio.forget_applied(self.coordinator.config_entry.entry_id)
        confirmed = intents.Scene | intents.MusicIntent | intents.VideoIntent | intents.PutBack  # by their own reads
        if colour is not None or (effect and not isinstance(effect[-1], confirmed)):
            await self._read_mode()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._submit(intents.Power(False))

    def _effect_intents(self, entry: Entry | None, colour: Intent | None) -> list[Intent]:
        if entry is None:  # effect off: a colour asked for leaves the effect itself
            return [self._put_back()] if self._effect_active and colour is None else []
        if entry.source == "saved":
            return []
        match entry.source:
            case "scene":
                return [intents.Scene(entry.value)]
            case "video":
                return [intents.VideoIntent(entry.value)]
        return [intents.MusicIntent(entry.value)]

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

    def _put_back(self) -> Intent:
        """Leave an effect by writing back the last complete static appearance."""
        baseline = self.coordinator.device.state.baseline
        if baseline is None:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recovery_not_ready")
        return intents.PutBack(intents.Snapshot(baseline))

    async def _read_mode(self, *also: Read) -> None:
        """A static write leaves any effect; read the mode (and what else it may change) when it is readable."""
        reads = self.coordinator.resolved.status.reads
        wanted = [*also, *([Read.COLOUR_MODE] if self._effect_active else [])]
        await self._submit(*(intents.Query(read) for read in wanted if read in reads))

    async def async_paint_segments(self, groups: list[dict[str, Any]], rgb_scale: int = PERCENT_MAX) -> None:
        painted = tuple((tuple(group["segments"]), _scaled(group["rgb_color"], rgb_scale)) for group in groups)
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
        await self._submit(intents.Query(Read.DREAMVIEW_BRIGHTNESS))  # the positions are read back, not guessed

    async def async_set_dreamview_member_connect(self, index: int, connected: bool) -> None:
        await self._submit(intents.DreamviewMemberConnection(index, connected))
        await self._submit(intents.Query(Read.DREAMVIEW_MEMBERS))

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
        if (effect is None) == (effect_id is None) or (
            None not in (diy_code, diy_destination) and diy_code != diy_destination
        ):
            raise invalid
        if effect is not None:
            named = [i for i in studio.compatible_items(entry) if normalise(i.name) == normalise(effect)]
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


def _scaled(rgb: Rgb, percent: int) -> Rgb:
    """A colour scaled by a percentage, each channel rounding half up."""
    red, green, blue = ((channel * percent + PERCENT_MAX // 2) // PERCENT_MAX for channel in rgb)
    return red, green, blue


class GoveePartLight(GoveeEntity, LightEntity):
    """One part of the lamp: on while the lamp and the part are both on; its colour and brightness are its segments'
    (or, where the part says so, the lamp's brightness)."""

    def __init__(self, coordinator: GoveeCoordinator, part: Part, main: GoveeLight) -> None:
        super().__init__(coordinator)
        self._part = part
        self.device_light = main  # light services act on the whole device, through the main light
        self._attr_translation_key = part.key
        self._attr_unique_id = f"{self.addr}_{part.key}"
        self._kelvin = coordinator.resolved.commands.kelvin
        self._attr_min_color_temp_kelvin = self._kelvin.low
        self._attr_max_color_temp_kelvin = self._kelvin.high
        self._attr_supported_color_modes = _colour_modes(part.caps, _PART_DIMMING)

    @property
    def available(self) -> bool:
        """Only an identity with this part has it."""
        return super().available and any(part.key == self._part.key for part in self.coordinator.resolved.parts)

    def _keys(self) -> list[Any]:
        part = self._part
        level = [("level", n) for n in part.segments] if Cap.SEGMENT_BRIGHTNESS in part.caps else []
        lamp = ["brightness"] if Cap.BRIGHTNESS in part.caps else []
        return ["power", ("part", part.enable), *(("colour", n) for n in part.segments), *level, *lamp]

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
        values = [self._value((kind, n)) for n in self._part.segments]
        return values[0] if values.count(values[0]) == len(values) else None

    @property
    def brightness(self) -> int | None:
        if Cap.BRIGHTNESS in self._part.caps:
            value = self._value("brightness")
        elif Cap.SEGMENT_BRIGHTNESS in self._part.caps:
            value = self._uniform("level")
        else:
            return None
        return round(value * _HA_BRIGHTNESS_MAX / PERCENT_MAX) if isinstance(value, int) else None

    @property
    def color_mode(self) -> ColorMode:
        supported = self.supported_color_modes or set()
        if not supported & set(_COLOUR_MODES.values()):
            return next(iter(supported))
        colour = self._uniform("colour")
        if isinstance(colour, int) and ColorMode.COLOR_TEMP in supported:
            return ColorMode.COLOR_TEMP
        if isinstance(colour, tuple) and ColorMode.RGB in supported:
            return ColorMode.RGB
        return ColorMode.UNKNOWN

    @property
    def rgb_color(self) -> Rgb | None:
        colour = self._uniform("colour")
        return colour if self.color_mode == ColorMode.RGB and isinstance(colour, tuple) else None

    @property
    def color_temp_kelvin(self) -> int | None:
        colour = self._uniform("colour")
        return colour if self.color_mode == ColorMode.COLOR_TEMP and isinstance(colour, int) else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        part, segments = self._part, self._part.segments
        if any(name in kwargs and not part.caps & caps for name, caps in _PART_TAKES.items()):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="invalid_segments")
        power = None if self._value("power") is True else intents.Power(True)
        enable = None if self._value(("part", part.enable)) is True else intents.PartPower(part.key, True)
        colour: Intent | None = None
        if ATTR_RGB_COLOR in kwargs:
            colour = intents.SegmentColour(((segments, tuple(kwargs[ATTR_RGB_COLOR])),))
        elif ATTR_COLOR_TEMP_KELVIN in kwargs:
            colour = intents.SegmentColourTemp(segments, kwargs[ATTR_COLOR_TEMP_KELVIN])
        level: Intent | None = None
        if ATTR_BRIGHTNESS in kwargs:
            percent = max(1, round(brightness_to_value((1, PERCENT_MAX), kwargs[ATTR_BRIGHTNESS])))
            whole = Cap.BRIGHTNESS in part.caps
            level = intents.Brightness(percent) if whole else intents.SegmentBrightness(segments, percent)
        await self._submit(power, enable, colour, level, invalid="invalid_segments")

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._submit(intents.PartPower(self._part.key, False))
