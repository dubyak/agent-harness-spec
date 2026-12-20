# Governance notes

By Will Kendall. These notes describe how the [spec](SPEC.md) mechanisms work as controls and the habits that keep them honest. These are my operating rules for a personal setup. At my last company, I took eval tooling through compliance approval, and these are the habits I carry into a larger setup. A company deployment still needs its own review, identity, and audit layer.

## Put each fix at the most deterministic layer

When a bot does something wrong, I ask which layer can stop it for certain. A code gate beats a tool permission, a tool permission beats a skill, and a skill beats a sentence in a prompt. The `perform` command in the adapters (see [SPEC.md](SPEC.md), approvals) refuses an unapproved request in code because a prompt cannot enforce approval. I reach for a prompt rule last.

## Least privilege by role

In the spec, personal bots and builders are separate roles. Following Meta's [Agents Rule of Two](https://ai.meta.com/blog/practical-ai-agent-security/), no agent holds untrusted input, sensitive data, and outbound action together. Personal bots can use gated mail and calendar tools but cannot write to code repos. Builders can use repos and shell but get no send tools. The shared Tasks folder is the handoff between them. A curator is the one bot that can promote a memory proposal, and only after I approve it.

## Human oversight with an audit trail

Approval records hold the exact draft before a decision. The approver reads the full recipients, subject, and body before deciding. Every decision is a file in git, so I can answer who approved what and when. An unattended run starts in deny. A task is never permission to send, buy, or delete anything outside the repo.

## An inferred lesson needs two sightings

When I correct a bot directly, the correction becomes a rule or skill proposal the first time, and I still approve the edit. When a bot only infers a lesson from watching, it proposes nothing durable until it sees the pattern twice. That keeps one odd afternoon from becoming policy. A curator drafts the proposal and I approve it.

## Treat "unknown" as an output

A bot may answer "unknown" or "I could not verify this." It must show evidence before it reports a task done. A finished run is not a deploy, and a green summary with no evidence counts as not done.

## Measure drift, not intentions

A setup that is designed but not running looks the same as one that works until you check. I treat three signals as failures: a native config that differs from its source (`check` exits 1), a memory proposal past its review limit, and a vault copy that lags the primary machine. Each one shows up in a command's output, not in my memory of what I set up.

## Re-test on a model swap

I tune skills and rules against a specific model. A model swap is a change like any other. I re-run the checks before I trust the same skill on a new model, and I compare the new run against a fresh baseline on the same code.

## Retire what does not earn its place

A skill or rule stays only if it beats the baseline without it. If an eval shows no gain, I delete it. Fewer instructions are easier to audit.

## What this does not cover

This repo does not cover identity, retention policy, access review, or incident response. Those belong to whoever deploys an agent at scale.
