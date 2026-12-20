# Personal agent contract

## 1. Purpose

The contract is the vault, shared skills, Tasks, one connector list, and routines. The vault is the source of truth for memory, tasks, and approvals. Harnesses are replaceable front ends. Switching harnesses must lose no memory. Switching machines must lose none either: every machine and every harness reads the same sources, and a stale copy is a failure to report, not a state to work from. The demo implements two local command adapters over one fictional vault.

## 2. Identity

Each bot has one `Agents/<name>/AGENT.md`. Its frontmatter declares `name`, `description`, and `tools`. Its body declares the role, scope, privacy tier, and owned routines.

The adapters generate native agent files under root `generated/`. Generated files must never be hand-edited, because hand-edited native files drift from the source. The toy tool list is a subset of `Read`, `Glob`, and `Grep`. Bot instructions do not grant permission to bypass an adapter gate.

Claude Code output includes `agents/<name>.md`, a `CLAUDE.md` pointer, and restrictive `settings.json`. Codex output includes `agents.toml`, one `<name>.toml` configuration per agent, one `<name>.md` prompt per agent, and an `AGENTS.md` pointer. Each `[agents.<name>]` table declares `description` and `config_file`. The `config_file` value is `<name>.toml`, relative to `agents.toml`.

Each Codex agent configuration sets `sandbox_mode = "read-only"`, `approval_policy = "never"`, and `web_search = "disabled"`. It sets `shell_tool = false` in `[features]` and `enabled = false` in `[apps._default]`. No MCP servers are configured. A read-only sandbox does not block arbitrary inherited MCP tools. A deployed configuration must disable inherited outbound tools separately.

Generated configurations are local artifacts. Neither adapter installs them or invokes a native harness. Generation refuses stale output files instead of deleting them.

`check` renders the same output in memory and compares it with `generated/<harness>/`. It reports each missing, changed, or stale file, writes nothing, and exits 1 on any drift. A deployment runs `check` after every pull and on a schedule, because a hand-copied rule is the usual way native files drift.

## 3. Root instructions

Vault `AGENTS.md` is the root map. Every generated pointer instructs the harness to read vault `AGENTS.md` and `Memory/core.md` first.

Standing rules (autonomy, evidence, memory, privacy) live as one file per rule in the shared root's `rules/` folder. Adapters render them into each harness's native rule format, such as the root `AGENTS.md` or `CLAUDE.md`, a Cursor `.mdc` file, or an Antigravity rule. No rule is hand-copied into a harness. A rule that one harness lacks or holds in a different version is drift, and `check` must report it. The demo vault keeps its rules in `AGENTS.md` and does not implement `rules/`.

OpenCode v2 reads `AGENTS.md` only. It does not fall back to `CLAUDE.md`. An OpenCode adapter must generate an `AGENTS.md` pointer. This demo does not implement that adapter.

The root map states only what is true today. A claim such as "this harness reads the shared skills" must be checkable on disk. A stale claim in the root map misleads every harness at once.

## 4. Memory

Canonical memory is vault Markdown. `Memory/core.md` is an always-load digest of approved, high-value entries. `Memory/cards/` contains entries with the schema in section 13. The toy digest derives from three approved cards and stays below 150 lines.

Every entry carries provenance: its origin, source, and recorder. Bots append new claims only to `Memory/inbox/<bot>/YYYY-MM-DD.md`. Each proposal has its own heading. Bots cannot edit another bot's inbox, cards, or the core digest. The legacy `Agents/inbox/` path is unsupported.

Inferred claims stay proposed and never silently become facts. An explicit "remember this" from the operator may be approved as stated. When a proposal conflicts with an existing entry, the conflict escalates to the operator and the last writer does not win. `Memory/core.md` stays short. A curator promotes a proposal to cards and the core digest only after the operator approves. The demo has no promotion command or shared promotion API. `Memory/log.md` records curator changes in a deployed system.

Proposals have a review limit, 7 days in the toy vault. `status` reports the age of the oldest unreviewed proposal and flags it once it passes the limit. Proposals that pile up for weeks while `Memory/core.md` stays empty mean memory is designed but not running. Treat that as a failure, not a backlog.

Native harness memory is a cache. Disable it or export it weekly to `Memory/imports/<harness>/`. This applies to Claude Code auto memory, Codex memories, ChatGPT memory, and equivalent stores. An importer turns each export into proposals with `origin: imported` in the inbox of the bot that owns the import. It never writes cards or the digest. Importers are outside the demo scope.

## 5. History and handoffs

Export sessions to `Sessions/<harness>/<agent>/`. Use one note per session. Put a short summary first, followed by decisions, open questions, and relevant source references. Session exports are history, not approved memory. Export runs on a schedule and covers every harness in use, including CLI variants and hosted bots. An export that runs only on demand falls behind.

A transcript is not a handoff. No harness resumes another harness's transcript, so cross-harness pickup depends on a written note. Every session that changes a task ends with a wrap-up: a `handoff` that rewrites `**Next step:**` and appends a log entry, with the session's owner as both `--bot` and `--to` when the work stays with it. Code work also keeps a short `STATUS.md` at the repo root with the goal, current state, next step, and links to outputs. The next session, in any harness, starts from that note.

The wrap-up is a skill the agent runs before it stops, or a blocking end-of-turn hook such as Claude Code's `Stop`. End-of-session hooks such as Claude Code's `SessionEnd` cannot block and run on a short time budget, so they only trigger the cheap, deterministic export. They never write the handoff.

## 6. Skills

`~/.agents/skills` is the single shared skills root. It sits inside `~/.agents`, a private git repository that also holds `rules/` and the generator scripts. Every machine clones it and pulls. Git, not a one-way copy, keeps history, lets a fix made on any machine flow back, and works when the primary machine is offline.

Prefer native discovery to links. Link a harness to the shared root only where it does not already scan it, and never twice. A harness that scans both its own folder and the shared root shows a duplicate of every skill when its own folder links back to the shared root. One idempotent linker creates the needed links on every machine after each pull, removes broken links, and skips folders that are not shared skills.

The shared root holds only skills the operator maintains. Skills that a vendor syncs in, such as account-synced skills, stay in that harness's own folder. Skill names are unique across the root, and a skill that references another skill uses its exact name. A large family of related skills sits behind one index skill, so every harness does not load dozens of descriptions into context.

Native discovery as checked in December 2026 (informative; harnesses change this often, so re-check on upgrade):

| Harness | Reads `~/.agents/skills` natively | Needs |
| --- | --- | --- |
| Codex | Yes, and follows symlinks | Nothing; per-skill links are redundant |
| Antigravity | Yes, at lower priority than `~/.gemini/config/skills` | Nothing |
| Cursor | Yes, and also `~/.claude/skills` | Nothing; see the duplicate rule above |
| Claude Code | No, only `~/.claude/skills` | A link from `~/.claude/skills` |

Skill installation and execution are outside the demo scope.

## 7. Coordination

`Tasks/` is the cross-bot and cross-harness coordination bus. The operator or one bot owns each task. A handoff updates `owner`, rewrites `**Next step:**`, and appends a dated entry to `## Log` in place.

Never rename or delete a task. Close it with `status: done` and a completion date. Preserve its log. The same protocol applies regardless of the owner's harness.

## 8. Connectors

A deployed vault has one canonical MCP server list. Each entry declares its name, command or URL, environment variable names, and allowed agents. Store secrets outside the vault. Never put environment variable values in the list. Adapters render each harness's native MCP configuration from this one list, so every harness that an agent runs in sees the same allowed connectors. A connector the operator relies on that is missing from one harness is drift, as with rules. Connector provisioning and live connections are outside the demo scope.

## 9. Routines

A deployed vault uses one YAML file per routine. Each routine declares `name`, `agent`, `schedule`, `prompt` or `skill`, `harness`, and `output`. The schedule includes its timezone. The toy timezone is `America/Chicago`.

Headless runs start where unapproved actions deny. Check usage limits before a run. Cron or launchd can call a harness headlessly. Native schedulers are optional. The demo documents routine ownership in agent definitions but implements no scheduler or runner.

## 10. Approval gates

The shared code gates `send`, `buy`, and `delete`. Harness tool configuration must also prevent agents from calling equivalent tools directly. Prompt instructions alone do not enforce a gate. The toy configurations restrict local capabilities. They cannot guarantee the permissions of an installed harness with inherited configuration. A real deployment must disable inherited outbound MCP tools and enforce gates around connected tools.

`request` stores the exact action payload in `Approvals/pending/<id>.md`. A send payload includes every recipient, the subject, and the body. Buy and delete payloads contain the exact supplied request text. The approver must see the exact draft before a decision. Filing a request exits successfully without performing it.

`approve` and `deny` require `--operator` and move the record to the matching folder. Approval does not perform the action. For an unapproved record, `perform` refuses the action and exits with a nonzero status. A successful demo performance appends a completion record to the approved file. Repeating `perform` does not add another completion record. It never calls a network API or performs a real send, purchase, or target deletion.

The `--operator` flag identifies a decision command in this trusted local simulation. It provides no authentication. A deployed system must separate agent capabilities from operator approval authority and bind approval to the exact payload.

## 11. Rule of Two

This section follows Meta's [Agents Rule of Two](https://ai.meta.com/blog/practical-ai-agent-security/) (2025). An agent combines at most two of these capabilities:

- Read untrusted input.
- Read sensitive data.
- Take outbound action.

A triage bot that reads untrusted mail and private context gets no outbound tool: no send, no forward, no web fetch, and writes only to its own inbox. Splitting those capabilities across roles limits the actions available to a compromised session.

## 12. Two front ends on one contract

Personal bot interfaces may expose gated mail or calendar tools. They must not write code repos. Builder sessions may use repo, shell, and GitHub tools. They must not have send tools.

Both front ends use the same vault schemas and approval rules. The toy agents have only read tools. Their adapter commands demonstrate the state changes through a trusted local CLI.

## 13. Schemas and commands

### Agent definition

The adapter parses a limited frontmatter subset. It supports plain scalar strings and JSON strings, lists, or objects on one line. The `payload` field uses a literal block containing JSON. It does not parse full YAML.

Required agent frontmatter fields are `name`, `description`, and `tools`. `tools` is a nonempty JSON list containing a subset of `Read`, `Glob`, and `Grep`. The bot name must match its folder. The body declares its role, scope, privacy tier, and routines.

### Memory card

Every card requires these frontmatter fields:

| Field | Value |
| --- | --- |
| `id` | Stable card identifier |
| `type` | `preference`, `fact`, `person`, `decision`, `instruction`, or `project-context` |
| `summary` | One-line claim |
| `status` | `proposed`, `approved`, `superseded`, or `rejected` |
| `scope` | `global`, `work`, or a project scope such as `project:tide` |
| `sensitivity` | `normal` in the toy vault |
| `origin` | `stated`, `inferred`, or `imported` |
| `source` | A source reference |
| `recorded_by` | The operator or bot that recorded the entry |
| `recorded` | ISO date |

The card body contains the claim and relevant evidence. The toy `cards/` directory contains only approved entries.

### Inbox proposal

`propose` appends a block to the requesting bot's daily file:

```markdown
## HH:MM proposal CT
- type: fact
- summary: Oakline published a changelog for the review.
- origin: stated
- confidence: high
- scope: project:tide
- sensitivity: normal
- source: fictional demo
- conflicts_with: (none known)
- text: Include the fictional Oakline changelog in the Tide CLI review outline.
```

The clock uses CT in `America/Chicago`. Allowed confidence values are `high`, `medium`, and `low`. The toy proposal command accepts `global`, `work`, and `project:tide` scopes. The type, origin, and sensitivity fields follow the card schema.

### Task

The filename is `Tasks/YYYY-MM-DD-slug.md`. Required frontmatter fields are `status`, `owner`, `waiting_on`, `project`, `due`, `priority`, `created`, `completed`, and `source`. Allowed status values are `inbox`, `todo`, `doing`, `waiting`, and `done`. Dates use ISO format. Empty `waiting_on` and `completed` values are allowed.

The body has one `# Title`, one `**Next step:**` line, and one `## Log`. Each log entry uses `- YYYY-MM-DD bot: what changed`.

### Approval

The filename is `Approvals/<status>/<id>.md`. Required fields are `id`, `action`, `requested_by`, `harness`, `created`, `payload`, and `status`. Actions are `send`, `buy`, and `delete`. Statuses are `pending`, `approved`, and `denied`.

The `payload` field is a YAML literal block containing a JSON object. The object preserves the exact recipients, subject, and body for a send, or the exact request text for a buy or delete. Operator decisions move the file without changing the payload. Demo performance adds a record to the body.

### Adapter commands

Both `python adapters/claude_code.py` and `python adapters/codex.py` accept `--vault`, which defaults to `./vault` relative to the working directory. They expose these commands:

| Command | Result |
| --- | --- |
| `gen` | Generate native agent files in `generated/<harness>/` |
| `check` | Report drift between `generated/<harness>/` and a fresh render; exit 1 on drift |
| `propose` | Append an inbox proposal for a known bot |
| `handoff` | Update a task's owner, next step, and log in place |
| `request` | File a pending approval and print its ID and path |
| `approve` | Record an explicit operator approval with `--operator` |
| `deny` | Record an explicit operator denial with `--operator` |
| `perform` | Refuse an unapproved action or record an approved action |
| `status` | Show digest line count, inbox counts, oldest proposal age, open tasks, and pending approvals |

`propose` requires `--bot`, `--type`, `--summary`, and `--text`. It accepts optional `--origin`, `--confidence`, `--scope`, and `--source`. Their defaults are `stated`, `high`, `global`, and `demo`, respectively. Unknown bots are rejected.

`handoff` requires `--task`, `--to`, `--next-step`, `--bot`, and `--note`. The task argument accepts its path or slug. The `--bot` value must match the task's current owner. A handoff never renames the file.

Every `request` requires `--bot`. `request send` requires one or more `--recipient` arguments, plus `--subject` and `--body`. `request buy` and `request delete` require `--payload` for the exact request text.

`approve` and `deny` require `--id` and `--operator`. `perform` requires `--id`.

## 14. Machines and sync

A deployment names one primary machine. Every other machine and every hosted bot reads the same vault and the same `~/.agents` repository. The vault syncs through git or a sync service. Either way, `status` on each machine reports when the vault last changed. An agent that finds its vault copy more than a day behind the primary reports that before it reads memory or updates a task, and does not propose memory from stale context.

A hosted bot that keeps its own skills or memory outside the shared root is a separate copy. Its skills move into the shared repository or stay out of the contract, and its memory reaches the vault only as inbox proposals.

## 15. Data boundaries

Each scope has one system of record. Personal scopes live in the vault. A work scope whose organization runs its own documents, meeting notes, or tickets keeps that material in those systems. The vault holds pointers and the operator's own notes, not copies. Session export and meeting import honor an exclude list per scope, so work transcripts do not land in the personal vault. An agent that works across both scopes reads work material through that scope's connectors and follows the Rule of Two in section 11.

## 16. Builder routing (informative)

Model routing for builder jobs is an operating practice. One routing file maps job types to harness and model, and the generator renders it into each harness's native profiles, as with rules. It is not implemented in the demo and creates no requirement for an adapter.
