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
After local validation, carry a completed resolution through PR publication, rebase-only merge to `master`, current-master validation and candidate release.
Use [govee-rc](../govee-rc/SKILL.md) to verify the exact published candidate before resolving its issues.
Stop without public mutation when a required check or publication fails.

- **Experimental model:** require owner confirmation of complete working support on its `confirmation_issue` thread.
  Update `SupportQuality.SUPPORTED`, the README row and dependent existing tests.
  Follow [change acceptance](../../../CONTRIBUTING.md#change-and-test-design).
  After the promotion ships in a verified candidate, react to the confirming comment and close the issue.
- **Bug:** confirm the fix is merged and shipped, and the maintainer or operator verifies it.
  An open fix PR must merge and ship first.
  Maintainer-verified bugs need no extra reporter confirmation, comment, reaction or proof.
- **Partial confirmation or new problems:** report the remaining gap and stop for an operator decision.
