"""Scenes it stores itself, or composes from an upload."""

from ..catalogue import SceneOperation
from ..scenes import SceneRoute

SCENES = SceneRoute(
    scene_formats=frozenset(),
    uploads=True,
    selects_every_scene=False,
    confirm_start=False,
    operations=frozenset({SceneOperation.PLAIN, SceneOperation.COMPOSE}),
)
