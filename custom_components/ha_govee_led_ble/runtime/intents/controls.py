"""Build light controls, device settings and status queries."""

from collections.abc import Iterable

from ...models.own_protocol import OwnSetting, Recall
from ...models.product import Part, Resolved
from ...models.vocab import (
    DISPLAY_SETTING_READS,
    DREAMVIEW_READS,
    Control,
    Read,
    part_mask_bits,
)
from ...protocol.converters import PERCENT_MAX, Rgb, segment_mask_lsb
from ...protocol.frame import guard
from ...protocol.writers import (
    bulk_status,
    dreamview,
    dreamview_module,
    light_count,
    standard_commands,
    standard_queries,
)
from .requests import (
    DISPLAY_SETTING,
    DREAMVIEW_MODULE,
    DREAMVIEW_SAME_BRIGHTNESS,
    Brightness,
    BulbColours,
    Colour,
    ColourTemp,
    DreamviewMemberBrightness,
    DreamviewMemberConnection,
    DreamviewSameBrightness,
    DreamviewSample,
    DreamviewSaturation,
    DreamviewSound,
    DreamviewSwitch,
    Intent,
    PartPower,
    Power,
    Query,
    RunAction,
    SegmentBrightness,
    SegmentColour,
    SegmentColourTemp,
    SetLightCount,
    SetOwn,
    SetRegister,
)


def cancel_light_count(m: Resolved) -> bytes:
    """Build the guarded cancel frame that exits cuttable-strip calibration mode."""
    return guard(m.schema, [light_count.direct_cancel()], m.transfers)[0]


def _device_frames(m: Resolved, intent: Intent) -> list[bytes]:
    cmd = m.commands
    every = tuple(range(1, m.segments + 1))
    write = cmd.writers
    match intent:
        case Power(on):
            return [write.power(on)]
        case Brightness(percent):
            return [write.brightness(cmd.brightness(percent))]
        case Colour(rgb):
            return [m.settable_colour.write(rgb, 0, (0, 0, 0), segment_mask_lsb(every, m.segments))]
        case ColourTemp(kelvin):
            return [_kelvin(m, every, kelvin)]
        case SegmentColour(groups):
            return [_segment_colour(m, segments, colour) for segments, colour in groups]
        case SegmentBrightness(segments, percent):
            return [
                standard_commands.static_brightness(
                    percent, segment_mask_lsb(brightness_segments(m, segments), m.segments)
                )
            ]
        case SegmentColourTemp(segments, kelvin, companion):
            return [_kelvin(m, segments, kelvin, companion)]
        case PartPower(key, on, mask):
            return [_part_power(m, key, on, mask)]
        case RunAction(name):
            if (action := m.action(name)) is None:
                raise ValueError(f"{m.sku} with this identity cannot {name.replace('_', ' ')}")
            return action.frames()
        case Query(Read.COLOUR_MODE, standalone=True):
            return [m.status.queries.colour_mode()]
        case Query(Read.SEGMENTS, group, standalone=True):
            return [m.status.queries.segments(group)]
        case Query(read, group):
            return [_query(m, read, group)]
        case SetRegister():
            return _register_frames(m, intent)
        case SetLightCount(count):
            if Control.LIGHT_COUNT not in m.controls:
                raise ValueError(f"{m.sku} with this identity has no light count setting")
            capacity = m.light_capacity
            if isinstance(count, bool) or capacity is None or not 1 <= count <= capacity:
                raise ValueError(f"light count must be between 1 and {capacity}")
            return light_count.direct_calibration(count)
        case SetOwn():
            return own_setting(m, intent).write(m, intent.values)
    raise ValueError(f"unknown intent {intent!r}")


def _one_colour(m: Resolved, colour: Rgb | BulbColours) -> Rgb:
    match colour:
        case (int(), int(), int()):
            return colour
    raise ValueError(f"{m.sku} takes one colour for each segment")


def _segment_colour(m: Resolved, segments: Iterable[int], colour: Rgb | BulbColours) -> bytes:
    mask = segment_mask_lsb(segments, m.segments)
    match colour:
        case ((_, _, _), _, _) if m.settable_colour.write_bulbs:
            return m.settable_colour.write_bulbs(colour, mask)
    return m.settable_colour.write(_one_colour(m, colour), 0, (0, 0, 0), mask)


def combined_query(m: Resolved, read: Read) -> bool:
    if whole := m.own.queries.get(Read.BULK_STATUS):
        return m.own.queries.get(read) is whole
    if m.status.bulk_connect:
        return read is Read.BULK_STATUS or (read in m.status.bulk and read in m.status.bulk_connect)
    return bool(m.status.bulk) and (
        read in {Read.COLOUR_MODE, Read.BULK_STATUS} or (Read.GRADUAL in m.status.bulk and read in m.status.bulk)
    )


def _query(m: Resolved, read: Read, group: int) -> bytes:
    if read not in m.reads:
        raise ValueError(f"{m.sku} cannot read {read}")
    if read is Read.LAMP_PRESETS and m.device_presets and (query := m.device_presets.request(())):
        return query
    if own := m.own.queries.get(read):
        return own()
    if combined_query(m, read):
        if m.status.bulk_connect:
            return bulk_status.query(m.status.bulk_connect)
        return bulk_status.query(r.value for r in m.bulk_domains)
    if read in m.status.bulk:
        return bulk_status.query((read.value,))
    queries = m.status.queries
    if read is Read.POWER:
        return queries.power()
    if read is Read.APPEARANCE and m.appearance:
        return m.appearance.query()
    if read is Read.PARTS and (part_query := m.status.part_status.query):
        return part_query()
    if read is Read.COLOUR_MODE:
        return queries.colour_mode()
    if read is Read.SEGMENTS:
        return queries.segments(group)
    if read is Read.GRADUAL:
        return queries.gradual()
    if read is Read.POWER_ON_BEHAVIOUR:
        return queries.power_on_behaviour()
    if read in DISPLAY_SETTING_READS:
        balance = m.video.white_balance if m.video is not None and read is Read.WHITE_BALANCE else None
        return standard_queries.query(DISPLAY_SETTING, setting=balance.setting if balance else read.value)
    if read in DREAMVIEW_READS and m.dreamview is not None and m.dreamview.module_addressed:
        setting = read.value.removeprefix("dreamview_") if read is not Read.DREAMVIEW else "switch"
        return dreamview_module.query(setting, music_group=m.dreamview.music_group)
    if read is Read.DREAMVIEW_SAME_BRIGHTNESS:
        return standard_queries.query(DREAMVIEW_MODULE, setting=DREAMVIEW_SAME_BRIGHTNESS)
    return standard_queries.query(read.value, group)


def check_register(m: Resolved, intent: SetRegister) -> None:
    register, value = intent.register, intent.value
    if register not in m.registers:
        raise ValueError(f"{m.sku} with this identity has no {register.replace('_', ' ')} setting")
    if isinstance(value, bool) or value not in m.register_values(register):
        raise ValueError(f"{register} does not accept {value}")


def _register_frames(m: Resolved, intent: SetRegister) -> list[bytes]:
    check_register(m, intent)
    writer = m.register_writer(intent.register)
    if writer is None:
        raise ValueError(f"{m.sku} does not say how to set {intent.register.replace('_', ' ')}")
    built = writer(intent.value)
    return built if isinstance(built, list) else [built]


def own_setting(m: Resolved, intent: SetOwn) -> OwnSetting:
    if (setting := m.own.settings.get(intent.name)) is None:
        raise ValueError(f"{m.sku} with this identity has no {intent.name.replace('_', ' ')} setting")
    return setting


def recall(m: Resolved, intent: Intent) -> Recall | None:
    """What the request leaves for the last known value to fill, once its turn comes."""
    setting = m.own.settings.get(intent.name) if isinstance(intent, SetOwn) else None
    return setting.recall if setting else None


def lamp_part(m: Resolved, key: str) -> Part:
    found = next((part for part in m.parts if part.key == key), None)
    if found is None:
        raise ValueError(f"{m.sku} with this identity has no part {key}")
    return found


def lit(m: Resolved) -> dict[str | tuple[str, int], object]:
    """What the lamp reports while the whole of it shows light."""
    return {"power": True, **{("part", part.enable): True for part in m.parts}}


def kelvin_segments(m: Resolved, segments: tuple[int, ...]) -> tuple[int, ...]:
    return _grouped_segments(m, segments, m.commands.kelvin_groups)


def brightness_segments(m: Resolved, segments: tuple[int, ...]) -> tuple[int, ...]:
    return _grouped_segments(m, segments, m.commands.brightness_groups)


def _grouped_segments(m: Resolved, segments: tuple[int, ...], groups: tuple[tuple[int, ...], ...]) -> tuple[int, ...]:
    if not groups:
        return segments
    segment_mask_lsb(segments, m.segments)
    selected = set(segments)
    return tuple(segment for group in groups if selected.intersection(group) for segment in group)


def _part_power(m: Resolved, key: str, on: bool, mask: int | None) -> bytes:
    part = lamp_part(m, key)
    writer = m.commands.writers.part_mask
    if writer is None:
        return m.commands.writers.part_enable(part.enable, on)
    bits = part_mask_bits(m.parts)
    if mask is None or mask & ~bits or bool(mask & (1 << part.enable)) != on:
        raise ValueError("a combined part write needs a fresh complete mask")
    return writer(mask)


def _kelvin(m: Resolved, segments: tuple[int, ...], kelvin: int, companion: Rgb | None = None) -> bytes:
    value, preview = m.commands.kelvin(kelvin)
    if companion is not None:
        if not m.commands.kelvin.palette_aliases or m.commands.kelvin.kelvin_of(companion) != value:
            raise ValueError("invalid Kelvin companion")
        preview = companion
    mask = segment_mask_lsb(kelvin_segments(m, segments), m.segments)
    return m.settable_colour.write(m.commands.kelvin_direct_rgb, value, preview, mask)


def _dreamview(m: Resolved, intent: Intent) -> bytes:
    if m.dreamview is None or not m.dreamview.enabled:
        raise ValueError(f"{m.sku} with this identity has no DreamView")
    module = m.dreamview.module_addressed
    if m.dreamview.music_group and isinstance(intent, DreamviewSaturation | DreamviewSample | DreamviewSound):
        raise ValueError("music groups have no video settings")
    match intent:
        case DreamviewSwitch(enabled):
            return (
                dreamview_module.switch(enabled, music_group=m.dreamview.music_group)
                if module
                else dreamview.switch(enabled)
            )
        case DreamviewSaturation(percent):
            _percent(percent, "saturation")
            return (dreamview_module.saturation if module else dreamview.saturation)(percent)
        case DreamviewSample(area, content):
            values = dreamview.sample_values(area, content, movie_first=m.dreamview.movie_first)
            return (dreamview_module.sample if module else dreamview.sample)(values)
        case DreamviewSound(enabled, softness):
            _percent(softness, "softness")
            return (dreamview_module.sound if module else dreamview.sound)(enabled, softness)
        case DreamviewSameBrightness(enabled):
            if not m.dreamview.same_brightness:
                raise ValueError(f"{m.sku} with this identity has no single DreamView brightness")
            return dreamview.same_brightness(enabled)
        case DreamviewMemberBrightness(position, level):
            _percent(level, "brightness")
            if not 0 <= position <= m.dreamview.max_members:
                raise ValueError(f"position must be 0 for the lamp or 1 to {m.dreamview.max_members} for a member")
            return (dreamview_module.member_brightness if module else dreamview.member_brightness)(position, level)
        case DreamviewMemberConnection(member, connected):
            if not 0 <= member < m.dreamview.max_members:
                raise ValueError(f"member must be from 0 to {m.dreamview.max_members - 1}")
            return (dreamview_module.member_connection if module else dreamview.member_connection)(member, connected)
    raise ValueError(f"not a DreamView intent: {intent}")


def _percent(value: int, name: str) -> None:
    if not 0 <= value <= PERCENT_MAX:
        raise ValueError(f"{name} must be from 0 to {PERCENT_MAX}")
