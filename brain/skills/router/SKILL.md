---
name: router
description: Decide whether a request touches this workspace, and which piece and profile it belongs to. Read-only.
invocation: model
read_only: true
scope: root
tags: [routing, workspace]
cost_note: One short read per workspace request; stops guessing at the piece, the profile and the playbook.
---
# Router

Use when a request might touch this workspace. Read-only: it reads the piece map in `AGENTS.md`, `CONTEXT.md` and `registry/pieces.yaml`, and changes nothing.

1. Not about this workspace (a general question, a quick lookup, free research): do nothing here and answer normally. Free work meets no gate.
2. About this workspace: name the piece by its id from the piece map in `AGENTS.md` (`pc_clients`, `pc_business`, `pc_outreach`, or a later one). Never guess a client from a name: say which room id the request needs and ask the operator to open it with `eng open`.
3. Say which profile applies: `free` at the workspace root, otherwise the piece's own profile (`room`, `crm`, `drafting`). A session in the wrong place is restarted by the launcher, never worked around.
4. A playbook is explicit-only: never start one on your own. Tell the operator the command that starts it.
5. Then follow the context-shopping rule in `AGENTS.md`: list the needs, buy only what a need requires, flag what the store cannot fill.

Return: the piece id, the profile, the next command, and anything you could not decide.
