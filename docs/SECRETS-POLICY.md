# Secrets policy

Status: written for the real-data gate (spec 07d), 2026-11-18. Counsel does not need to read this one; the owner and the second operator do.

## The rule
**No keys, tokens, passwords or mailbox exports in any repository.** Not in the main repo, not in a piece, not in a client room, not in a commit message, a branch name, a ticket or a chat. Everything of that kind lives in **per-machine files outside every repository**, and nothing in a repository needs to read one by content.

A **mailbox export** is bulk mail: a `.mbox`, `.mbx`, `.pst`, `.ost`, `.olm` or `.emlx` file, or any dump of a mailbox. Raw text of one message may enter a room or a contact as a pasted, data-labelled `.md` file (CR-4b: the owner pastes or exports it; no live mail connector). Bulk mail never does: it holds other people's data nobody has looked at.

## Where secrets live instead
- **Tool paths, versions and hashes:** `~/.config/business-workspace/tools.json` (or the folder named by `BW_CONFIG_DIR`), mode 700 folder, outside every repository. It holds paths and sha256 values, no credentials.
- **GitHub login:** the project's own GitHub CLI config folder, `~/.config/business-workspace/gh` (the tools file key `gh_config_dir`), holding only the repository owner's account. `bw-push` and `eng` set it themselves; run `export GH_CONFIG_DIR="$HOME/.config/business-workspace/gh"` in any other shell that runs `gh`.
- **Per-machine state:** `~/.local/state/business-workspace/` (sessions, hook logs, per-launch agent homes). It is outside every repository and every agent profile denies it.
- **Agent logins** (Claude, Codex) stay in the agents' own per-user folders. The launcher builds the session's environment from scratch: no `ANTHROPIC_API_KEY`, no token variable and no real home reach a session, and a credential never rides on argv.
- **Backup passphrase:** typed at a terminal for each backup and each restore (`docs/runbooks/backup-and-restore.md`); never stored in a file in a repository, never an argument, never in a shell history.

## What the scan catches (an accident catcher, not a boundary)
The commit scan reads what is staged; the pre-push hook reads what a push would send. Both block on a leak finding and name the **file and line, never the value**. A leak finding blocks even a `wip/` or `review/` push.
- **By content:** GitHub and cloud tokens, API keys, `Authorization` credentials, URLs with an embedded password, private key headers, and a high-entropy value assigned to a secret-like name (also in UTF-16 and split over lines).
- **By file name** (spec 07d): credential and key files (`.env` and `.env.*` other than `.env.example`, `.sample`, `.template` and `.dist`; `.netrc`; `.git-credentials`; `.pgpass`; `id_rsa`, `id_dsa`, `id_ecdsa`, `id_ed25519`; `.pem`, `.p12`, `.pfx`, `.jks`, `.keystore`, `.kdbx`) and mailbox exports (`.mbox`, `.mbx`, `.pst`, `.ost`, `.olm`, `.emlx`). The match ignores case and Unicode spelling and applies at any depth, and a file too large to read is still found by its name.
- A **fixture** that must carry such a name (a test with a synthetic key) is let through only by an allow entry that names the exact path and the exact sha256; any change to the file blocks again. Build fake secrets from fragments instead whenever you can.

It is an **accident catcher**: a renamed file, a base64-wrapped token or a key split across two files passes. The rule is the operator's; the scan only catches the slip. Two-developer review (`Approved-by` on control-plane changes, a second pair of eyes on pushes) is the second layer.

## What to do if one is committed
1. **Stop and do not push.** If it is only in a local commit that was never pushed, rewrite that commit (`git commit --amend`, or reset and recommit) and run `git reflog expire --expire=now --all` then `git gc --prune=now` in that clone.
2. **If it was pushed: rotate first.** Treat the credential as public from the moment of the push. **Rotate or revoke it at its issuer before anything else** (GitHub: delete the token and make a new one; a cloud key: deactivate it; a password: change it). Removing it from git history does not make it safe again.
3. Then purge it from history on a fresh mirror clone (`git filter-repo`, as in `docs/runbooks/contact-erasure.md` step 4: prove it with `git log --all -S`, force-push by hand, delete the other operator's clone and re-clone). Search the backups too.
4. Write one line in `docs/decisions.md`: the date, which kind of credential, that it was rotated, and whether history was purged. Never the value.
5. For a **mailbox export** that was committed: the same steps minus the rotation, and tell the owner, because other people's data is in it.

## What this policy does not cover
- A secret typed into an agent session or pasted into a chat: sessions can leak what they read, and the vendors keep what they are sent (`docs/SUBPROCESSORS.md`). Do not paste credentials into a session.
- Secrets in the operator's own mailbox, password manager or other tools: outside the workspace.
