"""Claude Code adapter for the shared vault contract."""

if __package__:
    from .vault import main
else:
    from vault import main


if __name__ == "__main__":
    raise SystemExit(main("claude-code"))
