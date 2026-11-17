# A push went out as the wrong GitHub account
Symptom: A git push used a GitHub account other than the project's account.
Cause: Over HTTPS, git follows the account that is active in the GitHub command line tool at that moment, and it can change in another terminal between the check and the push.
Fix: Push only through machinery/bin/bw-push, which checks the active account and the remote owner immediately before pushing; never switch accounts.
Tags: git, accounts
Source: PLAN.md
Cost note: One short note; saves a push that cannot be undone.
