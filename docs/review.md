# Review standard

A review is a second reader proving or refuting a change from evidence.  The reviewer is never the author.
Unproven means rejected.

## When

| Review | Required for |
|---|---|
| **Gate** | Before any shared change: a verb or verb parameter, helper, shared file, declaration field or option, a rename or move of a shared concept, or any edit outside a lamp's folder. |
| **Model** | At the end of work on each model. |
| **Second** | New models, behaviour changes spanning controllers, and [release holds](release-candidates.md#release-holds). |

## Roles

- **Author** supplies the proof below.
- **Reviewer** derives the expected result from the evidence, not the diff.  Default answer: reject.
- **Devil's advocate**, after two rejections of the same proposal: audits both and argues the opposite case.
  If that does not settle it, escalate to the operator.

## Gate proof

1. **Reference.** The behaviour it expresses, traced to the page, method, condition and version.
2. **No existing shape fits.** Each existing verb, helper or option tried, and why it fails.
3. **Right verb.** Its category, its model-independent meaning, and a [name](models.md#names) that says what happens.
4. **Sharing rules.** Shared code stays machinery: no lamp choice, no branching on a kind, family or option, and no
   Home Assistant in models.  See the [sharing rules](architecture.md#what-is-common-and-what-belongs-to-a-model).
5. **Blast radius.** Every lamp using the touched code, with tests showing its bytes and state unchanged or
   intentionally changed.

## Model checklist

- Every reachable route is traced on both sides.  An untraced route is unfinished, never accepted.
- Nothing is offered that the reference lacks.
- The folder reads on its own: every name says what happens without opening shared code.
- No choice the lamp makes lives in shared code.
- Every new shape passed a gate review.
- Tests prove intended behaviour; none only restate a declaration.
- No reference names, methods or private paths in code, tests or commits.

## Verdict

`ACCEPT`, `ACCEPT WITH CHANGES` (each change listed) or `REJECT` (the failing point and the missing proof).
State anything still uncertain and which conclusion depends on it.
