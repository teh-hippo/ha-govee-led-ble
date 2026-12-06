"""H60A6: a ceiling panel and ring, with native layer and point-group uploads."""

from dataclasses import replace

from ...protocol.converters import KelvinTable
from ...protocol.transport import Transfer
from ...protocol.writers import native_bodies, whole_colour
from ..vocab import (
    ACK,
    STANDARD_CONFIRM,
    VERSION_READS,
    WIFI_VERSION_READS,
    Cap,
    Case,
    Clock,
    ConnectRead,
    EffectKind,
    EffectRoute,
    Model,
    NativeFamily,
    Part,
    PolledRead,
    Read,
    Rule,
    Scenes,
    StandardCommands,
    StandardStatus,
    Start,
    When,
    Writers,
)

_PROTOCOL_IDS = frozenset({(1, 1), (1, 2), (1, 3)})
_SEGMENTS = 13
_LIGHTS = 133
_RING = tuple(range(1, _SEGMENTS))
_PARTS = (
    Part("panel", (_SEGMENTS,), 0, frozenset({Cap.RGB, Cap.COLOUR_TEMP, Cap.BRIGHTNESS})),
    Part("ring", _RING, 1, frozenset({Cap.RGB, Cap.COLOUR_TEMP})),
)
_KELVIN = KelvinTable(2700, 6500)
_CAPS = frozenset({Cap.POWER, Cap.BRIGHTNESS, Cap.SCENE})
_COMMANDS = StandardCommands(segments=_SEGMENTS, kelvin=_KELVIN)
_STATUS = StandardStatus(
    segment_group_size=4,
    connect=(*VERSION_READS, *WIFI_VERSION_READS, ConnectRead(Read.POWER), ConnectRead(Read.COLOUR_MODE)),
    polled=(PolledRead(Read.POWER, Clock.EVERY_POLL), PolledRead(Read.COLOUR_MODE, Clock.STATE)),
    bulk=frozenset({Read.POWER_ON_BEHAVIOUR, Read.PARTS}),
)
_SCENES = Scenes("h60a6", frozenset({0}))
_EFFECTS = {
    EffectKind.NATIVE_DIY: EffectRoute(Transfer.A3, Start.DIY, 254),
    EffectKind.NATIVE_PAINT: EffectRoute(Transfer.A4, Start.DIY, 254),
}
_NATIVE_FAMILIES = {
    797: NativeFamily(EffectKind.NATIVE_DIY, Transfer.A3, native_bodies.SUBTYPE),
    798: NativeFamily(EffectKind.NATIVE_PAINT, Transfer.A4, native_bodies.SUBTYPE),
}
_CONFIRM = {**STANDARD_CONFIRM, Cap.BRIGHTNESS: ACK}  # no standalone brightness read; bulk replies also carry it

_CAPS_SEGMENTS = _CAPS | {Cap.RGB, Cap.COLOUR_TEMP, Cap.SEGMENT_RGB, Cap.SEGMENT_COLOUR_TEMP}
# Listed IDs: the reference asks for the sections in the same combined read as the settings.
_STATUS_COMBINED = replace(_STATUS, bulk=_STATUS.bulk | {Read.SEGMENTS})
# The owner-qualified identity without an ID answers standalone section pages, as captured.
_STATUS_PAGES = replace(
    _STATUS,
    connect=(*_STATUS.connect, ConnectRead(Read.SEGMENTS)),
    polled=(*_STATUS.polled, PolledRead(Read.SEGMENTS, Clock.SEGMENTS)),
)
_PARTS_RGB = tuple(replace(p, caps=p.caps - {Cap.COLOUR_TEMP}) for p in _PARTS)
_COMMANDS_WHOLE = replace(_COMMANDS, segments=1, writers=Writers(static_colour=whole_colour.static_colour))
_PARTS_WHOLE = (Part("panel", (), 0, frozenset({Cap.BRIGHTNESS})), Part("ring", (), 1))
_PARTS_SWITCHED = (Part("panel", (), 0), Part("ring", (), 1))  # on/off only where colour is not qualified
# 1/2 and 1/3 also take relative section brightness (the reference's section brightness check for this product type).
_SECTIONS = {
    "caps": _CAPS_SEGMENTS | {Cap.SEGMENT_BRIGHTNESS},
    "commands": _COMMANDS,
    "status": _STATUS_COMBINED,
    "parts": _PARTS,
}
_SECTIONS_RGB = {
    **_SECTIONS,
    "caps": _CAPS_SEGMENTS - {Cap.SEGMENT_COLOUR_TEMP} | {Cap.SEGMENT_BRIGHTNESS},
    "parts": _PARTS_RGB,
}
_WHOLE = {
    "caps": _CAPS | {Cap.RGB, Cap.COLOUR_TEMP},
    "commands": _COMMANDS_WHOLE,
    "status": _STATUS,
    "parts": _PARTS_WHOLE,
}
_OWNER_QUALIFIED = {"caps": _CAPS_SEGMENTS, "commands": _COMMANDS, "status": _STATUS_PAGES, "parts": _PARTS}
_NO_COLOUR = {"caps": _CAPS, "commands": _COMMANDS, "status": _STATUS, "parts": _PARTS_SWITCHED}

MODEL = Model(
    sku="H60A6",
    protocol_ids=_PROTOCOL_IDS,
    caps=_CAPS,
    commands=_COMMANDS,
    status=_STATUS,
    confirm=_CONFIRM,
    scenes=_SCENES,
    effects=_EFFECTS,
    lights=_LIGHTS,
    native_families=_NATIVE_FAMILIES,
    power_on_behaviour=True,  # the reference offers it to the product type, whatever the identity
    rules=(
        Rule(
            "Colour by protocol ID, the reference's colour checks for this product type: 1/1 takes whole-device "
            "colour, 1/2 thirteen RGB sections and 1/3 adds masked Kelvin; its section brightness check grants "
            "relative section brightness on 1/2 and 1/3 only. "
            "Deviation: without a protocol ID only firmware 1.00.41 on hardware 1.04.03 gets sections, matching "
            "the byte baseline and its owner-qualified identity, which answers standalone section pages; other "
            "identities without an ID keep the panel and ring switches but no colour",
            cases=(
                Case((When(protocol_ids=frozenset({(1, 3)})),), _SECTIONS),
                Case((When(protocol_ids=frozenset({(1, 2)})),), _SECTIONS_RGB),
                Case((When(protocol_ids=frozenset({(1, 1)})),), _WHOLE),
                Case(
                    (When(firmware_one_of=frozenset({"1.00.41"}), hardware_one_of=frozenset({"1.04.03"})),),
                    _OWNER_QUALIFIED,
                ),
            ),
            otherwise=_NO_COLOUR,
        ),
    ),
)
