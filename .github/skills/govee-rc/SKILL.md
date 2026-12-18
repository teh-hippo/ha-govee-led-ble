---
name: govee-rc
description: >-
  Publish a verified Govee master RC, identify impacted issues and post operator-approved candidate comments.
license: MIT
---

# govee-rc

Use this workflow only when the operator explicitly invokes `/govee-rc` or requests this exact publication action.
Never continue into it from another skill, a merge or validation result.

Argument: an optional exact master candidate tag.
Use [release publication](../../../docs/release-publication.md) for exceptional publication and recovery and [release candidates](../../../docs/release-candidates.md) for qualification.

1. Establish the candidate.
   - Without a tag, verify exact current `master` passed validation and obtain approval to dispatch `Release` with `release_type=rc`.
   - With a tag, verify it is an immutable published prerelease.
   - Verify the exact source SHA, successful workflow, packaged tag, version and checksum.
   - Stop on failed, stale or incomplete publication.
2. Find the impact range from the preceding published candidate.
   Inspect commits, PRs, release notes, issue references and exact-SKU `confirmation_issue` links.
   Trace shared changes to affected models and operations; a missing text reference is not proof of no impact.
3. Classify each impacted issue and draft comments for every open issue shipped in the candidate:
   For model confirmation, ask whether everyday use works, not for a test checklist.
   Carry forward a specific owner observation requested in the commit or PR as one short example.
   Distinguish what the owner should see on the device from what a local preview can show.
   For a specific bug, ask about the affected operation.
   - `Needs qualification`: draft a short candidate comment with the exact tag, HACS installation and restart steps, the affected controls and the result to report;
   - `Ready for resolution`: draft a short candidate comment if the issue is still open, identify the contained fix or promotion and existing verification, and hand off closure or promotion to `govee-resolve`;
   - `Remaining gap`: draft a short candidate comment stating what shipped in the tag and what remains partial, conflicting or missing;
   - `No action`: record closed or unrelated items and take no public action.
4. Present the impact list, proposed handoffs and every drafted issue comment to the operator for approval before posting.
   After approval, post only the approved comments.
   Do not close issues, add reactions or change issue state here; `govee-resolve` owns promotions and closures.
