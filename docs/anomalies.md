# Anomalies

The reference is right, and we follow it.  An anomaly is a lamp whose behaviour we have proved but cannot yet explain.
We assume the missing piece is ours.  Every entry is an open question, not a fault in the reference.

## Hard proof

An entry needs all four:

1. Raw packets from a real lamp, with its exact protocol ID, hardware and firmware.
2. Known values that we set first, so the packets can be read only one way.
3. A complete trace of the reference, repeated independently, that finds no explanation.
4. The owner's approval.

A user report, a test, an agent's notes or a lamp that looks right is a lead, not proof.

**Agents never add, widen or change an entry.**  Show the owner the proof and stop.

An entry covers only the versions captured.  The lamp's folder names the entry beside the rule it allows.
Remove both once the behaviour is explained or the reference handles it.

## If another lamp shows the same signs

Tell the owner which entry it resembles, and collect the proof above for that lamp.
A match is a reason to look, never a reason to copy the rule to another model or version.

## Entries

### H618A sends four sections per page

A strip of lights reports the colour and brightness of each section, three or four sections to a message.
The reference reads H618A as three in each message.  However, this H618A sends four.

| | |
|---|---|
| Lamp | H618A, protocol 3/1, hardware 3.08.01, firmware 1.00.11 |
| Reference | Reads three sections from each page, on every version of this lamp |
| Lamp sends | Four sections on each page |
| What we do | Read four on this version.  Any other H618A starts at three and switches by itself, as below |
| Proof | Packets captured on 2026-12-31, in `test_h618a_reads_the_four_sections_a_real_lamp_sent_per_page` |
| Explanation | Unknown.  Best thought: the reference does not yet list this version among the lamps that send four |

**Signs on another lamp.**  It is read as three sections per page, and after setting every section to a different colour:

- the first three sections read back correctly, then the colours are out of place;
- sections 4, 8, 12 and every fourth one after are missing;
- the last sections read back as black or off.

The lamp looks right until something writes those colours back to it.  **Effect Off** does.

**How another H618A switches.**  It is read as three until a message carries a fourth section.  If the fifth message
is then empty, the lamp sends four: we read the sections again as four, until Home Assistant restarts or its versions
change.  If the fifth message has colours, we keep reading three.  Only a routine read decides this, never a command.

**What gets reported.**  Every lamp that is a strip of lights and is read as three logs a warning when a fourth section
arrives, and adds the message to its diagnostics.  Only H618A ever switches.  For example:

> H618A (protocol 3/1, hardware 3.08.02, firmware 1.00.12) sent more than 3 sections in a message.  Now reading 4.
> Please report this.  Message: aaa501…

**To confirm it,** set every section to a different colour and capture the raw `AA A5` replies.
Each section takes four bytes, starting at the fourth byte of the reply: its brightness, red, green and blue.
On page 1, bytes 16 to 19 then hold section 4's colour.  On a lamp that sends three, section 4 starts page 2.
