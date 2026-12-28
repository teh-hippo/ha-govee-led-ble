"""Scenes below firmware 1.03.01."""

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from ..own_protocol import OwnProtocol

if TYPE_CHECKING:
    from ..product import Resolved


def _scene(_m: Resolved, reply: Any) -> Mapping[Any, object]:
    """This firmware fills only the first byte of the scene number."""
    number = getattr(reply.mode_body, "first_byte", None)
    return {} if number is None else {"mode": ("scene", number)}


SCENES_BELOW_1_03_01 = OwnProtocol(replies={"colour_mode": _scene})
