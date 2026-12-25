"""Build light controls, device settings and status queries."""

from collections.abc import Callable, Iterable, Mapping
from functools import partial

from ...models.product import Operations, Part, Resolved
from ...models.vocab import (
    DEVICE_SWITCHES,
    DISPLAY_SETTING_READS,
    DREAMVIEW_READS,
    Control,
    LowBlueLightSpec,
    PartDialect,
    Read,
    Register,
    SelectSpec,
    WhiteBalanceScale,
    part_mask_bits,
)
from ...protocol.converters import PERCENT_MAX, Rgb
from ...protocol.frame import guard
from ...protocol.writers import (
    bulk_status,
    camera_controls,
    dreamview,
    dreamview_module,
    parts,
    projector,
    source_parts,
    standard_commands,
    standard_queries,
    video_settings,
)
from ...protocol.writers import (
    power_on as power_setting,
)
from .effects import _source_effect
from .requests import (
    DISPLAY_SETTING,
    DREAMVIEW_MODULE,
    DREAMVIEW_SAME_BRIGHTNESS,
    Brightness,
    BulbColours,
    CalibrateHdr,
    CalibrateWhiteBalance,
    Colour,
    ColourTemp,
    DisconnectSpeaker,
    DreamviewMemberBrightness,
    DreamviewMemberConnection,
    DreamviewSameBrightness,
    DreamviewSample,
    DreamviewSaturation,
    DreamviewSound,
    DreamviewSwitch,
    InitialiseProjector,
    Intent,
    PartPower,
    Power,
    Query,
    RefreshInstallation,
    RippleSpeed,
    SegmentBrightness,
    SegmentColour,
    SegmentColourTemp,
    SetLightCount,
    SetLogo,
    SetLowBlueLight,
    SetRegister,
    SourceEffect,
    SwapParts,
    WhiteSource,
)


def cancel_light_count(m: Resolved) -> bytes:
    """Build the guarded cancel frame that exits cuttable-strip calibration mode."""
    return guard(m.schema, [m.commands.writers.light_count_cancel()], m.transfers)[0]


def low_blue_light_frame(m: Resolved, enabled: bool, level: int) -> bytes:
    return guard(m.schema, [standard_commands.set_low_blue_light(enabled, level)], m.transfers)[0]


def _source_frames(m: Resolved, intent: Intent) -> list[bytes] | None:
    cmd = m.commands
    write = cmd.writers
    if m.status.part_dialect is PartDialect.SOURCE:
        match intent:
            case SourceEffect():
                return _source_effect(m, intent)
            case Colour(rgb):
                return [write.static_colour(rgb, 0, (0, 0, 0), 1)]
            case ColourTemp(kelvin):
                value, preview = cmd.kelvin(kelvin)
                return [write.static_colour(cmd.kelvin_direct_rgb, value, preview, 1)]
            case RippleSpeed(ripple):
                return [source_parts.ripple(ripple)]
            case WhiteSource(kelvin, level):
                value = level if level is not None else cmd.kelvin(kelvin or 0)[0]
                return [source_parts.white(value, brightness=level is not None)]
            case SegmentColour(groups):
                return [
                    frame
                    for positions, rgb in groups
                    for frame in source_parts.palette(cmd.mask(positions, m.segments), 0, _one_colour(m, rgb))
                ]
            case SegmentColourTemp(positions, kelvin):
                value, preview = cmd.kelvin(kelvin)
                return source_parts.palette(cmd.mask(positions, m.segments), value, preview)
            case SegmentBrightness(positions, percent):
                return source_parts.palette(cmd.mask(positions, m.segments), percent)
    return None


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
            return [write.static_colour(rgb, 0, (0, 0, 0), cmd.mask(every, m.segments))]
        case ColourTemp(kelvin):
            return [_kelvin(m, every, kelvin)]
        case SegmentColour(groups):
            return [_segment_colour(m, segments, colour) for segments, colour in groups]
        case SegmentBrightness(segments, percent):
            return [write.static_brightness(percent, cmd.mask(brightness_segments(m, segments), m.segments))]
        case SegmentColourTemp(segments, kelvin, companion):
            return [_kelvin(m, segments, kelvin, companion)]
        case PartPower(key, on, mask):
            return [_part_power(m, key, on, mask)]
        case InitialiseProjector():
            if m.projector_split is None:
                raise ValueError("projector appearance requires a known protocol")
            return projector.initialise(expanded=m.projector_split)
        case RefreshInstallation():
            if not m.refresh_installation:
                raise ValueError(f"{m.sku} with this identity does not support installation refresh")
            return [standard_commands.refresh_installation()]
        case CalibrateWhiteBalance():
            if not m.calibrate_white_balance:
                raise ValueError(f"{m.sku} with this identity does not support white balance calibration")
            return [video_settings.calibrate("calibrate_white_balance")]
        case CalibrateHdr():
            if not m.calibrate_hdr:
                raise ValueError(f"{m.sku} with this identity does not support HDR calibration")
            return [video_settings.calibrate("hdr_calibration")]
        case DisconnectSpeaker():
            if not m.disconnect_speaker:
                raise ValueError(f"{m.sku} with this identity cannot disconnect a speaker")
            projecting = Operations.disconnect_projector_speaker in m.actions
            return [(projector if projecting else standard_commands).disconnect_speaker()]
        case SwapParts():
            return [_swap_parts(m)]
        case Query(Read.COLOUR_MODE, standalone=True) if m.product.connection.power_refresh != "full":
            return [m.status.queries.colour_mode()]
        case Query(Read.SEGMENTS, group, standalone=True) if m.product.connection.power_refresh == "mode_and_pages":
            return [m.status.queries.segments(group)]
        case Query(standalone=True):
            raise ValueError("Standalone power recovery is not available")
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
            return m.commands.writers.light_count(count)
        case SetLogo(colour, brightness):
            if Control.LOGO not in m.controls:
                raise ValueError(f"{m.sku} with this identity has no logo setting")
            if (colour is None) != (brightness is None):
                raise ValueError("custom logo requires both colour and brightness")
            if brightness is not None and (type(brightness) is not int or not 1 <= brightness <= PERCENT_MAX):
                raise ValueError("logo brightness must be between 1 and 100")
            return [standard_commands.logo(colour, brightness)]
        case SetLowBlueLight(enabled, level):
            return [_low_blue_light(m, enabled, level)]
    raise ValueError(f"unknown intent {intent!r}")


def _one_colour(m: Resolved, colour: Rgb | BulbColours) -> Rgb:
    match colour:
        case (int(), int(), int()):
            return colour
    raise ValueError(f"{m.sku} takes one colour for each segment")


def _segment_colour(m: Resolved, segments: Iterable[int], colour: Rgb | BulbColours) -> bytes:
    mask = m.commands.mask(segments, m.segments)
    match colour:
        case ((_, _, _), _, _) if m.commands.bulb_colours:
            return standard_commands.static_gradient(colour, mask)
    return m.commands.writers.static_colour(_one_colour(m, colour), 0, (0, 0, 0), mask)


def _low_blue_light(m: Resolved, enabled: bool, level: int | None) -> bytes:
    if Control.LOW_BLUE_LIGHT not in m.controls:
        raise ValueError(f"{m.sku} with this identity has no low-blue-light setting")
    spec = m.control_spec(Control.LOW_BLUE_LIGHT)
    assert isinstance(spec, LowBlueLightSpec)
    if not isinstance(enabled, bool) or (
        level is not None and (type(level) is not int or not spec.minimum <= level <= spec.maximum)
    ):
        raise ValueError("invalid low-blue-light setting")
    return standard_commands.set_low_blue_light(enabled, spec.default_level if level is None else level)


def combined_query(m: Resolved, read: Read) -> bool:
    if m.status.bulk_connect or m.status.part_dialect is PartDialect.INDEXED_PALETTE:
        return read is Read.BULK_STATUS or (read in m.status.bulk and read in m.status.bulk_connect)
    return bool(m.status.bulk) and (
        read in {Read.COLOUR_MODE, Read.BULK_STATUS} or (Read.GRADUAL in m.status.bulk and read in m.status.bulk)
    )


def _query(m: Resolved, read: Read, group: int) -> bytes:
    if read not in m.reads:
        raise ValueError(f"{m.sku} cannot read {read}")
    if read is Read.LAMP_PRESETS and m.device_presets:
        return m.device_presets.inventory()
    if read is Read.HDMI_BOX_LIGHT:
        return parts.device_info()
    if Read.TOUCH_KEY in m.status.bulk_connect and read in {Read.TOUCH_KEY, Read.BULK_STATUS}:
        return bulk_status.touch_key_query()
    if combined_query(m, read):
        if m.status.bulk_connect:
            return bulk_status.query(m.status.bulk_connect)
        if m.status.part_dialect is PartDialect.INDEXED_PALETTE:
            return bulk_status.query("indexed_parts" if r is Read.PARTS else r.value for r in m.bulk_domains)
        return bulk_status.query(r.value for r in m.bulk_domains)
    if m.status.part_dialect is PartDialect.INDEXED_PALETTE:
        if read is Read.PARTS:
            return bulk_status.query(("indexed_parts",))
        if read is Read.SEGMENTS:
            return m.status.queries.segments(1)
    if read in m.status.bulk:
        return bulk_status.query((read.value,))
    queries = m.status.queries
    if read is Read.POWER:
        return queries.power()
    if read is Read.PROJECTOR_APPEARANCE:
        return projector.appearance_query()
    if read is Read.PARTS and m.status.part_dialect is PartDialect.SOURCE:
        return standard_queries.query("source_parts")
    if read is Read.PARTS and m.status.part_dialect is PartDialect.INDEXED:
        return standard_queries.query("indexed_parts")
    if read is Read.PARTS and m.status.part_dialect is PartDialect.DEVICE_INFO:
        return parts.device_info()
    if read is Read.COLOUR_MODE:
        return queries.colour_mode()
    if read is Read.SEGMENTS:
        return queries.segments(group)
    if read is Read.GRADUAL:
        return queries.gradual()
    if read is Read.POWER_ON_BEHAVIOUR:
        return queries.power_on_behaviour()
    if read in DISPLAY_SETTING_READS:
        if read is Read.BLANK_SCREEN and m.video and m.video.hdmi:
            return standard_queries.query(DISPLAY_SETTING, setting="hdmi_blank_screen")
        if (
            read is Read.WHITE_BALANCE
            and m.video is not None
            and m.video.white_balance is WhiteBalanceScale.DIRECT_POSITION
        ):
            return standard_queries.query(DISPLAY_SETTING, setting="white_balance_position")
        return standard_queries.query(DISPLAY_SETTING, setting=read.value)
    if read in DREAMVIEW_READS and m.dreamview is not None and m.dreamview.module_addressed:
        setting = read.value.removeprefix("dreamview_") if read is not Read.DREAMVIEW else "switch"
        return dreamview_module.query(setting, music_group=m.dreamview.music_group)
    if read is Read.DREAMVIEW_SAME_BRIGHTNESS:
        return standard_queries.query(DREAMVIEW_MODULE, setting=DREAMVIEW_SAME_BRIGHTNESS)
    return standard_queries.query(read.value, group)


def _register_frames(m: Resolved, intent: SetRegister) -> list[bytes]:
    register, value = intent.register, intent.value
    if register not in m.registers:
        raise ValueError(f"{m.sku} with this identity has no {register.replace('_', ' ')} setting")
    if isinstance(value, bool) or value not in m.register_values(register):
        raise ValueError(f"{register} does not accept {value}")
    if register is Register.GRADUAL:
        return [m.commands.writers.gradual(value)]
    if register is Register.LOCAL_SOUND_PLAYBACK:
        return [intent.playback()]
    if register is Register.POWER_ON_BEHAVIOUR and m.commands.boolean_power_on:
        return [power_setting.boolean_setting(value)]
    if register in DEVICE_SWITCHES:
        return [standard_commands.device_switch(number, value) for number in m.switch_numbers(register, bool(value))]
    result = [_REGISTER_WRITERS[register](value)]
    if register is Register.LOCAL_SOUND_ENABLED and value:
        result.append(projector.playback(first_sound(m)))
    return result


def first_sound(m: Resolved) -> int:
    sounds = m.control_spec(Control.LOCAL_SOUND)
    assert isinstance(sounds, SelectSpec)
    return sounds.options[0][1]


_REGISTER_WRITERS: Mapping[Register, Callable[[int], bytes]] = {
    Register.PROJECTOR_PAIRING: partial(projector.setting, 2),
    Register.PAIRING_PROMPT: partial(projector.setting, 3),
    Register.QUIET_START: partial(projector.setting, 4),
    Register.LOCAL_SOUND_ENABLED: partial(projector.setting, 6),
    Register.DREAMVIEW_LASER: partial(projector.setting, 7),
    Register.LOCAL_VOLUME: projector.volume,
    Register.LOCAL_SOUND: projector.playback,
    Register.CONFIGURED_STRINGS: standard_commands.configured_strings,
    Register.CURRENT_LIMIT: standard_commands.current_limit,
    Register.CURTAIN_DIRECTION: standard_commands.curtain_direction,
    Register.POWER_ON_BEHAVIOUR: power_setting.setting,
    Register.BRIGHTNESS_MODE: standard_commands.brightness_mode,
    Register.STRIP_DIRECTION: lambda value: camera_controls.control(Register.STRIP_DIRECTION.value, value),
    Register.CAMERA_POSITION: lambda value: camera_controls.control(Register.CAMERA_POSITION.value, value),
}


def lamp_part(m: Resolved, key: str) -> Part:
    found = next((part for part in m.parts if part.key == key), None)
    if found is None:
        raise ValueError(f"{m.sku} with this identity has no part {key}")
    return found


def kelvin_segments(m: Resolved, segments: tuple[int, ...]) -> tuple[int, ...]:
    return _grouped_segments(m, segments, m.commands.kelvin_groups)


def brightness_segments(m: Resolved, segments: tuple[int, ...]) -> tuple[int, ...]:
    return _grouped_segments(m, segments, m.commands.brightness_groups)


def _grouped_segments(m: Resolved, segments: tuple[int, ...], groups: tuple[tuple[int, ...], ...]) -> tuple[int, ...]:
    if not groups:
        return segments
    m.commands.mask(segments, m.segments)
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


def _swap_parts(m: Resolved) -> bytes:
    if (writer := m.commands.writers.swap_parts) is None:
        raise ValueError(f"{m.sku} cannot swap parts")
    return writer()


def _kelvin(m: Resolved, segments: tuple[int, ...], kelvin: int, companion: Rgb | None = None) -> bytes:
    value, preview = m.commands.kelvin(kelvin)
    if companion is not None:
        if not m.commands.kelvin.palette_aliases or m.commands.kelvin.kelvin_of(companion) != value:
            raise ValueError("invalid Kelvin companion")
        preview = companion
    mask = m.commands.mask(kelvin_segments(m, segments), m.segments)
    return m.commands.writers.static_colour(m.commands.kelvin_direct_rgb, value, preview, mask)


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
