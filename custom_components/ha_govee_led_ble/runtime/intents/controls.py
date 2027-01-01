"""Build light controls, device settings and status queries."""

from collections.abc import Iterable, Sequence

from ...models.own_protocol import OwnSetting, Recall
from ...models.painting import SectionPaint, Sent, colour_number, message_order, one_colour
from ...models.product import Part, Resolved, Sections
from ...models.put_back import Look
from ...models.vocab import (
    DISPLAY_SETTING_READS,
    NO_COLOUR,
    Control,
    Read,
    ReadName,
    part_mask_bits,
)
from ...protocol.converters import Rgb, segment_mask_lsb
from ...protocol.frame import guard
from ...protocol.writers import (
    bulk_status,
    standard_commands,
    standard_queries,
)
from .requests import (
    DISPLAY_SETTING,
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
    PutBack,
    Query,
    RemotePairing,
    RunAction,
    SegmentBrightness,
    SegmentColour,
    SegmentColourTemp,
    SetLightCount,
    SetOwn,
    SetRegister,
)


def cancel_light_count(m: Resolved) -> bytes | None:
    """Build the guarded frame that exits the lamp's light-count calibration, where it has one."""
    if (installation := m.installation) is None or installation.cancel is None:
        return None
    return guard(m.schema, [installation.cancel()], m.transfers)[0]


def _device_frames(m: Resolved, intent: Intent) -> list[bytes]:
    cmd = m.commands
    every = tuple(range(1, m.segments + 1))
    write = cmd.writers
    match intent:
        case PutBack():
            return list(look(m, intent).frames)
        case Power(on):
            return [write.power(on)]
        case Brightness(percent):
            return [write.brightness(cmd.brightness(percent))]
        case Colour(rgb):
            if rgb == NO_COLOUR and m.colour_pieces > 1:
                raise ValueError("no colour is taken only by chosen sections on a lamp with more than one colour piece")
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
        case SegmentColourTemp(segments, kelvin):
            return [_kelvin(m, segments, kelvin)]
        case PartPower(key, on, mask):
            return [_part_power(m, key, on, mask)]
        case RemotePairing(pair):
            if m.remote is None:
                raise ValueError(f"{m.sku} has no remote to pair")
            return [m.remote.write(pair)]
        case RunAction(name, options):
            if (action := m.action(name)) is None:
                raise ValueError(f"{m.sku} with this identity cannot {name.replace('_', ' ')}")
            return action.frames(options)
        case Query(Read.COLOUR_MODE, standalone=True):
            return [_query_one(m, Read.COLOUR_MODE)]
        case Query(Read.SEGMENTS, group, standalone=True):
            return [_query_segments(m, group)]
        case Query(read, group):
            return [_query(m, read, group)]
        case SetRegister():
            return _register_frames(m, intent)
        case SetLightCount(count):
            installation = m.installation
            if Control.LIGHT_COUNT not in m.controls or installation is None or installation.calibrate is None:
                raise ValueError(f"{m.sku} with this identity has no light count setting")
            counts = installation.counts
            if isinstance(count, bool) or count not in counts:
                raise ValueError(f"light count must be one of {_counts_text(counts)}")
            return installation.calibrate(count)
        case SetOwn():
            return own_setting(m, intent).write(m, intent.values)
    raise ValueError(f"unknown intent {intent!r}")


def _counts_text(counts: Sequence[int]) -> str:
    if not isinstance(counts, range):
        return ", ".join(map(str, counts))
    steps = f" in steps of {counts.step}" if counts.step != 1 else ""
    return f"{counts[0]} to {counts[-1]}{steps}"


def as_sent(m: Resolved, intent: SegmentColour) -> SegmentColour:
    """Each colour once, as and in the order it is sent. A section, or one part of a bulb, picked black takes the
    lamp's unlit colour, and a section named twice takes the later colour."""
    assert m.sections is not None  # the capability needs them
    colours: dict[int, Rgb | BulbColours] = {}
    for segments, colour in intent.groups:
        segment_mask_lsb(segments, m.segments)  # refuses a group that names no section, or one the lamp lacks
        colours.update(dict.fromkeys(segments, _sent(m.sections, colour)))
    groups: dict[Rgb | BulbColours, list[int]] = {}
    for number in sorted(colours):
        groups.setdefault(colours[number], []).append(number)
    return SegmentColour(tuple((tuple(groups[colour]), colour) for colour in message_order(groups, _message_number)))


def _message_number(colour: Rgb | BulbColours) -> int:
    match colour:
        case (int() as red, int() as green, int() as blue):
            return colour_number((red, green, blue))
    return 0  # parts of a bulb are not one colour, so stay in section order


def _sent(sections: Sections, colour: Rgb | BulbColours) -> Rgb | BulbColours:
    if isinstance(colour[0], tuple):
        return tuple(sections.sent(part) for part in colour)
    return sections.sent(colour)


def _evened(colour: SectionPaint) -> SectionPaint:
    """A bulb whose parts are all one colour is that colour."""
    first = colour[0]
    return first if isinstance(first, tuple) and len(set(colour)) == 1 else colour


def look(m: Resolved, intent: PutBack) -> Sent:
    """The messages that put a snapshot back, as the lamp states them, and what they leave."""
    if m.put_back is None:
        raise ValueError(f"{m.sku} with this identity has no static colour to leave an effect with")
    asked = None if intent.brightness is None else m.commands.brightness(intent.brightness)
    return m.put_back.look(m, Look(intent.snapshot.appearance, asked))


def every_section(m: Resolved, intent: SegmentColour) -> Sent | None:
    """What a paint of every section in two or more colours sends, where the lamp sends them together."""
    if m.sections is None:
        return None
    colours = {number: colour for segments, colour in as_sent(m, intent).groups for number in segments}
    every = range(1, m.segments + 1)
    if colours.keys() != set(every) or len(set(map(_evened, colours.values()))) == 1:
        return None
    return m.sections.every_section(m, tuple(colours[n] for n in every))


def _segment_colour(m: Resolved, segments: Iterable[int], colour: Rgb | BulbColours) -> bytes:
    mask = segment_mask_lsb(segments, m.segments)
    if isinstance(colour[0], tuple) and m.settable_colour.write_bulbs:
        return m.settable_colour.write_bulbs(colour, mask)
    return m.settable_colour.write(one_colour(m, colour), 0, (0, 0, 0), mask)


def combined_query(m: Resolved, read: ReadName) -> bool:
    if whole := m.own.queries.get(Read.BULK_STATUS):
        return m.own.queries.get(read) is whole
    if m.status.bulk_connect:
        return read == Read.BULK_STATUS or (read in m.status.bulk and read in m.status.bulk_connect)
    return bool(m.status.bulk) and (
        read in {Read.COLOUR_MODE, Read.BULK_STATUS} or (Read.GRADUAL in m.status.bulk and read in m.status.bulk)
    )


def _query_segments(m: Resolved, group: int) -> bytes:
    if (stated := m.status.queries.segments) is None:
        raise ValueError(f"{m.sku} reads segments without saying how")
    return stated(group)


def _query_one(m: Resolved, read: ReadName) -> bytes:
    """A read with more than one form, as the lamp's reports and settings name it."""
    queries = m.status.queries
    if read == Read.COLOUR_MODE:
        stated = queries.colour_mode
    else:
        stated = queries.gradual if read == Read.GRADUAL else queries.power_on_behaviour
    if stated is None:
        raise ValueError(f"{m.sku} reads {read} without saying how")
    return stated()


def _query(m: Resolved, read: ReadName, group: int) -> bytes:
    if read not in m.reads:
        raise ValueError(f"{m.sku} cannot read {read}")
    if read == Read.REMOTE_PAIRING and m.remote:
        return m.remote.query()
    if read == Read.LAMP_PRESETS and m.device_presets and (query := m.device_presets.request(())):
        return query
    if own := m.own.queries.get(read):
        return own()
    if combined_query(m, read):
        if m.status.bulk_connect:
            return bulk_status.query(m.status.bulk_connect)
        return bulk_status.query(m.bulk_domains)
    if read in m.status.bulk:
        return bulk_status.query((read,))
    if read == Read.POWER:
        return standard_queries.power()
    if read == Read.APPEARANCE and m.appearance:
        return m.appearance.query()
    if read == Read.PARTS and callable(part_query := m.status.part_status.query):
        return part_query()
    if read == Read.SEGMENTS:
        return _query_segments(m, group)
    if read in (Read.COLOUR_MODE, Read.GRADUAL, Read.POWER_ON_BEHAVIOUR):
        return _query_one(m, read)
    if read in DISPLAY_SETTING_READS:
        balance = m.video.white_balance if m.video is not None and read == Read.WHITE_BALANCE else None
        return standard_queries.query(DISPLAY_SETTING, setting=balance.setting if balance else read)
    if m.dreamview and read in m.dreamview.reads:
        return m.dreamview.commands.query(read)
    return standard_queries.query(read, group)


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
        assert m.commands.writers.part_enable is not None
        return m.commands.writers.part_enable(part.enable, on)
    bits = part_mask_bits(m.parts)
    if mask is None or mask & ~bits or bool(mask & (1 << part.enable)) != on:
        raise ValueError("a combined part write needs a fresh complete mask")
    return writer(mask)


def _kelvin(m: Resolved, segments: tuple[int, ...], kelvin: int) -> bytes:
    value, preview = m.commands.kelvin(kelvin)
    mask = segment_mask_lsb(kelvin_segments(m, segments), m.segments)
    return m.settable_colour.write(m.commands.kelvin_direct_rgb, value, preview, mask)


def _dreamview(m: Resolved, intent: Intent) -> bytes:
    if (group := m.dreamview) is None:
        raise ValueError(f"{m.sku} with this identity has no DreamView")
    commands = group.commands
    match intent:
        case DreamviewSwitch(enabled):
            return commands.switch(enabled)
        case DreamviewSaturation(percent) if commands.saturation and group.saturation_bounds:
            _within(percent, group.saturation_bounds, "saturation")
            return commands.saturation(percent)
        case DreamviewSample(area, content) if commands.sample:
            return commands.sample(area, content)
        case DreamviewSound(enabled, softness) if commands.sound and group.softness_bounds:
            _within(softness, group.softness_bounds, "softness")
            return commands.sound(enabled, softness)
        case DreamviewSaturation() | DreamviewSample() | DreamviewSound():
            raise ValueError(f"{m.sku} has no DreamView video settings")
        case DreamviewSameBrightness(enabled):
            if group.same_brightness_is_on is None:
                raise ValueError(f"{m.sku} with this identity has no single DreamView brightness")
            return commands.same_brightness(enabled)
        case DreamviewMemberBrightness(position, level):
            _within(level, group.member_brightness_bounds, "brightness")
            if not 0 <= position <= group.max_members:
                raise ValueError(f"position must be 0 for the lamp or 1 to {group.max_members} for a member")
            return commands.member_brightness(position, level)
        case DreamviewMemberConnection(member, connected):
            if not 0 <= member < group.max_members:
                raise ValueError(f"member must be from 0 to {group.max_members - 1}")
            return commands.member_connection(member, connected)
    raise ValueError(f"not a DreamView intent: {intent}")


def _within(value: int, bounds: tuple[int, int], name: str) -> None:
    low, high = bounds
    if not low <= value <= high:
        raise ValueError(f"{name} must be from {low} to {high}")
