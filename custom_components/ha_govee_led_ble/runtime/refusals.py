"""Refuse a change made by hand that the lamp's present state does not allow, before anything is sent.

A whole look (a Studio effect, a replay, Effect Off) is never refused, so only entities and actions ask.
"""

from collections.abc import Callable, Sequence

from ..models.product import Resolved
from ..models.refusals import (
    Refusal,
    SectionLevelOnWhite,
    SectionsOfPartOff,
    SettingWhileOff,
    white_shown,
)
from . import intents, operations
from .status import FieldKey


class BlockedError(Exception):  # no handler for a bad value may take it
    """The lamp's state refuses the change; the message is for the user."""


def _changed(intent: intents.Intent) -> set[int]:
    """The sections a change goes to."""
    match intent:
        case intents.SegmentColour(groups):
            return {n for segments, _ in groups for n in segments}
        case intents.SegmentColourTemp(segments) | intents.SegmentBrightness(segments):
            return set(segments)
    return set()


def _held(rule: SectionsOfPartOff, shown: Callable[[FieldKey], object]) -> set[int]:
    """The sections of the rule's parts that are off."""
    return {n for part, own in rule.sections.items() if shown(("part", part)) is False for n in own}


def _refused(m: Resolved, rule: Refusal, intent: intents.Intent, shown: Callable[[FieldKey], object]) -> bool:
    match rule, intent:
        case SectionLevelOnWhite(refuses=refuses), intents.SegmentBrightness(segments) if m.sections and m.segments:
            every = [white_shown(shown(("colour", n))) for n in range(1, m.segments + 1)]
            return refuses([every[n - 1] for n in segments if 0 < n <= len(every)], every)
        case SectionsOfPartOff(), _:
            # Only a change with nowhere lit to go: this rule's part is among the off ones it names.
            changed = _changed(intent)
            held = [_held(other, shown) for other in m.refusals if isinstance(other, SectionsOfPartOff)]
            return bool(changed & _held(rule, shown)) and changed <= set().union(*held)
        case SettingWhileOff(settings=settings, needs=needs), intents.SetRegister(register):
            return register in settings and shown(needs) == 0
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
        elif isinstance(intent, intents.Power) and intent.on:
            left.update({("part", part.enable): None for part in m.parts})  # not known until the lamp says
