"""What a lamp supplies to play a different scene on each stretch of its lights."""

from collections.abc import Callable
from dataclasses import dataclass, field

from .catalogue import Scene
from .geometry import SceneGroupLayout
from .vocab import Evidence, ReadName


@dataclass(frozen=True, slots=True)
class SceneGrouping:
    most: int
    fewest_lights: int  # in one group
    fewest_to_split: int  # lights a group needs before the editor halves it
    assign: Callable[[int, Scene, bytes], list[bytes]]  # to the groups in a mask; no body plays a stored scene
    start: Callable[[int], bytes]
    reported_code: Callable[[Scene], int]  # the number its reply gives a scene
    arrange: Callable[[SceneGroupLayout], list[bytes]]
    direction_labels: tuple[str, str] = field(kw_only=True)  # of a group played forwards, and reversed
    confirm: Evidence = field(kw_only=True)  # an assignment's
    layout_confirm: Evidence = field(kw_only=True)
    layout_reread: tuple[ReadName, ...] = field(kw_only=True)
