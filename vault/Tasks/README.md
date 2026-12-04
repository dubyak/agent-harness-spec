# Task protocol

One Markdown file represents one task. Its filename is `YYYY-MM-DD-slug.md`. The owner is the operator or one of research, writer, and curator. Keep the filename stable.

## Required frontmatter

Every task declares `status`, `owner`, `waiting_on`, `project`, `due`, `priority`, `created`, `completed`, and `source`. Use `inbox`, `todo`, `doing`, `waiting`, or `done` for status. Dates use ISO format. Use an empty value for `waiting_on` or `completed` when no value applies.

## Body

Start with one `# Title`. Include one `**Next step:**` line that says what the current owner should do. Keep a `## Log` with dated entries in this form:

```markdown
- 2026-11-20 research: Collected the fictional review brief.
```

## Handoff and closure

The current owner hands off through the adapter. A handoff sets the new owner, rewrites the next step, and appends a log entry in place. The `--bot` argument must identify the current owner.

Never rename or delete tasks. To close a task, set `status: done`, add the completion date, and record the result in the log. Preserve the file and its history across harness changes.
