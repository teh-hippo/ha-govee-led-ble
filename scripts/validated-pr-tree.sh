#!/usr/bin/env bash
# A PR run's head_sha identifies the branch, not the merge commit checked out by Actions.
set -euo pipefail

repo="repos/$GITHUB_REPOSITORY"
pr=$(gh api "$repo/commits/$GITHUB_SHA/pulls" | jq -er --arg sha "$GITHUB_SHA" --arg repo "$GITHUB_REPOSITORY" '
  map(select(.merged_at and .merge_commit_sha == $sha and .base.ref == "master"
    and .base.repo.full_name == $repo and .head.repo.full_name == $repo))
  | select(length == 1) | .[0] | [.number, .head.sha] | @tsv')
read -r number head <<< "$pr"
[[ "$number" =~ ^[0-9]+$ && "$head" =~ ^[a-f0-9]{40}$ ]] || exit 1

run=$(gh api "$repo/actions/workflows/validate.yml/runs?event=pull_request&head_sha=$head" |
  jq -er --arg prefix "Validate PR $number at " --arg repo "$GITHUB_REPOSITORY" '
    [.workflow_runs[] | select(.head_repository.full_name == $repo and (.display_title | startswith($prefix)))]
    | first | select(.conclusion == "success") | [.id, (.display_title | ltrimstr($prefix))] | @tsv')
read -r id merge <<< "$run"
[[ "$id" =~ ^[0-9]+$ && "$merge" =~ ^[a-f0-9]{40}$ ]] || exit 1

tree=$(git rev-parse "$GITHUB_SHA^{tree}")
gh api "$repo/git/commits/$merge" | jq -e --arg tree "$tree" --arg head "$head" '
  .tree.sha == $tree and (.parents | length == 2) and .parents[1].sha == $head' >/dev/null
echo "Reusing Validate run $id for PR #$number: identical tree $tree."
