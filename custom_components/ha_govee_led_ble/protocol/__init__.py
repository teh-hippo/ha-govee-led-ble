"""Bytes on the wire: shared Kaitai blocks, their writers, framing, encryption and advertisements.

Keep this module to the loader: the modules below import it, so re-exporting them here would make a cycle.
"""

from importlib import import_module
from typing import Any


def load_generated_class(module_name: str, class_name: str) -> Any:
    return getattr(import_module(f"{__package__}.generated.{module_name}"), class_name)
