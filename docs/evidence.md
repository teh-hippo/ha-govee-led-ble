# Model evidence

## Start here

Write down what the user did, what happened, and what would tell the likely explanations apart.
Start at the first point where the lamp did something unexpected.
An error during cleanup may have nothing to do with the original failure.

The private guide is `README.md` under the local Git setting `govee.evidenceRoot`.
Keep its location and contents private.  If you cannot find it, ask.
Its route index shows where to look.  Its behaviour catalogue lists what is known for each version, with exceptions.
Before changing something that already works, search closed issues for the SKU and the action.

## Reference code that counts

Only the reference proves how a lamp behaves.
A capture or a real lamp can lead you to our mistake.  It never proves a model done and never casts doubt on the reference.
Our code and tests show what we do, not what is right.

- Use the newest version of the reference that you can follow for each behaviour.
- A model appearing in a list or catalogue does not prove that it can be controlled that way.
- Compare discovery, setup and later advertisements using the same name and manufacturer data.
  Diagnostics show the advertised name and ID (`advertised`) and what we decided from them (`decision`).

### When a lamp seems to disagree

The mistake is ours, in one of three places:

- **Which lamp we think it is:** its name, protocol ID, firmware and hardware, and the page the reference opens for them.
- **What we send:** the bytes, their order and timing, and what the reference sends before them.
- **How we read the reply:** its layout, signs, limits and flags.

Find the mistake.  Until then, record what is unexplained.
Check whether it resembles a known [anomaly](anomalies.md).  Only the owner approves a new one.

### Find the active page

Follow the user's action to the code that runs for that exact [identity](architecture.md#31-identity-and-rules),
including anything that page overrides.

- Code with the right name, a catalogue entry or a similar model is only a lead.
- Separate what happens over Bluetooth from steps that need another connection.
- When two pages accept the same identity, start from the home screen and follow the tap to the page it opens.
  A version check on the other page does not limit this one.
- When a value is read in pages, find how this page decides how many to ask for: its starting value, any override,
  and what it uses when the lamp does not say.
  The number of lights, sections and sections per page can all differ.
  Try no sections, a partly filled page and one page more than the largest installation needs.

### When a shared implementation is missing

If you cannot find the code behind an action, that is a gap in what we can see.  It does not mean the lamp lacks the action.
Before calling it blocked:

1. Start from the code that calls it.  Follow overrides, inherited code and callbacks into other modules.
   Check that the files hold working code, not only names.
2. If the newest version stops at a name, find the newest version that has the code.
   Check that both agree on who calls it, when, with what values, and how the reply is read.
   Look for a changed override or an earlier exit.
   Note which version proves each step.  If the two versions conflict at a step, the older one proves nothing beyond it.
3. Check first connection, reconnection, entering the mode and explicit reads separately.
   For a write, tell apart the lamp's acknowledgement, a value the page only remembers, and a value read back from the lamp.
   Follow a remembered value through an unrelated edit, leaving and re-entering the mode, a reconnect and a change of identity.
4. If a step is still missing, say exactly which one, what you tried, and what would settle it.  Carry on with other work.

## Scope a comparison

Compare both ways: what does the reference offer that we lack, and what do we offer that it lacks?
Trace shared behaviour once, then check in the reference that each lamp and identity uses it.

### Compare operation inventories

List everything the reference's page can do first, including what we lack.  For a new model, do this before writing `describe`.
For each action, note which identity gets it, what is sent, what is read and where you found it.
Note when a similar model does it differently, so nobody copies that model.

Then check:

- **Each value, setting and reply.**  A value in a menu may still be limited when it is sent: check there too.
- **Each feature of a page separately.**  A page can replace one feature and share the rest.
- **Settings tables that cover many models.**  Compare the table with every model at once.
  A difference is only a lead, because the model's own page may replace that setting.
- **Protocol ID, firmware and hardware one at a time.**
- **Version checks.**  Find the check that decides first for this model.  A later check it never reaches does not apply.
- **Names.**  Different names can mean the same action, and lamps can share a command but name its values differently.
  Follow the value, and check each lamp's own names.
- **Editors.**  Check each way of making an effect, including the first value beyond each limit.

Take the bytes a test expects from the reference, never from our output: our writer and reader can share a mistake.
Check byte order in the code that writes each number.

Before undoing an earlier fix, find the case it was made for and test both.
Follow the reference, and say in the PR what was decided before and which case tells the two apart.

### Writes and replies

Sending a command, the lamp acknowledging it and the lamp showing the result are three different events.  Check each.
A report the lamp sends by itself may update what we know without answering a question we are waiting on.

#### How the reference reads a value

Follow the value to where it is used.  Check how signs, limits, flags and unknown values are handled there.
Apply the limits for sending to replies only if the reference does.

### Mode transitions

What changed, what stayed, and what can be put back?
Consider the state beforehand, especially when an edit leaves a value out or the lamp reconnects.
The colour we show is not always one the lamp reported.

### Effects

Creating, importing, uploading, starting and reading back an effect are separate abilities.
An effect's number alone does not say what was uploaded.
Follow the chosen effect from the editor until it plays.
Check which settings are saved with it and which come from the lamp's current state.

## Check for regressions

For problems after an upgrade, compare versions that show whether the fault is new or was always there.
[Historical replay](../tools/rebuild_baseline/README.md#grading-and-retention) shows what changed, not which behaviour is right.
