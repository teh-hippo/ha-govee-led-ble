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
Stop without public mutation when a required check or merge fails.

- **Experimental model:** require owner confirmation of complete working support on its `confirmation_issue` thread.
  Promote it as [Support status](../../../CONTRIBUTING.md#support-status) says, and meet the [review standards](../../../CONTRIBUTING.md#review-and-change-design).
  Once owner confirmation is complete, use a closing issue reference in the promotion PR; verify the request closed when the PR merged.
  Do not close before the Supported promotion is merged.
- **Bug:** confirm the fix is merged into an exact published release containing the fix, and the maintainer or operator verifies it.
  Maintainer-verified bugs need no extra reporter confirmation, comment, reaction or proof.
- **Partial confirmation or new problems:** report the remaining gap and stop for an operator decision.
