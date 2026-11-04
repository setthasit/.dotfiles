#!/usr/bin/env bash
# Prints the git tree hash of the working tree as it is now, untracked files
# included, ignored files and .plans left out. Equal content gives an equal hash,
# committed or not. Works on a copy of the index, so nothing is staged.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
index=$(git rev-parse --path-format=absolute --git-path index)
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
if [ -f "$index" ]; then
  cp "$index" "$scratch/index"
fi
export GIT_INDEX_FILE="$scratch/index"
git -C "$root" add -A
git -C "$root" rm -r -q --cached --ignore-unmatch -- .plans
git -C "$root" write-tree
