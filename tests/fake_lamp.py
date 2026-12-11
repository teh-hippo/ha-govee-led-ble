"""A fake lamp at the BLE boundary: acknowledges writes and answers queries from its own state.

What the lamp is (its model, versions, advertisement and segment page layout) is given as facts about the lamp, never
taken from the integration's rules: a query in a layout the lamp does not speak goes unanswered, as on hardware.
"""

import asyncio
from dataclasses import dataclass, field
from functools import reduce
from types import SimpleNamespace
from typing import Any, Literal

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pytest_homeassistant.components.bluetooth import MockBleakClient

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import COLOUR_SEGMENTS, IdentityValue, Model, required, resolve
from custom_components.ha_govee_led_ble.protocol.encryption import (
    SCHEMA,
    Encryption,
    EncryptionVersion,
    parse_marker,
)
from custom_components.ha_govee_led_ble.protocol.encryption_v2 import (
    HANDSHAKE_KEY,
    HANDSHAKE_MAGIC,
    IDENTITY_SIZE,
    REQUEST_HEADER_SIZE,
    RESPONSE_HEADER_SIZE,
    RESPONSE_SIZE,
    SKU_SIZE,
    TAG_SIZE,
    HandshakeKind,
    derive_v2_key,
    is_v2_handshake,
    open_frame,
    seal,
)
from custom_components.ha_govee_led_ble.protocol.frame import child, parse, schema_root, serialize
from custom_components.ha_govee_led_ble.protocol.transport import (
    A1_PREFIX,
    A1_UPLOAD,
    A3_FINAL_INDEX,
    A3_PREFIX,
    A4_PREFIX,
    BULK_PREFIX,
    COMMAND_PREFIX,
    ENCRYPTION_UUID,
    FRAME_SIZE,
    LIGHT_SERVICE_UUID,
    QUERY_PREFIX,
    REPORT_PREFIX,
)
from custom_components.ha_govee_led_ble.protocol.writers.effect_bodies import Subtype
from custom_components.ha_govee_led_ble.protocol.writers.standard_commands import Cmd
from custom_components.ha_govee_led_ble.protocol.writers.standard_queries import Query
from tests.lamps import SYNTHETIC_MODELS

ADDRESS = "AA:BB:CC:DD:EE:FF"
OTA_SERVICE_UUID = "00010203-0405-0607-0809-0a0b0c0d1912"
WHITE = (255, 255, 255)
Domain = Query.Domain
HARDWARE_PREFIX = b"\x03"  # standard_status.ksy hardware_version_body
_MODE_SUBS = {
    Cmd.MultiSub.scene,
    Cmd.MultiSub.music,
    Cmd.MultiSub.music_0f,
    Cmd.MultiSub.diy,
    Cmd.MultiSub.video,
    Cmd.MultiSub.early_music,
}
_MODE_ECHO = slice(2, 5)  # a mode command's sub-command and code, which the mode reply carries back
_VIDEO_ECHO = slice(2, 9)  # sub-command, source and settings
_DISPLAY_SETTING = Domain.display_setting
_RELATIVE_BRIGHTNESS = Domain.relative_brightness
WHITE_BALANCE, BLANK_SCREEN = 0x00, 0x0A  # video_settings.ksy display_setting_id
AUTO_GAINS = bytes(3)  # video_settings.ksy white_balance: not manual
_CAMERA_REGISTERS = (Domain.strip_direction, Domain.camera_position, Domain.gradual, Domain.gradual_early)
HEALTHY = 1  # camera_controls.ksy camera_status
SAME_BRIGHTNESS = 0x04  # dreamview.ksy module_setting
LIGHT_STATUS = (0x30, 0x01)  # lamp_reports.ksy: the detail report, then its light status kind
_DREAMVIEW_BODY = {  # the bytes each setting's command and reply share
    Domain.dreamview: 1,
    Domain.dreamview_saturation: 1,
    Domain.dreamview_sample: 2,
    Domain.dreamview_sound: 2,
    Domain.dreamview_module: 2,
}


def frame(*parts: int | bytes) -> bytes:
    body = b"".join(bytes([part]) if isinstance(part, int) else part for part in parts).ljust(FRAME_SIZE - 1, b"\0")
    return body + bytes([reduce(lambda a, b: a ^ b, body)])


@dataclass(frozen=True)
class Speaks:
    """What a lamp is, as hardware shows it."""

    model: Model
    name: str
    firmware: bytes
    hardware: bytes  # as the reply carries it after HARDWARE_PREFIX
    pages: Literal["segments", "colour_segments"]  # the segment query it answers
    group_size: int  # records per page
    advertised: dict[int, bytes] = field(default_factory=dict)  # manufacturer data, keyed as HA keys it
    part_count: int | None = None
    native: bool = False  # native A3/58 acknowledgements carry a prefix before the status
    early: bool = False  # speaks the early command language: its own colour and music selectors, A1 uploads
    whole_colour: bool = False  # static colour-mode replies use whole_static (0x0d)
    wifi: tuple[bytes, bytes] | None = None  # the Wi-Fi chip's firmware and hardware, on a lamp that has one
    lights: int | None = None  # the lights it counts installed, on a lamp that reports them
    marker: bytes | None = None  # characteristic 2b12 payload when the lamp exposes it


def lamp_for(sku: str) -> Speaks:
    model = SYNTHETIC_MODELS[sku] if sku in SYNTHETIC_MODELS else MODELS[sku]
    video = model.video is not None
    protocol_id = (
        ((2, 1) if video else max(model.protocol_ids))
        if IdentityValue.PROTOCOL_ID in required(model) and model.protocol_ids
        else None
    )
    advertised = {0x8803: bytes([0xEC, 0, protocol_id[0], protocol_id[1]])} if protocol_id is not None else {}
    wifi = (b"1.00.30", b"1.03.00") if video else None
    firmware = b"1.10.04" if video else b"1.06.10"
    hardware = b"3.02.01" if video else b"3.08.01" if protocol_id == (3, 1) else b"1.00.05"
    lights = (
        model.lights or model.commands.segments * model.segment_layout.lights_per_segment
        if model.segment_layout is not None
        else None
    )
    resolved = resolve(
        model,
        firmware.decode(),
        hardware.decode(),
        protocol_id,
        wifi_firmware=wifi[0].decode() if wifi else None,
        wifi_hardware=wifi[1].decode() if wifi else None,
        lights=lights,
    )
    return Speaks(
        model,
        f"ihoment_{sku}_EEFF",
        firmware,
        hardware,
        "colour_segments" if resolved.status.queries.segments is COLOUR_SEGMENTS else "segments",
        resolved.status.segment_group_size or 3,
        advertised,
        part_count=len(resolved.parts) or None,
        native=bool(resolved.native_families),
        whole_colour=resolved.status.mode_colour,
        wifi=wifi,
        lights=lights,
    )


class Lamp:
    """Scriptable faults: delayed or dropped replies, ignored writes and failing GATT calls."""

    def __init__(self, speaks: Speaks) -> None:
        self.speaks = speaks
        self._write = schema_root(speaks.model.schema).Write
        self.power, self.brightness, self.kelvin = False, 100, 0
        self.mode: bytes | None = None  # colour-mode reply body for scene or music; None while static
        layout = speaks.model.segment_layout
        count = speaks.model.commands.segments
        if layout is not None and speaks.lights is not None:
            count = min(speaks.lights // layout.lights_per_segment, layout.max_segments)
        self.segments: list[tuple[int, tuple[int, ...]]] = [(100, WHITE)] * count
        self.versions = {Domain.firmware: speaks.firmware, Domain.hardware: HARDWARE_PREFIX + speaks.hardware}
        if speaks.wifi is not None:
            self.versions |= {Domain.wifi_firmware: speaks.wifi[0], Domain.wifi_hardware: speaks.wifi[1]}
        if speaks.lights is not None:
            self.versions[Domain.physical_ic_count] = speaks.lights.to_bytes(2)
        self.delay: dict[int, float] = {}  # query domain -> reply delay
        self.drop: dict[int, int] = {}  # query domain -> replies to drop
        self.ignore_writes = False  # acknowledge, update only the colour-mode echo
        self.uploads: Literal["accepted", "refused", "unanswered"] = "accepted"  # how it answers a finished upload
        self.fail: dict[str, BaseException] = {}  # "notify", "read" or "write" -> error
        self.marker = speaks.marker
        self.mtu_size = 512
        self.acquired_mtu: int | None = None
        self.marker_action: list[Literal["normal", "stall", "drop"]] = []
        self.handshake: list[Literal["accepted", "corrupt", "unanswered", "drop", "reply_then_drop"]] = []
        self.disconnect_gate: asyncio.Event | None = None
        self.camera: dict[int, int] = dict.fromkeys(_CAMERA_REGISTERS, 0) | {Domain.camera_status: HEALTHY}
        self.white_balance = AUTO_GAINS
        self.blank_screen = bytes([0, 2, 10, 0, 120, 0])  # off, same tone, 10 s and 120 s
        self.edges = bytes([1, 4, 100, 100, 100, 100])  # video_settings.ksy relative_brightness: four edges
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
        self.bulk_settings = {0x41: bytes([2, 0])}
        self.report_parts_in_bulk = False
        self.parts = [True] * (
            len(speaks.model.parts) if speaks.part_count is None else speaks.part_count
        )  # each part's enable flag, by part number
        self.clients: list[FakeClient] = []
        self.written: list[bytes] = []
        self._upload = 0
        self.lights = speaks.lights
        self._calibrating = False
        self._pending_lights: int | None = None
        self.light_count_reply: dict[int, Literal["accepted", "refused", "unanswered", "applied_unanswered"]] = {}

    def handle(self, client: FakeClient, data: bytes) -> None:
        self.written.append(data)
        write = parse(self._write, data)
        if write.header == A3_PREFIX:
            if write.body.index == 0:
                self._upload = write.body.body.subtype
            elif write.body.index == A3_FINAL_INDEX and self.uploads != "unanswered":
                # Upload status sits one byte later for music bodies.
                prefix = (
                    [0] if self._upload == Subtype.music_body or (self.speaks.native and self._upload == 0x58) else []
                )
                client.notify(frame(A3_PREFIX, self._upload, *prefix, self.uploads == "refused"))
            return
        if write.header == BULK_PREFIX:
            records = {
                1: bytes([int(self.power)]),
                4: bytes([self.brightness]),
                5: self.mode or self._static_reply(),
            }
            if self.bulk_mode_misses:
                records.pop(5)
                self.bulk_mode_misses -= 1
            extras = dict(self.bulk_settings)
            if self.report_parts_in_bulk:
                extras[0x30] = bytes(self.parts)
            records |= {int(d): extras[int(d)] for d in write.body.domains if int(d) in extras}
            pages = []  # sections asked for come as one record per page, as on listed IDs
            if Domain.segments in (int(d) for d in write.body.domains):
                size = self.speaks.group_size
                for group in range(1, (len(self.segments) + size - 1) // size + 1):
                    page = self.segments[(group - 1) * size : group * size]
                    pages.append((int(Domain.segments), bytes([group, *(b for lvl, rgb in page for b in (lvl, *rgb))])))
            for bulk_frame in bulk_frames(
                b"".join(bytes([domain, len(value)]) + value for domain, value in [*records.items(), *pages])
            ):
                client.notify(bulk_frame)
            return
        if write.header == A4_PREFIX:
            if write.body.index == 0:
                self._upload = write.body.body.subtype
            elif write.body.index == 0xFFFF and self.uploads != "unanswered":
                client.notify(frame(A4_PREFIX, self._upload, self.uploads == "refused"))
            return
        if write.header == A1_PREFIX:
            if write.body.index == A3_FINAL_INDEX and self.uploads != "unanswered":
                client.notify(frame(A1_PREFIX, A1_UPLOAD, self.uploads == "refused"))
            return
        if write.header == COMMAND_PREFIX:
            if _named(write.body.opcode) == "light_count":
                self._handle_light_count(client, write.body.body)
                return
            if _named(write.body.opcode) == "power_on_behaviour":
                self.bulk_settings[0x41] = bytes([2, int(write.body.body.state)])
            else:
                self._apply(write.body, data)
            echo = (
                data[2:3] if int(write.body.opcode) == Domain.dreamview_module else b""
            )  # its setting, as a video lamp sent
            client.notify(frame(COMMAND_PREFIX, write.body.opcode, echo))
            if _named(write.body.opcode) == "part_enable":  # a lamp with parts reports their state after a change
                client.notify(frame(REPORT_PREFIX, *LIGHT_STATUS, self.power, *self.parts))
            return
        domain = write.body.domain
        if self.drop.get(domain):
            self.drop[domain] -= 1
            return
        body = write.body.body
        if (reply := self._reply(domain, int(getattr(body, "group", getattr(body, "setting", 0))))) is not None:
            asyncio.get_running_loop().call_later(self.delay.get(domain, 0), client.notify, reply)
        return

    def _handle_light_count(self, client: FakeClient, op: Any) -> None:
        action = int(op.action)
        mode = self.light_count_reply.get(action, "accepted")
        if mode == "unanswered":
            return
        if mode == "refused":
            client.notify(frame(COMMAND_PREFIX, 0x46, 1))
            return
        if action == 0:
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
            client.notify(frame(COMMAND_PREFIX, 0x46, 0))

    def _set_lights(self, lights: int) -> None:
        self.lights = lights
        self.versions[Domain.physical_ic_count] = lights.to_bytes(2)
        if (layout := self.speaks.model.segment_layout) is not None:
            raw = (
                (lights + layout.lights_per_segment - 1) // layout.lights_per_segment
                if layout.round_up
                else lights // layout.lights_per_segment
            )
            count = min(max(1, raw), layout.max_segments)
            if count < len(self.segments):
                self.segments = self.segments[:count]
            elif count > len(self.segments):
                self.segments = [*self.segments, *([(100, WHITE)] * (count - len(self.segments)))]

    def _apply(self, command: Any, data: bytes) -> None:
        if command.opcode == Cmd.CommandOp.multi:
            self._apply_multi(command.body, data)
            return
        if self.ignore_writes:
            return
        if _named(command.opcode) == "part_enable":  # shares its code with a camera register
            self.parts[command.body.part] = bool(command.body.enabled)
        elif int(command.opcode) in _CAMERA_REGISTERS:  # the command and query codes are the same
            self.camera[int(command.opcode)] = command.body.value
        elif command.opcode == _DISPLAY_SETTING:
            payload = data[4 : 4 + data[3]]
            if command.body.setting == WHITE_BALANCE:
                self.white_balance = payload
            else:
                self.blank_screen = payload
        elif command.opcode == _RELATIVE_BRIGHTNESS:
            self.edges = data[2 : 4 + data[3]]
        elif int(command.opcode) == Domain.dreamview_brightness:  # a level at one position
            levels = bytearray(self.dreamview[Domain.dreamview_brightness].ljust(command.body.position + 1, b"\0"))
            levels[command.body.position] = command.body.level
            self.dreamview[Domain.dreamview_brightness] = bytes(levels)
        elif int(command.opcode) == Domain.dreamview_members:  # one member's connection
            members = bytearray(self.dreamview[Domain.dreamview_members])
            members[command.body.member] = command.body.connected
            self.dreamview[Domain.dreamview_members] = bytes(members)
        elif int(command.opcode) in self.dreamview:  # the rest store their body as the query replies it
            self.dreamview[int(command.opcode)] = data[2 : 2 + _DREAMVIEW_BODY[int(command.opcode)]]
        elif command.opcode == Cmd.CommandOp.power:
            self.power = bool(command.body.is_on)
        elif command.opcode == Cmd.CommandOp.brightness:  # stored as the frame carries it: a percent or a register
            body = command.body
            self.brightness = body.register if hasattr(body, "register") else body.percent

    def _apply_multi(self, multi: Any, data: bytes) -> None:
        static = multi.sub_body if multi.sub == Cmd.MultiSub.static else None
        if static is not None and static.static_sub == Cmd.StaticSub.colour:
            self.kelvin = static.static_body.kelvin
        if self.ignore_writes:
            return
        if multi.sub == Cmd.MultiSub.video:
            self.mode = data[_VIDEO_ECHO]
        elif multi.sub in _MODE_SUBS:
            self.mode = data[_MODE_ECHO]
        elif int(multi.sub) == Cmd.MultiSub.whole_static:
            self.mode, body = None, multi.sub_body
            self.kelvin = body.kelvin
            rgb = body.rgb_preview if self.kelvin else body.rgb_direct
            self.segments[0] = (self.segments[0][0], (rgb.red, rgb.green, rgb.blue))
        elif multi.sub == Cmd.MultiSub.early_static_colour:
            self.mode, body = None, multi.sub_body
            self.kelvin = body.kelvin
            for n in range(len(self.segments)):
                if body.mask >> n & 1:
                    self.segments[n] = (self.segments[n][0], (body.rgb.red, body.rgb.green, body.rgb.blue))
        elif static is not None:
            self.mode = None
            body = static.static_body
            hit = [n for n in range(len(self.segments)) if int.from_bytes(body.mask.bits, "little") >> n & 1]
            if static.static_sub == Cmd.StaticSub.colour:
                rgb = body.rgb_preview if self.kelvin else body.rgb_direct  # a Kelvin write stores its companion
                for n in hit:
                    self.segments[n] = (self.segments[n][0], (rgb.red, rgb.green, rgb.blue))
            else:
                for n in hit:
                    self.segments[n] = (body.percent, self.segments[n][1])

    def _static_reply(self) -> bytes:
        if self.speaks.whole_colour:
            colour = bytes(self.segments[0][1])
            direct, companion = (bytes(WHITE), colour) if self.kelvin else (colour, bytes(3))
            return bytes([Cmd.MultiSub.whole_static]) + direct + self.kelvin.to_bytes(2) + companion
        if self.speaks.early:
            return bytes([Cmd.MultiSub.early_static_colour]) + self.kelvin.to_bytes(2)
        return bytes([Cmd.MultiSub.static, Cmd.StaticSub.colour]) + self.kelvin.to_bytes(2)

    def _reply(self, domain: int, group: int) -> bytes | None:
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
            Domain.colour_mode: self.mode or self._static_reply(),
        }
        if domain in self.camera:
            return frame(QUERY_PREFIX, domain, self.camera[domain])
        if domain == Domain.power_on_behaviour:
            return frame(QUERY_PREFIX, domain, self.bulk_settings[0x41])
        if domain == _DISPLAY_SETTING:
            payload = AUTO_GAINS + self.white_balance if group == WHITE_BALANCE else self.blank_screen
            return frame(QUERY_PREFIX, domain, group, len(payload), payload)
        if domain == _RELATIVE_BRIGHTNESS:
            return frame(QUERY_PREFIX, domain, self.edges)
        if domain in self.dreamview:
            return frame(QUERY_PREFIX, domain, self.dreamview[domain])
        if (value := values.get(domain) or self.versions.get(domain)) is None:
            return None  # a query this lamp does not answer
        return frame(QUERY_PREFIX, domain, value)


def _named(opcode: Any) -> str | None:
    return getattr(opcode, "name", None)


class FakeClient(MockBleakClient):  # type: ignore[misc]
    lamp: Lamp

    def __init__(self, device, *args, disconnected_callback=None, **kwargs) -> None:
        # Skip the platform backend; this client only talks to the fake lamp.
        self.lost = disconnected_callback
        self.connected, self.cache_cleared = True, False
        self.callback: Any = None
        self._mtu_size: Any = self.lamp.mtu_size
        self.raw_written: list[bytes] = []
        self.cipher: tuple[bytes, bytes, bytes] | None = None
        self.disconnect_started = asyncio.Event()
        self._in_counter = 0
        self._out_counter = 1
        if self.lamp.acquired_mtu is not None:
            self._backend = SimpleNamespace(_acquire_mtu=self._acquire_mtu)
        self.lamp.clients.append(self)

    async def _acquire_mtu(self) -> None:
        self._mtu_size = self.lamp.acquired_mtu

    @property
    def mtu_size(self) -> Any:
        return self._mtu_size

    @property
    def is_connected(self) -> bool:
        return self.connected

    @property
    def services(self) -> tuple[Any, ...]:
        ota = SimpleNamespace(
            uuid=OTA_SERVICE_UUID,
            characteristics=(SimpleNamespace(uuid=ENCRYPTION_UUID, is_ota=True),),
        )
        if self.lamp.marker is None:
            return (ota,)
        characteristic = SimpleNamespace(uuid=ENCRYPTION_UUID, is_ota=False)
        return (ota, SimpleNamespace(uuid=LIGHT_SERVICE_UUID, characteristics=(characteristic,)))

    async def disconnect(self, *args, **kwargs) -> None:
        self.disconnect_started.set()
        if self.lamp.disconnect_gate is not None:
            await self.lamp.disconnect_gate.wait()
        self.connected = False

    async def clear_cache(self, *args, **kwargs) -> bool:
        self.cache_cleared = True
        return True

    async def read_gatt_char(self, characteristic, **kwargs) -> bytearray:
        assert not getattr(characteristic, "is_ota", False)
        if error := self.lamp.fail.get("read"):
            raise error
        action = self.lamp.marker_action.pop(0) if self.lamp.marker_action else "normal"
        if action == "stall":
            await asyncio.get_running_loop().create_future()
        assert self.lamp.marker is not None
        if action == "drop":
            self.lost(self)
        return bytearray(self.lamp.marker)

    async def start_notify(self, _uuid, callback, **kwargs) -> None:
        if error := self.lamp.fail.get("notify"):
            raise error
        self.callback = callback

    async def write_gatt_char(self, _uuid, data, response=False) -> None:
        if error := self.lamp.fail.get("write"):
            raise error
        raw = bytes(data)
        self.raw_written.append(raw)
        if self.lamp.marker is not None and parse_marker(self.lamp.marker) == EncryptionVersion.v2:
            if self.cipher is None:
                if is_v2_handshake(raw):
                    self._accept_handshake(raw)
                return
            counter, plain = open_frame(raw, self.cipher[0], self.cipher[2])
            assert counter == self._in_counter + 1
            self._in_counter = counter
            self.lamp.handle(self, plain)
            return
        self.lamp.handle(self, raw)

    def _accept_handshake(self, raw: bytes) -> None:
        action = self.lamp.handshake.pop(0) if self.lamp.handshake else "accepted"
        if action == "unanswered":
            self.raw_notify(frame(REPORT_PREFIX, *LIGHT_STATUS, 0))
            return
        if action == "drop":
            self.lost(self)
            return
        if action == "corrupt":
            self.raw_notify(HANDSHAKE_MAGIC + b"\x01" + bytes(RESPONSE_SIZE - 3))
            return
        request = parse(Encryption.V2Request, raw, root=SCHEMA)
        assert request.header.tag_length == TAG_SIZE
        aad = serialize(request.header, REQUEST_HEADER_SIZE)
        client_iv = AESGCM(HANDSHAKE_KEY).decrypt(request.header.nonce, request.sealed, aad)
        device_iv = b"lamp-iv!"
        sku = self.lamp.speaks.model.sku.encode("ascii")[:SKU_SIZE].ljust(SKU_SIZE, b"0")
        mac = bytes.fromhex(ADDRESS.replace(":", ""))
        key = derive_v2_key(sku, mac)
        identity = child(Encryption.V2Identity, SCHEMA)
        identity.iv_key, identity.sku, identity.mac_wire_order = device_iv, sku, mac
        reply = child(Encryption.V2Response, SCHEMA)
        header = child(Encryption.V2ResponseHeader, reply)
        header.magic, header.kind, header.nonce = HANDSHAKE_MAGIC, HandshakeKind.response, b"lamp-nonce!!"
        reply_aad = serialize(header, RESPONSE_HEADER_SIZE)
        reply.header = header
        reply.sealed = AESGCM(HANDSHAKE_KEY).encrypt(header.nonce, serialize(identity, IDENTITY_SIZE), reply_aad)
        self.cipher = (client_iv, device_iv, key)
        self.raw_notify(serialize(reply, RESPONSE_SIZE))
        if action == "reply_then_drop":
            self.lost(self)

    def next_out_counter(self) -> int:
        counter = self._out_counter
        self._out_counter += 1
        return counter

    def raw_notify(self, data: bytes) -> None:
        if self.connected:
            self.callback(None, bytearray(data))

    def notify(self, data: bytes) -> None:
        if not self.connected:
            return
        if self.cipher is not None:
            data = seal(data, self.cipher[1], self.cipher[2], self._out_counter)
            self._out_counter += 1
        self.raw_notify(data)


def bulk_frames(payload: bytes) -> list[bytes]:
    """A bulk reply, independently framed as the lamp sends it."""
    first, rest = payload[:12], payload[12:]
    chunks = [rest[i : i + 17] for i in range(0, len(rest), 17)]
    count = len(chunks) + 1
    final_size = len(chunks[-1]) if chunks else len(first)
    start = frame(0xAC, 0, count.to_bytes(2, "little"), final_size, 3, 0, first)
    return [start, *(frame(0xAC, 255 if i == len(chunks) else i, chunk) for i, chunk in enumerate(chunks, 1))]
