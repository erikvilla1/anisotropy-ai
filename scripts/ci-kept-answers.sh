#!/usr/bin/env bash
# The answers a paid check keeps from one run to the next (ADR-0121): the newest completed run of a workflow that kept them, downloaded.
#
#     scripts/ci-kept-answers.sh <workflow file> <artifact> <folder>
#
# A run without them pays again for every answer it had, so what cannot be read stops the run before it asks anything (ADR-0121
# amendment 21); only when no earlier run kept any does it start with none. Needs GH_TOKEN and GITHUB_REPOSITORY.
set -euo pipefail
workflow=$1 artifact=$2 folder=$3
stop() { echo "::error::$1, so this run would pay again for answers already kept. Nothing was asked; start it again."; exit 1; }

runs=$(gh api "repos/$GITHUB_REPOSITORY/actions/workflows/$workflow/runs?status=completed&per_page=30" --jq '.workflow_runs[].id') \
  || stop "The earlier runs could not be listed"
for run in $runs; do
  held=$(gh api "repos/$GITHUB_REPOSITORY/actions/runs/$run/artifacts?per_page=100" \
    --jq "[.artifacts[] | select(.name == \"$artifact\" and (.expired | not))] | length") || stop "The files of run $run could not be listed"
  [ "$held" = 0 ] && continue
  for try in 1 2 3; do
    rm -rf "$folder"
    if gh run download "$run" --repo "$GITHUB_REPOSITORY" --name "$artifact" --dir "$folder"; then
      echo "Answers from run $run."
      exit 0
    fi
    sleep $((try * ${KEPT_ANSWERS_WAIT_S:-10}))
  done
  stop "The answers of run $run could not be downloaded"
done
echo "No earlier run kept answers: this one starts with none."
