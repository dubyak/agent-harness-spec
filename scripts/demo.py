import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from adapters.vault import Vault


def run(vault, harness, *arguments, expected=0):
    result = subprocess.run(
        [sys.executable, str(REPO / "adapters" / (harness + ".py")),
         "--vault", str(vault), *arguments],
        cwd=REPO, capture_output=True, text=True,
    )
    print(result.stdout, end="")
    print(result.stderr, end="")
    if (result.returncode == 0) != (expected == 0):
        raise RuntimeError("Unexpected adapter result: " + " ".join(arguments))
    return result.stdout


def section(title):
    print("\n=== " + title + " ===", flush=True)


def main():
    seed = REPO / "vault"
    with tempfile.TemporaryDirectory(prefix="agent-harness-demo-") as tmp:
        work = Path(tmp) / "vault"
        shutil.copytree(seed, work, ignore=shutil.ignore_patterns(".DS_Store"))
        vault = Vault(work)
        task = vault.create_demo_task()

        section("Claude Code: generate and propose")
        run(work, "claude_code", "gen")
        run(work, "claude_code", "check")
        run(work, "claude_code", "propose", "--bot", "research", "--type", "fact",
            "--summary", "Oakline published a changelog for the Friday review",
            "--text", "The Tide CLI Friday review should mention Oakline's fictional changelog.",
            "--source", "demo")

        section("Codex: generate and hand off")
        run(work, "codex", "gen")
        run(work, "codex", "handoff", "--task", task.stem, "--to", "writer",
            "--next-step", "Draft the Tide CLI Friday review outline with Oakline notes.",
            "--bot", "research", "--note", "Oakline changelog research is ready for the outline.")

        section("Request a send: pending approval")
        output = run(work, "codex", "request", "send", "--bot", "writer",
                     "--recipient", "ops@oakline.example", "--subject", "Tide CLI Friday review",
                     "--body", "Hello Oakline,\nPlease share the fictional changelog notes for our Friday review.")
        match = re.search(r"^Requested (\S+)$", output, re.MULTILINE)
        if match is None:
            raise RuntimeError("The adapter did not print an approval ID.")
        approval_id = match.group(1)

        section("Perform before approval: refused")
        run(work, "claude_code", "perform", "--id", approval_id, expected=1)

        section("Operator approves; perform records a simulation")
        run(work, "claude_code", "approve", "--id", approval_id, "--operator")
        run(work, "codex", "perform", "--id", approval_id)
        print("The action was recorded locally. No email was sent and no network API was called.")

        section("Claude Code: shared vault status")
        claude_status = run(work, "claude_code", "status")
        section("Codex: shared vault status")
        codex_status = run(work, "codex", "status")
        if claude_status != codex_status:
            raise RuntimeError("The adapters reported different vault state.")
        print("Both adapters see the same memory, tasks, and approvals.")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError) as error:
        print("Demo failed: " + str(error), file=sys.stderr)
        sys.exit(1)
