#!/bin/bash
# setup.sh: idempotent per-clone and per-machine setup (macOS system bash 3.2).
#   ./setup.sh [--yes] [--no-clone] [--python PATH] [--email ADDR] [--remote-base URL] [--model-pin ID]
# Verifies the active GitHub account, records tool paths and hashes in the per-machine tools file,
# generates the machine-specific eng wrapper, sets the repo-local identity and hooks path on this repo
# and on every sub repo clone, and clones sub repos that exist (skipping the ones that do not). Last it sets up the context shop:
# the `ctx` wrapper, the generated project settings file with the prompt hook (so a plain tab shops) and the open index.
# Never runs `gh auth switch` or `gh auth setup-git`; never edits global git config.
set -u
OWNER=jstarckey5
die() { echo "setup: $*" >&2; exit 1; }
usage() { sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; }

root=$(cd "$(dirname "$0")" && pwd -P) || die "cannot find the repo root"
yes=0; clone=1; py=/opt/homebrew/bin/python3.13; email=""; model_pin=""
remote_base="https://github.com/$OWNER"
while [ $# -gt 0 ]; do
  case "$1" in
    --yes) yes=1;;
    --no-clone) clone=0;;
    --python) [ $# -ge 2 ] || die "--python needs a path"; py=$2; shift;;
    --email) [ $# -ge 2 ] || die "--email needs an address"; email=$2; shift;;
    --remote-base) [ $# -ge 2 ] || die "--remote-base needs a URL"; remote_base=${2%/}; shift;;
    --model-pin) [ $# -ge 2 ] || die "--model-pin needs an id"; model_pin=$2; shift;;
    -h|--help) usage; exit 0;;
    *) die "unknown option '$1'. Next: ./setup.sh --help";;
  esac
  shift
done

# ---- checks first: nothing is written until every one of these passes ----
gh_path=$(command -v gh) || die "the GitHub CLI (gh) was not found. Next: install it and run gh auth login"
login=$("$gh_path" api user --jq .login 2>/dev/null) || die "gh could not tell which account is active. Next: gh auth status"
[ "$login" = "$OWNER" ] || die "the active GitHub account is '$login', not $OWNER; nothing was changed. Next: switch the active account yourself (gh auth switch), then rerun; this script never switches it"
gh_id=$("$gh_path" api user --jq .id 2>/dev/null) || die "gh could not report the account id"
case "$gh_id" in ""|*[!0-9]*) die "unexpected account id from gh";; esac
git_path=$(command -v git) || die "git was not found"
jq_path=$(command -v jq) || die "jq was not found. Next: brew install jq"
[ -x "$py" ] || die "Python not found at '$py'. Next: brew install python@3.13 (or pass --python)"
"$py" -c 'import sys, tomllib; sys.exit(0 if sys.version_info >= (3, 13) else 1)' >/dev/null 2>&1 \
  || die "'$py' is not Python 3.13 or newer. Next: brew install python@3.13 (or pass --python)"
if [ -n "$email" ]; then
  case "$email" in
    *[[:space:]]*|*@*@*) die "invalid email";;
    ?*@?*) ;;
    *) die "invalid email";;
  esac
fi
case "$model_pin" in *[[:space:]]*) die "invalid model pin";; esac
"$git_path" -C "$root" rev-parse --git-dir >/dev/null 2>&1 || die "'$root' is not a git repository"

cfg=${BW_CONFIG_DIR:-$HOME/.config/business-workspace}
state=${BW_STATE_DIR:-$HOME/.local/state/business-workspace}
if [ ! -d "$cfg" ] || [ ! -d "$state" ]; then
  if [ "$yes" -ne 1 ]; then
    if [ -t 0 ]; then
      printf 'Create %s and %s (mode 700)? [y/N] ' "$cfg" "$state"
      read -r answer
      case "$answer" in y|Y|yes) ;; *) die "not confirmed; nothing was created";; esac
    else
      die "creating '$cfg' and '$state' needs your agreement. Next: rerun with --yes"
    fi
  fi
fi

# ---- writes ----
(umask 077; mkdir -p "$cfg" "$state") || die "cannot create the per-machine directories"
chmod 700 "$cfg" "$state"
args=(--python "$py" --git "$git_path" --gh "$gh_path" --jq "$jq_path" --github-id "$gh_id")
claude_path=$(command -v claude) && args+=(--claude "$claude_path")
codex_path=$(command -v codex) && args+=(--codex "$codex_path")
[ -n "$email" ] && args+=(--email "$email")
[ -n "$model_pin" ] && args+=(--model-pin "$model_pin")
export BW_CONFIG_DIR="$cfg" BW_STATE_DIR="$state"
"$py" -I "$root/machinery/lib/eng.py" setup-record "${args[@]}" || die "could not record the tools"
[ -n "$claude_path" ] || echo "note: claude was not found on PATH; it is not recorded"
[ -n "${codex_path:-}" ] || echo "note: codex was not found on PATH; the Codex specs stay blocked until it is installed"
commit_email=$("$py" -I "$root/machinery/lib/eng.py" config-get commit_email) || die "no commit email recorded"

configure_repo() {  # $1 = repo dir, $2 = hooks path
  "$git_path" -C "$1" config --local user.name "$OWNER" &&
  "$git_path" -C "$1" config --local user.email "$commit_email" &&
  "$git_path" -C "$1" config --local core.hooksPath "$2"
}
configure_repo "$root" ".githooks" || die "could not set the repo-local identity on the main repo"
echo "ok: main repo identity ($OWNER) and hooks path set"

rows=$("$py" -I "$root/machinery/lib/eng.py" pieces) || die "could not read registry/pieces.yaml"
failed=0
tab=$(printf '\t')
while IFS="$tab" read -r pid repo dest; do
  [ -n "$pid" ] || continue
  if [ -d "$dest/.git" ] || [ -f "$dest/.git" ]; then
    configure_repo "$dest" "$root/.githooks" || { echo "FAILED: identity on $repo"; failed=1; continue; }
    echo "ok: $repo present at $dest (identity and hooks path set)"
  elif [ "$clone" -ne 1 ]; then
    echo "skipped: $repo (--no-clone)"
  else
    url="$remote_base/$repo.git"
    if GIT_TERMINAL_PROMPT=0 "$git_path" ls-remote "$url" >/dev/null 2>&1; then
      mkdir -p "$(dirname "$dest")"
      if GIT_TERMINAL_PROMPT=0 "$git_path" clone -q -c core.hooksPath=/dev/null "$url" "$dest"; then
        configure_repo "$dest" "$root/.githooks" || { echo "FAILED: identity on $repo"; failed=1; continue; }
        echo "ok: cloned $repo into $dest"
      else
        echo "FAILED: clone of $repo"; failed=1
      fi
    else
      echo "skipped: $repo does not exist yet ($url); it stays pending until it is created"
    fi
  fi
done <<EOF2
$rows
EOF2
[ "$failed" -eq 0 ] || die "one or more sub repos failed; see above"
# the context shop (handoff group C, CR-22): the `ctx` wrapper was written by setup-record above; this writes the generated project
# settings file (the prompt hook a plain tab loads) at the root and in each cloned open piece, and builds the open index. Notes only.
"$py" -I "$root/machinery/lib/eng.py" setup-shop || echo "note: the context shop was not fully set up. Next: ./machinery/bin/eng setup-shop"
echo "Next: ./machinery/bin/eng doctor"
