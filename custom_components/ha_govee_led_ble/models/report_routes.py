"""Connection reads and reply layouts selected by a product's observations."""

from dataclasses import replace
from typing import TYPE_CHECKING, cast

from ..protocol.converters import KelvinRange, brightness_percent
from ..protocol.writers import standard_queries
from .part_status import INDIVIDUAL_SWITCHES
from .status import (
    SEGMENT_READS,
    STANDARD_POLLED,
    ConnectRead,
    InlineMusic,
    PairKelvin,
    PartStatus,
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

_MUSIC = {
    "single_music": InlineMusic.SINGLE,
    "styled_music": InlineMusic.STYLED,
    "style_and_sensitivity": InlineMusic.STYLED_SENSITIVITY,
    "picker_music": InlineMusic.STANDARD_PALETTE,
    "device_style": InlineMusic.DEVICE_STYLE,
}


def _queries(model: Resolved, *, colour_only: bool) -> Queries:
    light = model.light
    settings = {route.name for route in model.setting_operations}
    flagged = all(report.options.get("flagged", True) for report in model.reports if report.name == "mode")
    return Queries(
        power=light.power_query or standard_queries.power,
        colour_mode=standard_queries.flagged_colour_mode if flagged else standard_queries.colour_mode,
        segments=standard_queries.colour_segments if colour_only else standard_queries.segments,
        gradual=standard_queries.gradual_early if "early_gradual" in settings else standard_queries.gradual,
        power_on_behaviour=standard_queries.power_on_state
        if "power_return_state" in settings
        else standard_queries.power_on_behaviour,
    )


def _bulk(model: Resolved, parts: PartStatus, *, combined_sections: bool) -> frozenset[Read]:
    domains = set(parts.bulk)
    if combined_sections:
        domains.add(Read.SEGMENTS)
        if any(setting.name == "gradual" for setting in model.setting_operations):
            domains.add(Read.GRADUAL)
    return frozenset(domains)


def _schedule(
    model: Resolved, reports: set[str], parts: PartStatus, bulk: frozenset[Read]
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
    if parts.individual or "switch_mask" in reports:
        reads = (*reads, ConnectRead(Read.PARTS))
    if standalone:
        reads = (*reads, *SEGMENT_READS)
    if model.product.connection.bulk_connect:
        reads = ()
    reads = (*reads, *parts.connect)
    if model.appearance:
        reads = (*reads, ConnectRead(Read.PROJECTOR_APPEARANCE, optional=True))
    polled: tuple[PolledRead, ...] = STANDARD_POLLED if standalone else STANDARD_POLLED[:-1]
    brightness = model.light.brightness
    omitted: set[Read] = set()
    if not reports.intersection({"mode", "strip_mode", "static_mode", "scene"}):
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
    parts = INDIVIDUAL_SWITCHES if "indexed_switches" in reports else model.declared_part_status
    inline = next((_MUSIC[name] for name in reports if name in _MUSIC), None)
    if inline is InlineMusic.STYLED and reports["styled_music"].options.get("capped"):
        inline = InlineMusic.STYLED_CAPPED
    names = set(reports)
    bulk = _bulk(model, parts, combined_sections=bool(pages and pages.combined))
    reads, polled, combined_mode = _schedule(model, names, parts, bulk)
    colour_layout = None
    if "signed_kelvin" in reports:
        colour_layout = WholeColourLayout.SIGNED_KELVIN
    elif "flagged_colour" in reports:
        colour_layout = WholeColourLayout.FLAGGED
    bars: tuple[tuple[int, ...], ...] = ()
    if pages:
        if pages.white_by:
            bars = tuple(pages.white_by.members.values())
        if pages.white_per_head:
            heads = tuple(part.segments for part in model.parts if part.controls.white)
            if not parts.individual or heads != tuple((n,) for n in range(1, model.segments + 1)):
                raise ValueError("Head white needs one indexed white control per section")
    light = model.light
    strip = reports.get("strip_mode")
    return StandardStatus(
        brightness_reply=light.brightness.decode if light.brightness else brightness_percent,
        segment_group_size=pages.size if pages else None,
        minimum_page_lights=pages.minimum_lights if pages else None,
        replay_levels_through=pages.replay_levels_through if pages else None,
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
        reuse_music_colour=bool(model.music_spec and model.music_spec.start.options.get("keeps_setting")),
        inline_music=inline,
        inline_all_music_colours="external_music" in reports
        and bool(reports["external_music"].options.get("inline_all")),
        pair_kelvin=cast(PairKelvin, pair.arguments[0]) if (pair := reports.get("paired_colour")) else None,
        section_colour=pages.colour if pages else SectionColour.PAGE,
        kelvin_bars=bars,
        require_numeric_kelvin=bool(light.rgb and light.rgb.options.get("confirm_white")),
        part_status=parts,
        part_mask_reply="switch_mask" in reports,
        queries=_queries(model, colour_only=bool(pages and pages.colour_only)),
    )
