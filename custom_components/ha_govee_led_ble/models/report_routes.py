"""Connection reads and reply layouts selected by a product's observations."""

from collections.abc import Callable, Mapping
from dataclasses import replace
from typing import TYPE_CHECKING, cast

from ..protocol.writers import standard_queries
from .status import (
    ConnectRead,
    PartStatus,
    PolledRead,
    Queries,
    ReadName,
    StandardStatus,
)
from .vocab import Register

if TYPE_CHECKING:
    from .product import Observation, Resolved, SectionReport


def _queries(model: Resolved, pages: SectionReport | None) -> Queries:
    from .product import ModeReport  # noqa: PLC0415 - product imports the report binder.

    def query(register: Register) -> Callable[[], bytes] | None:
        setting = model.setting(register)
        return setting.query if setting else None

    mode = next((report for report in model.reports if isinstance(report, ModeReport)), None)
    return Queries(
        colour_mode=None
        if mode is None
        else standard_queries.flagged_colour_mode
        if mode.flagged
        else standard_queries.colour_mode,
        segments=None
        if pages is None
        else standard_queries.colour_segments
        if pages.colour_only
        else standard_queries.segments,
        gradual=query(Register.GRADUAL),
        power_on_behaviour=query(Register.POWER_ON_BEHAVIOUR),
    )


def _schedule(
    model: Resolved, reports: Mapping[str, Observation], parts: PartStatus
) -> tuple[tuple[ConnectRead, ...], tuple[PolledRead, ...]]:
    if (order := reports.get("on_connect")) is None or (kept := reports.get("polled")) is None:
        raise ValueError(f"{model.sku} does not state what it reads on connection and polls")
    reads = (*cast(tuple[ConnectRead, ...], order.arguments), *parts.connect)
    polled = cast(tuple[PolledRead, ...], kept.arguments)
    if optional := model.product.connection.optional_reads:
        reads = tuple(replace(step, optional=True) if step.read in optional else step for step in reads)
    return reads, polled


def _either_way(reads: tuple[ReadName, ...]) -> Callable[[bool], tuple[ReadName, ...]]:
    def refresh(_on: bool) -> tuple[ReadName, ...]:
        return reads

    return refresh


def bind_reports(model: Resolved) -> StandardStatus:
    from .product import BulkReport, ModeReport, MusicReport, SectionReport  # noqa: PLC0415 - product imports the report binder.

    reports = {source.name: source for source in model.reports}
    if len(reports) != len(model.reports):
        raise ValueError("Duplicate report declaration")
    connection = model.product.connection
    pages = reports.get("sections")
    if pages is not None and not isinstance(pages, SectionReport):
        raise TypeError("Expected a section report")
    music = reports.get("music")
    if music is not None and not isinstance(music, MusicReport):
        raise TypeError("Expected a music report")
    parts = model.declared_part_status
    bulk = reports.get("bulk")
    if bulk is not None and not isinstance(bulk, BulkReport):
        raise TypeError("Expected a combined read report")
    reads, polled = _schedule(model, reports, parts)
    light = model.light
    if (bulk is not None or bool(connection.bulk_connect)) != (light.combined_power_is_on is not None):
        raise ValueError(f"{model.sku} must state combined_power_is_on exactly when it has a combined read")
    mode = reports.get("mode")
    power_refresh = connection.power_refresh
    if (after := reports.get("after_power_change")) is not None:
        power_refresh = _either_way(cast(tuple[ReadName, ...], after.arguments))
    return StandardStatus(
        read_music=music.read if music else None,
        brightness_reply=light.brightness.scale.from_wire,
        segment_group_size=pages.size if pages else None,
        segment_group_grows_to=pages.grows_to if pages else None,
        connect=reads,
        polled=polled,
        power_refresh=power_refresh,
        bulk=bulk.reads if bulk else (),
        bulk_partial=bulk is not None and bulk.partial,
        bulk_connect=connection.bulk_connect,
        reports_light_count="light_count" in reports,
        reads_unasked="nothing_unasked" not in reports,
        level_zero_shows=cast(int, zero.arguments[0]) if (zero := reports.get("section_level_zero_shows")) else None,
        reported_whites=model.kelvin,
        unused_modes=mode.unused if isinstance(mode, ModeReport) else frozenset(),
        section_colour=pages.colour if pages else None,
        sections_shown=pages.shown if pages else None,
        part_status=parts,
        part_mask_reply="switch_mask" in reports,
        queries=_queries(model, pages),
    )
