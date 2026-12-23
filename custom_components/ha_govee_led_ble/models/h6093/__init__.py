"""H6093 Star Light Projector."""

from .. import status
from ..vocab import (
    EDITOR_ROUTE,
    FLAGGED_COLOUR_QUERY,
    PROJECTOR_POWER,
    PROJECTOR_POWER_QUERY,
    PROJECTOR_SCENE,
    VERSION_READS,
    WHOLE_COLOUR,
    Capability,
    Case,
    Clock,
    ConnectRead,
    Control,
    EffectKind,
    Geometry,
    KelvinRange,
    Model,
    Outcome,
    PolledRead,
    ProtocolId,
    Queries,
    Read,
    Rule,
    SceneOperation,
    Scenes,
    StandardCommands,
    StandardStatus,
    When,
    Writers,
    replace,
)

_ORIGINAL = frozenset({ProtocolId(1, 1)})
_SPLIT_PROJECTOR_IDS = frozenset({ProtocolId(1, 2), ProtocolId(2, 1)})

MODEL = Model(
    sku="H6093",
    protocol_ids=_ORIGINAL | _SPLIT_PROJECTOR_IDS,
    capabilities=frozenset({Capability.POWER, Capability.BRIGHTNESS, Capability.RGB, Capability.SCENE}),
    geometry=Geometry(sections=1),
    effects={EffectKind.PROJECTION: replace(EDITOR_ROUTE, encoding="projection", upload_reply="prefix_status")},
    controls=frozenset(
        {
            Control.PAIRING_PROMPT,
            Control.QUIET_START,
            Control.LOCAL_SOUND_ENABLED,
            Control.LOCAL_SOUND,
            Control.LOCAL_SOUND_PLAYBACK,
            Control.LOCAL_VOLUME,
        }
    ),
    commands=StandardCommands(
        kelvin=KelvinRange(2000, 9000),
        writers=Writers(power=PROJECTOR_POWER, static_colour=WHOLE_COLOUR),
    ),
    status=StandardStatus(
        polled=(
            PolledRead(Read.POWER, Clock.EVERY_POLL),
            PolledRead(Read.BRIGHTNESS, Clock.STATE),
            PolledRead(Read.COLOUR_MODE, Clock.STATE),
        ),
        mode_colour=True,
        queries=Queries(power=PROJECTOR_POWER_QUERY, colour_mode=FLAGGED_COLOUR_QUERY),
    ),
    scenes=Scenes(
        "h6093",
        operations=frozenset({SceneOperation.PLAIN, SceneOperation.NATIVE}),
        native_upload=PROJECTOR_SCENE,
        projector_activation=True,
    ),
    rules=(
        Rule(
            "DreamView laser participation",
            cases=(Case((When(protocol_ids=frozenset({ProtocolId(2, 1)})),), Outcome(controls_dreamview_laser=True)),),
            otherwise=Outcome(controls_dreamview_laser=False),
        ),
        Rule(
            "independent projector palettes",
            cases=(
                Case(
                    (When(protocol_ids=_ORIGINAL),),
                    Outcome(
                        projector_split=False,
                        status_connect=(
                            *VERSION_READS,
                            *status.connection_reads,
                            ConnectRead(Read.PROJECTOR_APPEARANCE, optional=True),
                        ),
                    ),
                ),
                Case(
                    (When(protocol_ids=_SPLIT_PROJECTOR_IDS),),
                    Outcome(projector_split=True, status_connect=(*VERSION_READS, *status.connection_reads)),
                ),
            ),
            otherwise=Outcome(projector_split=None, status_connect=(*VERSION_READS, *status.connection_reads)),
        ),
    ),
)
