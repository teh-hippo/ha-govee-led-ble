"""Versions the bundled Effect Studio panel checks; they match frontend/src/contracts.ts pairwise.

Raise EDITOR_API_VERSION and EDITOR_ASSET_VERSION together, upward only, whenever a payload shape changes.
"""

from typing import Final

from ..effects.compiler import COMPILER_VERSION
from ..effects.content import EFFECT_SCHEMA_VERSION

EDITOR_API_VERSION: Final = 26
EDITOR_ASSET_VERSION: Final = 55
EFFECT_COMPILER_VERSION: Final = COMPILER_VERSION
__all__ = ["EDITOR_API_VERSION", "EDITOR_ASSET_VERSION", "EFFECT_COMPILER_VERSION", "EFFECT_SCHEMA_VERSION"]
