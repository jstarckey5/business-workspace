#!/bin/bash
# usage: pr.sh "<title>" "<body-file>"   (run inside the repo on the spec branch; builder-merge under owner override)
set -eu
repo_dir=$(pwd)
title="$1"; bodyfile="$2"
branch=$(git rev-parse --abbrev-ref HEAD)
[ "$branch" != "main" ] || { echo "refusing: on main"; exit 1; }
[ "$(gh api user --jq .login)" = "jstarckey5" ] || { echo "wrong gh account"; exit 1; }
slug=$(git config --get remote.origin.url | sed -E 's#.*github.com[:/]##; s#\.git$##')
case "$slug" in jstarckey5/*) ;; *) echo "wrong remote owner: $slug"; exit 1;; esac
if [ -x "$repo_dir/machinery/bin/bw-push" ]; then "$repo_dir/machinery/bin/bw-push" "$branch"; else git push origin "HEAD:refs/heads/$branch"; fi
url=$(gh pr create --repo "$slug" --base main --head "$branch" --assignee jstarckey5 --title "$title" --body-file "$bodyfile")
echo "$url"
num=${url##*/}
[ "$(gh api user --jq .login)" = "jstarckey5" ]
gh pr merge "$num" --repo "$slug" --merge --delete-branch >/dev/null
git checkout -q main
git pull -q --ff-only origin main
git branch -D "$branch" >/dev/null 2>&1 || true
git fetch -p -q origin
git log --oneline -2
