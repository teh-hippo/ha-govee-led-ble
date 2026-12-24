"""Connection reads and reply layouts selected by a product's observations."""

from dataclasses import replace
from typing import TYPE_CHECKING

from ..protocol.converters import KelvinRange, brightness_percent
from ..protocol.writers import projector, standard_queries
from .status import (
    SEGMENT_READS,
    STANDARD_POLLED,
    ConnectRead,
    InlineMusic,
    PartDialect,
    PolledRead,
    Queries,
    Read,
    SectionColour,
    StandardStatus,
    WholeColourLayout,
    connection_reads,
)

if TYPE_CHECKING:
    from .product import Resolved

_FLAGGED_COMPANIONS = KelvinRange(1000, 10000, palette_aliases=True)

_PARTS = {
    "sources": PartDialect.SOURCE,
    "indexed_palette": PartDialect.INDEXED_PALETTE,
    "indexed_switches": PartDialect.INDEXED,
    "part_switches": PartDialect.DEVICE_INFO,
}
_MUSIC = {
    "single_music": InlineMusic.SINGLE,
    "styled_music": InlineMusic.STYLED,
    "capped_styled_music": InlineMusic.STYLED_CAPPED,
    "style_and_sensitivity": InlineMusic.STYLED_SENSITIVITY,
    "picker_music": InlineMusic.STANDARD_PALETTE,
    "device_style": InlineMusic.DEVICE_STYLE,
}


def _queries(model: Resolved, *, colour_only: bool) -> Queries:
    light = model.light
    settings = {route.name for route in model.setting_operations}
    plain = any(report.name == "plain_mode" for report in model.reports)
    projection = light.power is projector.power
    return Queries(
        power=standard_queries.projection if projection else standard_queries.power,
        colour_mode=standard_queries.colour_mode if plain else standard_queries.flagged_colour_mode,
        segments=standard_queries.colour_segments if colour_only else standard_queries.segments,
        gradual=standard_queries.gradual_early if "early_gradual" in settings else standard_queries.gradual,
        power_on_behaviour=standard_queries.power_on_state
        if "power_return_state" in settings
        else standard_queries.power_on_behaviour,
    )


def _bulk(model: Resolved, names: set[str], *, combined_sections: bool) -> frozenset[Read]:
    domains = set[Read]()
    if "indexed_palette" in names:
        domains.update((Read.POWER_ON_BEHAVIOUR, Read.PARTS, Read.GRADUAL, Read.SEGMENTS))
    if "bulk_parts" in names:
        domains.update((Read.POWER_ON_BEHAVIOUR, Read.PARTS))
    if combined_sections:
        domains.add(Read.SEGMENTS)
        if any(setting.name == "gradual" for setting in model.setting_operations):
            domains.add(Read.GRADUAL)
    return frozenset(domains)


def _schedule(
    model: Resolved, reports: set[str], dialect: PartDialect | None, bulk: frozenset[Read]
) -> tuple[tuple[ConnectRead, ...], tuple[PolledRead, ...], bool]:
    standalone = "sections" in reports and Read.SEGMENTS not in bulk
    reads: tuple[ConnectRead, ...] = connection_reads
    if "gradual" in reports:
        reads = (
            ConnectRead(Read.BRIGHTNESS),
            ConnectRead(Read.GRADUAL, optional=True),
            ConnectRead(Read.POWER),
            ConnectRead(Read.COLOUR_MODE),
        )
    if dialect is PartDialect.INDEXED or "switch_mask" in reports:
        reads = (*reads, ConnectRead(Read.PARTS))
    if standalone:
        reads = (*reads, *SEGMENT_READS)
    if dialect is PartDialect.INDEXED_PALETTE:
        reads = (*reads, ConnectRead(Read.BULK_STATUS))
    if model.product.connection.bulk_connect:
        reads = ()
    if dialect is PartDialect.DEVICE_INFO:
        reads = (*reads, ConnectRead(Read.PARTS))
    if "projection" in reports:
        reads = (*reads, ConnectRead(Read.PROJECTOR_APPEARANCE, optional=True))
    polled: tuple[PolledRead, ...] = STANDARD_POLLED if standalone else STANDARD_POLLED[:-1]
    brightness = model.light.brightness
    omitted: set[Read] = set()
    if not reports.intersection({"mode", "strip_mode", "plain_mode", "static_mode", "scene"}):
        omitted.add(Read.COLOUR_MODE)
    if brightness is None or (brightness.confirm and brightness.confirm.name == "ack"):
        omitted.add(Read.BRIGHTNESS)
    if omitted:
        reads = tuple(step for step in reads if step.read not in omitted)
        polled = tuple(step for step in polled if step.read not in omitted)
    combined_mode = bool(bulk and brightness and brightness.confirm and brightness.confirm.name == "mode")
    if combined_mode:
        reads = (ConnectRead(Read.COLOUR_MODE),)
        polled = tuple(step for step in polled if step.read in {Read.POWER, Read.COLOUR_MODE})
    if optional := model.product.connection.optional_reads:
        reads = tuple(replace(step, optional=True) if step.read in optional else step for step in reads)
    if model.parts and (clock := model.product.connection.part_poll):
        polled = (*polled, PolledRead(Read.PARTS, clock))
    return reads, polled, combined_mode


def bind_reports(model: Resolved) -> StandardStatus:
    from .product import SectionReport  # noqa: PLC0415 - product imports the report binder.

    reports = {source.name: source for source in model.reports}
    if len(reports) != len(model.reports):
        raise ValueError("Duplicate report declaration")
    connection = model.product.connection
    pages = reports.get("sections")
    if pages is not None and not isinstance(pages, SectionReport):
        raise TypeError("Expected a section report")
    dialect = next((_PARTS[name] for name in reports if name in _PARTS), None)
    inline = next((_MUSIC[name] for name in reports if name in _MUSIC), None)
    names = set(reports)
    bulk = _bulk(model, names, combined_sections=bool(pages and pages.combined))
    reads, polled, combined_mode = _schedule(model, names, dialect, bulk)
    colour_layout = None
    if "signed_kelvin" in reports:
        colour_layout = WholeColourLayout.SIGNED_KELVIN
    elif "flagged_colour" in reports:
        colour_layout = WholeColourLayout.FLAGGED
    bars: tuple[tuple[int, ...], ...] = ()
    source_bounds = None
    if pages:
        if pages.white_by:
            bars = tuple(pages.white_by.members.values())
        if pages.white_per_source:
            if dialect is not PartDialect.SOURCE:
                raise ValueError("Source white requires source reports")
            bottom = next(part for part in model.parts if part.key == "bottom")
            if bottom.controls.white is None:
                raise ValueError("Source white requires a white bottom light")
            source_bounds = bottom.controls.white.kelvin.display_bounds
        if pages.white_per_head:
            heads = tuple(part.segments for part in model.parts if part.controls.white)
            if dialect is not PartDialect.INDEXED or heads != tuple((n,) for n in range(1, model.segments + 1)):
                raise ValueError("Head white needs one indexed white control per section")
    light = model.light
    strip = reports.get("strip_mode")
    return StandardStatus(
        brightness_reply=light.brightness.decode if light.brightness else brightness_percent,
        segment_group_size=pages.size if pages else None,
        minimum_page_lights=pages.minimum_lights if pages else None,
        replay_levels_through=pages.replay_levels_through if pages else None,
        source_kelvin_bounds=source_bounds,
        exchange_ends="sources" in reports and bool(reports["sources"].options.get("exchange_ends")),
        companion_kelvin=_FLAGGED_COMPANIONS if "flagged_colour" in reports and light.white else None,
        connect=reads,
        requires_blending=Read.GRADUAL not in connection.optional_reads,
        polled=polled,
        bulk=bulk,
        bulk_partial=combined_mode or connection.bulk_partial,
        bulk_connect=connection.bulk_connect,
        retained_palette=connection.retained_palette,
        reports_light_count=model.refresh_installation,
        mode_colour="colour_if_present" in reports or colour_layout is not None,
        mode_colour_layout=colour_layout,
        reported_kelvin=model.kelvin,
        remapped_mode=bool(strip and strip.arguments[0]),
        legacy_scene_id="legacy_scene" in reports,
        reuse_music_colour=bool(model.music_spec and model.music_spec.start.name == "keep_music_setting"),
        inline_music=inline,
        inline_all_music_colours="external_music" in reports
        and bool(reports["external_music"].options.get("inline_all")),
        mode_pair_colour="paired_colour" in reports,
        section_colour=pages.colour if pages else SectionColour.PAGE,
        kelvin_bars=bars,
        require_numeric_kelvin=bool(light.rgb and light.rgb.options.get("confirm_white")),
        part_dialect=dialect,
        part_mask_reply="switch_mask" in reports,
        queries=_queries(model, colour_only=bool(pages and pages.colour_only)),
    )
