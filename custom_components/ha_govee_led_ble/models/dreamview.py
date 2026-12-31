"""DreamView: how a lamp leads a group of other lamps."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from functools import partial

from ..protocol.writers import dreamview, dreamview_module, standard_queries
from .status import OnReading, Read, ReadName
from .vocab import Evidence

_MODULE_READINGS = {
    "switch": Read.DREAMVIEW,
    "brightness": Read.DREAMVIEW_BRIGHTNESS,
    "same_brightness": Read.DREAMVIEW_SAME_BRIGHTNESS,
    "members": Read.DREAMVIEW_MEMBERS,
    "saturation": Read.DREAMVIEW_SATURATION,
    "sample": Read.DREAMVIEW_SAMPLE,
    "sound": Read.DREAMVIEW_SOUND,
}
_MODULE_SETTINGS = {read: setting for setting, read in _MODULE_READINGS.items()}


def _query(read: ReadName) -> bytes:
    if read == Read.DREAMVIEW_SAME_BRIGHTNESS:
        return standard_queries.query("dreamview_module", setting="same_brightness")
    return standard_queries.query(read)


def _module_query(read: ReadName, *, music_group: bool) -> bytes:
    return dreamview_module.query(_MODULE_SETTINGS[Read(read)], music_group=music_group)


@dataclass(frozen=True, slots=True, kw_only=True)
class GroupCommands:
    """The group commands a lamp takes, and how it answers. A setting it does not have is None."""

    query: Callable[[ReadName], bytes]
    switch: Callable[[bool], bytes]
    member_brightness: Callable[[int, int], bytes]
    member_connection: Callable[[int, bool], bytes]
    same_brightness: Callable[[bool], bytes]
    saturation: Callable[[int], bytes] | None
    sample: Callable[[str, str], bytes] | None
    sound: Callable[[bool, int], bytes] | None
    readings: Mapping[str, Read]  # the settings it reports by number, and the reading each fills
    ack_names_setting: bool


SEPARATE_GROUP = GroupCommands(
    query=_query,
    switch=dreamview.switch,
    member_brightness=dreamview.member_brightness,
    member_connection=dreamview.member_connection,
    same_brightness=dreamview.same_brightness,
    saturation=dreamview.saturation,
    sample=dreamview.sample,
    sound=dreamview.sound,
    readings={"same_brightness": Read.DREAMVIEW_SAME_BRIGHTNESS},
    ack_names_setting=False,
)
VIDEO_GROUP = GroupCommands(
    query=partial(_module_query, music_group=False),
    switch=partial(dreamview_module.switch, music_group=False),
    member_brightness=dreamview_module.member_brightness,
    member_connection=dreamview_module.member_connection,
    same_brightness=dreamview.same_brightness,
    saturation=dreamview_module.saturation,
    sample=partial(dreamview_module.sample, movie_first=False),
    sound=dreamview_module.sound,
    readings=_MODULE_READINGS,
    ack_names_setting=True,
)
MOVIE_FIRST_GROUP = replace(VIDEO_GROUP, sample=partial(dreamview_module.sample, movie_first=True))
MUSIC_GROUP = replace(
    VIDEO_GROUP,
    query=partial(_module_query, music_group=True),
    switch=partial(dreamview_module.switch, music_group=True),
    saturation=None,
    sample=None,
    sound=None,
)


@dataclass(frozen=True, slots=True)
class DreamView:
    commands: GroupCommands
    max_members: int
    # The lowest and highest each may be set to; None: the lamp has no such setting.
    member_brightness_bounds: tuple[int, int]
    saturation_bounds: tuple[int, int] | None
    softness_bounds: tuple[int, int] | None
    is_on: OnReading  # its answer about the group switch, and about sound
    announced_is_on: OnReading  # the switch as it reports it unasked
    same_brightness_is_on: OnReading | None  # one brightness for the whole group; None: no such setting
    confirm: Evidence  # any of its settings'

    @property
    def reads(self) -> tuple[Read, ...]:
        """In the reference's order: settings, then the members' connections and brightness."""
        offered = {
            Read.DREAMVIEW_SATURATION: self.commands.saturation is not None,
            Read.DREAMVIEW_SAMPLE: self.commands.sample is not None,
            Read.DREAMVIEW_SAME_BRIGHTNESS: self.same_brightness_is_on is not None,
            Read.DREAMVIEW_SOUND: self.commands.sound is not None,
            Read.DREAMVIEW: True,
            Read.DREAMVIEW_MEMBERS: True,
            Read.DREAMVIEW_BRIGHTNESS: True,
        }
        return tuple(read for read, has in offered.items() if has)
