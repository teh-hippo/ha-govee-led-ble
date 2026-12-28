# Release publication

Use this for exceptional publication tasks.
For normal installation and testing, see [release candidates](release-candidates.md).
The `govee-rc` workflow owns normal master RC dispatch and publication verification.

Continue the current series unless the operator deliberately chooses another.
Preview the normal tag with the [workflow's pinned Semantic Release command](../.github/workflows/release.yml)
using `version --no-changelog --no-vcs-release --as-prerelease --prerelease-token rc --print`
on the validated revision with the same tag history (exclude PR candidates in a disposable clone).
Compare with the last stable release and show `bash scripts/upgrade-warning.sh <proposed-tag>`.
The workflow includes this warning while the temporary profile migration ships, regardless of release number.

Every dispatch needs `summary`: about five plain sentences on what changed for users.
The notes are the warning, the summary and one link to all changes, never a commit list.

## Intentionally starting a major version

To move directly from an existing RC series to the next major RC without publishing a stable version,
dispatch `release_type=rc` with `advance_rc_major=true` and `force_major=false`.
This retains candidate history and requires the first RC of the next major version.
Use it once, not for subsequent candidates or stable publication.
For a skipped stable major, review the eventual stable calculation separately before dispatch.

Select `force_major=true` for an operator-requested major version.
For example, `gh workflow run release.yml --ref master -f release_type=rc -f force_major=true -f summary="$summary"` uses Python Semantic Release's standard `--major` option.
Write the summary for all changes since the last stable release; the link covers the same range.
Subsequent manually dispatched candidates continue normal RC numbering.

When that candidate is ready for stable, select `release_type=stable` and `force_major=true` again.
Repeat the override because ordinary stable calculation can select a lower version.
The workflow rejects downgrades and existing forced versions.
Recover failed publication at its existing immutable tag.

## Building an optional PR candidate

Push the reviewed commit after the [verification gate](../CONTRIBUTING.md#development), obtain approval for publication and public notes, then dispatch **Prerelease Package** on the branch.
The branch requires an open same-repository PR targeting `master`.

| Input | Meaning |
| --- | --- |
| `publish` | Required: `true` publishes the tag/prerelease; `false` uploads package, checksum and metadata as a run artefact. |
| `target_sha` | Defaults to branch head; must belong to the selected branch. |
| `version` | Defaults to the current manifest prerelease's base version, or the next patch after a stable manifest, with `-pr-<PR number>.<candidate number>`; explicit values must identify that PR as a prerelease. |
| `release_notes` | Defaults to a generic candidate note. |
| `cache_dependencies` | Defaults to `true`; an approved controlled cold-build comparison may select `false`. |

Numbers advance from existing PR tags; retrying the latest candidate's exact commit reuses its version.
Build-only runs leave numbers available.
PR preview numbering is independent of stable version calculation.
Download build-only artefacts with `gh run download <run id>`.

Existing published tags remain unchanged.
HACS (also called Marketplace) lists both master and PR candidates when prerelease updates are enabled.
The version numbers do not separate the two into different update channels.

The prerelease workflow verifies branch membership, installs the repository-pinned Kaitai compiler and stamps the packaged manifest.
Use the public tag (`<version>-pr-<PR number>.<candidate number>`) to install it.
The running integration reports `<version>rc<candidate number>+pr<PR number>`; the source SHA in the release metadata identifies its commit.
Source versions remain unchanged.
Publish a new candidate for later fixes.

## Recovering a failed publication

Recover publication using the existing version, exact commit and original notes.
Packages are verified before `gh release create` uploads through a draft and publishes.
An interrupted upload or cleanup can leave a draft.
Never replace published tags or assets.  Check GitHub's `isImmutable` separately: enabling protection
does not lock older releases.  Approved release note corrections do not change the package.

For a PR candidate, retry the same exact SHA and version.
The publisher resolves existing tags, including annotated tags, to that exact commit.

For a failed master publication:

1. Stop other publication attempts for that tag and inspect the failed run.
   Run `gh release view <tag> --json tagName,isDraft`. If the release is already published, stop; nothing needs recovery.
2. If publication is incomplete, check the saved release metadata before removing any draft.
   Confirm its versioning step completed and the remote tag exists.
   Check newer published versions; GitHub's latest stable must remain the newest stable release.
   Download the failed run's `release-<tag>` artefact, which preserves the release commit, tag, prerelease flag and original notes.
   Recovery requires that original metadata; investigate if it is missing.
   If an incomplete draft remains, recheck `isDraft` and remove only the draft with `gh release delete <tag> --yes`.
   Do not delete the remote tag or pass `--cleanup-tag`.
3. Use a fresh worktree at the exact tag and download the metadata there.
   The following commands use an absolute path for the recovery worktree:

   ```bash
   tag=v7.40.1-rc.1
   run_id=123456789
   recovery=/absolute/path/to/release-recovery
   git fetch origin "refs/tags/$tag:refs/tags/$tag"
   git worktree add --detach "$recovery" "$tag"
   gh run download "$run_id" --name "release-$tag" --dir "$recovery/release-metadata"
   test "$(cat "$recovery/release-metadata/tag")" = "$tag"
   test "$(git -C "$recovery" rev-parse HEAD)" = "$(cat "$recovery/release-metadata/commit")"
   uv --directory "$recovery" sync --locked
   make -C "$recovery" clean package
   uv --directory "$recovery" run --no-sync python scripts/package.py \
     --source custom_components/ha_govee_led_ble --verify-archive dist/ha_govee_led_ble.zip
   ```

4. Verify the checksum, then invoke the same publisher with the saved identity and notes.
   The publisher rechecks the immutable remote tag.
   Run this only after the package verification above succeeds:

   ```bash
   (cd "$recovery/dist" && sha256sum --check ha_govee_led_ble.zip.sha256)
   GITHUB_REPOSITORY=teh-hippo/ha-govee-led-ble \
     bash "$recovery/scripts/publish-release.sh" \
       "$tag" "$(cat "$recovery/release-metadata/commit")" "$(cat "$recovery/release-metadata/prerelease")" \
       "$recovery/release-metadata/release-notes.md" \
       "$recovery/dist/ha_govee_led_ble.zip" "$recovery/dist/ha_govee_led_ble.zip.sha256" "$recovery/uv.lock"
   ```

Use the configured Node/Kaitai tools and authenticated GitHub CLI for recovery.
Recovery resumes asset publication with the saved versioning result.
