"""Classify operation failures at the runtime boundary without surfacing exception details."""

from bleak.exc import BleakError

from .runtime.commands import (
    CalibrationUncertainError,
    DeviceCommandError,
    LampOffError,
    RejectedError,
    RemoteNotPairedError,
    UnansweredError,
)


def command_error_key(err: DeviceCommandError, fallback: str = "device_command_failed") -> str:
    if isinstance(err, CalibrationUncertainError):
        return "calibration_uncertain"
    if isinstance(err, LampOffError):
        return "remote_needs_lamp_on"
    if isinstance(err, RemoteNotPairedError):
        return "remote_not_paired"
    if isinstance(err, RejectedError):
        return "device_command_rejected"
    if isinstance(err, UnansweredError):
        return "device_command_unanswered"
    if isinstance(err.__cause__, TimeoutError):
        return "device_command_timed_out"
    if isinstance(err.__cause__, BleakError):
        return "device_communication_failed"
    return fallback
