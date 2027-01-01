"""A fake lamp at the BLE boundary: acknowledges writes and answers queries from its own state.

What the lamp is (its model, versions, advertisement and segment page layout) is given as facts about the lamp, never
taken from the integration's rules: a query in a layout the lamp does not speak goes unanswered, as on hardware.
"""

import asyncio
from collections.abc import Callable
from contextlib import asynccontextmanager
from contextvars import Context
from dataclasses import dataclass, field
from typing import Any, Literal

from bleak.assigned_numbers import CharacteristicPropertyName
from bleak.backends.characteristic import BleakGATTCharacteristic
from bleak.backends.service import BleakGATTService, BleakGATTServiceCollection
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pytest_homeassistant.components.bluetooth import MockBleakClient

from custom_components.ha_govee_led_ble.models.geometry import SectionLayout
from custom_components.ha_govee_led_ble.models.product import Resolved
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.static_colour import Flagged, FlaggedOrLowest
from custom_components.ha_govee_led_ble.models.status import EVERY_SECTION, Read
from custom_components.ha_govee_led_ble.models.vocab import Control, OwnPaletteFamily, SwitchSpec
from custom_components.ha_govee_led_ble.protocol.advertisement import ProtocolId
from custom_components.ha_govee_led_ble.protocol.converters import KelvinRange
from custom_components.ha_govee_led_ble.protocol.encryption import (
    SCHEMA,
    Encryption,
    EncryptionVersion,
    parse_marker,
)
from custom_components.ha_govee_led_ble.protocol.encryption_v1 import HANDSHAKE_KEY as V1_HANDSHAKE_KEY
from custom_components.ha_govee_led_ble.protocol.encryption_v1 import HandshakeStep, v1_transform
from custom_components.ha_govee_led_ble.protocol.encryption_v2 import HANDSHAKE_KEY
from custom_components.ha_govee_led_ble.protocol.frame import child, parse, schema_root, serialize_frame
from custom_components.ha_govee_led_ble.protocol.transport import (
    BULK_PREFIX,
    BYTE_INDEX_UPLOAD_PREFIX,
    COMMAND_PREFIX,
    COUNTED_UPLOAD_COMMAND,
    COUNTED_UPLOAD_PREFIX,
    ENCRYPTION_UUID,
    FINAL_BYTE_INDEX,
    QUERY_PREFIX,
    REPORT_PREFIX,
    WORD_INDEX_UPLOAD_PREFIX,
    BulkAssembly,
)
from custom_components.ha_govee_led_ble.protocol.writers.effect_bodies import Subtype
from custom_components.ha_govee_led_ble.protocol.writers.standard_commands import Cmd
from custom_components.ha_govee_led_ble.protocol.writers.standard_queries import Query, colour_segments
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests import ADDRESS
from tests.frames import frame
from tests.identified import identified
from tests.models.powered_by_parts import POWERED_BY_PARTS
lazy from tests.lamps import SYNTHETIC_MODELS

LIGHT_SERVICE_UUID = "00010203-0405-0607-0809-0a0b0c0d1910"
READ_UUID = "00010203-0405-0607-0809-0a0b0c0d2b10"
WRITE_UUID = "00010203-0405-0607-0809-0a0b0c0d2b11"
OTA_SERVICE_UUID = "00010203-0405-0607-0809-0a0b0c0d1912"
V1_SESSION_KEY = bytes(range(0x10, 0x20))
HandshakeAction = Literal[
    "accepted",
    "corrupt",
    "unanswered",
    "drop",
    "drop_fragment",
    "reply_then_drop",
    "stray_then_accepted",
    "repeat_confirm",
]


def _open_v2(key: bytes, nonce: bytes, sealed: bytes, header: bytes, tag_length: int) -> bytes:
    decryptor = Cipher(
        algorithms.AES(key), modes.GCM(nonce, sealed[-tag_length:], min_tag_length=tag_length)
    ).decryptor()
    decryptor.authenticate_additional_data(header)
    return decryptor.update(sealed[:-tag_length]) + decryptor.finalize()


WHITE = (255, 255, 255)
Domain = Query.Domain
_WHITES = KelvinRange(1000, 10000, palette_aliases=False)
HARDWARE_PREFIX = b"\x03"  # standard_status.ksy hardware_version_body
WHOLE_METRES = 5  # cut_length.ksy action whole_metres
_MODE_SUBS = {
    Cmd.MultiSub.scene,
    Cmd.MultiSub.music,
    Cmd.MultiSub.rhythm_flag_music,
    Cmd.MultiSub.diy,
    Cmd.MultiSub.video,
    Cmd.MultiSub.music_0c,
}
_MODE_ECHO = slice(2, 5)  # a mode command's sub-command and code, which the mode reply carries back
_VIDEO_ECHO = slice(2, 9)  # sub-command, source and settings
_INLINE_VIDEO_ECHO = slice(2, 13)
_DISPLAY_SETTING = Domain.display_setting
_RELATIVE_BRIGHTNESS = Domain.relative_brightness
WHITE_BALANCE, WHITE_BALANCE_POSITION, BLANK_SCREEN, BLACK_BORDER = 0x00, 0x06, 0x0A, 0x0B
HDR_CONTRAST = 0x11
WHOLE_RELATIVE_BRIGHTNESS = 0x02
AUTO_GAINS = bytes(3)  # video_settings.ksy white_balance: not manual
# Each switch number's byte and bit in the packed device flags.
_VALUE_REGISTERS = (
    Domain.strip_direction,
    Domain.installation_direction,
    Domain.camera_position,
    Domain.gradual,
    Domain.gradual_14,
    Domain.curtain_direction,
)
HEALTHY = 1  # camera_controls.ksy camera_status
SAME_BRIGHTNESS = 0x04  # dreamview.ksy module_setting
MUSIC_GROUP_READS = tuple(frame(QUERY_PREFIX, 0x60, setting) for setting in (SAME_BRIGHTNESS, 1, 5, 3))
_MODULE_QUERY_DOMAINS = {
    1: Domain.dreamview,
    3: Domain.dreamview_brightness,
    5: Domain.dreamview_members,
    9: Domain.dreamview_saturation,
    10: Domain.dreamview_sample,
    11: Domain.dreamview_sound,
}
LIGHT_STATUS = (0x30, 0x01)  # lamp_reports.ksy: the detail report, then its light status kind
_DREAMVIEW_BODY = {  # the bytes each setting's command and reply share
    Domain.dreamview: 1,
    Domain.dreamview_saturation: 1,
    Domain.dreamview_sample: 2,
    Domain.dreamview_sound: 2,
    Domain.dreamview_module: 2,
}


_CHOSEN: dict[int, bytes] = {}  # stands for the ID that selects the lamp's rules


@dataclass(frozen=True)
class Speaks:
    """What a lamp is, as hardware shows it."""

    model: Resolved
    name: str
    firmware: bytes
    hardware: bytes  # as the reply carries it after HARDWARE_PREFIX
    pages: Literal["segments", "colour_segments"]  # the segment query it answers
    group_size: int  # records per page
    advertised: dict[int, bytes] = field(default_factory=lambda: _CHOSEN)  # manufacturer data, keyed as HA keys it
    part_count: int | None = None
    native: bool = False  # native A3/58 acknowledgements carry a prefix before the status
    kelvin_static: bool = False  # static colour-mode replies use static_0b (0x0b), carrying only the Kelvin
    whole_colour: bool = False  # static colour-mode replies use whole_static (0x0d)
    wifi: tuple[bytes, bytes] | None = None  # the Wi-Fi chip's firmware and hardware, on a lamp that has one
    lights: int | None = None  # the lights it counts installed, on a lamp that reports them
    section_count: int | None = None
    marker: bytes | None = None  # characteristic 2b12 payload when the lamp exposes it
    music_reply_selector: int | None = None
    # Its whole power is the parts': it switches every part, and one part switched on in the dark lights it alone.
    powered_by_parts: bool = False

    def __post_init__(self) -> None:
        if self.advertised is _CHOSEN:
            unit = self.model.unit
            object.__setattr__(self, "advertised", advertisement(None if unit.name_chosen else unit.protocol))

    def identity_replies(self) -> dict[int, bytes]:
        values = {int(Domain.firmware): self.firmware, int(Domain.hardware): HARDWARE_PREFIX + self.hardware}
        if self.wifi is not None:
            values.update({Domain.wifi_firmware: self.wifi[0], Domain.wifi_hardware: self.wifi[1]})
        if self.lights is not None:
            values[Domain.physical_ic_count] = self.count_reply(self.lights)
        return values

    def count_reply(self, lights: int) -> bytes:
        """A lamp whose count reply gives its sections reports them all on its first output."""
        if self.model.product.connection.sections_to_read == EVERY_SECTION:
            return lights.to_bytes(2)
        sections = self.model.geometry.sections
        records = sections.count(lights) if isinstance(sections, SectionLayout) else self.model.segments
        return lights.to_bytes(2) + bytes((records, 0, 0, 0))

    @property
    def flagged_colour(self) -> bool:
        read = self.model.static_colour.read if self.model.static_colour is not None else None
        return isinstance(read, Flagged | FlaggedOrLowest)


def advertisement(protocol: str | None) -> dict[int, bytes]:
    """Manufacturer data carrying `protocol` as a `type/code` ID, or none for a name-chosen controller."""
    if protocol is None:
        return {}
    kind, code = map(int, protocol.split("/"))
    return {0x8803: b"\xec" + kind.to_bytes(2, "big") + bytes([code])}


def lamp_for(sku: str) -> Speaks:
    model = MODELS.get(sku) or SYNTHETIC_MODELS[sku]
    video = any(variant.video is not None for variant in model.variants)
    listed = [ProtocolId(*map(int, each.split("/"))) for each in model.protocols]
    protocol_id = ProtocolId(2, 1) if video and (2, 1) in listed else max(listed)
    chosen = identified(model, protocol_id)
    wifi = (b"1.00.30", b"1.03.00") if video else None
    firmware = b"1.10.04" if video else b"1.06.10"
    hardware = b"3.02.01" if video else b"3.08.01" if protocol_id == (3, 1) else b"1.00.05"
    resolved = model.resolve(
        chosen,
        firmware=firmware.decode(),
        hardware=hardware.decode(),
        wifi_firmware=wifi[0].decode() if wifi else None,
        wifi_hardware=wifi[1].decode() if wifi else None,
    )
    sections = resolved.geometry.sections
    lights = None
    if Read.PHYSICAL_IC_COUNT in resolved.reads or Read.PHYSICAL_IC_COUNT in resolved.status.bulk_connect:
        lights = resolved.lights
        if lights is None and isinstance(sections, SectionLayout) and resolved.geometry.configured_strings is None:
            lights = sections.max_sections * sections.per_section
    return Speaks(
        resolved,
        chosen.evidence.name,
        firmware,
        hardware,
        "colour_segments" if resolved.status.queries.segments is colour_segments else "segments",
        resolved.status.segment_group_size or 3,
        part_count=len(resolved.parts) or None,
        powered_by_parts=sku in POWERED_BY_PARTS,
        native=bool(
            resolved.native_families
            or (resolved.palette and any(isinstance(family, OwnPaletteFamily) for family in resolved.palette.families))
        ),
        whole_colour=mode_colours(resolved) == {1},
        wifi=wifi,
        lights=lights,
        section_count=resolved.segments,
    )


class Lamp:
    """Scriptable faults: delayed or dropped replies, ignored writes and failing GATT calls."""

    logo = bytes(5)
    # How it answers a command it does not take; None takes it.
    declines: Callable[[bytes], Literal["refused", "unanswered"] | None] | None = None
    first_part = 0  # the number of its first part
    upload_ack_prefix = 0
    upload_ack_delay = 0.0  # seconds before a finished byte-index upload is answered
    layered_reply_prefix: int | None = None
    remote_paired = 0  # what it reports of its own remote
    missing_light_characteristic: str | None = None
    write_properties: tuple[CharacteristicPropertyName, ...] = ("write-without-response",)
    defer_notifications = False
    on_write: Callable[[bytes], None] | None = None  # told each frame as the lamp takes it
    _sections_named_last = False  # the last colour message named its sections, rather than a group
    # Stated by each simulated lamp, apart from its folder, so that a folder sending the other kind fails.
    numbered_levels: int | None = None  # the levels in a message that starts with its group's number; None: in order
    plain_levels_after_named_sections = False  # levels after a colour message naming its sections carry no number

    def __init__(self, speaks: Speaks) -> None:
        self.speaks = speaks
        self._write = schema_root(speaks.model.schema).Write
        self.three_colours = hasattr(schema_root(speaks.model.schema), "StaticGradient")
        self.lower_colours: dict[int, tuple[tuple[int, int, int], ...]] = {}
        self.power, self.brightness, self.kelvin, self.bar_kelvin = False, 100, 0, [0] * len(speaks.model.white_bars)
        self.mode: bytes | None = None  # colour-mode reply body for scene or music; None while static
        self.projector_flags = self.track = self.volume = self.playing = 0
        self.bluetooth_speaker = False
        sections = speaks.model.geometry.sections
        count = speaks.section_count or (
            sections.count(speaks.lights)
            if isinstance(sections, SectionLayout) and speaks.lights is not None
            else speaks.model.segments
        )
        self.segments: list[tuple[int, tuple[int, ...]]] = [(100, WHITE)] * count
        self.configured_strings = (
            count // layout.per_string if (layout := speaks.model.geometry.configured_strings) else None
        )
        self.versions = speaks.identity_replies()
        self.brightness_mode = 1
        self.delay: dict[int, float] = {}  # query domain -> reply delay
        self.ack_delay: dict[int, float | None] = {}  # command opcode -> acknowledgement delay; None drops it
        self.drop: dict[int, int] = {}  # query domain -> replies to drop
        self.ignore_writes = False  # acknowledge, update only the colour-mode echo
        self.uploads: Literal["accepted", "refused", "unanswered"] = "accepted"  # how it answers a finished upload
        self.fail: dict[str, BaseException] = {}  # "notify", "read" or "write" -> error
        self.marker = speaks.marker
        self.encryption: int | None = None  # the version it speaks; None speaks what its marker declares
        self.mtu_size = 512
        self.max_write_without_response_size = 50
        self.max_notification_size = 50
        self.marker_action: list[Literal["normal", "stall", "drop"]] = []
        self.handshake: list[HandshakeAction] = []
        self.disconnect_gate: asyncio.Event | None = None
        self.write_started: asyncio.Event | None = None
        self.write_gate: asyncio.Event | None = None
        self.camera: dict[int, int] = dict.fromkeys(_VALUE_REGISTERS, 0) | {Domain.camera_status: HEALTHY}
        self.current_limit = 0
        self.low_blue_light, self.refuse_low_blue_light = (False, 100), False
        self.low_blue_light_ack: Literal["accepted", "unanswered", "unsolicited"] = "accepted"
        self._video_registers()
        self.dreamview = {  # reply bodies by query domain; dreamview.ksy
            Domain.dreamview: bytes([0]),
            Domain.dreamview_saturation: bytes([100]),
            Domain.dreamview_sample: bytes([0, 0]),
            Domain.dreamview_sound: bytes([0, 50]),
            Domain.dreamview_members: bytes(10),
            Domain.dreamview_brightness: bytes([100]),
            Domain.dreamview_module: bytes([SAME_BRIGHTNESS, 0]),
        }
        self.bulk_mode_misses = 0
        self.bulk_omissions: dict[int, int] = {}
        self.bulk_settings = {
            0x41: b"\x00"
            if Control.POWER_ON_BEHAVIOUR in speaks.model.controls
            and isinstance(speaks.model.control_spec(Control.POWER_ON_BEHAVIOUR), SwitchSpec)
            else bytes([2, 0]),
            0x42: bytes(4),
        }
        self.report_parts_in_bulk = False
        self.parts = [True] * (
            len(speaks.model.parts) if speaks.part_count is None else speaks.part_count
        )  # each part's enable flag, by part number
        self.part_mask_override: int | None = None
        self.swap_ack = True
        self.clients: list[FakeClient] = []
        self.written: list[bytes] = []
        self._upload, self._upload_data = 0, bytearray()
        self.lights = speaks.lights
        self._calibrating = False
        self._pending_lights: int | None = None
        self.light_count_reply: dict[int, Literal["accepted", "refused", "unanswered", "applied_unanswered"]] = {}

    def _video_registers(self) -> None:
        self.white_balance = AUTO_GAINS
        self.white_balance_position: bytes | None = None
        self.blank_screen, self.black_border, self.hdr_contrast, self.whole_relative_brightness = (
            bytes([0, 2, 10, 0, 120, 0]),  # off, same tone, 10 s and 120 s
            bytes([0]),
            bytes([0, 50]),
            bytes([50]),
        )
        self.edges = bytes([1, 4, 100, 100, 100, 100])
        self.box_light = bytes([1, 50, 1, 9])
        self.hdmi = {1: bytes([50]), 3: bytes([1, 5]), 5: bytes([50] * 4), 12: bytes([0, 30, 0]), 14: bytes([100])}

    @asynccontextmanager
    async def pause_poll(self, device):
        """Hold a real poll at the BLE boundary while another action queues."""
        self.write_started, self.write_gate = asyncio.Event(), asyncio.Event()
        poll = asyncio.create_task(device.refresh())
        try:
            await asyncio.wait_for(self.write_started.wait(), 1)
            yield
        finally:
            self.write_gate.set()
            await poll
            self.write_started = self.write_gate = None

    def _apply_setting(self, command: Any) -> bool:
        """Settings the lamp keeps outside its appearance; False leaves the command to `apply_command`."""
        body = command.body
        match _named(command.opcode):
            case "power_on_behaviour":
                self.bulk_settings[0x41] = (
                    bytes([body.enabled]) if hasattr(body, "enabled") else bytes([2, int(body.state)])
                )
            case "scene_group_layout" if not self.ignore_writes:
                lengths = b"".join(length.to_bytes(2, "little") for length in body.lengths)
                mask = sum(1 << index for index, reversed_ in enumerate(body.reversed) if reversed_)
                self.versions[0x48] = bytes([0, body.num_lengths]) + lengths + bytes([mask])
            case "remote_pairing":
                self.remote_paired *= body.value  # forgotten at once; a pairing is reported by the lamp
            case "brightness_mode" if not self.ignore_writes:
                self.brightness_mode = body.value
            case "configured_strings" if not self.ignore_writes:
                self.configured_strings = body.count
                layout = self.speaks.model.geometry.configured_strings
                assert layout is not None
                count = body.count * layout.per_string
                if self.speaks.lights is not None:
                    self._set_lights(count)
                else:
                    self.segments = (self.segments + [(100, WHITE)] * count)[:count]
            case "scene_group_layout" | "brightness_mode" | "configured_strings":
                pass
            case _:
                return False
        return True

    def _handle_bulk_query(self, client: FakeClient, data: bytes, body: Any) -> None:
        if data[1] == 6:  # the Bluetooth names, with no phone connected
            names = bytes((0, 0, 8)) + b"GVH0000A"
            client.notify(frame(0xAC, 0, (1).to_bytes(2, "little"), len(names), 6, 1, names))
        elif not hasattr(body, "selector") and hasattr(body, "domains"):
            self._handle_bulk(client, body.domains)

    def handle(self, client: FakeClient, data: bytes) -> None:
        self.written.append(data)
        if self.on_write is not None:
            self.on_write(data)
        write = parse(self._write, data)
        if write.header == BYTE_INDEX_UPLOAD_PREFIX:
            self._handle_upload(client, data, write.body)
            return
        if write.header == BULK_PREFIX:
            self._handle_bulk_query(client, data, write.body)
            return
        if write.header == WORD_INDEX_UPLOAD_PREFIX:
            if write.body.index == 0:
                self._upload = write.body.body.subtype
            elif write.body.index == 0xFFFF and self.uploads != "unanswered":
                client.notify(frame(WORD_INDEX_UPLOAD_PREFIX, self._upload, self.uploads == "refused"))
            return
        if write.header == COUNTED_UPLOAD_PREFIX:
            if write.body.index == FINAL_BYTE_INDEX and self.uploads != "unanswered":
                client.notify(frame(COUNTED_UPLOAD_PREFIX, COUNTED_UPLOAD_COMMAND, self.uploads == "refused"))
            return
        if write.header == COMMAND_PREFIX:
            if self._declined(client, data, write.body.opcode):
                return
            if _named(write.body.opcode) == "low_blue_light" and self.refuse_low_blue_light:
                client.notify(frame(COMMAND_PREFIX, write.body.opcode, 1))
                return
            if _named(write.body.opcode) == "light_count":
                self._handle_light_count(client, write.body.body)
                return
            if _named(write.body.opcode) == "cut_length":
                self._handle_light_count(client, write.body.body, int(write.body.opcode))
                return
            if not self._apply_setting(write.body):
                self.apply_command(write.body, data)
            if _named(write.body.opcode) == "low_blue_light" and self.low_blue_light_ack != "accepted":
                if self.low_blue_light_ack == "unsolicited":
                    client.notify(self.query_reply(Domain.low_blue_light, 1))
                return
            if _named(write.body.opcode) == "swap" and not self.swap_ack:
                return
            echo = (
                data[2:3] if int(write.body.opcode) == Domain.dreamview_module else b""
            )  # its setting, as a video lamp sent
            ack = frame(COMMAND_PREFIX, write.body.opcode, echo)
            delay = self.ack_delay.get(int(write.body.opcode), 0)
            if delay:
                asyncio.get_running_loop().call_later(delay, client.notify, ack)
            elif delay is not None:
                client.notify(ack)
            if _named(write.body.opcode) == "part_enable" and self.speaks.model.status.part_status.replies == {}:
                client.notify(frame(REPORT_PREFIX, *LIGHT_STATUS, self.power, *self.parts))
            return
        self._handle_query(client, write.body)

    def _handle_upload(self, client: FakeClient, data: bytes, upload: Any) -> None:
        self._keep_upload(upload.index, data)
        if upload.index == 0:
            self._upload = upload.body.subtype
        elif upload.index == FINAL_BYTE_INDEX and self.uploads != "unanswered":
            prefix = (
                [self.upload_ack_prefix]
                if self._upload in (Subtype.music_body, Subtype.section_colours, 0x0C)
                or (self.speaks.native and self._upload == 0x58)
                else []
            )
            if self._upload == Subtype.layered_effect and self.layered_reply_prefix is not None:
                prefix = [self.layered_reply_prefix]
            answer = frame(BYTE_INDEX_UPLOAD_PREFIX, self._upload, *prefix, self.uploads == "refused")
            if self.upload_ack_delay:
                asyncio.get_running_loop().call_later(self.upload_ack_delay, client.notify, answer)
            else:
                client.notify(answer)

    def _keep_upload(self, index: int, data: bytes) -> None:
        if index == 0:
            self._upload_data = bytearray()
        self._upload_data += data[2:-1]

    def _show_uploaded_sections(self) -> None:
        self.mode, self.kelvin = None, 0
        # Grouped colours are already shown, and so is an upload shown once.
        if not self._upload_data or self._upload != Subtype.section_colours:
            return
        upload = parse(schema_root(self.speaks.model.schema).UploadBody, bytes(self._upload_data))
        self._upload_data = bytearray()
        for record in upload.body.records:
            if (level := getattr(record, "level", None)) is not None:
                for n in getattr(record, "sections", None) or record.bulbs:
                    self.segments[n] = (level, self.segments[n][1])
                continue
            if (rgb := getattr(record, "rgb", None)) is not None:
                look, targets = [(rgb.red, rgb.green, rgb.blue)], record.sections
            elif (parts := getattr(record, "colours", None)) is not None:
                look, targets = [(part.red, part.green, part.blue) for part in parts], record.bulbs
            else:
                look, targets = [_WHITES(record.kelvin)[1]], record.bulbs
            for n in targets:
                self.segments[n] = (self.segments[n][0], look[0])
                self.lower_colours.pop(n, None)
                if len(set(look)) > 1:
                    self.lower_colours[n] = tuple(look[1:])

    def _declined(self, client: FakeClient, data: bytes, opcode: Any) -> bool:
        declined = self.declines(data) if self.declines else None
        if declined == "refused":
            client.notify(frame(COMMAND_PREFIX, opcode, 1))
        return declined is not None

    def _handle_query(self, client: FakeClient, query: Any) -> None:
        domain = query.domain
        if self.drop.get(domain):
            self.drop[domain] -= 1
            return
        body = query.body
        if (
            domain == Domain.hardware
            and self.speaks.model.video
            and "hdmi_box_light" in self.speaks.model.reads
            and body.selector == 8
        ):
            client.notify(frame(QUERY_PREFIX, domain, 8, 0, 0, self.box_light))
            return
        if (
            domain == Domain.hardware
            and Read.HARDWARE.value in self.speaks.model.status.part_status.replies
            and body.selector == 8
        ):
            flags = int(self.power) | sum(int(on) << (n + 1) for n, on in enumerate(self.parts))
            client.notify(frame(QUERY_PREFIX, domain, 8, self.brightness, flags))
            return
        if (reply := self.query_reply(domain, int(getattr(body, "group", getattr(body, "setting", 0))))) is not None:
            asyncio.get_running_loop().call_later(self.delay.get(domain, 0), client.notify, reply)
        return

    def _handle_bulk(self, client: FakeClient, domains: Any) -> None:
        if hasattr(domains, "domain"):  # a lamp that names its own set of domains
            domains = [domains.domain]
        elif hasattr(domains, "domains"):
            domains = list(domains.domains)
        # The default includes base records for testing; their presence on hardware is not established.
        records = {1: bytes([int(self.power)]), 4: bytes([self.brightness]), 5: self.mode or self.static_reply()}
        if self.bulk_mode_misses:
            records.pop(5)
            self.bulk_mode_misses -= 1
        extras = {int(Domain.gradual): bytes([self.camera[Domain.gradual]])} | self.bulk_settings
        if self.report_parts_in_bulk:
            extras[0x30] = bytes(self.parts)
        if "indexed_parts" in self.speaks.model.status.part_status.combined:
            flags = int(self.power) | sum(int(on) << (n + 1) for n, on in enumerate(self.parts))
            extras[0x36] = bytes([flags])
        if self.speaks.model.status.bulk_connect:
            firmware = bytes(map(int, self.versions[Domain.firmware].split(b".")))
            hardware = bytes(map(int, self.versions[Domain.hardware].removeprefix(HARDWARE_PREFIX).split(b".")))
            records[7] = b"\x10" + bytes(8) + firmware + hardware + bytes(2)
            if Domain.physical_ic_count in self.versions:
                extras[int(Domain.physical_ic_count)] = self.versions[Domain.physical_ic_count]
            extras[0x42] = self.device_details()
        records |= {int(domain): extras[int(domain)] for domain in domains if int(domain) in extras}
        pages = []
        if Domain.segments in (int(domain) for domain in domains):
            size = self.speaks.group_size
            for group in range(1, (len(self.segments) + size - 1) // size + 1):
                page = self.segments[(group - 1) * size : group * size]
                page += [(0, (0, 0, 0))] * (size - len(page))
                body = bytes([group, *(b for lvl, rgb in page for b in (lvl, *rgb))])
                if self.three_colours:
                    body += bytes(b for colour in self.lower_colours.get(group - 1, (page[0][1],) * 2) for b in colour)
                pages.append((int(Domain.segments), body))
        for domain, remaining in self.bulk_omissions.items():
            if remaining:
                self.bulk_omissions[domain] -= 1
                records.pop(domain, None)
                if domain == Domain.segments:
                    pages = pages[:-1]
        for bulk_frame in bulk_frames(
            b"".join(bytes([domain, len(value)]) + value for domain, value in [*records.items(), *pages])
        ):
            client.notify(bulk_frame)

    def _handle_light_count(self, client: FakeClient, op: Any, opcode: int = 0x46) -> None:
        action = int(op.action)
        mode = self.light_count_reply.get(action, "accepted")
        if mode == "unanswered":
            return
        if mode == "refused":
            client.notify(frame(COMMAND_PREFIX, opcode, 1))
            return
        if action == WHOLE_METRES:
            self._set_lights(int(op.payload.count))
        elif action == 0:
            self._calibrating = True
            self._pending_lights = None
        elif action == 1 and self._calibrating:
            self._pending_lights = int(op.payload.count)
        elif action == 3:
            self._calibrating = False
            self._pending_lights = None
        elif action == 4 and self._calibrating and self._pending_lights is not None:
            self._set_lights(self._pending_lights)
            self._calibrating = False
            self._pending_lights = None
        if mode != "applied_unanswered":
            client.notify(frame(COMMAND_PREFIX, opcode, 0))

    def _set_lights(self, lights: int) -> None:
        self.lights = lights
        self.versions[Domain.physical_ic_count] = self.speaks.count_reply(lights)
        if isinstance(layout := self.speaks.model.geometry.sections, SectionLayout):
            count = layout.count(lights)
            if count < len(self.segments):
                self.segments = self.segments[:count]
            elif count > len(self.segments):
                self.segments = [*self.segments, *([(100, WHITE)] * (count - len(self.segments)))]

    def apply_source(self, body: Any) -> None:
        """Only a lamp with separate sources takes this write."""
        raise NotImplementedError

    def _apply_projector(self, command: Any) -> None:
        if _named(command.opcode) == "projection":
            if command.body.selector == 1:
                self.parts[0] = bool(command.body.enabled)
            else:
                mask = {3: 8, 4: 32, 6: 4, 7: 2}[command.body.selector]
                self.projector_flags = self.projector_flags & ~mask | (mask if command.body.enabled else 0)
            return
        if _named(command.opcode) == "playback":
            self.track, self.playing = command.body.track, command.body.playing
            if self.playing:
                self.projector_flags |= 4
            return
        if _named(command.opcode) == "volume":
            self.volume = command.body.level

    def apply_register(self, command: Any, data: bytes) -> None:
        self.camera[int(command.opcode)] = command.body.value

    def apply_power(self, on: bool) -> None:
        self.power = on
        if self.speaks.powered_by_parts:
            self.parts = [on] * len(self.parts)

    def switch_part(self, part: int, on: bool) -> None:
        if self.speaks.powered_by_parts and not self.power:
            self.parts = [False] * len(self.parts)
        self.parts[part] = on
        self._follow_parts()

    def _follow_parts(self) -> None:
        if self.speaks.powered_by_parts:
            self.power = any(self.parts)

    def apply_command(self, command: Any, data: bytes) -> None:
        if command.opcode == Cmd.CommandOp.multi:
            self._apply_multi(command.body, data)
            return
        if self.ignore_writes:
            return
        if _named(command.opcode) in {"projection", "playback", "volume"}:
            self._apply_projector(command)
            return
        if _named(command.opcode) in {"part_enable", "indexed_enable"}:
            self.switch_part(command.body.part - self.first_part, bool(command.body.enabled))
        elif _named(command.opcode) == "combined_enable":
            self.parts = [bool(command.body.mask & (1 << part.enable)) for part in self.speaks.model.parts]
            self._follow_parts()
        elif _named(command.opcode) == "swap":
            self.segments.reverse()
        elif int(command.opcode) in _VALUE_REGISTERS:
            self.apply_register(command, data)
        elif command.opcode == Cmd.CommandOp.current_limit:
            self.current_limit = command.body.value
        elif _named(command.opcode) == "logo":
            self.logo = data[2:7]
        elif _named(command.opcode) == "low_blue_light":
            self.low_blue_light = bool(command.body.enabled), command.body.blue
        elif _named(command.opcode) == "hdmi_box_light":
            self.box_light = data[2:6]
        elif command.opcode == _DISPLAY_SETTING:
            payload = data[4 : 4 + data[3]]
            if command.body.setting in self.hdmi:
                self.hdmi[command.body.setting] = payload + self.hdmi[command.body.setting][len(payload) :]
            elif command.body.setting == WHITE_BALANCE:
                self.white_balance = payload
            elif command.body.setting == WHITE_BALANCE_POSITION:
                self.white_balance_position = payload
            elif command.body.setting == HDR_CONTRAST:
                self.hdr_contrast = payload
            elif command.body.setting == WHOLE_RELATIVE_BRIGHTNESS:
                self.whole_relative_brightness = payload
            elif command.body.setting == BLACK_BORDER:
                self.black_border = payload
            else:
                self.blank_screen = payload
        elif command.opcode == _RELATIVE_BRIGHTNESS:
            self.edges = (
                data[2:10] if self.speaks.model.edge_evidence == Read.RELATIVE_BRIGHTNESS else data[2 : 4 + data[3]]
            )
        elif int(command.opcode) in self.dreamview:
            domain, payload = int(command.opcode), data[2:]
            if (
                domain == Domain.dreamview_module
                and self.speaks.model.dreamview
                and self.speaks.model.dreamview.commands.ack_names_setting
                and payload[0] in _MODULE_QUERY_DOMAINS
            ):
                domain, payload = _MODULE_QUERY_DOMAINS[payload[0]], payload[1:]
            self._store_dreamview(domain, payload)
        elif command.opcode == Cmd.CommandOp.power:
            self.apply_power(bool(command.body.is_on))
        elif command.opcode == Cmd.CommandOp.brightness:  # stored as the frame carries it: a percent or a register
            body = command.body
            self.brightness = next(getattr(body, name) for name in _BRIGHTNESS_FIELDS if hasattr(body, name))

    def _apply_whole(self, static: Any) -> None:
        if static.static_sub == Cmd.StaticSub.show_upload:
            self._show_uploaded_sections()
        elif _named(static.static_sub) == "levels":
            self._apply_levels(list(static.static_body.values))
        else:
            self._apply_group(static.static_body)

    def _apply_group(self, body: Any) -> None:
        self.mode, self.kelvin = None, 0
        self._sections_named_last = False
        first = (body.group - 1) * len(body.colours)
        for n, rgb in enumerate(body.colours, first):
            if n < len(self.segments):
                self.segments[n] = (self.segments[n][0], (rgb.red, rgb.green, rgb.blue))
                self.lower_colours.pop(n, None)

    def _apply_multi(self, multi: Any, data: bytes) -> None:
        if _named(multi.sub) == "source":
            self.apply_source(multi.sub_body)
            return
        static = multi.sub_body if multi.sub == Cmd.MultiSub.static else None
        if static is not None and static.static_sub == Cmd.StaticSub.colour:
            self.kelvin = static.static_body.kelvin
        if self.ignore_writes:
            return
        if multi.sub == Cmd.MultiSub.video:
            video = self.speaks.model.video
            self.mode = data[_INLINE_VIDEO_ECHO if video is not None and video.inline_zones else _VIDEO_ECHO]
        elif _named(multi.sub) == "appearance":
            self.mode = bytes([multi.sub])
        elif multi.sub in _MODE_SUBS:
            self.mode = data[_MODE_ECHO]
            if multi.sub == Cmd.MultiSub.music and self.speaks.music_reply_selector is not None:
                self.mode = bytes([self.speaks.music_reply_selector]) + self.mode[1:]
        elif int(multi.sub) == Cmd.MultiSub.whole_static:
            self.mode, body = None, multi.sub_body
            self.kelvin = body.kelvin
            rgb = body.rgb_preview if self.kelvin else body.rgb_direct
            self.segments = [(level, (rgb.red, rgb.green, rgb.blue)) for level, _ in self.segments]
        elif multi.sub == 0x02 and self.speaks.flagged_colour:
            self.mode, body = None, multi.sub_body
            rgb = body.rgb_preview if body.is_temperature else body.rgb_direct
            colour = (rgb.red, rgb.green, rgb.blue)
            self.kelvin = (self.speaks.model.commands.kelvin.kelvin_of(colour) or 0) if body.is_temperature else 0
            self.segments = [(level, colour) for level, _ in self.segments]
        elif multi.sub == Cmd.MultiSub.static_0b:
            self.mode, body = None, multi.sub_body
            self.kelvin = body.kelvin
            for n in range(len(self.segments)):
                if body.mask >> n & 1:
                    self.segments[n] = (self.segments[n][0], (body.rgb.red, body.rgb.green, body.rgb.blue))
        elif static is not None and _named(static.static_sub) in _WHOLE_SUBS:
            self._apply_whole(static)
        elif static is not None:
            self.mode = None
            body = static.static_body
            hit = [n for n in range(len(self.segments)) if int.from_bytes(body.mask.bits, "little") >> n & 1]
            if static.static_sub == Cmd.StaticSub.colour:
                self._sections_named_last = True
                rgb = body.rgb_preview if self.kelvin else body.rgb_direct  # a Kelvin write stores its companion
                for n in hit:
                    self.segments[n] = (self.segments[n][0], (rgb.red, rgb.green, rgb.blue))
                    self.lower_colours.pop(n, None)
                for index, bar in enumerate(self.speaks.model.white_bars):
                    if any(n + 1 in bar for n in hit):
                        self.bar_kelvin[index] = self.kelvin
            elif static.static_sub == Cmd.StaticSub.gradient:
                top, *lower = ((c.red, c.green, c.blue) for c in body.colours)
                for n in hit:
                    self.segments[n] = (self.segments[n][0], top)
                    self.lower_colours[n] = tuple(lower)
            else:
                for n in hit:
                    self.segments[n] = (body.percent, self.segments[n][1])

    def _apply_levels(self, values: list[int]) -> None:
        """Levels in order, or a group number then that group's levels on a lamp that numbers them."""
        sku, size = self.speaks.model.sku, self.numbered_levels
        first = 0
        if size is not None and not (self._sections_named_last and self.plain_levels_after_named_sections):
            group, values, rest = values[0], values[1 : 1 + size], values[1 + size :]
            assert 1 <= group <= -(-len(self.segments) // size), f"{sku} takes a group number first, not {group}"
            assert not any(rest), f"{sku} takes {size} levels in a message"
            first = (group - 1) * size
        for n, level in enumerate(values, first):
            if n < len(self.segments):
                self.segments[n] = (level, self.segments[n][1])

    def _store_dreamview(self, domain: int, payload: bytes) -> None:
        if domain in (Domain.dreamview_brightness, Domain.dreamview_members):
            position, value = (payload[1], payload[0]) if domain == Domain.dreamview_brightness else payload[:2]
            state = bytearray(self.dreamview[domain].ljust(position + 1, b"\0"))
            state[position] = value
            self.dreamview[domain] = bytes(state)
        else:
            self.dreamview[domain] = payload[: _DREAMVIEW_BODY[domain]]

    def static_reply(self) -> bytes:
        if self.speaks.whole_colour:
            colour = bytes(self.segments[0][1])
            direct, companion = (bytes(WHITE), colour) if self.kelvin else (colour, bytes(3))
            if self.speaks.flagged_colour:
                return b"\x02" + direct + bytes([bool(self.kelvin)]) + companion
            return bytes([Cmd.MultiSub.whole_static]) + direct + self.kelvin.to_bytes(2) + companion
        if self.speaks.kelvin_static:
            return bytes([Cmd.MultiSub.static_0b]) + self.kelvin.to_bytes(2)
        if self.bar_kelvin:
            return bytes([Cmd.MultiSub.static, Cmd.StaticSub.colour]) + b"".join(k.to_bytes(2) for k in self.bar_kelvin)
        second = self.camera[Domain.gradual] if Read.GRADUAL in self.speaks.model.reads else Cmd.StaticSub.colour
        return bytes([Cmd.MultiSub.static, second]) + self.kelvin.to_bytes(2)

    def device_details(self) -> bytes:
        return self.bulk_settings[0x42]

    def query_reply(self, domain: int, group: int) -> bytes | None:
        if domain == Domain.projection:
            flags = self.projector_flags | int(self.parts[0]) << 6
            speaker = self.playing << 7 | int(self.bluetooth_speaker) << 6
            return frame(QUERY_PREFIX, domain, flags, self.brightness, speaker, self.track, self.volume)
        if domain == Domain.indexed_parts:
            individual = self.speaks.model.status.part_status.individual
            return frame(QUERY_PREFIX, domain, bytes(self.parts) if individual else bytes([self.power]))
        if domain == Domain.parts:
            mask = self.part_mask_override
            if mask is None:
                mask = sum(
                    1 << part.enable
                    for part, enabled in zip(self.speaks.model.parts, self.parts, strict=True)
                    if enabled
                )
            return frame(QUERY_PREFIX, domain, mask)
        if domain in (Domain.segments, Domain.colour_segments):
            if domain != Domain[self.speaks.pages]:
                return None  # a layout this lamp does not speak
            size = self.speaks.group_size
            page = self.segments[(group - 1) * size : group * size]
            if domain == Domain.colour_segments:
                return frame(QUERY_PREFIX, domain, group, b"".join(bytes(rgb) for _level, rgb in page))
            return frame(QUERY_PREFIX, domain, group, b"".join(bytes([level, *rgb]) for level, rgb in page))
        values = {
            Domain.power: bytes([self.power, *self.dreamview[Domain.dreamview]]),  # as a video lamp replied
            Domain.brightness: bytes([self.brightness]),
            Domain.colour_mode: self.mode or self.static_reply(),
        }
        if domain == Domain.installation_direction:  # a selector precedes the value
            return frame(QUERY_PREFIX, domain, 2, self.camera[domain])
        if domain in self.camera:
            return frame(QUERY_PREFIX, domain, self.camera[domain])
        if domain == Domain.current_limit:
            return frame(QUERY_PREFIX, domain, self.current_limit)
        if domain == Domain.remote_pairing:
            return frame(QUERY_PREFIX, domain, self.remote_paired)
        if domain == Domain.logo:
            return frame(QUERY_PREFIX, domain, self.logo)
        if domain == Domain.low_blue_light:
            enabled, level = self.low_blue_light
            return frame(QUERY_PREFIX, domain, 1, enabled, 100, 100, level)
        if domain == Domain.power_on_behaviour:
            return frame(QUERY_PREFIX, domain, self.bulk_settings[0x41])
        if domain == Domain.brightness_mode:
            return frame(QUERY_PREFIX, domain, self.brightness_mode)
        if domain == Domain.configured_strings and self.configured_strings is not None:
            return frame(QUERY_PREFIX, domain, self.configured_strings)
        if domain == _DISPLAY_SETTING:
            if group in self.hdmi:
                return frame(QUERY_PREFIX, domain, group, len(self.hdmi[group]), self.hdmi[group])
            if group == WHITE_BALANCE_POSITION:
                return (
                    None
                    if self.white_balance_position is None
                    else frame(QUERY_PREFIX, domain, group, 1, self.white_balance_position)
                )
            payload = (
                AUTO_GAINS + self.white_balance
                if group == WHITE_BALANCE
                else self.hdr_contrast
                if group == HDR_CONTRAST
                else self.whole_relative_brightness
                if group == WHOLE_RELATIVE_BRIGHTNESS
                else self.black_border
                if group == BLACK_BORDER
                else self.blank_screen
            )
            return frame(QUERY_PREFIX, domain, group, len(payload), payload)
        if domain == _RELATIVE_BRIGHTNESS:
            return frame(QUERY_PREFIX, domain, self.edges)
        if (
            domain == Domain.dreamview_module
            and self.speaks.model.dreamview
            and self.speaks.model.dreamview.commands.ack_names_setting
            and group in _MODULE_QUERY_DOMAINS
        ):
            return frame(QUERY_PREFIX, domain, group, self.dreamview[_MODULE_QUERY_DOMAINS[group]])
        if domain in self.dreamview:
            return frame(QUERY_PREFIX, domain, self.dreamview[domain])
        if (value := values.get(domain) or self.versions.get(domain)) is None:
            return None  # a query this lamp does not answer
        return frame(QUERY_PREFIX, domain, value)


_BRIGHTNESS_FIELDS = ("register", "percent", "value")
_WHOLE_SUBS = ("show_upload", "grouped_colours", "levels")


def _named(opcode: Any) -> str | None:
    return getattr(opcode, "name", None)


class FakeClient(MockBleakClient):  # type: ignore[misc]
    lamp: Lamp

    def __init__(self, device, *args, disconnected_callback=None, **kwargs) -> None:
        # Skip the platform backend; this client only talks to the fake lamp.
        self.lamp = FakeClient.lamp
        self.lost = disconnected_callback
        self.connected, self.cache_cleared = True, False
        self.callback: Any = None
        self._max_write = self.lamp.max_write_without_response_size
        self._max_notify = self.lamp.max_notification_size
        self.raw_written: list[bytes] = []
        self.raw_notified: list[bytes] = []
        self.confirmed: list[bool] = []  # whether each write asked for confirmation
        self.cipher: tuple[bytes, bytes, bytes] | None = None
        self._split_v2 = False
        self._fragment = b""
        self.v1_key: bytes | None = None  # set once a v1 handshake confirms
        self.disconnect_started = asyncio.Event()
        self.disconnect_count = 0
        self._in_counter = 0
        self._out_counter = 1
        self._services = BleakGATTServiceCollection()
        for handle, service_uuid in enumerate((OTA_SERVICE_UUID, LIGHT_SERVICE_UUID), start=1):
            service = BleakGATTService(None, handle * 10, service_uuid)
            self._services.add_service(service)
            light = service_uuid == LIGHT_SERVICE_UUID
            properties: dict[str, tuple[CharacteristicPropertyName, ...]] = {
                READ_UUID: ("notify",),
                WRITE_UUID: self.lamp.write_properties if light else ("write",),
            }
            if not light or self.lamp.marker is not None:
                properties[ENCRYPTION_UUID] = ("read",)
            for offset, (uuid, offered) in enumerate(properties.items(), 1):
                if light and uuid == self.lamp.missing_light_characteristic:
                    continue
                self._services.add_characteristic(
                    BleakGATTCharacteristic(
                        None, service.handle + offset, uuid, list(offered), lambda: self._max_write, service
                    )
                )
        self.lamp.clients.append(self)

    @property
    def mtu_size(self) -> int:
        return self.lamp.mtu_size

    @property
    def is_connected(self) -> bool:
        return self.connected

    @property
    def services(self) -> BleakGATTServiceCollection:
        return self._services

    def _target(self, target, uuid: str) -> BleakGATTCharacteristic:
        assert isinstance(target, BleakGATTCharacteristic) and target.service_uuid == LIGHT_SERVICE_UUID
        assert target.uuid == uuid and self.services.get_characteristic(target.handle) is target
        return target

    async def disconnect(self, *args, **kwargs) -> None:
        self.disconnect_count += 1
        self.disconnect_started.set()
        if self.lamp.disconnect_gate is not None:
            await self.lamp.disconnect_gate.wait()
        self.connected = False

    async def clear_cache(self, *args, **kwargs) -> bool:
        self.cache_cleared = True
        return True

    async def read_gatt_char(self, characteristic, **kwargs) -> bytearray:
        self._target(characteristic, ENCRYPTION_UUID)
        if error := self.lamp.fail.get("read"):
            raise error
        action = self.lamp.marker_action.pop(0) if self.lamp.marker_action else "normal"
        if action == "stall":
            await asyncio.get_running_loop().create_future()
        assert self.lamp.marker is not None
        if action == "drop":
            self.lost(self)
        return bytearray(self.lamp.marker)

    async def start_notify(self, characteristic, callback, **kwargs) -> None:
        self._sender = self._target(characteristic, READ_UUID)
        if error := self.lamp.fail.get("notify"):
            raise error
        self.callback = callback

    async def write_gatt_char(self, characteristic, data, response=False) -> None:
        self._target(characteristic, WRITE_UUID)
        self.confirmed.append(response)
        if error := self.lamp.fail.get("write"):
            raise error
        if self.lamp.write_started is not None:
            self.lamp.write_started.set()
        if self.lamp.write_gate is not None:
            await self.lamp.write_gate.wait()
        raw = bytes(data)
        assert len(raw) <= self._max_write
        self.raw_written.append(raw)
        version = self.lamp.encryption
        if version is None:
            version = parse_marker(self.lamp.marker).version if self.lamp.marker is not None else 0
        if version == EncryptionVersion.v1:
            if self.v1_key is None:
                self._accept_v1_handshake(raw)
                return
            self.lamp.handle(self, v1_transform(raw, self.v1_key, encrypt=False))
            return
        if version == EncryptionVersion.v2:
            if self.cipher is None:
                self._accept_handshake(raw)
                return
            if self._split_v2:
                complete = self._join_v2(raw, b"\xe7\x1a\x02", 39)
                if complete is None:
                    return
                header, wire_counter, sealed = complete[:7], complete[3:7], complete[7:]
            else:
                header = wire_counter = raw[:4]
                sealed = raw[4:]
            client_iv, _, key = self.cipher
            plain = _open_v2(key, client_iv + wire_counter, sealed, header, 12 if self._split_v2 else 16)
            counter = int.from_bytes(wire_counter, "big")
            assert counter == self._in_counter + 1
            self._in_counter = counter
            self.lamp.handle(self, plain)
            return
        self.lamp.handle(self, raw)

    def _join_v2(self, raw: bytes, prefix: bytes, size: int) -> bytes | None:
        if not self._fragment:
            assert len(raw) == 20 and raw.startswith(prefix)
            self._fragment = raw
            return None
        assert 1 < len(raw) <= size - 19 and raw.startswith(b"\xff")
        complete, self._fragment = self._fragment + raw[1:], b""
        return complete

    def _accept_handshake(self, raw: bytes) -> None:
        if raw.startswith(b"\xe7\x19\x01\x02") or self._fragment:
            complete = self._join_v2(raw, b"\xe7\x19\x01\x02", 37)
            if complete is None:
                return
            self._split_v2 = True
            raw = complete
        else:
            assert raw.startswith(b"\xe7\x11\x01") and len(raw) == 40
        offset, tag_length = (4, 12) if self._split_v2 else (3, 16)
        nonce = raw[offset : offset + 12]
        header = raw[: offset + 13]
        assert header[-1] == tag_length
        client_iv = _open_v2(HANDSHAKE_KEY, nonce, raw[len(header) :], header, tag_length)
        assert len(client_iv) == 8
        action = self.lamp.handshake.pop(0) if self.lamp.handshake else "accepted"
        if action == "unanswered":
            self.raw_notify(frame(REPORT_PREFIX, *LIGHT_STATUS, 0))
            return
        if action == "drop":
            self.lost(self)
            return
        device_iv = b"lamp-iv!"
        sku = self.lamp.speaks.model.sku.encode("ascii")[:5].ljust(5, b"0")
        mac = bytes.fromhex(ADDRESS.replace(":", ""))
        nonce = b"lamp-nonce!!"
        reply_header = (b"\xe7\x19\x00\x03" if self._split_v2 else b"\xe7\x11\x00") + nonce
        identity = device_iv + sku + mac
        reply = reply_header + AESGCM(HANDSHAKE_KEY).encrypt(nonce, identity, reply_header)[: 19 + tag_length]
        if action == "corrupt":
            reply = reply[:-1] + bytes((reply[-1] ^ 1,))
        elif action != "drop_fragment":
            derivation_key = bytes.fromhex("ae028b630bae6ecc4bff1b249e22f955")
            encryptor = Cipher(algorithms.AES(derivation_key), modes.ECB()).encryptor()  # noqa: S305 - protocol key derivation
            key = encryptor.update((sku + mac).ljust(16, b"\0")) + encryptor.finalize()
            self.cipher = (client_iv, device_iv, key)
        if self._split_v2:
            self.raw_notify(reply[:20])
            if action != "drop_fragment":
                self.raw_notify(b"\x02" + reply[20:39])
                self.raw_notify(b"\xff" + reply[39:])
        else:
            self.raw_notify(reply)
        if action == "reply_then_drop":
            self.lost(self)

    def _accept_v1_handshake(self, raw: bytes) -> None:
        request = parse(Encryption.V1Request, v1_transform(raw, V1_HANDSHAKE_KEY, encrypt=False), root=SCHEMA)
        action = self.lamp.handshake[0] if self.lamp.handshake else "accepted"
        if action == "unanswered":
            self.lamp.handshake[:1] = []
            self.raw_notify(frame(REPORT_PREFIX, *LIGHT_STATUS, 0))
            return
        if action == "stray_then_accepted":
            self.raw_notify(frame(REPORT_PREFIX, *LIGHT_STATUS, 0))
        reply = child(Encryption.V1Reply, SCHEMA)
        reply.magic, reply.step = SCHEMA.v1_handshake_magic, request.step
        if request.step == HandshakeStep.session_key:
            reply.body = child(Encryption.V1SessionKey, reply)
            reply.body.key, reply.body.unknown_padding = V1_SESSION_KEY, b"\x00"
        else:
            reply.body = bytes(range(17))
        sealed = v1_transform(serialize_frame(reply), V1_HANDSHAKE_KEY, encrypt=True)
        self.raw_notify(sealed)
        if request.step == HandshakeStep.confirm:
            self.lamp.handshake[:1] = []
            self.v1_key = V1_SESSION_KEY
            if action == "repeat_confirm":
                self.raw_notify(sealed)

    def next_out_counter(self) -> int:
        counter = self._out_counter
        self._out_counter += 1
        return counter

    def raw_notify(self, data: bytes) -> None:
        if self.connected:
            assert len(data) <= self._max_notify
            self.raw_notified.append(data)
            args = (self._sender, bytearray(data))
            if self.lamp.defer_notifications:
                asyncio.get_running_loop().call_soon(self.callback, *args, context=Context())
            else:
                self.callback(*args)

    def notify(self, data: bytes) -> None:
        if not self.connected:
            return
        if self.cipher is not None:
            _, device_iv, key = self.cipher
            counter = self.next_out_counter().to_bytes(4, "big")
            if self._split_v2:
                assert len(data) == 20
                header = b"\xe7\x1a\x02" + counter
                encoded = header + AESGCM(key).encrypt(device_iv + counter, data, header)[:32]
                self.raw_notify(encoded[:20])
                self.raw_notify(b"\xff" + encoded[20:])
                return
            data = counter + AESGCM(key).encrypt(device_iv + counter, data, counter)
        elif self.v1_key is not None:
            data = v1_transform(data, self.v1_key, encrypt=True)
        self.raw_notify(data)


def mode_colours(model: Resolved) -> frozenset[int]:
    """The sections whose colour the lamp's mode reply gives, alone or within its combined reply."""
    found = set()
    for tag in (0x02, 0x0D, 0x15):
        body = bytes((tag, 0x11, 0x22, 0x33)).ljust(17, b"\0")
        packets = [frame(QUERY_PREFIX, Domain.colour_mode, body)]
        if model.status.bulk:
            packets += bulk_frames(bytes((Domain.colour_mode, len(body))) + body)
        bulk = BulkAssembly()
        for packet in packets:
            if isinstance(event := decode(model, packet, bulk), Reply):
                colours = {key[1] for key, value in event.fields.items() if key[0] == "colour" and value is not None}
                found |= colours
    return frozenset(found)


def bulk_frames(payload: bytes) -> list[bytes]:
    """A bulk reply, independently framed as the lamp sends it."""
    first, rest = payload[:12], payload[12:]
    chunks = [rest[i : i + 17] for i in range(0, len(rest), 17)]
    count = len(chunks) + 1
    final_size = len(chunks[-1]) if chunks else len(first)
    start = frame(0xAC, 0, count.to_bytes(2, "little"), final_size, 3, 0, first)
    return [start, *(frame(0xAC, 255 if i == len(chunks) else i, chunk) for i, chunk in enumerate(chunks, 1))]


def heard(device: Device) -> Device:
    """The device has heard the lamp in range advertise, as the coordinator tells it before any connection."""
    speaks = FakeClient.lamp.speaks
    device.advertisement(speaks.advertised, speaks.name)
    return device
