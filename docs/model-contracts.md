# Model implementation contracts

Rules for turning behaviour [proven from the reference](evidence.md) into declarations.
The fields themselves are defined in `models/`.

## Status and confirmation

- Every folder states `identity_reads`, with only the extra reads its rules need.
  A read is optional only where the reference goes on without a reply.
- Read only values we use.
- Prefer confirming a write with a read the lamp answers.  Use an acknowledgement where the reference never reads the value
  or where a read costs too much.
- The section colour policy says what a colour temperature reported for the whole lamp does to the colours its sections report.
  Never infer a brightness or a successful write from a temperature's RGB.
- `UntilMoreArrive` is only for a lamp in [anomalies](anomalies.md).

## DreamView and parts

- Reading a group's video switch does not switch the group on.
  A connection status does not prove which member it is, or that it is there.
- Declare a part only for a physically separate light the reference switches by itself.
- Where one command carries every part's switch, read them all first and refuse unknown ones.
- A command that swaps bars is sent once, always followed by a refresh, and never repeated when unanswered.

## Video

- The lamp's delays and detections limit what a user asks for, not what the lamp may report.
- Where a command repeats every picture setting, a partial change needs a fresh reply first.
- Where a message carries bytes we do not set, read them before each write.  Without them, stop.
- For a slow action, an acknowledgement is not completion.

## Messages

- Sending, reading and confirming are separate choices for each operation.
- In a `.ksy`, `write` holds what the model may send and `notify` what the lamp sends unasked.
  Keep unknown bytes as `unknown_*`, without invented checks.  Never edit `protocol/generated/`.
- A writer does not establish the matching [reply](evidence.md#writes-and-replies), and reading a colour does not establish
  that it can be restored.
- Start an uploaded effect only after the lamp accepts the upload.

## Effects and music

- Two effects can be uploaded the same way and still have different contents.
- Authored layers are sent as they are.  Studio keeps them within the lamp's stated limits.
- A saved template keeps its settings, not its layers.
- Do not infer a reply's layout from an upload number, or a scene's number from a preset ID.
- Scene groups are read before every write.  If the layout changed, refuse.
- Music names and numbers are unique within a lamp.  The same number can mean something else on another.
