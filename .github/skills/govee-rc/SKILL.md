---
name: govee-rc
description: Publish or verify a Govee master RC and propose useful issue updates.
license: MIT
---

# govee-rc

Only on explicit invocation or publication request, never inferred from merge or validation.

1. With an existing tag, verify only.  Otherwise check exact current master passed Validate.
   Check [release holds](../../../docs/release-candidates.md#release-holds) before requesting dispatch.
   Stop if the list is unavailable or a hold applies.  Validation does not clear a hold.
   Continue the RC series by default.  Show the SHA, last stable, current RC, calculated tag, user-facing
   breaks and [upgrade warning](../../../docs/release-publication.md) before dispatch approval.
   For a major override explain why continuing is unsuitable and the stable-release consequences.
   Breaking markers alone never justify it.  Recheck master before dispatching `Release` with `release_type=rc`.
2. Verify successful run, source SHA, published prerelease, tag commit, immutability, notes, packaged
   version and downloaded checksum.  Stop on stale, failed or incomplete evidence.
   Candidates up to `v10.0.0-rc.2` predate immutability; report that rather than failing them.
3. Compare with the preceding published candidate.  Inspect commits, PRs, notes, issue references and
   exact-SKU requests.  Trace shared changes to affected operations even without explicit references.
4. Report remaining gaps, owner checks and closure recommendations privately.  Leave closed and unrelated
   issues alone.  Draft only useful updates under [public communication](../../../AGENTS.md#public-communication).
   For retests give the exact tag, Marketplace and restart steps, and one concrete device observation from
   the issue or PR, distinguishing preview from playback.  Post only approved drafts.
   Leave closures to [govee-resolve](../govee-resolve/SKILL.md); no reactions or state changes.
