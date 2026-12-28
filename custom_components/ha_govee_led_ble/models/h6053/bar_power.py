"""The bar switches also say whether the lamp is on: it is while either bar is."""

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from ..own_protocol import OwnProtocol

if TYPE_CHECKING:
    from ..product import Resolved


def _power(_m: Resolved, data: Any) -> Mapping[Any, object]:
    return {"power": data.mask != 0}


BAR_POWER = OwnProtocol(replies={"parts": _power})
