"""Power-on setting writers for the three-state and memory dialects."""

from .. import load_generated_class
from ..frame import child, serialize_frame

PowerOn = load_generated_class("power_on", "PowerOn")


def setting(value: int) -> bytes:
    root = PowerOn()
    root.body = child(PowerOn.Setting, root)
    root.body.selector = PowerOn.Request.state
    root.body.state = PowerOn.PowerOnState(value)
    return serialize_frame(root)


def boolean_setting(value: int) -> bytes:
    root = PowerOn.BooleanWrite()
    root.body = child(PowerOn.BooleanSetting, root)
    root.body.enabled = value
    return serialize_frame(root)
