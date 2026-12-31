"""What a lamp supplies to play a different scene on each stretch of its lights."""

from collections.abc import Callable
from dataclasses import dataclass, field

from .catalogue import Scene, SceneType
from .geometry import SceneGroupLayout
from .scenes import SceneOffer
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
    uploaded_types: frozenset[SceneType] = field(kw_only=True)  # the kinds of scene a group takes as an upload
    confirm: Evidence = field(kw_only=True)  # an assignment's
    layout_confirm: Evidence = field(kw_only=True)
    layout_reread: tuple[ReadName, ...] = field(kw_only=True)
    before_write_interval: float = field(kw_only=True)  # seconds, before each write of an assignment and its start

    def accepts(self, offered: SceneOffer, scene: Scene) -> bool:
        """Whether a group can play it: chosen by its code, or uploaded."""
        return (
            scene.code > 0
            and offered.accepts(scene)
            and (offered.by_selector(scene) or (bool(scene.param) and scene.scene_type in self.uploaded_types))
        )
