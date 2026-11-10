#!/usr/bin/env bash
# Writer stop gate. Runs a checkout's own .agents/writer-checks.sh on the files a writer
# changed, counting a detached task worktree's commits that no branch holds, and sends a
# failure back with exit 2. The script is repo code, so it runs only in the main checkout
# of a repo listed in ~/.config/ai/writer-checks.allow or in a worktree git lists for that
# repo at <main>/.claude/worktrees/<name>. `--status [dir]` prints the gate's answer only.
set -uo pipefail
unset GIT_DIR GIT_WORK_TREE GIT_COMMON_DIR

allow_list="$HOME/.config/ai/writer-checks.allow"
checks=".agents/writer-checks.sh"

worktree_paths() {
  local field
  git -C "$1" worktree list --porcelain -z 2>/dev/null |
    while IFS= read -r -d '' field; do
      case "$field" in
        "worktree "*) printf '%s\0' "${field#worktree }" ;;
      esac
    done
}

is_lane_path() {
  local top=$1 main=$2 name
  case "$top" in
    "$main"/.claude/worktrees/*) ;;
    *) return 1 ;;
  esac
  name=${top#"$main"/.claude/worktrees/}
  [ -n "$name" ] && [[ "$name" != */* ]]
}

# Usage: is_listed_lane <top> <main> [other worktree paths...]
is_listed_lane() {
  local top=$1 main=$2 path
  shift 2
  is_lane_path "$top" "$main" || return 1
  for path in "$@"; do
    [ "$path" = "$top" ] && return 0
  done
  return 1
}

is_on_allow_list() {
  local line
  [ -r "$allow_list" ] || return 1
  while IFS= read -r line || [ -n "$line" ]; do
    [ "$line" = "$1" ] && return 0
  done <"$allow_list"
  return 1
}

# Sets main to the repo that lists the linked worktree $1 as a lane, else sets reason.
find_lane_main() {
  local top=$1 path
  local -a paths=()
  while IFS= read -r -d '' path; do
    paths+=("$path")
  done < <(worktree_paths "$top")
  if [ "${#paths[@]}" -eq 0 ]; then
    reason="not a git checkout"
    return 1
  fi
  main=${paths[0]}
  if ! is_listed_lane "$top" "${paths[@]}"; then
    reason="$top is not a worktree git lists under $main/.claude/worktrees/"
    return 1
  fi
}

# Sets top and main when the checkout at $1 may run its checks, else sets reason.
gate() {
  local git_dir common_dir
  if ! top=$(git -C "$1" rev-parse --show-toplevel 2>/dev/null) ||
    ! git_dir=$(git -C "$top" rev-parse --path-format=absolute --git-dir 2>/dev/null) ||
    ! common_dir=$(git -C "$top" rev-parse --path-format=absolute --git-common-dir 2>/dev/null); then
    reason="not a git checkout"
    return 1
  fi
  if [ "$git_dir" = "$common_dir" ]; then
    main=$top
  else
    find_lane_main "$top" || return 1
  fi
  if ! is_on_allow_list "$main"; then
    reason="$main is not on the allow list"
    return 1
  fi
  if [ ! -x "$top/$checks" ]; then
    reason="no executable $checks at $top"
    return 1
  fi
}

# Takes the top and main a passing gate set: only a linked worktree's top differs from main.
is_detached_task_worktree() {
  local top=$1 main=$2
  [ "$top" != "$main" ] && ! git -C "$top" symbolic-ref -q HEAD >/dev/null
}

changed_files() {
  local top=$1 main=$2
  git -C "$top" diff --name-only HEAD
  git -C "$top" ls-files --others --exclude-standard
  if is_detached_task_worktree "$top" "$main"; then
    git -C "$top" log --name-only --format= HEAD --not --branches
  fi
}

if [ "${1:-}" = --status ]; then
  if gate "${2:-$PWD}"; then
    echo "on: $main"
  else
    echo "off: $reason"
  fi
  exit 0
fi

input=$(cat)
[ "$(jq -r '.stop_hook_active // false' <<<"$input")" = true ] && exit 0

cwd=$(jq -r '.cwd // empty' <<<"$input")
[ -n "$cwd" ] || exit 0
gate "$cwd" || exit 0

files=$(changed_files "$top" "$main" | sort -u)
[ -n "$files" ] || exit 0

output=$(cd "$top" && printf '%s\n' "$files" | timeout 540 "$top/$checks" 2>&1)
status=$?
[ "$status" -eq 0 ] && exit 0

{
  echo "Writer checks failed (exit $status): $checks"
  printf '%s\n' "$output" | tail -n 40
  echo "Fix a failure in your Files, then finish. A failure outside your Files: name it in your report and finish."
} >&2
exit 2
