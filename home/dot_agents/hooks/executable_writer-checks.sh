#!/usr/bin/env bash
# Writer stop gate. Runs a repo's own .agents/writer-checks.sh on the files a
# writer changed, and sends a failure back to the writer with exit 2. Runs only
# in repos listed in ~/.config/ai/writer-checks.allow, because the script is
# repo code. Results are saved under .git/agent-checks/<tree hash>, so a tree is
# checked once: `run` checks it now, `show` prints the saved result.
set -uo pipefail
TIMEOUT_STATUS=124
hooks_dir=$(cd "$(dirname "$0")" && pwd)
mode=${1:-hook}

case "$mode" in
  hook)
    input=$(cat)
    [ "$(jq -r '.stop_hook_active // false' <<<"$input")" = true ] && exit 0
    cwd=$(jq -r '.cwd // empty' <<<"$input")
    [ -n "$cwd" ] || exit 0
    ;;
  run | show) cwd=$PWD ;;
  *)
    echo "usage: writer-checks.sh [run | show]" >&2
    exit 64
    ;;
esac

root=$(git -C "$cwd" rev-parse --show-toplevel 2>/dev/null) || {
  [ "$mode" = hook ] && exit 0
  echo "Not inside a git repository: $cwd" >&2
  exit 1
}
script="$root/.agents/writer-checks.sh"
store="$(git -C "$root" rev-parse --path-format=absolute --git-common-dir)/agent-checks"

tree_key() { (cd "$root" && bash "$hooks_dir/tree-key.sh"); }

is_allowed() {
  grep -qxF "$root" "$HOME/.config/ai/writer-checks.allow" 2>/dev/null && [ -x "$script" ]
}

changed_files() {
  { git -C "$root" diff --name-only HEAD; git -C "$root" ls-files --others --exclude-standard; } | sort -u
}

scratch=
trap '[ -z "$scratch" ] || rm -rf "$scratch"' EXIT

# Sets `result` to the directory holding status and output for `tree`.
check_tree() {
  result="$store/$tree"
  [ -f "$result/status" ] && return
  mkdir -p "$store"
  scratch=$(mktemp -d "$store/.run.XXXXXX")
  result=$scratch
  (cd "$root" && printf '%s\n' "$files" | WRITER_CHECKS_OUT="$scratch" timeout 540 "$script") >"$scratch/output.txt" 2>&1
  echo $? >"$scratch/status"
  # Not saved: a timeout can pass on a quieter machine, and an edit mid-run changed the tree.
  [ "$(cat "$scratch/status")" = "$TIMEOUT_STATUS" ] && return
  [ "$(tree_key)" = "$tree" ] || return
  if [ ! -e "$store/$tree" ] && mv "$scratch" "$store/$tree"; then
    result="$store/$tree"
  fi
  find "$store" -mindepth 1 -maxdepth 1 -mtime +7 -exec rm -rf {} +
}

print_result() {
  local status
  status=$(cat "$result/status")
  if [ "$status" = 0 ]; then
    echo "Writer checks PASS for tree $tree"
  else
    echo "Writer checks FAIL (exit $status) for tree $tree"
  fi
  if [ "$result" = "$store/$tree" ]; then
    for report in "$result"/*.xml; do
      [ -f "$report" ] && echo "JUnit: $report"
    done
  else
    echo "Not saved: the run timed out, or the tree changed while it ran"
  fi
  tail -n 40 "$result/output.txt"
}

if [ "$mode" = show ]; then
  tree=$(tree_key) || exit 1
  result="$store/$tree"
  if [ ! -f "$result/status" ]; then
    echo "No saved writer checks result for tree $tree"
    exit 3
  fi
  print_result
  exit 0
fi

if ! is_allowed; then
  [ "$mode" = hook ] && exit 0
  echo "Writer checks are off: $root is not in ~/.config/ai/writer-checks.allow, or has no executable .agents/writer-checks.sh" >&2
  exit 3
fi

files=$(changed_files)
if [ -z "$files" ]; then
  [ "$mode" = run ] && echo "No changed files to check"
  exit 0
fi

tree=$(tree_key) || exit 1
check_tree
status=$(cat "$result/status")

if [ "$mode" = run ]; then
  print_result
  exit "$status"
fi

[ "$status" = 0 ] && exit 0
{
  echo "Writer checks failed (exit $status): .agents/writer-checks.sh"
  tail -n 40 "$result/output.txt"
  echo "Fix a failure in your Files, then finish. A failure outside your Files: name it in your report and finish."
} >&2
exit 2
