"""Content of the effects whose bodies are a lamp's own."""

from collections.abc import Mapping
from typing import Any

from ..models.editing import EffectError, OwnBody, integer
from ..models.product import Resolved

_WORD = 0xFFFF


def decode(model: Resolved, content: Mapping[str, Any], *, scene: bool = False) -> OwnBody:
    """The body of saved native content: a scene needs only its family's route; authored content also the lamp's
    permission for the family's body format."""
    family = model.native_families.get(integer(content, "family", 0, _WORD))
    if family is None or family.read is None or not (scene or family.body in model.effects):
        raise EffectError("native effect family is not supported by this identity")
    return family.read(model, {key: value for key, value in content.items() if not scene or key != "template"})


def content(
    body: OwnBody,
    family: int,
    template: Mapping[str, int] | None = None,
    speed: int | None = None,
    *,
    preset_id: int | None = None,
) -> dict[str, Any]:
    saved = {"kind": body.kind, "family": family, **body.content()}
    source = {"preset_id": preset_id, "template": template and dict(template), "speed_index": speed}
    return saved | {key: value for key, value in source.items() if key in saved}
