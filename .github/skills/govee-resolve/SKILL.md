---
name: govee-resolve
description: Verify Govee issue resolution and close only on explicit approval.
license: MIT
---

# govee-resolve

Look at the exact SKU or issue and what was released for it.  If asked whether an issue can close, recommend; do not close it.
Get approval for each issue to close, and for any public text or reaction.

- **Model request:** check it closed with the [adding PR](../../../CONTRIBUTING.md#adding-a-model).
  If it did not, check that the model is on master and in a published release, then suggest closing with a link to that release.
- **Bug:** suggest closing once a likely fix is in a published release, or when the reporter has gone quiet.
  They can reopen it.  Say whether the fix was confirmed on a lamp or only in software.
- **Unclear:** leave open and ask for what is missing.  Track separate faults separately.
