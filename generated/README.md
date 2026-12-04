# Generated agent files

Adapters write native agent files to `generated/claude-code/` and `generated/codex/`. These directories are ignored by Git. Never hand-edit their contents.

Edit `vault/Agents/<name>/AGENT.md`, then run the matching adapter's `gen` command. The adapters do not write to the operator's native configuration directories.

Generation refuses stale output files instead of deleting them. After removing an agent identity, start from an empty output directory before regenerating.

These files are local artifacts. The demo never installs them or invokes a native harness. A real deployment must disable inherited outbound MCP tools and enforce approval gates around connected tools.
