"""Transport checksum and A3 fragmentation tests."""

import pytest

from custom_components.ha_govee_led_ble.transport import (
    fragment_a1_02,
    fragment_a3,
    fragment_a4,
    is_effect_upload_frame,
    reassemble_a1_02,
    reassemble_a3,
    reassemble_a4,
    xor_checksum,
)

H = bytes.fromhex


def test_effect_upload_frame_classification_is_transport_owned() -> None:
    assert all(is_effect_upload_frame(packet) for packet in fragment_a1_02(H("fe000064")))
    assert all(is_effect_upload_frame(packet) for packet in fragment_a3(0x02, bytes(20)))
    assert all(is_effect_upload_frame(packet) for packet in fragment_a4(0x58, H("5020")))
    assert not is_effect_upload_frame(H("33050a2500000000000000000000000000000019"))


@pytest.mark.parametrize("frame_size", [20, 64, 500])
@pytest.mark.parametrize("length", [0, 1, 12, 13, 28, 29, 255, 4096])
def test_a4_preserves_exact_native_body_and_short_final_frame(frame_size, length):
    body = bytes(index % 256 for index in range(length))
    packets = fragment_a4(0x58, body, frame_size=frame_size)
    assert reassemble_a4(packets) == (0x58, body)
    assert all(len(packet) <= frame_size and xor_checksum(packet) == 0 for packet in packets)
    assert packets[0][4:6] == len(packets).to_bytes(2, "little")
    assert packets[-1][1:3] == b"\xff\xff"
    if length <= frame_size - 8:
        assert len(packets[0]) == length + 8
        assert packets[-1] == H("a4ffffa4")


def test_a4_direct_boundaries_and_malformed_transfers():
    assert fragment_a4(0x58, H("5020")) == [H("a400000102005850208f"), H("a4ffffa4")]
    packets = fragment_a4(0x58, bytes(range(45)))
    for malformed in (
        packets[:-1],
        [*packets[:1], *packets[2:]],
        [packets[0], packets[0], *packets[1:]],
        [*packets[:-1], packets[-1][:-1] + b"\x00"],
        [*packets[:-1], H("a4ffffa4")],
    ):
        with pytest.raises(ValueError):
            reassemble_a4(malformed)
    with pytest.raises(ValueError):
        fragment_a4(0x58, b"native", frame_size=19)


def _assert_valid(frame: bytes) -> None:
    assert len(frame) == 20
    assert xor_checksum(frame[:19]) == frame[19]


def test_xor_checksum() -> None:
    assert xor_checksum(bytes(19)) == 0
    assert xor_checksum(bytearray([0x33, 0x01, 0x01] + [0] * 16)) == 0x33
    assert xor_checksum(bytearray([0xAA, 0x01] + [0] * 17)) == 0xAB


def test_a3_fragmentation_preserves_reference_forms() -> None:
    frames = fragment_a3(0x02, bytes(20))
    assert frames == [
        H("a3000102020000000000000000000000000000a2"),
        H("a3ff00000000000000000000000000000000005c"),
    ]
    single = fragment_a3(0x04, H("010064038b00ff"))
    assert single == [
        H("a300010204010064038b00ff00000000000000b6"),
        H("a3ff00000000000000000000000000000000005c"),
    ]
    for frame in (*frames, *single):
        _assert_valid(frame)


def test_a1_fragmentation_preserves_observed_form() -> None:
    body = H("fe00006403ff0000")
    frames = fragment_a1_02(body)

    assert frames == [
        H("a1020001000000000000000000000000000000a2"),
        H("a10201fe00006403ff00000000000000000000c4"),
        H("a102ff000000000000000000000000000000005c"),
    ]
    assert reassemble_a1_02(frames) == body + bytes(8)
    for frame in frames:
        _assert_valid(frame)


def test_a1_and_a3_transports_reject_each_other() -> None:
    a1_frames = fragment_a1_02(H("fe00006403ff0000"))
    a3_frames = fragment_a3(0x04, H("fe00006403ff0000"))

    with pytest.raises(ValueError, match="not an A1 02 frame"):
        reassemble_a1_02(a3_frames)
    with pytest.raises(ValueError, match="invalid prefix"):
        reassemble_a3(a1_frames)


@pytest.mark.parametrize("terminator", [False, True])
def test_a3_reassembly_uses_line_count_not_the_final_index(terminator: bool) -> None:
    for length in range(120):
        frames = fragment_a3(0x02, bytes(length), terminator=terminator)
        body = b"".join(frame[2:19] for frame in frames)
        assert body[0] == 0x01
        assert len(body) == body[1] * 17
        assert body[1] >= 2


def test_plain_final_frame_can_carry_data() -> None:
    frames = fragment_a3(0x02, bytes(range(1, 81)))
    assert [frame[1] for frame in frames] == [0, 1, 2, 3, 0xFF]
    assert any(frames[-1][2:19])


def test_a3_reassembler_returns_the_padded_generated_envelope() -> None:
    frames = fragment_a3(0x04, H("09093206ff00000000ff"))

    envelope = reassemble_a3(frames)

    assert envelope == H("01020409093206ff00000000ff") + bytes(21)
    assert len(envelope) == envelope[1] * 17


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda frames: [frames[0][:-1], *frames[1:]], "exactly 20 bytes"),
        (
            lambda frames: [bytes([0xA2]) + frames[0][1:], *frames[1:]],
            "invalid prefix",
        ),
        (
            lambda frames: [frames[0][:-1] + bytes([frames[0][-1] ^ 1]), *frames[1:]],
            "invalid checksum",
        ),
        (
            lambda frames: [
                frames[0][:1]
                + b"\x01"
                + frames[0][2:-1]
                + bytes([xor_checksum(frames[0][:1] + b"\x01" + frames[0][2:-1])]),
                *frames[1:],
            ],
            "index 1, expected 0",
        ),
        (
            lambda frames: [
                frames[0][:3]
                + b"\x03"
                + frames[0][4:-1]
                + bytes([xor_checksum(frames[0][:3] + b"\x03" + frames[0][4:-1])]),
                *frames[1:],
            ],
            "declares 3 frames, received 2",
        ),
    ],
)
def test_a3_reassembler_rejects_invalid_generated_frames(mutate, message: str) -> None:
    frames = fragment_a3(0x04, H("09093206ff00000000ff"))

    with pytest.raises(ValueError, match=message):
        reassemble_a3(mutate(frames))
