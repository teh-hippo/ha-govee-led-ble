# Review standard

A review is a second reader proving or refuting a change from evidence.  The reviewer is never the author.
Unproven means rejected.

## When

| Review | Required for |
|---|---|
| **Gate** | Adding or renaming shared vocabulary (verb, verb parameter, declaration field, option) or changing what shared code does for the lamps using it. |
| **Model** | After changing a model's folder. |
| **Second** | New models and behaviour changes spanning controllers. |

## Self-review

The author does this before calling any change finished, reading the whole diff rather than recalling it.

1. **Lamp choices.**  For each changed line in shared code, name the lamp fact it relies on.  If another lamp could
   answer differently, move it to the lamps.  Look for defaults, fallbacks, limits, lamp names and tests on a kind or option.
2. **Every lamp.**  List the lamps using the touched code.  Show each one's bytes and state are unchanged, or trace the
   change to the reference.
3. **Studio.**  Limits, starting values and choices in `frontend/` come from the catalogue, not from the editor.
   Nothing depends on the model's name, or on the name of an effect or setting.
4. **Reach.**  Search for the same fault in every other lamp, identity and editor.  Repeat until a full pass finds none.
5. **Leftovers.**  Remove unused options, helpers, tests and documentation the change replaced.
6. **Checks.**  Run all of `make check` after the last edit.  Report what failed, was skipped or is untraced.

Self-review never replaces a gate, model or second review.

## Roles

- **Author** supplies the proof below.
- **Reviewer** derives the expected result from the evidence, not the diff.  Default answer: reject.

After two rejections of the same proposal, escalate to the operator.

## Gate proof

1. **Reference.** The behaviour it expresses, traced to the page, method, condition and version.
2. **No existing shape fits.** Each existing verb, helper or option tried, and why it fails.
3. **Right verb.** Its category, its model-independent meaning, and a [name](models.md#names) that says what happens.
4. **Sharing rules.** The change follows the [sharing rules](architecture.md#what-is-common-and-what-belongs-to-a-model).
5. **Blast radius.** Every lamp using the touched code, with tests showing its bytes and state unchanged or
   intentionally changed.

## Model checklist

Check the model against the [agent rules for models and shared code](../AGENTS.md#models-and-shared-code),
the [test rules](../CONTRIBUTING.md#tests) and the [public communication rules](../AGENTS.md#public-communication).
Every new shape passed a gate review.

## Verdict

`ACCEPT`, `ACCEPT WITH CHANGES` (each change listed) or `REJECT` (the failing point and the missing proof).
State anything still uncertain and which conclusion depends on it.
