"""H60B2 head colours shown from a temperature report."""

from collections.abc import Mapping

from ..product import Reports
from ..section_colour import SectionColour, SectionField, WhiteReport


def _white_sections(white: WhiteReport) -> Mapping[SectionField, object]:
    """A steady temperature report fills every head with its white at full level; pages keep that white."""
    return {
        **Reports.sections_show_white_rgb.show(white),
        **Reports.steady_reply_fills_sections_white.show(white),
    }


WHITE_SECTIONS = SectionColour(_white_sections, only_steady=False)
