"""Scenes it stores itself, or composes from an upload."""

from ...protocol.writers.effect_bodies import composed_scene
from ..catalogue import SceneOperation, SceneType
from ..scenes import SceneColours, SceneRoute
from .recolour import COMPOSED_SCENE


def scene_route(before_write_interval: float) -> SceneRoute:
    return SceneRoute(
        scene_formats=frozenset(),
        uploads=True,
        selects_every_scene=False,
        palette_colours=None,
        confirm_start=False,
        upload_reply="status",
        operations=frozenset({SceneOperation.PLAIN, SceneOperation.COMPOSE}),
        compose=composed_scene,
        recolouring=SceneColours(
            offsets=range(0, 331, 30),
            start=0,
            by_type={SceneType.COMPOSE: COMPOSED_SCENE},
        ),
        before_write_interval=before_write_interval,
    )
