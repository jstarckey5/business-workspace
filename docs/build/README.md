# Build helpers (copies kept so a resume does not depend on a temp folder)
These are the builder's working files, copied out of the session scratchpad on 2026-11-18 when the build was paused. They are reference copies, not machinery: the paths inside them name the scratchpad of the session that wrote them (`/private/tmp/claude-501/.../scratchpad`) and must be refreshed in a new session.
- `BRIEF-COMMON.md`: the common sub-brief every builder subagent reads (build rules, limits, test commands, push rules, the context-shopping rule, the CPU limit, the return format).
- `limit-run.sh`: the test-run limiter (owner requirement: the Mac stays under 60% CPU). Test runs queue for `SLOTS` machine-wide slots (default 2; lower it to 1 if CPU passes 60%) at the lowest priority; a `-k` subset skips the queue. Copy it to a scratchpad, fix the `D=` path, `chmod +x`.
- `pr.sh`: push through `bw-push`, open a PR and merge it with a merge commit (builder merge under the owner override).
- The cold-review report of round 2 is `docs/reviews/slice-1a-r2-security-mechanics.md`.
