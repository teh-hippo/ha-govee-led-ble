"""What a lamp supplies to play a different scene on each stretch of its lights."""

from collections.abc import Callable
from dataclasses import dataclass

from .catalogue import Scene
from .geometry import SceneGroupLayout


@dataclass(frozen=True, slots=True)
class SceneGrouping:
    most: int
    assign: Callable[[int, Scene, bytes], list[bytes]]  # to the groups in a mask; no body plays a stored scene
    start: Callable[[int], bytes]
    arrange: Callable[[SceneGroupLayout], list[bytes]]
