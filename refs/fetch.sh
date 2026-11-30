#!/usr/bin/env bash
# Clone every reference listed in refs/repos.tsv into refs/src/<name>, pinned to the recorded commit.
# refs/src/ is gitignored: this repo never redistributes third-party code.
# Usage: refs/fetch.sh [name ...]   (no names = all)
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
dest="$here/src"
mkdir -p "$dest"
want=" $* "
tail -n +2 "$here/repos.tsv" | while IFS=$'\t' read -r name url commit _license; do
  [ $# -gt 0 ] && [[ "$want" != *" $name "* ]] && continue
  dir="$dest/$name"
  if [ ! -d "$dir/.git" ]; then
    git init -q "$dir"
    git -C "$dir" remote add origin "$url"
  fi
  echo "== $name @ ${commit:0:7}"
  git -C "$dir" fetch -q --depth 1 origin "$commit"
  git -C "$dir" -c advice.detachedHead=false checkout -q FETCH_HEAD
done
