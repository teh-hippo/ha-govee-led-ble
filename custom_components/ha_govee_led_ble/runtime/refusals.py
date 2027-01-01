"""Refuse a change the lamp's present state does not allow, before anything is sent."""

from collections.abc import Callable, Sequence

from ..models.product import Resolved
from ..models.refusals import (
    Refusal,
    SectionLevelOnWhite,
    SectionsOfPartOff,
    SettingWhileOff,
    VideoSettingWhileOn,
    white_shown,
)
from . import intents, operations
from .status import FieldKey


class BlockedError(ValueError):
    """The lamp's state refuses the change; the message is for the user."""


def _changed(intent: intents.Intent) -> set[int]:
    """The sections a change goes to."""
    match intent:
        case intents.SegmentColour(groups):
            return {n for segments, _ in groups for n in segments}
        case intents.SegmentColourTemp(segments) | intents.SegmentBrightness(segments):
            return set(segments)
    return set()


def _refused(m: Resolved, rule: Refusal, intent: intents.Intent, shown: Callable[[FieldKey], object]) -> bool:
    match rule, intent:
        case SectionLevelOnWhite(refuses=refuses), intents.SegmentBrightness(segments) if m.sections and m.segments:
            every = [white_shown(shown(("colour", n))) for n in range(1, m.segments + 1)]
            return refuses([every[n - 1] for n in segments if 0 < n <= len(every)], every)
        case SectionsOfPartOff(sections=sections), _:
            changed = _changed(intent)
            return any(shown(("part", part)) is False and changed & set(own) for part, own in sections.items())
        case SettingWhileOff(settings=settings, needs=needs), intents.SetRegister(register):
            return register in settings and shown(needs) == 0
        case VideoSettingWhileOn(setting=setting, switch=switch), intents.VideoIntent():
            registers = (item for item in intent.settings if isinstance(item, intents.VideoRegister))
            asked = next((item.value for item in registers if item.read == setting), None)
            stays_on = shown(f"video_{switch}") is True and getattr(intent, switch) is not False
            return stays_on and asked is not None and asked != shown(setting)
    return False


def allow(m: Resolved, changes: Sequence[intents.Intent], shown: Callable[[FieldKey], object]) -> None:
    """Raise for the first change refused, each judged as the ones before it leave the lamp."""
    if not m.refusals:
        return
    left: dict[FieldKey, object] = {}
    for intent in changes:
        for rule in m.refusals:
            if _refused(m, rule, intent, lambda key: left[key] if key in left else shown(key)):
                raise BlockedError(rule.message)
        if isinstance(intent, intents.PartPower | intents.SegmentColour | intents.SegmentColourTemp):
            left.update(operations.requested_fields(m, intent))  # what a later change in the same action meets
