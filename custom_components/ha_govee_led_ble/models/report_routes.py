"""Connection reads and reply layouts selected by a product's observations."""

from collections.abc import Callable, Mapping
from dataclasses import replace
from typing import TYPE_CHECKING, cast

from ..protocol.converters import brightness_percent
from ..protocol.writers import standard_queries
from .music_replies import described_music
from .status import (
    SEGMENT_READS,
    STANDARD_POLLED,
    ConnectRead,
    PartStatus,
    PolledRead,
    Queries,
    Read,
    ReadName,
    StandardStatus,
    connection_reads,
)
from .vocab import ACK, Capability, Register

if TYPE_CHECKING:
    from .product import Observation, Resolved


def _queries(model: Resolved, *, colour_only: bool) -> Queries:
    from .product import ModeReport  # noqa: PLC0415 - product imports the report binder.

    def query(register: Register, shared: Callable[[], bytes]) -> Callable[[], bytes]:
        setting = model.setting(register)
        return setting.query if setting and setting.query else shared

    flagged = all(report.flagged for report in model.reports if isinstance(report, ModeReport))
    return Queries(
        colour_mode=standard_queries.flagged_colour_mode if flagged else standard_queries.colour_mode,
        segments=standard_queries.colour_segments if colour_only else standard_queries.segments,
        gradual=query(Register.GRADUAL, standard_queries.gradual),
        power_on_behaviour=query(Register.POWER_ON_BEHAVIOUR, standard_queries.power_on_behaviour),
    )


def _bulk(model: Resolved, parts: PartStatus, *, combined_sections: bool) -> frozenset[ReadName]:
    domains = set(parts.bulk)
    if combined_sections:
        domains.add(Read.SEGMENTS)
        if model.setting(Register.GRADUAL):
            domains.add(Read.GRADUAL)
    return frozenset(domains)


def _schedule(
    model: Resolved, reports: Mapping[str, Observation], parts: PartStatus, bulk: frozenset[ReadName]
) -> tuple[tuple[ConnectRead, ...], tuple[PolledRead, ...], bool]:
    standalone = "sections" in reports and Read.SEGMENTS not in bulk
    order = reports.get("on_connect")
    reads = cast(tuple[ConnectRead, ...], order.arguments) if order else connection_reads
    if parts.individual or "switch_mask" in reports:
        reads = (*reads, ConnectRead(Read.PARTS, optional=False, unless_known=False))
    if standalone:
        reads = (*reads, *SEGMENT_READS)
    if model.product.connection.bulk_connect:
        reads = ()
    reads = (*reads, *parts.connect)
    if model.appearance and not model.appearance.remembered:
        reads = (*reads, ConnectRead(Read.APPEARANCE, optional=True, unless_known=False))
    polled: tuple[PolledRead, ...] = STANDARD_POLLED if standalone else STANDARD_POLLED[:-1]
    if (kept := reports.get("polled")) is not None:
        polled = cast(tuple[PolledRead, ...], kept.arguments)
    confirmed = model.evidence(Capability.BRIGHTNESS)
    omitted: set[ReadName] = set()
    if reports.keys().isdisjoint({"mode", "static_mode", "scene"}):
        omitted.add(Read.COLOUR_MODE)
    if confirmed in (None, ACK):
        omitted.add(Read.BRIGHTNESS)
    if omitted:
        reads = tuple(step for step in reads if step.read not in omitted)
        polled = tuple(step for step in polled if step.read not in omitted)
    combined_mode = bool(bulk) and confirmed == Read.COLOUR_MODE
    if combined_mode:
        reads = (ConnectRead(Read.COLOUR_MODE, optional=False, unless_known=False),)
        polled = tuple(step for step in polled if step.read in {Read.POWER, Read.COLOUR_MODE})
    if optional := model.product.connection.optional_reads:
        reads = tuple(replace(step, optional=True) if step.read in optional else step for step in reads)
    if model.parts and (clock := model.product.connection.part_poll):
        polled = (*polled, PolledRead(Read.PARTS, clock))
    return reads, polled, combined_mode


def _either_way(reads: tuple[ReadName, ...]) -> Callable[[bool], tuple[ReadName, ...]]:
    def refresh(_on: bool) -> tuple[ReadName, ...]:
        return reads

    return refresh


def bind_reports(model: Resolved) -> StandardStatus:
    from .product import ModeReport, MusicReport, SectionReport  # noqa: PLC0415 - product imports the report binder.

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
    bulk = _bulk(model, parts, combined_sections=bool(pages and pages.combined))
    reads, polled, combined_mode = _schedule(model, reports, parts, bulk)
    light = model.light
    mode = reports.get("mode")
    power_refresh = connection.power_refresh
    if (after := reports.get("after_power_change")) is not None:
        power_refresh = _either_way(cast(tuple[ReadName, ...], after.arguments))
    return StandardStatus(
        read_music=music.read if music else described_music,
        brightness_reply=light.brightness.decode if light.brightness else brightness_percent,
        segment_group_size=pages.size if pages else None,
        minimum_page_lights=pages.minimum_lights if pages else None,
        connect=reads,
        requires_blending=Read.GRADUAL not in connection.optional_reads,
        polled=polled,
        power_refresh=power_refresh,
        bulk=bulk,
        bulk_partial=combined_mode or connection.bulk_partial,
        bulk_connect=connection.bulk_connect,
        reports_light_count="light_count" in reports,
        reads_unasked="nothing_unasked" not in reports,
        reported_kelvin=model.kelvin,
        unused_modes=mode.unused if isinstance(mode, ModeReport) else frozenset(),
        section_colour=pages.colour if pages else None,
        sections_shown=pages.shown if pages else None,
        part_status=parts,
        part_mask_reply="switch_mask" in reports,
        queries=_queries(model, colour_only=bool(pages and pages.colour_only)),
    )
