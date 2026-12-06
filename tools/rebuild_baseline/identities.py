"""The lamp identities captured for every SKU: one on each side of every boundary in master's revision logic.

Labels name the values: `pact1.1-fw1.06.00-hw1.00.02`; an identity master cannot tell apart is `unidentified`.
"""

from __future__ import annotations

from typing import NamedTuple


class Identity(NamedTuple):
    pact_type: int | None = None
    pact_code: int | None = None
    firmware: str | None = None
    hardware: str | None = None
    wifi: tuple[str, str] | None = None
    original_controller: bool = False


UNIDENTIFIED = Identity()
UNIDENTIFIED_LABEL = "unidentified"
ORIGINAL_CONTROLLER_LABEL = "original-controller"


def label(identity: Identity) -> str:
    parts = []
    if identity.original_controller:
        parts.append(ORIGINAL_CONTROLLER_LABEL)
    if identity.pact_type is not None:
        parts.append(f"pact{identity.pact_type}.{identity.pact_code}")
    if identity.firmware is not None:
        parts.append(f"fw{identity.firmware}")
    if identity.hardware is not None:
        parts.append(f"hw{identity.hardware}")
    return "-".join(parts) or UNIDENTIFIED_LABEL


def _identity(
    pact: tuple[int, int] | None = None, fw: str | None = None, hw: str | None = None, *, original: bool = False
) -> Identity:
    pact_type, pact_code = pact or (None, None)
    return Identity(pact_type, pact_code, fw, hw, None, original)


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
    older, later = (1, 1), (10, 1)
    return [
        _identity(original=True),
        _identity(original=True, fw="1.03.00", hw="1.00.00"),
        _identity(older),
        *[_identity(older, fw, "1.00.00") for fw in ("1.02.99", "1.03.00", "1.06.99", "1.07.00")],
        _identity(later),
        *[_identity(later, fw, "2.01.00") for fw in ("1.02.99", "1.03.00", "2.03.99", "2.04.00")],
        *_band(later, matching=False),
        *[_identity(pact, "2.04.00", "2.01.00") for pact in ((10, 2), (10, 3))],
    ]


def _h6159() -> list[Identity]:
    older, later = (1, 1), (2, 1)
    return [
        _identity(original=True),
        _identity(original=True, fw="1.03.00", hw="1.00.00"),
        _identity(older),
        _identity(later),
        _identity(original=True, fw="1.00.10", hw="0.00.00"),
        _identity(original=True, fw="1.03.00", hw="0.00.00"),
        *[_identity(older, fw, "1.00.00") for fw in ("1.02.02", "1.02.03", "1.02.99", "1.03.00", "1.06.99", "1.07.00")],
        *[_identity(older, "1.07.00", hw) for hw in ("0.99.99", "1.99.99", "2.00.00", "2.01.00")],
        *[_identity(later, fw, "2.01.00") for fw in ("1.02.02", "1.02.03", "1.02.99", "1.03.00", "2.03.99", "2.04.00")],
        _identity(later, "1.03.00", "1.00.00"),
        *_band(later, matching=False),
    ]


def _h6182() -> list[Identity]:
    older, later = (1, 1), (2, 1)
    return [
        _identity(original=True),
        _identity(original=True, hw="1.00.00"),
        _identity(original=True, hw="2.01.00"),
        _identity(older),
        _identity(later),
        *[_identity(older, hw=hw) for hw in ("0.99.99", "1.00.00", "1.99.99", "2.00.00", "2.01.00")],
        _identity(later, hw="1.00.00"),
        _identity(later, hw="2.01.00"),
        *[_identity(later, fw, "2.01.00") for fw in ("1.02.99", "1.03.00", "2.03.99", "2.04.00")],
        _identity((2, 2), "1.02.99", "2.01.00"),
        _identity(later, "1.03.00", "1.00.00"),
        *_band(later, matching=False),
    ]


def _h6181() -> list[Identity]:
    older, later = (1, 1), (10, 1)
    return [
        _identity(original=True),
        _identity(older),
        _identity(older, "1.03.00", "1.00.03"),
        _identity(older, "1.03.00", "1.00.04"),
        _identity(older, "1.03.01", "1.00.03"),
        _identity(later),
        *[_identity(later, fw, "2.01.00") for fw in ("1.02.99", "1.03.00", "2.03.99", "2.04.00")],
        _identity((10, 2), "1.02.99", "2.01.00"),
        _identity((10, 3), "2.04.00", "2.01.00"),
        *_band(later, matching=False),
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
    ]


def _h6125() -> list[Identity]:
    first, second = (1, 1), (1, 2)
    return [
        _identity(first),
        _identity((10, 1)),
        *[_identity(first, fw, "1.00.03") for fw in ("1.03.00", "1.03.01", "1.03.99", "1.04.00", "1.05.99", "1.06.00")],
        _identity(first, "1.03.01", "1.00.04"),
        _identity(first, "1.04.00", "1.00.04"),
        _identity(first, "1.06.00", "1.00.02"),
        _identity(first, "1.07.00", "1.00.00"),
        _identity(first, "1.07.00", "1.00.03"),
        _identity(first, "1.06.99", "1.00.04"),
        _identity(first, "1.07.00", "1.00.04"),
        _identity(second, "1.03.00", "1.00.03"),
        _identity(second, "1.03.01", "1.00.03"),
        _identity(first, "1.03.01", "2.01.00"),
        _identity(first, "2.04.00", "2.01.00"),
        _identity((10, 1), "2.03.99", "2.01.00"),
        _identity((10, 1), "3.00.99", "3.00.00"),
        _identity((10, 3), "2.04.00", "2.01.00"),
        _identity((10, 4), "2.04.00", "2.01.00"),
        *_band((10, 1), matching=True),
    ]


def _h6127() -> list[Identity]:
    telink, second = (1, 1), (1, 2)
    return [
        _identity(telink),
        _identity((10, 1)),
        *[
            _identity(telink, fw, "1.00.03")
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
        _identity(telink, "1.06.00", "1.00.01"),
        _identity(telink, "1.06.00", "1.00.02"),
        _identity(telink, "1.07.00", "1.00.00"),
        _identity(telink, "1.07.00", "1.00.02"),
        _identity(second, "1.03.01", "1.00.03"),
        _identity(second, "1.03.00", "1.00.03"),
        _identity(None, "1.01.16", "1.00.03"),
        _identity(None, "1.03.00", "1.00.03"),
        _identity(None, "1.03.01", "1.00.03"),
        _identity(telink, "2.04.00", "2.01.00"),
        _identity((10, 1), "2.03.99", "2.01.00"),
        _identity((10, 1), "3.00.99", "3.00.00"),
        _identity((10, 3), "2.04.00", "2.01.00"),
        _identity((10, 4), "2.04.00", "2.01.00"),
        *_band((10, 1), matching=True),
    ]


def _h6102() -> list[Identity]:
    first, second = (1, 1), (1, 2)
    return [
        _identity(first),
        _identity((10, 1)),
        *[
            _identity(first, fw, "1.00.03")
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
        _identity(first, "1.06.00", "1.00.02"),
        _identity(first, "1.07.00", "1.00.00"),
        _identity(second, "1.03.00", "1.00.03"),
        _identity(first, "2.04.00", "2.01.00"),
        _identity((10, 1), "2.04.00", "1.00.01"),
        _identity((10, 1), "2.04.00", "1.00.02"),
        _identity((10, 1), "2.03.99", "2.01.00"),
        _identity((10, 1), "3.00.99", "3.00.00"),
        _identity((10, 3), "2.04.00", "2.01.00"),
        *_band((10, 1), matching=True),
    ]


def _h6072() -> list[Identity]:
    first, second = (1, 1), (2, 1)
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
        _identity(first, "1.03.00"),
        _identity(first, "1.03.00", "0.00.00"),
        _identity(first, "1.02.99", "1.00.01"),
        _identity(first, "1.03.00", "1.00.01"),
        _identity(second, "2.01.99", "1.00.01"),
        _identity(second, "2.02.00", "1.00.01"),
        _identity(second, "2.04.06", "1.00.01"),
        _identity(second, "2.04.07", "1.00.01"),
    ]


def _h6076() -> list[Identity]:
    return [
        *_pacts((1, 1), (2, 1)),
        *[_identity(pact, fw) for pact in ((1, 1), (2, 1)) for fw in ("1.01.99", "1.02.00")],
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
    ]


def _scene_hardware(hw: str) -> list[Identity]:
    return [
        _identity(None, "1.05.99", hw),
        _identity(None, "1.06.00", f"1.00.0{int(hw[-1]) - 1}"),
        _identity(None, "1.06.00", hw),
    ]


def _build() -> dict[str, list[Identity]]:
    scene_hw2, scene_hw3 = _scene_hardware("1.00.02"), _scene_hardware("1.00.03")
    standard = _pacts((1, 1), (2, 1))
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
        "H605C": _pacts((1, 1), (1, 2)),
        "H8604": _pacts((1, 1), (2, 1), (3, 1)),
        "H6046": standard,
        "H607C": _pacts((1, 1), (2, 1), (2, 2)),
        "H6097": standard,
        "H61E5": standard,
        "H7020": standard,
        "H7029": _pacts((1, 1)),
        "H60A1": _h60a1(),
        "H60A6": _h60a6(),
        "H61F5": _pacts((4, 1)),
        "H617C": scene_hw2,
        "H617E": scene_hw2,
        "H617F": scene_hw3,
        "H619A": scene_hw2,
        "H6072": _h6072(),
        "H6076": _h6076(),
        "H6179": _pacts((1, 1), (10, 1)),
        "H6117": _h6117(),
        "H6125": _h6125(),
        "H6127": _h6127(),
        "H6102": _h6102(),
    }


GENERATED = _build()

# H617A, H618A and H6199 keep their original labels.
LEGACY_LABELS: dict[str, dict[str, Identity]] = {
    "H617A": {
        "unidentified": Identity(),
        "fw1.5": Identity(None, None, "1.05.00", "1.00.02"),
        "fw1.6-hw1.0.2": Identity(None, None, "1.06.00", "1.00.02"),
        "fw1.6-hw1.0.3": Identity(None, None, "1.06.00", "1.00.03"),
    },
    "H618A": {
        "unidentified": Identity(),
        "legacy": Identity(None, None, "1.05.00", "1.00.01"),
        "pact3-hw3": Identity(3, 1, "1.05.00", "3.00.00"),
        "modern": Identity(None, None, "1.06.00", "1.00.02"),
    },
    "H6199": {
        "no-pact": Identity(),
        "pact1-telink-fw1.6.0": Identity(1, 1, "1.06.00", "1.00.05"),
        "pact1-telink-fw1.6.1": Identity(1, 1, "1.06.01", "1.00.05"),
        "pact2-fw1.5": Identity(2, 1, "1.05.00", "3.00.00"),
        # Wi-Fi versions do not change master's output; the rebuild's rules read them.
        "pact2-frk-fw1.10.4": Identity(2, 1, "1.10.04", "3.02.01", ("1.00.33", "1.03.00")),
    },
}


def identities_for(sku: str) -> dict[str, Identity]:
    """Label to identity; `unidentified` is first, and alone for a SKU whose revision logic reads nothing."""
    if sku in LEGACY_LABELS:
        return LEGACY_LABELS[sku]
    unique = dict.fromkeys([UNIDENTIFIED, *GENERATED.get(sku, [])])
    return {label(identity): identity for identity in unique}
