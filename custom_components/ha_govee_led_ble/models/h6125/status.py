"""The unsolicited brightness report, which the shared reader takes at zero as the lowest level."""

from typing import TYPE_CHECKING

from ...protocol.frame import schema_root
from ..own_protocol import OwnProtocol
from ..status import Read

if TYPE_CHECKING:
    from ..product import Resolved

_REPORT = schema_root("h6125").LampReportsBrightnessReply


def _brightness_report(model: Resolved, body: object) -> dict[str, int]:
    return {"brightness": model.status.brightness_reply(1)} if isinstance(body, _REPORT) and body.value == 0 else {}


BRIGHTNESS_REPORTS_FLOOR_ZERO = OwnProtocol(replies={Read.BRIGHTNESS: _brightness_report})
