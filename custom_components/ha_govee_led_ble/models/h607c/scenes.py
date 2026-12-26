"""Scenes it stores itself, or composes from an upload."""

from ..catalogue import SceneOperation
from ..scenes import SceneRoute

SCENES = SceneRoute(operations=frozenset({SceneOperation.PLAIN, SceneOperation.COMPOSE}))
