# Toy vault instructions

This vault contains fictional data for Alex Rivera at Northshore Labs. Tide CLI is the fictional product. Oakline is a fictional competitor. Use `America/Chicago` for local clock times.

Read this file and `Memory/core.md` before work. Read the active bot's `Agents/<name>/AGENT.md` for its role and tool limits.

## Map

- `Agents/` defines research, writer, and curator.
- `Memory/index.md` maps the approved digest, cards, and proposal inboxes.
- `Tasks/` holds shared work and handoffs. Read `Tasks/README.md` before an update.
- `Sessions/<harness>/<agent>/` holds session exports with the summary first.
- `Approvals/pending/`, `approved/`, and `denied/` hold exact action requests and operator decisions.

## Roles

Research reads memory and tasks, proposes facts, and hands off research work. Writer drafts content and updates tasks it owns. Curator reviews proposals and promotes them only after operator approval. The demo does not implement promotion.

## Write rules

Append proposed memory only to `Memory/inbox/<bot>/YYYY-MM-DD.md` for the active bot. Never edit another bot's inbox, `Memory/cards/`, or `Memory/core.md` through proposal commands. Do not use `Agents/inbox/`.

Update tasks in place. Change the owner, next step, and log together on handoff. Never rename or delete a task. Close a task with `status: done`.

Send, buy, and delete require the operator's approval of the exact payload. A pending request is not approval. The toy adapters only record approved actions. They never contact a service or delete a target.

Generated native agent files live under root `generated/`. Regenerate them from these definitions. Never hand-edit them.
