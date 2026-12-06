"""Test-only lamps: shapes no shipped model has yet, for tests of what models share. Never registered in the
integration; a test adds one to the registry for its own run.

Each lamp's schema is tests/lamps/<sku>.ksy, compiled by `make protocol` against the shipped blocks and loaded here as
if it were a shipped schema.
"""

import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from custom_components.ha_govee_led_ble.models.vocab import (
    Cap,
    Model,
    Part,
    Read,
    StandardCommands,
    StandardStatus,
    Switch,
)
from custom_components.ha_govee_led_ble.protocol.converters import KelvinTable

_GENERATED = Path(__file__).parent / "generated"
_PACKAGE = "custom_components.ha_govee_led_ble.protocol.generated"

for _path in sorted(_GENERATED.glob("*.py")):
    _spec = spec_from_file_location(f"{_PACKAGE}.{_path.stem}", _path)
    assert _spec is not None and _spec.loader is not None, "run make protocol"
    _module = module_from_spec(_spec)
    sys.modules[_spec.name] = _module
    _spec.loader.exec_module(_module)

_SEGMENTS = 15
_RING = tuple(range(1, _SEGMENTS))

# A panel (part 0, the last segment, dimmed with the lamp) and a ring (part 1, the rest, dimmed by its segments);
# its gradual register is a switch, with no camera.
PARTS = Model(
    sku="HPART",
    protocol_ids=frozenset(),
    caps=frozenset(
        {Cap.POWER, Cap.BRIGHTNESS, Cap.RGB, Cap.COLOUR_TEMP, Cap.SEGMENT_RGB, Cap.SEGMENT_BRIGHTNESS}
        | {Cap.SEGMENT_COLOUR_TEMP}
    ),
    commands=StandardCommands(segments=_SEGMENTS, kelvin=KelvinTable(2700, 6500)),
    status=StandardStatus(
        reads=frozenset({Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE, Read.FIRMWARE, Read.HARDWARE, Read.SEGMENTS}),
        segment_group_size=3,
    ),
    parts=(
        Part("panel", (_SEGMENTS,), 0, frozenset({Cap.RGB, Cap.COLOUR_TEMP, Cap.BRIGHTNESS})),
        Part("ring", _RING, 1, frozenset({Cap.RGB, Cap.COLOUR_TEMP, Cap.SEGMENT_BRIGHTNESS})),
    ),
    switches=frozenset({Switch.GRADUAL}),
)
