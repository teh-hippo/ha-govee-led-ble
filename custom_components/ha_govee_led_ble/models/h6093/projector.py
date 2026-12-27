"""Projection settings and explicit first-use appearance."""

from collections.abc import Mapping, Sequence
from dataclasses import replace
from functools import partial

from ...protocol.converters import PERCENT_MAX, brightness_percent
from ...protocol.frame import child, parse, parse_exact, parse_partly, rgb_node, schema_root, serialize, serialize_frame
from ...protocol.transport import Upload, fragment_byte_indexed
from ...protocol.writers import parts, standard_commands
from ..actions import Action
from ..appearance import Appearance, LightSource, SourceEdit
from ..catalogue import SceneOperation
from ..product import Setting
from ..scenes import SceneRoute
from ..status import Read
from ..vocab import SwitchSpec
from .status import PROJECTION

Wire = schema_root("h6093")
_MAX_COLOURS = 8


STARS = LightSource("stars", "star_brightness")
AURORA = LightSource("aurora", "aurora_brightness", colour="aurora_rgb")


def observed(data: bytes) -> dict[str, object]:
    body = parse(Wire.ReportedAppearance, data, root=Wire())
    colours = [(rgb.red, rgb.green, rgb.blue) for rgb in body.colours if rgb.red or rgb.green or rgb.blue]
    return {
        "appearance": data,
        "stars": body.stars > 0,
        "star_brightness": brightness_percent(body.star_brightness),
        "aurora": body.aurora > 0,
        "aurora_brightness": brightness_percent(body.brightness),
        "aurora_rgb": colours[0] if len(colours) == 1 else None,
    }


def remembered_observed(data: bytes) -> dict[str, object]:
    body = parse(Wire.Appearance, data, True, root=Wire())
    colours = [(rgb.red, rgb.green, rgb.blue) for rgb in body.coarse.colours]
    return {
        "appearance": data,
        "stars": body.stars > 0,
        "star_brightness": body.star_brightness,
        "aurora": body.aurora > 0,
        "aurora_brightness": body.brightness,
        "aurora_rgb": colours[0] if len(colours) == 1 else None,
    }


def edit(data: bytes, request: SourceEdit, *, expanded: bool = False) -> bytes:
    """The original protocol supplies a complete, freshly editable body; later ones edit the copy last written."""
    body, error = parse_partly(Wire.Appearance, data, expanded, root=Wire())
    if error:
        raise ValueError("invalid projector appearance for editing") from error
    if not 1 <= body.coarse.num_colours <= _MAX_COLOURS or (body.stars and body.star_brightness > PERCENT_MAX):
        raise ValueError("invalid projector appearance for editing")
    stars = request.source == STARS.key
    if stars and request.colour is not None:
        raise ValueError("stars have no colour palette")
    if not request.enabled and not (body.aurora if stars else body.stars):
        raise ValueError("turn off projection instead of disabling the last active source")
    level = (
        request.brightness if request.brightness is not None else (body.star_brightness if stars else body.brightness)
    )
    if request.enabled and not 1 <= level <= PERCENT_MAX:
        raise ValueError("set an explicit projector source brightness")
    length = len(data)
    if stars:
        body.stars, body.star_brightness = int(request.enabled), level
    else:
        body.aurora, body.brightness = int(request.enabled), level
        if request.colour is not None:
            length -= (body.coarse.num_colours - 1) * 3
            body.coarse.num_colours = 1
            body.coarse.colours = [rgb_node(body.coarse, request.colour)]
    return serialize(body, length)


def setting(selector: int, enabled: int) -> bytes:
    command = Wire.Command()
    command.opcode = Wire.CommandOp.projection
    command.body = child(Wire.Setting, command)
    command.body.selector = selector
    command.body.enabled = enabled
    command.body.padding = [0] * 15
    return serialize_frame(command)


def disconnect_speaker() -> bytes:
    command = Wire.Command()
    command.opcode = Wire.CommandOp.disconnect_speaker
    command.body = child(Wire.Empty, command)
    command.body.padding = [0] * 17
    return serialize_frame(command)


def appearance_query() -> bytes:
    query = Wire.AppearanceQuery()
    query.body = child(Wire.AppearanceRequest, query)
    query.body.padding = [0] * 15
    return serialize_frame(query)


_COLOUR_FLOW_PATTERN = 4  # colour flow, not steady: the single blue colour makes it look still


FIRST_BRIGHTNESS = 100


def first_appearance(*, expanded: bool = False) -> bytes:
    root = Wire()
    appearance = child(Wire.Appearance, root, expanded)
    appearance.stars, appearance.star_brightness = 1, 50
    appearance.flicker, appearance.flicker_speed = 0, 50
    appearance.movement, appearance.movement_speed = 0, 50
    appearance.aurora, appearance.aurora_speed, appearance.brightness = 1, 0, 100
    appearance.pattern, appearance.effect_speed = _COLOUR_FLOW_PATTERN, 0
    appearance.opaque_tail = b""
    if expanded:
        appearance.split = 1
    for name in ("coarse", "fine") if expanded else ("coarse",):
        palette = child(Wire.Palette, appearance, expanded)
        if expanded:
            palette.enabled = 1
        palette.num_colours = 1
        palette.colours = [rgb_node(palette, (0, 0, 255))]
        setattr(appearance, name, palette)
    return serialize(appearance, 22 if expanded else 15)


def initialise(*, expanded: bool = False) -> list[bytes]:
    return [
        standard_commands.power(True),
        parts.enable(PROJECTION, True),
        standard_commands.brightness(FIRST_BRIGHTNESS),
        *activate(first_appearance(expanded=expanded)),
    ]


def activate(body: bytes) -> list[bytes]:
    command = Wire.Command()
    command.opcode = Wire.CommandOp.multi
    command.body = child(Wire.Activation, command)
    command.body.subtype = Wire.UploadKind.appearance
    command.body.padding = [0] * 16
    return [*fragment_byte_indexed(command.body.subtype, body), serialize_frame(command)]


def speeds(param: bytes, settings: Sequence[Mapping[str, Sequence[int]]]) -> bytes:
    body = parse_exact(Wire.Scene, param, root=Wire())
    for record, values in zip(body.layers, settings, strict=False):
        layer = record.body
        layer.movement, coarse, fine = values["aurora"]
        flicker, movement = values["stars"]
        if layer.coarse.enabled:
            layer.coarse.speed = coarse
        if hasattr(layer, "fine") and layer.fine.enabled:
            layer.fine.speed = fine
        if layer.flicker:
            layer.flicker_speed = flicker
        if layer.moving:
            # The reference writes the second star value to flicker too.
            layer.flicker_speed = movement
    return serialize(body, len(param))


def scene(param: bytes) -> Upload:
    if not param.startswith(Wire.Scene.marker) or not param[1:]:
        raise ValueError("missing projector scene body")
    parse_exact(Wire.Scene, param, root=Wire())
    return Upload(Wire.UploadKind.scene, param[1:])


INITIALISE = Action(
    "initialise_projector",
    initialise,
    then=(Read.POWER, Read.PARTS, Read.BRIGHTNESS, Read.COLOUR_MODE, Read.APPEARANCE),
    shows={
        "power": True,
        ("part", PROJECTION): True,
        "brightness": FIRST_BRIGHTNESS,
        "mode": ("appearance", None),
    },
    rearranges=True,
)
INITIALISE_SPLIT = replace(INITIALISE, write=partial(initialise, expanded=True))
DISCONNECT_SPEAKER = Action("disconnect_speaker", disconnect_speaker, offered=False)
SWITCHES = {
    name: Setting(
        name,
        writer=partial(setting, selector),
        spec=SwitchSpec(name, visible_default=visible, reported_in=Read.PARTS),
    )
    for name, selector, visible in (
        ("projector_pairing", 2, False),
        ("pairing_prompt", 3, True),
        ("quiet_start", 4, True),
        ("dreamview_laser", 7, True),
    )
}
APPEARANCE = Appearance(
    (STARS, AURORA),
    editable={"power": True, ("part", PROJECTION): True, "mode": ("appearance", None)},
    reads=(Read.POWER, Read.PARTS, Read.COLOUR_MODE),
    query=appearance_query,
    observe=observed,
    edit=edit,
    activate=activate,
)
# Stars, flicker and movement on; aurora green and blue, unsplit.
_UNEDITED = bytes.fromhex("01 64 01 5a 01 5a 01 0a 64 01 32 00 02 00 ff 00 00 00 ff")
# Later protocols do not report their appearance, so edits change the copy last edited, as the reference does.
APPEARANCE_SPLIT = replace(
    APPEARANCE,
    observe=remembered_observed,
    edit=partial(edit, expanded=True),
    remembered=lambda: _UNEDITED,
)

SCENES = SceneRoute(
    operations=frozenset({SceneOperation.PLAIN, SceneOperation.NATIVE}),
    native_upload=scene,
    native_speeds=speeds,
    confirm_start=True,
)
