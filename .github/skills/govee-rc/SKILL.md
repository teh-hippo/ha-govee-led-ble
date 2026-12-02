---
name: govee-rc
description: >-
  Publish a verified Govee master RC and identify impacted issues for qualification or resolution.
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
3. Classify each impacted issue for handoff:
   - `Needs qualification`: identify the tag, affected controls and result to report;
   - `Ready for resolution`: identify the contained fix or promotion and existing verification;
   - `Remaining gap`: state what is partial, conflicting or missing;
   - `No action`: record closed or unrelated items.
4. Present the impact list and proposed handoffs.
   Do not comment, react, close or change issues here; `govee-resolve` owns approved issue-state changes.
