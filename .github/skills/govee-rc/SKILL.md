---
name: govee-rc
description: Publish or verify a Govee master RC and propose useful issue updates.
license: MIT
---

# govee-rc

Run this only when the owner asks for a release candidate.  A merge or a passing check is not a request.

1. If the tag already exists, skip to step 2.  Otherwise check that the latest master commit passed Validate.
   Continue the current RC series by default.  Before asking for approval to publish, show the commit, the last
   stable release, the current RC, the new tag, what breaks for users, and the upgrade warning and summary that
   [release publication](../../../docs/release-publication.md) describes.
   To start a new major version instead, explain why the series cannot continue and what that means for the stable release.
   Commits marked as breaking are not reason enough.
   Check master has not moved, then run `Release` with `release_type=rc` and the approved `summary`.
2. Check that the run succeeded from the right commit, that the prerelease is published and immutable, and that
   its tag, notes, packaged version and downloaded checksum are right.  Stop if anything is old, failed or missing.
   Candidates up to `v10.0.0-rc.2` came before immutable releases: report that, but do not fail them.
3. Compare with the previous published candidate: commits, PRs, notes, linked issues and requests for each SKU.
   For shared changes, work out which lamps and actions they affect, even when no issue is linked.
4. Tell the owner privately what is missing, what they should check and which issues could close.
   Leave closed and unrelated issues alone.
   Draft only useful updates, following [public communication](../../../AGENTS.md#public-communication).
   When asking someone to test again, give the exact tag, the Marketplace and restart steps, and one thing to look for
   on the lamp, taken from the issue or PR.  Say whether to look at the preview or the lamp playing it.
   Post only approved drafts.
   Leave closures to [govee-resolve](../govee-resolve/SKILL.md); no reactions or state changes.
