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
An owner report on a published candidate counts; no stable release is required for promotion.
Before publishing a promotion PR, verify that its base branch contains the implementation the owner tested.
If it exists only on a development branch, retain the report and defer promotion on `master` until integration.
Obtain approval for PR publication and rebase-only merge.
If checks or merge fail, stop before further public changes.

- **Experimental model:** assess the `confirmation_issue` thread using [Support status](../../../CONTRIBUTING.md#support-status).
  Follow the [review standards](../../../CONTRIBUTING.md#review-and-change-design).
  Once owner confirmation is complete, use a closing issue reference in the promotion PR; verify the request closed when the PR merged.
  Do not close before the Supported promotion is merged.
- **Bug:** confirm the fix is merged into an exact published release containing the fix, and the maintainer or operator verifies it.
  Maintainer-verified bugs need no extra reporter confirmation, comment, reaction or proof.
- **Unclear confirmation:** keep the request open and identify the specific clarification needed.
  Track reported defects separately under [issue policy](../../../CONTRIBUTING.md#requesting-support-or-suggesting-fixes).
