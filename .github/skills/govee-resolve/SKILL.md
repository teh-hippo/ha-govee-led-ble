---
name: govee-resolve
description: Verify Govee issue resolution and close only on explicit approval.
license: MIT
---

# govee-resolve

Inspect the exact SKU or issue and release evidence.  A question about closure asks for a recommendation,
not action.  Obtain explicit approval for named closures and any public text or reactions.

- **Model request:** check it closed with the [adding PR](../../../CONTRIBUTING.md#adding-a-model).
  If missed, confirm listing on master and shipment, then propose closure with the candidate link.
- **Bug:** verify the merged fix is in an exact published release and the maintainer or operator has
  verified the reported fault.  Software reproduction can establish a parser fix, not physical behaviour.
  No extra reporter confirmation or comment is required.
- **Unclear:** leave open and identify the missing evidence.  Track distinct defects separately.
