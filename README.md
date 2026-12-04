# Agent harness spec

By Will Kendall

This repo is a written contract and a runnable toy for personal AI agents: memory, tasks, and approvals live in one Markdown vault, two adapters generate Claude Code and Codex config from one agent definition, and outbound actions stay blocked in code until an operator approves.

It is for people running several coding or assistant agents who want to switch tools without losing memory and want an approval gate that a prompt cannot bypass.

## What you can do

From the repo root with Python 3 (standard library only), you can run the 19-test suite, run the end-to-end demo, generate Claude Code and Codex config from one set of agent definitions, and walk an outbound action through `request`, `approve`, `deny`, and `perform` from the command line.

### Run the tests and the demo

```sh
python3 -m unittest
python3 scripts/demo.py
```

`python3 -m unittest` runs 19 tests against temporary copies of `vault/` and prints `Ran 19 tests ... OK`. The committed `vault/` files stay unchanged.

`python3 scripts/demo.py` copies `vault/` into a temporary directory and runs both adapters against that copy. It walks through five steps:

1. Generates Claude Code and Codex configs, then proposes one fact to `Memory/inbox/research/`.
2. Hands off a dated copy of the seed task from `research` to `writer`.
3. Files a pending `send` request to `ops@oakline.example` and runs `perform`, which fails with `Error: Approval is not in approved/; action blocked`.
4. Approves the request with `--operator` and runs `perform` again to record a local simulation.
5. Prints matching `status` output from both adapters: 4 nonempty content lines in `Memory/core.md`, 1 inbox proposal under `research`, 2 open tasks, and no pending approvals.

The demo never sends email or calls a network API. It leaves `vault/` unchanged.

### Generate Claude Code and Codex config

```sh
python3 adapters/claude_code.py --vault ./vault gen
python3 adapters/codex.py --vault ./vault gen
```

Both commands read `vault/Agents/<name>/AGENT.md` for the 3 agents (`curator`, `research`, `writer`) and print each generated path:

- `claude_code.py gen` writes 5 files under `generated/claude-code/`: `CLAUDE.md`, `settings.json`, and `agents/{curator,research,writer}.md`.
- `codex.py gen` writes 8 files under `generated/codex/`: `AGENTS.md`, `agents.toml`, and `{curator,research,writer}.{md,toml}`.

Neither adapter installs config into your home directory or launches a native tool. Generation refuses stale files in `generated/` if an agent is removed.

### Try the approval gate from the command line

```sh
python3 adapters/claude_code.py --help
python3 adapters/codex.py --help
```

Both commands list the 8 subcommands: `gen`, `propose`, `handoff`, `request`, `approve`, `deny`, `perform`, and `status`.

To test `request`, `approve`, `deny`, and `perform` without editing the committed `vault/`, run against a temporary copy:

```sh
cp -R ./vault /tmp/toy-vault
python3 adapters/codex.py --vault /tmp/toy-vault request send \
  --bot writer --recipient ops@oakline.example \
  --subject "Tide CLI Friday review" --body "Please share the changelog notes."
```

`request` prints `Requested <id>`, writes the exact JSON payload to `Approvals/pending/<id>.md`, and exits without performing the action. Using that printed `<id>`:

```sh
python3 adapters/claude_code.py --vault /tmp/toy-vault perform --id <id>
python3 adapters/claude_code.py --vault /tmp/toy-vault approve --id <id> --operator
python3 adapters/codex.py --vault /tmp/toy-vault perform --id <id>
```

The first `perform` exits with code 2 and prints `Error: Approval is not in approved/; action blocked`. `approve --operator` moves the file to `Approvals/approved/<id>.md` without performing the action. The second `perform` appends a local completion record to that file and prints `Simulation only; no network action.` To deny a request instead, run `deny --id <id> --operator`. That moves the file to `Approvals/denied/<id>.md`, and `perform` keeps exiting with code 2. `request` also accepts `buy` and `delete` with `--payload`. Delete `/tmp/toy-vault` when you finish.

## The problem

When you switch between AI tools like Claude Code and Codex, memory stored inside one tool stays behind, and duplicate agent definitions drift out of sync. A prompt can ask an agent to check with you before sending email, spending money, or deleting a target, yet a prompt cannot enforce that boundary on its own.

This contract keeps shared memory, tasks, and approvals in one Markdown vault, generates tool config from one `AGENT.md` per agent, and enforces the outbound gate in shared Python code in [adapters/vault.py](adapters/vault.py).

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

I wrote this as my personal setup contract and a working local toy. At my last company, I was the PM leading the squad that built our customer service agent platform. I built the eval set hands-on. I managed the internal engineers, engineering contractors, and cross-functional team, and I coached teammates on AI, evals, and agents. Here it is just me, so I own the product decisions and the tooling.

## Key decisions and tradeoffs

### Markdown vault over a database

Storing memory, tasks, and approvals as Markdown files lets me read, search, and carry the vault across tools with standard file utilities. The tradeoff is slower structured queries and a need to coordinate concurrent writers.

### Code gates over prompt rules

Shared code in [adapters/vault.py](adapters/vault.py) refuses `perform` on `send`, `buy`, and `delete` until the exact request is approved. A connected deployment still needs a trusted approval boundary outside the agent session and controls around outbound tools.

### One AGENT.md per agent

Each agent has one definition under `vault/Agents/<name>/AGENT.md`. The [Claude Code](adapters/claude_code.py) and [Codex](adapters/codex.py) adapters generate native config files from that source so tool configs match. The tradeoff is updating the adapters whenever a tool changes its native format.

### Agent inboxes before canonical memory

Agents append new claims only to their own daily file under `vault/Memory/inbox/<agent>/`. A curator promotes claims into `vault/Memory/cards/` and `vault/Memory/core.md` only after operator approval. This adds review work. Memory promotion is specified in [SPEC.md](SPEC.md) and left out of the demo code.

### Shared Tasks folder for handoffs

Files in `vault/Tasks/` keep task owner, next step, and dated log entries in one place across tools without renaming files. Handoffs still require coordination, and holding a task never authorizes an outbound action.

### Separate roles under the Rule of Two

Following Meta's [Agents Rule of Two](https://ai.meta.com/blog/practical-ai-agent-security/), personal agents and code builders hold separate access. The shared `vault/Tasks/` folder carries handoffs between them. Switching sessions adds friction. In return, a compromised session has fewer capabilities to combine.

## What it shows

The example uses fictional data: Alex Rivera runs Northshore Labs, which builds Tide CLI, and 3 agents (`research`, `writer`, `curator`) share the vault. This code has not been run on live traffic and makes no production claims.

`python3 -m unittest` passes all 19 tests, and `python3 scripts/demo.py` runs end to end locally. Both [adapters/claude_code.py](adapters/claude_code.py) and [adapters/codex.py](adapters/codex.py) operate on the same vault, `perform` blocks unapproved actions with exit code 2, and an approved `perform` writes a local simulation record without sending email, spending money, or deleting a target.

- [SPEC.md](SPEC.md) defines the vault contract, file schemas, and adapter commands.
- [GOVERNANCE.md](GOVERNANCE.md) explains how these mechanisms act as controls, including human oversight, audit trails, model-swap re-tests, and monitoring habits. Evals and monitoring are documented there and are not built into this demo.
- [vault/](vault/) contains the fictional memory cards, `Memory/core.md` digest, seed task, agent definitions, and approval folders.
- [scripts/demo.py](scripts/demo.py) runs the local walkthrough across both adapters on a temporary copy of `vault/`.

## Scope

The standard-library parser supports a narrow frontmatter subset: plain scalar strings, single-line JSON strings and lists, and literal JSON approval payloads. Arbitrary YAML needs a full YAML parser.

The `--operator` flag marks an explicit operator decision in this trusted local simulation; it does not authenticate a person. A real deployment needs an approval service or separate operator boundary and must disable inherited outbound tools in the installed agent tool.

Hosted execution, real email, payments, connector provisioning, memory importers, routine runners, and shared skill installation are out of scope. Other tools could follow the contract. This repo implements adapters only for Claude Code and Codex.

The [MIT license](LICENSE) covers the code and documents.
