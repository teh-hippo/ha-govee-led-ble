"""The lamp identities captured for every SKU: one on each side of every boundary in master's revision logic.

Labels name the values: `pact1.1-fw1.06.00-hw1.00.02`; an identity master cannot tell apart is `unidentified`.
Every input master reads is part of the identity and of its label: protocol ID, firmware, hardware, the Wi-Fi chip's
versions, whether the versions were configured by hand, and whether the lamp was identified by its name
(`identified-by-name`) or by its versions without a protocol ID (`identified-by-versions`).
"""

from __future__ import annotations

from typing import Any, NamedTuple

MASTER_COMMIT = "7c8d2f9e61b78f2099a266f15af78c691ba3074b"
HISTORICAL_SKUS = frozenset(
    """
H1771 H1A42 H1A43 H1AB2 H600A H601C H6020 H6022 H6046 H6053 H605C H6072
H6076 H607C H6093 H6097 H6099 H60A1 H60A6 H60B0 H60B2 H6102 H6117 H6125
H6127 H612A H6138 H6139 H6159 H6179 H617A H617C H617E H617F H6181 H6182
H618A H6199 H619A H61E5 H61F5 H66A0 H7020 H7025 H7029 H705A H70C2 H8604
""".split()
)


class Identity(NamedTuple):
    pact_type: int | None = None
    pact_code: int | None = None
    firmware: str | None = None
    hardware: str | None = None
    wifi: tuple[str, str] | None = None  # Wi-Fi firmware, Wi-Fi hardware
    identified_by: str | None = None  # how the coordinator qualified the controller: "name" or "versions"
    plaintext_marker: bool = False  # the lamp answered in plaintext, which the versions route may require
    configured: tuple[str, ...] = ()  # which of firmware and hardware were entered by hand, not read


UNIDENTIFIED = Identity()
UNIDENTIFIED_LABEL = "unidentified"
IDENTIFIED_BY_LABEL = "identified-by"
PLAINTEXT_MARKER_LABEL = "plaintext-marker"
CONFIGURED_LABEL = "configured"
BOTH = ("firmware", "hardware")
NO_VALUE = "none"


def identity_context(identity: Identity) -> dict[str, Any]:
    context: dict[str, Any] = {
        "pact": [identity.pact_type, identity.pact_code],
        "firmware": identity.firmware,
        "hardware": identity.hardware,
    }
    optional = {
        "wifi": list(identity.wifi) if identity.wifi else None,
        "identified_by": identity.identified_by,
        "plaintext_marker": identity.plaintext_marker or None,
        "configured": list(identity.configured) or None,
    }
    return context | {key: value for key, value in optional.items() if value is not None}


def label(identity: Identity) -> str:
    parts = []
    if identity.identified_by:
        parts.append(f"{IDENTIFIED_BY_LABEL}-{identity.identified_by}")
    if identity.plaintext_marker:
        parts.append(PLAINTEXT_MARKER_LABEL)
    if identity.configured:
        parts.append("-".join((CONFIGURED_LABEL, *identity.configured)))
    if identity.pact_type is not None or identity.pact_code is not None:
        pact_type = NO_VALUE if identity.pact_type is None else identity.pact_type
        pact_code = NO_VALUE if identity.pact_code is None else identity.pact_code
        parts.append(f"pact{pact_type}.{pact_code}")
    if identity.firmware is not None:
        parts.append(f"fw{identity.firmware}")
    if identity.hardware is not None:
        parts.append(f"hw{identity.hardware}")
    if identity.wifi is not None:
        parts.append(f"wifi-fw{identity.wifi[0]}-hw{identity.wifi[1]}")
    return "-".join(parts) or UNIDENTIFIED_LABEL


def _identity(
    pact: tuple[int | None, int | None] | None = None,
    fw: str | None = None,
    hw: str | None = None,
    *,
    wifi: tuple[str, str] | None = None,
    name_chosen: str | None = None,
    marker: bool = False,
    configured: tuple[str, ...] = (),
) -> Identity:
    pact_type, pact_code = pact or (None, None)
    return Identity(pact_type, pact_code, fw, hw, wifi, name_chosen, marker, configured)


# Hardware numbers are major * 10000 + minor * 100 + patch. A hardware band is [20100, 20200) or [30000, 40000)
# without [30400, 30500); each edge has a value below and a value at or above it.
HARDWARE_BAND_EDGES = (
    "2.00.99",
    "2.01.00",
    "2.01.99",
    "2.02.00",
    "2.99.99",
    "3.00.00",
    "3.03.99",
    "3.04.00",
    "3.04.99",
    "3.05.00",
    "3.99.99",
    "4.00.00",
)
# Firmware that unlocks the palette music modes for hardware of the same major version.
MATCHING_FIRMWARE = {"2": "2.04.00", "3": "3.01.00", "4": "4.01.00"}


def _band(pact: tuple[int, int], *, matching: bool) -> list[Identity]:
    return [
        _identity(pact, MATCHING_FIRMWARE[hw[0]] if matching else MATCHING_FIRMWARE["2"], hw)
        for hw in HARDWARE_BAND_EDGES
    ]


def _pacts(*pacts: tuple[int, int]) -> list[Identity]:
    return [_identity(pact) for pact in pacts]


def _name_chosen_controller(firmware: str, hardware: str, *, marker: bool = False) -> list[Identity]:
    """Master's own identifying versions: qualified by name, by versions (with the marker where one is needed),
    not qualified, and with a protocol ID missing its code."""
    return [
        _identity(None, firmware, hardware, name_chosen="name"),
        _identity(None, firmware, hardware, name_chosen="versions", marker=marker),
        *([_identity(None, firmware, hardware, name_chosen="versions")] if marker else []),
        _identity(None, firmware, hardware),
        _identity((1, None), firmware, hardware, name_chosen="name"),
    ]


def _h6053() -> list[Identity]:
    pact_1_1, pact_2_1, pact_3_1 = (1, 1), (2, 1), (3, 1)
    return [
        _identity(pact_1_1),
        _identity(pact_2_1),
        _identity(pact_1_1, "1.00.11", "1.00.00"),
        _identity(pact_1_1, "1.00.12", "1.00.00"),
        _identity(pact_1_1, "1.00.12", "0.99.99"),
        _identity(pact_1_1, "1.00.12"),
        _identity(pact_2_1, "1.00.99", "1.00.00"),
        _identity(pact_2_1, "1.01.00", "1.00.00"),
        _identity(pact_2_1, "1.01.00", "0.00.00"),
        _identity(pact_2_1, "1.07.99", "1.00.00"),
        _identity(pact_2_1, "1.08.00", "1.00.00"),
        _identity(pact_3_1),
        _identity(pact_3_1, "1.01.00", "1.00.00"),
        _identity(None, "1.00.10", "0.00.00"),
        _identity(None, "1.00.12", "1.00.00"),
        _identity(None, "1.01.00", "0.00.00"),
        _identity(pact_1_1, "1.01.00", "0.00.00"),
        _identity(pact_1_1, "1.01.00", "1.00.00"),
        _identity(pact_1_1, "1.08.00", "0.00.00"),
        _identity(pact_1_1, "1.08.00", "1.00.00"),
        _identity(pact_2_1, "1.00.10", "0.00.00"),
        _identity(pact_2_1, "1.08.00", "0.00.00"),
    ]


def _h6139() -> list[Identity]:
    pact_1_1, pact_10_0, pact_10_1 = (1, 1), (10, 0), (10, 1)
    return [
        _identity(name_chosen="name"),
        _identity(name_chosen="name", fw="1.03.00", hw="1.00.00"),
        *_name_chosen_controller("1.07.02", "1.00.01"),
        _identity(pact_1_1),
        *[_identity(pact_1_1, fw, "1.00.00") for fw in ("1.02.99", "1.03.00", "1.06.99", "1.07.00")],
        _identity(pact_10_1),
        *[_identity(pact_10_1, fw, "2.01.00") for fw in ("1.02.99", "1.03.00", "2.03.99", "2.04.00")],
        *_band(pact_10_1, matching=False),
        *[_identity(pact, "2.04.00", "2.01.00") for pact in ((10, 2), (10, 3))],
        # Master recorded register brightness and A3 upload for 10/0; hold versions fixed for the comparison.
        _identity(pact_10_0, "1.07.00", "1.00.00"),
        _identity(pact_10_1, "1.07.00", "1.00.00"),
    ]


def _h6159() -> list[Identity]:
    pact_1_1, pact_2_1 = (1, 1), (2, 1)
    return [
        _identity(name_chosen="name"),
        _identity(name_chosen="name", fw="1.03.00", hw="1.00.00"),
        _identity(pact_1_1),
        _identity(pact_2_1),
        _identity(name_chosen="name", fw="1.00.10", hw="0.00.00"),
        _identity(name_chosen="name", fw="1.03.00", hw="0.00.00"),
        *_name_chosen_controller("1.07.02", "1.00.02"),
        *[
            _identity(pact_1_1, fw, "1.00.00")
            for fw in ("1.02.02", "1.02.03", "1.02.99", "1.03.00", "1.06.99", "1.07.00")
        ],
        *[_identity(pact_1_1, "1.07.00", hw) for hw in ("0.99.99", "1.99.99", "2.00.00", "2.01.00")],
        *[
            _identity(pact_2_1, fw, "2.01.00")
            for fw in ("1.02.02", "1.02.03", "1.02.99", "1.03.00", "2.03.99", "2.04.00")
        ],
        _identity(pact_2_1, "1.03.00", "1.00.00"),
        *_band(pact_2_1, matching=False),
    ]


def _h6182() -> list[Identity]:
    pact_1_1, pact_2_1 = (1, 1), (2, 1)
    return [
        _identity(name_chosen="name"),
        _identity(name_chosen="name", hw="1.00.00"),
        _identity(name_chosen="name", hw="2.01.00"),
        *_name_chosen_controller("1.02.16", "1.00.01"),
        _identity(pact_1_1),
        _identity(pact_2_1),
        *[_identity(pact_1_1, hw=hw) for hw in ("0.99.99", "1.00.00", "1.99.99", "2.00.00", "2.01.00")],
        _identity(pact_2_1, hw="1.00.00"),
        _identity(pact_2_1, hw="2.01.00"),
        *[_identity(pact_2_1, fw, "2.01.00") for fw in ("1.02.99", "1.03.00", "2.03.99", "2.04.00")],
        _identity((2, 2), "1.02.99", "2.01.00"),
        _identity(pact_2_1, "1.03.00", "1.00.00"),
        *_band(pact_2_1, matching=False),
    ]


def _h6181() -> list[Identity]:
    pact_1_1, pact_10_1 = (1, 1), (10, 1)
    return [
        _identity(name_chosen="name"),
        *_name_chosen_controller("1.03.00", "1.00.03", marker=True),
        _identity(pact_1_1),
        _identity(pact_1_1, "1.03.00", "1.00.03"),
        _identity(pact_1_1, "1.03.00", "1.00.04"),
        _identity(pact_1_1, "1.03.01", "1.00.03"),
        _identity(pact_10_1),
        *[_identity(pact_10_1, fw, "2.01.00") for fw in ("1.02.99", "1.03.00", "2.03.99", "2.04.00")],
        _identity((10, 2), "1.02.99", "2.01.00"),
        _identity((10, 3), "2.04.00", "2.01.00"),
        *_band(pact_10_1, matching=False),
    ]


def _h6117() -> list[Identity]:
    pact_1_1, pact_2_1 = (1, 1), (2, 1)
    return [
        _identity(pact_1_1),
        _identity(pact_2_1),
        *[_identity(pact_1_1, fw, "1.00.01") for fw in ("1.02.02", "1.02.03", "1.03.17", "1.03.18", "1.06.00")],
        *[
            _identity(pact_1_1, fw, "1.00.02")
            for fw in ("1.03.18", "1.03.99", "1.04.00", "1.05.99", "1.06.00", "1.06.99", "1.07.00")
        ],
        _identity(pact_1_1, "1.07.00", "1.00.00"),
        _identity(pact_1_1, "2.04.00", "1.00.00"),
        _identity(pact_1_1, "1.06.00", "2.01.00"),
        _identity(pact_1_1, "2.04.00", "2.01.00"),
        _identity(pact_2_1, "1.03.17", "1.00.01"),
        _identity(pact_2_1, "1.03.18", "1.00.01"),
        _identity(pact_2_1, "1.04.00", "1.00.02"),
        _identity(pact_2_1, "1.06.00", "1.00.02"),
        _identity(pact_2_1, "1.07.00", "1.00.02"),
        _identity(pact_2_1, "2.03.99", "2.01.00"),
        _identity(pact_2_1, "3.00.99", "3.00.00"),
        *_band(pact_2_1, matching=True),
        # Valid versions with a protocol type or code of zero: the power-only fallback.
        _identity((0, 1), "1.06.00", "1.00.02"),
        _identity((1, 0), "1.06.00", "1.00.02"),
    ]


def _h6125() -> list[Identity]:
    pact_1_1, pact_1_2, pact_10_1 = (1, 1), (1, 2), (10, 1)
    return [
        _identity(pact_1_1),
        _identity(pact_10_1),
        *[
            _identity(pact_1_1, fw, "1.00.03")
            for fw in ("1.03.00", "1.03.01", "1.03.99", "1.04.00", "1.05.99", "1.06.00")
        ],
        _identity(pact_1_1, "1.03.00", "1.00.04"),
        _identity(pact_1_1, "1.03.01", "1.00.04"),
        _identity(pact_1_1, "1.04.00", "1.00.04"),
        _identity(pact_1_1, "1.06.00", "1.00.02"),
        _identity(pact_1_1, "1.07.00", "1.00.00"),
        _identity(pact_1_1, "1.07.00", "1.00.03"),
        _identity(pact_1_1, "1.06.99", "1.00.04"),
        _identity(pact_1_1, "1.07.00", "1.00.04"),
        _identity(pact_1_2, "1.03.00", "1.00.03"),
        _identity(pact_1_2, "1.03.01", "1.00.03"),
        _identity(pact_1_1, "1.03.01", "2.01.00"),
        _identity(pact_1_1, "2.04.00", "2.01.00"),
        _identity(pact_10_1, "2.03.99", "2.01.00"),
        _identity(pact_10_1, "3.00.99", "3.00.00"),
        *[_identity(pact, "2.04.00", "2.01.00") for pact in ((10, 2), (10, 3), (10, 4))],
        *_band(pact_10_1, matching=True),
    ]


def _h6127() -> list[Identity]:
    pact_1_1, pact_1_2, pact_10_1 = (1, 1), (1, 2), (10, 1)
    return [
        _identity(pact_1_1),
        _identity(pact_10_1),
        *[
            _identity(pact_1_1, fw, "1.00.03")
            for fw in (
                "1.01.15",
                "1.01.16",
                "1.01.19",
                "1.01.20",
                "1.03.00",
                "1.03.01",
                "1.03.99",
                "1.04.00",
                "1.05.99",
                "1.06.00",
                "1.06.99",
                "1.07.00",
            )
        ],
        _identity(pact_1_1, "1.06.00", "1.00.01"),
        _identity(pact_1_1, "1.06.00", "1.00.02"),
        _identity(pact_1_1, "1.07.00", "1.00.00"),
        _identity(pact_1_1, "1.07.00", "1.00.02"),
        _identity(pact_1_2, "1.03.01", "1.00.03"),
        _identity(pact_1_2, "1.03.00", "1.00.03"),
        _identity(None, "1.01.16", "1.00.03"),
        _identity(None, "1.03.00", "1.00.03"),
        _identity(None, "1.03.01", "1.00.03"),
        _identity(pact_1_1, "2.04.00", "2.01.00"),
        _identity(pact_10_1, "2.03.99", "2.01.00"),
        _identity(pact_10_1, "3.00.99", "3.00.00"),
        *[_identity(pact, "2.04.00", "2.01.00") for pact in ((10, 2), (10, 3), (10, 4))],
        *_band(pact_10_1, matching=True),
    ]


def _h6102() -> list[Identity]:
    pact_1_1, pact_1_2, pact_10_1, pact_10_2 = (1, 1), (1, 2), (10, 1), (10, 2)
    return [
        _identity(pact_1_1),
        _identity(pact_10_1),
        *[
            _identity(pact_1_1, fw, "1.00.03")
            for fw in (
                "1.01.19",
                "1.01.20",
                "1.03.00",
                "1.03.01",
                "1.03.99",
                "1.04.00",
                "1.05.99",
                "1.06.00",
                "1.06.99",
                "1.07.00",
            )
        ],
        _identity(pact_1_1, "1.06.00", "1.00.02"),
        _identity(pact_1_1, "1.07.00", "1.00.00"),
        _identity(pact_1_2, "1.03.00", "1.00.03"),
        _identity(pact_1_1, "2.04.00", "2.01.00"),
        _identity(pact_10_1, "2.04.00", "1.00.01"),
        _identity(pact_10_1, "2.04.00", "1.00.02"),
        _identity(pact_10_1, "2.03.99", "2.01.00"),
        _identity(pact_10_1, "3.00.99", "3.00.00"),
        _identity((10, 3), "2.04.00", "2.01.00"),
        _identity(pact_10_2, "2.04.00", "1.00.01"),
        _identity(pact_10_2, "2.04.00", "1.00.02"),
        _identity(pact_10_2, "2.03.99", "2.01.00"),
        _identity(pact_10_2, "3.00.99", "3.00.00"),
        *_band(pact_10_1, matching=True),
        *_band(pact_10_2, matching=True),
        # Versions entered by hand are authorised on 1/1 and 1/2 only; the same values read from the lamp are not.
        *[_identity(pact, "1.06.00", "1.00.03", configured=BOTH) for pact in (pact_1_1, pact_1_2)],
        *[_identity(pact, "2.04.00", "2.01.00", configured=BOTH) for pact in (pact_10_1, pact_10_2)],
        # Each version is checked on its own source, and a malformed one is not a version.
        _identity(pact_10_1, "2.04.00", "2.01.00", configured=("firmware",)),
        _identity(pact_10_1, "2.04.00", "2.01.00", configured=("hardware",)),
        _identity(pact_1_1, "1.06.00", "1.00.03", configured=("firmware",)),
        _identity(pact_1_1, "1.6.0", "1.00.03", configured=BOTH),
    ]


def _h6072() -> list[Identity]:
    pact_1_1, pact_2_1 = (1, 1), (2, 1)
    return [
        *[
            _identity(None, fw, hw)
            for fw, hw in (("1.00.10", "1.00.01"), ("1.00.11", "1.00.01"), ("1.00.11", "1.00.00"))
        ],
        _identity(None, "1.00.99", "1.00.01"),
        _identity(None, "1.01.00", "1.00.01"),
        _identity(None, "1.03.00", "1.00.01"),
        _identity(None, "1.01.00"),
        _identity(None, "1.01.00", "0.00.00"),
        _identity(pact_1_1, "1.03.00"),
        _identity(pact_1_1, "1.03.00", "0.00.00"),
        _identity(pact_1_1, "1.02.99", "1.00.01"),
        _identity(pact_1_1, "1.03.00", "1.00.01"),
        _identity(pact_2_1, "2.01.99", "1.00.01"),
        _identity(pact_2_1, "2.02.00", "1.00.01"),
        _identity(pact_2_1, "2.04.06", "1.00.01"),
        _identity(pact_2_1, "2.04.07", "1.00.01"),
    ]


def _h6076() -> list[Identity]:
    pact_1_1, pact_2_1 = (1, 1), (2, 1)
    return [
        *_pacts(pact_1_1, pact_2_1),
        *[_identity(pact, fw) for pact in (pact_1_1, pact_2_1) for fw in ("1.01.99", "1.02.00")],
        _identity(None, "1.02.00"),
    ]


def _h60a1() -> list[Identity]:
    return [
        _identity(None, "1.02.20", "1.04.03"),
        _identity(None, "1.02.21", "1.04.03"),
        _identity(None, "1.02.20", "1.04.02"),
        *_pacts((1, 1), (2, 1), (1, 2)),
        _identity((1, 1), "1.02.20", "1.04.02"),
        _identity((1, 1), "1.02.20", "1.04.03"),
    ]


def _h60a6() -> list[Identity]:
    return [
        _identity(None, "1.00.41", "1.04.03"),
        _identity(None, "1.00.42", "1.04.03"),
        _identity(None, "1.00.41", "1.04.02"),
        *_pacts((1, 1), (1, 2), (1, 3), (1, 4), (2, 1)),
        # The exact version pair grants segmentation only when no protocol ID is known.
        _identity((2, 1), "1.00.41", "1.04.03"),
    ]


def _scene_hardware(hw: str) -> list[Identity]:
    return [
        _identity(None, "1.05.99", hw),
        _identity(None, "1.06.00", f"1.00.0{int(hw[-1]) - 1}"),
        _identity(None, "1.06.00", hw),
    ]


def _h617a() -> list[Identity]:
    """Firmware 1.06.00 with hardware 1.00.01 isolates scene admission from the hardware that reads it back."""
    return [_identity(None, "1.06.00", "1.00.01")]


def _h618a() -> list[Identity]:
    """Firmware 1.06.00 with hardware 1.00.01 isolates read-back; protocol 3/1 below hardware 3 isolates its route."""
    return [_identity(None, "1.06.00", "1.00.01"), _identity((3, 1), "1.05.00", "2.99.99")]


def _h6199() -> list[Identity]:
    """Language, scene uploads, sound effects, DreamView brightness and the video registers, one input at a time."""
    pact_1_1, pact_2_1, pact_3_1, pact_4_1, pact_5_1 = (1, 1), (2, 1), (3, 1), (4, 1), (5, 1)
    wifi = ("1.00.33", "1.03.00")  # Wi-Fi firmware, Wi-Fi hardware
    return [
        *[_identity(pact, "1.10.04", "3.02.01", wifi=wifi) for pact in (pact_3_1, pact_4_1, pact_5_1)],
        # Sound effects and scene uploads: firmware 1.06.01 on hardware 1.x, 1.07.02 on hardware 3.x except 3.04.x.
        *[_identity(pact, fw, "1.00.05") for pact in (pact_2_1, pact_1_1) for fw in ("1.06.00", "1.06.01")],
        *[_identity(pact, fw, "3.02.01") for pact in (pact_1_1, pact_2_1) for fw in ("1.07.01", "1.07.02")],
        *[
            _identity(pact, "1.10.04", hw, wifi=wifi)
            for pact in (pact_1_1, pact_2_1)
            for hw in ("3.03.99", "3.04.00", "3.05.00")
        ],
        _identity(pact_2_1, "1.10.04", "4.00.00", wifi=wifi),
        # One brightness for the whole DreamView group: firmware 1.09.00 on hardware 3.02.01.
        _identity(pact_2_1, "1.08.99", "3.02.01", wifi=wifi),
        _identity(pact_2_1, "1.09.00", "3.02.01", wifi=wifi),
        _identity(pact_2_1, "1.09.00", "3.02.00", wifi=wifi),
        # Video registers: each identity moves one input across its cut-off with every other input satisfied; the
        # first has no Wi-Fi versions, which master cannot decide and the rebuild waits for.
        _identity(pact_2_1, "1.10.04", "3.02.01"),
        *[_identity(pact_2_1, fw, "3.02.01", wifi=wifi) for fw in ("1.08.10", "1.08.11", "1.10.01", "1.10.02")],
        *[_identity(pact_2_1, "1.10.04", hw, wifi=wifi) for hw in ("3.02.00", "3.02.10", "3.02.11")],
        *[
            _identity(pact_2_1, "1.10.04", "3.02.01", wifi=(wifi_fw, wifi[1]))
            for wifi_fw in ("1.00.22", "1.00.23", "1.00.29", "1.00.30")
        ],
        *[_identity(pact_2_1, "1.10.04", "3.02.01", wifi=(wifi[0], wifi_hw)) for wifi_hw in ("1.02.99", "1.03.01")],
    ]


def _h605c() -> list[Identity]:
    """Relative brightness and blank screen need lamp 1.00.12 and Wi-Fi 1.00.08; the whole-screen form lamp 1.00.09,
    Wi-Fi firmware 1.00.04 and Wi-Fi hardware 1.03.30."""
    pact_1_1, pact_1_2 = (1, 1), (1, 2)
    firmware, wifi = "1.00.12", ("1.00.08", "1.03.30")  # Wi-Fi firmware, Wi-Fi hardware
    return [
        *_pacts(pact_1_1, pact_1_2),
        _identity(pact_1_1, firmware, wifi=wifi),
        *[_identity(pact_1_1, fw, wifi=wifi) for fw in ("1.00.08", "1.00.09", "1.00.11")],
        *[_identity(pact_1_1, firmware, wifi=(wifi_fw, wifi[1])) for wifi_fw in ("1.00.03", "1.00.04", "1.00.07")],
        _identity(pact_1_1, firmware, wifi=(wifi[0], "1.03.29")),
    ]


def _h6099() -> list[Identity]:
    return [_identity(wifi=(wifi_fw, "1.00.00")) for wifi_fw in ("1.00.10", "1.00.11")]


def _h8604() -> list[Identity]:
    """Preserve master's transposed Wi-Fi axes; test the corrected gate separately against the reference."""
    return [
        *_pacts((1, 1), (2, 1), (3, 1)),
        *[
            _identity((1, 1), wifi=(wifi_fw, wifi_hw))
            for wifi_fw in ("2.01.10", "2.01.11", "2.01.12")
            for wifi_hw in ("2.02.10", "2.02.11")
        ],
    ]


def _build() -> dict[str, list[Identity]]:
    scene_hw2, scene_hw3 = _scene_hardware("1.00.02"), _scene_hardware("1.00.03")
    pacts_1_1_and_2_1 = _pacts((1, 1), (2, 1))
    return {
        "H612A": _pacts((1, 1), (1, 2), (2, 1)),
        "H6053": _h6053(),
        "H6093": _pacts((1, 1), (1, 2), (2, 1)),
        "H6138": _h6139(),
        "H6139": _h6139(),
        "H6159": _h6159(),
        "H6182": _h6182(),
        "H6181": _h6181(),
        "H60B0": _pacts((1, 1), (1, 2), (1, 3)),
        "H705A": _pacts((1, 1), (1, 2)),
        "H605C": _h605c(),
        "H6099": _h6099(),
        "H8604": _h8604(),
        "H6046": pacts_1_1_and_2_1,
        "H607C": _pacts((1, 1), (2, 1), (2, 2)),
        "H6097": pacts_1_1_and_2_1,
        "H61E5": pacts_1_1_and_2_1,
        "H7020": pacts_1_1_and_2_1,
        "H7029": _pacts((1, 1)),
        "H60A1": _h60a1(),
        "H60A6": _h60a6(),
        "H61F5": _pacts((4, 1)),
        "H617A": _h617a(),
        "H617C": scene_hw2,
        "H617E": scene_hw2,
        "H617F": scene_hw3,
        "H618A": _h618a(),
        "H619A": scene_hw2,
        "H6072": _h6072(),
        "H6076": _h6076(),
        "H6179": _pacts((1, 1), (10, 1)),
        "H6117": _h6117(),
        "H6125": _h6125(),
        "H6127": _h6127(),
        "H6102": _h6102(),
        "H6199": _h6199(),
    }


GENERATED = _build()

# H617A, H618A and H6199 keep the labels they were captured under; identities added since are labelled by their values.
CAPTURED_LABELS: dict[str, dict[str, Identity]] = {
    "H617A": {
        "unidentified": Identity(),
        "fw1.5": Identity(None, None, "1.05.00", "1.00.02"),
        "fw1.6-hw1.0.2": Identity(None, None, "1.06.00", "1.00.02"),
        "fw1.6-hw1.0.3": Identity(None, None, "1.06.00", "1.00.03"),
    },
    "H618A": {
        "unidentified": Identity(),
        "fw1.05.00-hw1.00.01": Identity(None, None, "1.05.00", "1.00.01"),
        "pact3-hw3": Identity(3, 1, "1.05.00", "3.00.00"),
        "fw1.06.00-hw1.00.02": Identity(None, None, "1.06.00", "1.00.02"),
    },
    "H6199": {
        "no-pact": Identity(),
        "pact1-telink-fw1.6.0": Identity(1, 1, "1.06.00", "1.00.05"),
        "pact1-telink-fw1.6.1": Identity(1, 1, "1.06.01", "1.00.05"),
        "pact2-fw1.5": Identity(2, 1, "1.05.00", "3.00.00"),
        "pact2-frk-fw1.10.4": Identity(2, 1, "1.10.04", "3.02.01", ("1.00.33", "1.03.00")),
    },
}


def identities_for(sku: str, revision_policy: str | None) -> dict[str, Identity]:
    """Label to identity; `unidentified` is first, and alone for a SKU whose revision logic reads nothing.

    A SKU with a revision policy in master must be listed here, or its revisions would silently go uncaptured.
    """
    if revision_policy is not None and sku not in GENERATED and sku not in CAPTURED_LABELS:
        raise KeyError(f"{sku} has master revision policy {revision_policy!r} but no identities in identities.py")
    named = dict(CAPTURED_LABELS.get(sku, {}))
    known = set(named.values())
    for identity in dict.fromkeys([UNIDENTIFIED, *GENERATED.get(sku, [])]):
        if identity not in known:
            named[label(identity)] = identity
            known.add(identity)
    return named
