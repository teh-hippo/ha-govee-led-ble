"""Model checks the type system cannot express."""

import pkgutil
from importlib import import_module

from ..firmware_version import FirmwareVersion
from ..protocol.frame import schema_root
from .catalogue import scenes
from .vocab import ACK, Cap, Match, Model, Read

_SEGMENT_CAPS = {Cap.SEGMENT_RGB, Cap.SEGMENT_BRIGHTNESS, Cap.SEGMENT_COLOR_TEMP}


def models() -> list[Model]:
    """Every MODEL under models/<sku>/."""
    return [
        import_module(f"{__package__}.{info.name}").MODEL
        for info in pkgutil.iter_modules(import_module(__package__).__path__)
        if info.ispkg and not info.name.startswith("_")
    ]


def check(model: Model) -> list[str]:
    errors: list[str] = []
    try:
        root = schema_root(model.schema)
        errors += [
            f"schema has no {name} type" for name in ("Write", "Notify", "UploadBody") if not hasattr(root, name)
        ]
    except (ImportError, AttributeError) as error:
        errors.append(f"schema {model.schema} is not generated: {error}")

    names = [revision.name for revision in model.revisions]
    if len(set(names)) != len(names):
        errors.append("revision names repeat")
    if not model.revisions or model.revisions[-1].match != Match():
        errors.append("last revision must be a catch-all")
    for revision in model.revisions:
        bounds = (*revision.match.fw, *revision.match.hw)
        errors += [f"{revision.name}: bad version {v!r}" for v in bounds if v and FirmwareVersion.parse(v) is None]

    errors += [f"{cap} has no confirmation evidence" for cap in model.caps - set(model.confirm)]
    errors += [
        f"{cap} is confirmed by {read}, which the model cannot read"
        for cap, read in model.confirm.items()
        if read != ACK and read not in model.status.reads
    ]
    # An acknowledgement or a colour-mode echo does not show what each segment renders.
    if model.confirm.get(Cap.SEGMENT_COLOR_TEMP, Read.SEGMENTS) != Read.SEGMENTS:
        errors.append("segment colour temperature must be confirmed by segment pages")

    cmd = model.commands
    if not 2000 <= cmd.kelvin.low < cmd.kelvin.high or cmd.kelvin.high > 9900 or cmd.kelvin.low % 100:
        errors.append("Kelvin range must lie on the companion table")
    if _SEGMENT_CAPS & model.caps and cmd.segments < 1:
        errors.append("segment capabilities need segments")
    if model.status.segment_group_size < 1:
        errors.append("segment group size must be positive")
    if Cap.SCENE in model.caps and model.scenes is None:
        errors.append("scene capability needs a scene axis")
    if Cap.MUSIC in model.caps and model.music is None:
        errors.append("music capability needs a music axis")
    if model.music is not None:
        modes = model.music.modes
        if len({m.slug for m in modes}) != len(modes) or len({m.code for m in modes}) != len(modes):
            errors.append("music mode slugs and codes must be unique")

    if not model.studio_categories <= {"effects", "multi_layered", "advanced"}:
        errors.append("unknown Effect Studio category")

    for axis in filter(None, (model.scenes, *(revision.scenes for revision in model.revisions))):
        try:
            scenes(axis.catalogue)
        except (OSError, ValueError, KeyError) as error:
            errors.append(f"scene catalogue {axis.catalogue}: {error}")
    return errors
