import { expect, it } from "vitest";
import { errorMessage } from "../../src/ui-utils";

it.each([
  ["device_command_rejected", "The light refused the requested operation."],
  ["device_command_unanswered", "The light did not provide the reply needed to complete the operation."],
  ["device_state_unconfirmed", "The light did not confirm the change."],
  ["device_command_timed_out", "The Bluetooth operation timed out."],
  ["device_communication_failed", "Bluetooth communication with the light failed."],
])("renders the observed device outcome for %s without backend details", (code, message) => {
  expect(errorMessage({ code, message: "internal detail" })).toBe(message);
});
