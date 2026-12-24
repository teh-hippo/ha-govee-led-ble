"""Durable evidence while a numbered upload may overwrite the last confirmed appearance."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from homeassistant.config_entries import ConfigEntry

from ..runtime.commands import CompiledSubmission
from ..storage import Doc, Document


@asynccontextmanager
async def pending(
    cache: Document,
    entry: ConfigEntry,
    submission: CompiledSubmission,
    number: int | None,
    source: dict[str, Any] | None = None,
) -> AsyncIterator[Doc]:
    if number is None:
        yield {}
        return
    key = entry.entry_id
    previous: Doc | None = None
    marker = {"phase": "pending", "diy_code": number, "source": source}
    outcome: Doc = {"phase": "uncertain"}

    def begin(data: Doc) -> Doc:
        nonlocal previous
        previous = data["devices"].get(key)
        return {**data, "devices": {**data["devices"], key: marker}}

    def settle(data: Doc) -> Doc:
        if data["devices"].get(key) is not marker:
            return data
        devices = dict(data["devices"])
        if submission.attempted:
            devices[key] = {**marker, **outcome}
        elif previous is not None:
            devices[key] = previous
        else:
            del devices[key]
        return {**data, "devices": devices}

    await cache.update(begin)
    completed = False
    try:
        submission.check(entry.runtime_data.resolved)
        yield outcome
        completed = True
    finally:
        if submission.attempted:
            entry.runtime_data.effect_confirmation = None
        if not completed or not submission.attempted or source is None:
            await cache.update(settle)
