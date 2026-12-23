"""H6125 and H6127 controller selection, independent of section count and music writer."""

from .vocab import (
    EARLY_COMMANDS,
    BrightnessRegister,
    Case,
    Outcome,
    ProtocolId,
    Rule,
    When,
    Writers,
    brightness_percent,
)

TEN_THREE = frozenset({ProtocolId(10, 3)})
SHARED_PAGE = (When("1.03.01"), When(protocol_ids=TEN_THREE))
_REGISTER = BrightnessRegister(6, 254)

brightness = Rule(
    "the shared brightness slider uses percentages outside 1.x hardware",
    cases=(
        Case(
            (
                When("1.03.01", hardware_below="1.00.00"),
                When("1.03.01", "2.00.00"),
                When(hardware_below="1.00.00", protocol_ids=TEN_THREE),
                When(hardware_at_least="2.00.00", protocol_ids=TEN_THREE),
            ),
            Outcome(
                commands_brightness=brightness_percent,
                status_brightness_reply=brightness_percent,
                commands_writers_brightness=Writers().brightness,
            ),
        ),
    ),
    otherwise=Outcome(
        commands_brightness=_REGISTER.to_wire,
        status_brightness_reply=_REGISTER.from_wire,
        commands_writers_brightness=EARLY_COMMANDS.brightness,
    ),
)
