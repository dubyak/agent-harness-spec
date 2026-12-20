# Agent harness spec

By Will Kendall

A written contract and runnable local toy for personal AI agents: memory, tasks, and approvals live in one Markdown vault, two adapters generate Claude Code and Codex config from one agent definition, and outbound actions stay blocked in code until an operator approves them.

Built for people running multiple coding or assistant agents who want to swap tools without losing memory, and who want an approval gate a prompt cannot talk its way around.

## How it works

When you switch between tools like Claude Code and Codex, tool-local memory gets left behind and duplicate agent definitions drift apart. Putting shared memory, tasks, and approvals in a plain Markdown vault keeps one source of truth, while [adapters/vault.py](adapters/vault.py) enforces outbound approval gates in code rather than in prompts.

```mermaid
flowchart TB
  agents["Agents<br/>research, writer, curator<br/>one AGENT.md each"]
  harness["Harness adapters<br/>Claude Code, Codex<br/>generate native config"]
  tools["Tools<br/>read-only by default"]
  vault[("Markdown vault<br/>memory, tasks, approvals<br/>source of truth")]
  gate{"Approval gate in code<br/>perform refuses until approved"}
  out["Outbound action<br/>send, buy, delete<br/>recorded only in this demo"]
  op(["Operator<br/>approves or denies every outbound action<br/>approves memory promotion"])
  ev["Evals<br/>re-run on model swap"]
  mon["Monitoring<br/>audit sample, evidence before done"]

  agents --> harness
  harness --> tools
  harness <--> vault
  vault -->|"request, exact draft"| gate
  op -->|decision| gate
  gate -->|approved only| out
  vault -.-> ev
  vault -.-> mon
  ev -.-> op
  mon -.-> op

  classDef planned stroke-dasharray: 5 5,fill:#f6f6f6,color:#444
  class ev,mon planned
```

The dashed boxes describe evals and monitoring in [GOVERNANCE.md](GOVERNANCE.md); they are not built into this demo. [PNG fallback](docs/images/architecture.png) | [SVG](docs/images/architecture.svg)

## Try it locally

Requires Python 3 (standard library only, no network calls, and the committed `vault/` stays untouched).

```sh
git clone https://github.com/dubyak/agent-harness-spec.git
cd agent-harness-spec
python3 -m unittest
python3 scripts/demo.py
```

- `python3 -m unittest` runs all 22 tests against temporary copies of `vault/`.
- `python3 scripts/demo.py` runs both adapters end-to-end on a temporary copy of the fictional Northshore Labs vault:
  1. Generates Claude Code and Codex configs from `vault/Agents/<name>/AGENT.md` and proposes a fact to `Memory/inbox/research/`.
  2. Hands off a dated copy of the seed task from `research` to `writer`.
  3. Files a pending `send` request to `ops@oakline.example` and calls `perform`, which fails with exit code 2 (`Error: Approval is not in approved/; action blocked`).
  4. Approves the exact request with `--operator` and reruns `perform` to record a local simulation.
  5. Prints matching `status` output from both adapters.

<details>
<summary>CLI walkthrough: generate native configs and step through request / approve / deny / perform</summary>

### Generate Claude Code and Codex config

```sh
python3 adapters/claude_code.py --vault ./vault gen
python3 adapters/codex.py --vault ./vault gen
```

- `claude_code.py gen` writes 5 files under `generated/claude-code/`: `CLAUDE.md`, `settings.json`, and `agents/{curator,research,writer}.md`.
- `codex.py gen` writes 8 files under `generated/codex/`: `AGENTS.md`, `agents.toml`, and `{curator,research,writer}.{md,toml}`.

Neither adapter installs config into your home directory or launches a native tool, and generation refuses stale files if an agent is removed.

Run `check` to catch drift. It compares `generated/<harness>/` with a fresh render, lists every missing, hand-edited, or stale file, and exits 1 without writing anything:

```sh
python3 adapters/codex.py --vault ./vault check
```

### Step through the approval gate manually

```sh
cp -R ./vault /tmp/toy-vault
python3 adapters/codex.py --vault /tmp/toy-vault request send \
  --bot writer --recipient ops@oakline.example \
  --subject "Tide CLI Friday review" --body "Please share the changelog notes."
```

Using the `<id>` printed by `request`:

```sh
python3 adapters/claude_code.py --vault /tmp/toy-vault perform --id <id>          # blocked (exit 2)
python3 adapters/claude_code.py --vault /tmp/toy-vault approve --id <id> --operator
python3 adapters/codex.py --vault /tmp/toy-vault perform --id <id>                # local simulation recorded
```

To deny instead, run `deny --id <id> --operator` (moves the file to `Approvals/denied/<id>.md`, and `perform` keeps exiting with code 2). `request` also accepts `buy` and `delete` with `--payload`. Delete `/tmp/toy-vault` when done.

</details>

## Key decisions and tradeoffs

I wrote this as my personal setup contract and a working local toy. At my last company, I was the PM leading the squad that built our customer service agent platform, and I built the eval set hands-on while managing internal engineers, contractors, and cross-functional teammates. Here it is just me, so I own the product decisions and the tooling.

- **Markdown vault over a database:** Storing memory, tasks, and approvals as Markdown lets me read, search, and carry the vault across tools with standard file utilities. The tradeoff is slower structured queries and coordinating concurrent writers.
- **Code gates over prompt rules:** Shared code in [adapters/vault.py](adapters/vault.py) refuses `perform` on `send`, `buy`, and `delete` until the exact request is approved. A connected deployment still needs a trusted approval boundary outside the agent session and controls around outbound tools.
- **One `AGENT.md` per agent:** Each agent has one definition under `vault/Agents/<name>/AGENT.md`. The [Claude Code](adapters/claude_code.py) and [Codex](adapters/codex.py) adapters generate native configs from that source so tool configs stay in sync. The tradeoff is updating adapters when a tool changes its native format.
- **Agent inboxes before canonical memory:** Agents append new claims only to their own daily file under `vault/Memory/inbox/<agent>/`. A curator promotes claims into `vault/Memory/cards/` and `vault/Memory/core.md` only after operator approval (specified in [SPEC.md](SPEC.md), omitted from the toy code).
- **Shared Tasks folder for handoffs:** Files in `vault/Tasks/` keep task owner, next step, and dated logs in one place without renaming files. Holding a task never authorizes an outbound action.
- **Separate roles under the Rule of Two:** Following Meta's [Agents Rule of Two](https://ai.meta.com/blog/practical-ai-agent-security/), personal agents and code builders hold separate access and hand off through `vault/Tasks/`. Switching sessions adds friction in exchange for a smaller blast radius.

## What's inside

- [SPEC.md](SPEC.md): Vault contract, file schemas, and adapter commands.
- [GOVERNANCE.md](GOVERNANCE.md): Human oversight, audit trails, model-swap re-tests, and monitoring habits (documented here; not built into the demo).
- [vault/](vault/): Fictional Northshore Labs / Tide CLI memory cards, `Memory/core.md`, seed task, agent definitions (`research`, `writer`, `curator`), and approval folders.
- [adapters/](adapters/): Shared vault logic plus Claude Code and Codex adapters.
- [scripts/demo.py](scripts/demo.py) & [tests/](tests/): Offline walkthrough and 22 unit tests.

## Scope

The standard-library parser supports a narrow frontmatter subset (plain scalar strings, single-line JSON strings and lists, and literal JSON approval payloads); arbitrary YAML needs a full YAML parser. `--operator` marks an explicit operator decision in this trusted local simulation and does not authenticate a person. Hosted execution, real email, payments, connector provisioning, memory importers, and routine runners are out of scope.

Licensed under the [MIT license](LICENSE).
