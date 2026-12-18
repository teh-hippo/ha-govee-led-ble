---
name: govee-resolve
description: >-
  Close a shipped, verified Govee bug or a shipped new-model request.
license: MIT
---

# govee-resolve

Argument: an exact SKU, support request or bug issue.
Inspect the issue and release evidence first; open device evidence only if needed to resolve a discrepancy.
Treat invocation as approval for routine local implementation, generated output, git housekeeping, commits and validation.
Obtain operator approval before pushing, releasing, publishing public comments or reactions, or changing issue state.
One approval may cover an explicit named sequence of those public actions.
If checks or merge fail, stop before further public changes.

- **Model request:** confirm the model is listed on `master` and shipped in a published candidate, following [Adding a model](../../../CONTRIBUTING.md#adding-a-model).
  Verify the request closed when its PR merged; otherwise close it with a link to that candidate.
- **Bug:** confirm the fix is merged into an exact published release containing the fix, and the maintainer or operator verifies it.
  Maintainer-verified bugs need no extra reporter confirmation, comment, reaction or proof.
- **Unclear report:** keep the issue open and identify the specific clarification needed.
  Track reported defects separately under [issue policy](../../../CONTRIBUTING.md#requesting-support-or-suggesting-fixes).
