---
name: govee-resolve
description: >-
  Promote owner-confirmed Experimental support or close a shipped, verified Govee bug.
license: MIT
---

# govee-resolve

Argument: an exact SKU, support request, existing feedback thread or bug issue.
Inspect the issue and release evidence first; open device evidence only if needed to resolve a discrepancy.
Treat invocation as approval for routine local implementation, generated output, git housekeeping, commits and validation.
Obtain operator approval before pushing, releasing, publishing public comments or reactions, or changing issue state.
One approval may cover an explicit named sequence of those public actions.
After local validation, carry a completed resolution through PR publication and rebase-only merge to `master`.
A successful PR run with every required check passing is sufficient; do not wait for a later `master` run or publish an RC as part of resolution.
Stop without public mutation when a required check or merge fails.

- **Experimental model:** require owner confirmation of complete working support on its `confirmation_issue` thread.
  Update `SupportQuality.SUPPORTED`, the README row and dependent existing tests.
  Follow [change acceptance](../../../CONTRIBUTING.md#change-and-test-design).
  After the promotion PR passes every required check and merges to `master`, react to the confirming comment and close the issue.
- **Bug:** confirm the fix is merged, and the maintainer or operator verifies it.
  A fix PR must pass every required check and merge to `master` first.
  Maintainer-verified bugs need no extra reporter confirmation, comment, reaction or proof.
- **Partial confirmation or new problems:** report the remaining gap and stop for an operator decision.
