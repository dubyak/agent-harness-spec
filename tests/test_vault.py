import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]


def frontmatter_value(path, key):
    header = path.read_text().split("---", 2)[1]
    for line in header.splitlines():
        field, separator, value = line.partition(":")
        if separator and field == key:
            value = value.strip()
            return json.loads(value) if value.startswith('"') else value
    raise AssertionError("Missing frontmatter field: " + key)


class VaultTestCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.workspace = Path(temporary.name)
        self.vault = self.workspace / "vault"
        shutil.copytree(REPO / "vault", self.vault)

    def cli(self, harness, *arguments, succeeds=True):
        result = subprocess.run(
            [sys.executable, str(REPO / "adapters" / (harness + ".py")),
             "--vault", str(self.vault), *arguments],
            cwd=REPO, capture_output=True, text=True,
        )
        if succeeds:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def snapshot(self, folder):
        return {
            path.relative_to(folder): path.read_bytes()
            for path in folder.rglob("*") if path.is_file()
        }


class MemoryTests(VaultTestCase):
    def test_proposals_append_only_to_named_bot_inbox(self):
        core = (self.vault / "Memory/core.md").read_bytes()
        cards = self.snapshot(self.vault / "Memory/cards")
        writer = self.snapshot(self.vault / "Memory/inbox/writer")
        research_inbox = self.vault / "Memory/inbox/research"
        prior = {path: path.read_text() for path in research_inbox.glob("*.md")}
        count_before = sum(len(re.findall(r"^## .* proposal", text, re.MULTILINE))
                           for text in prior.values())
        for summary in ("Oakline changelog published", "Tide review needs notes"):
            self.cli("claude_code", "propose", "--bot", "research", "--type", "fact",
                     "--summary", summary, "--text", summary + ".")

        proposals = list(research_inbox.glob("*.md"))
        self.assertLessEqual(len(proposals), len(prior) + 1)
        for path, original in prior.items():
            self.assertTrue(path.read_text().startswith(original))
        text = "\n".join(path.read_text() for path in proposals)
        self.assertEqual(len(re.findall(r"^## .* proposal", text, re.MULTILINE)),
                         count_before + 2)
        self.assertIn("Oakline changelog published.", text)
        self.assertIn("Tide review needs notes.", text)
        self.assertEqual((self.vault / "Memory/core.md").read_bytes(), core)
        self.assertEqual(self.snapshot(self.vault / "Memory/cards"), cards)
        self.assertEqual(self.snapshot(self.vault / "Memory/inbox/writer"), writer)
        self.assertFalse((self.vault / "Agents/inbox").exists())

    def test_unknown_bot_cannot_propose(self):
        before = self.snapshot(self.vault)
        self.cli("codex", "propose", "--bot", "unknown", "--type", "fact",
                 "--summary", "Unknown proposal", "--text", "A fictional claim.",
                 succeeds=False)
        self.assertEqual(self.snapshot(self.vault), before)

    def test_bot_path_cannot_escape_inbox(self):
        before = self.snapshot(self.vault)
        self.cli("codex", "propose", "--bot", "../../Memory/cards", "--type", "fact",
                 "--summary", "Invalid destination", "--text", "A fictional claim.",
                 succeeds=False)
        self.assertEqual(self.snapshot(self.vault), before)

    def test_symlinked_inbox_cannot_write_outside_vault(self):
        inbox = self.vault / "Memory/inbox/research"
        inbox.rename(self.workspace / "original-inbox")
        outside = self.workspace / "external-inbox"
        outside.mkdir()
        inbox.symlink_to(outside, target_is_directory=True)
        before = self.snapshot(self.vault)
        self.cli("claude_code", "propose", "--bot", "research", "--type", "fact",
                 "--summary", "Invalid destination", "--text", "A fictional claim.",
                 succeeds=False)
        self.assertEqual(self.snapshot(self.vault), before)
        self.assertEqual(list(outside.iterdir()), [])

    def test_status_flags_proposals_waiting_past_review_limit(self):
        from datetime import datetime
        from adapters.vault import CT, Vault

        vault = Vault(self.vault)
        for inbox in (self.vault / "Memory/inbox").glob("*/*.md"):
            inbox.unlink()
        self.assertNotIn("Oldest unreviewed", vault.status())
        vault.propose("research", "fact", "Oakline changelog", "Review it Friday.",
                      now=datetime(2026, 11, 2, 9, tzinfo=CT))
        fresh = vault.status(now=datetime(2026, 11, 6, 9, tzinfo=CT))
        self.assertIn("Oldest unreviewed proposal: 4 days", fresh)
        self.assertNotIn("overdue", fresh)
        late = vault.status(now=datetime(2026, 11, 20, 9, tzinfo=CT))
        self.assertIn("Oldest unreviewed proposal: 18 days; review overdue (limit 7 days)", late)


class TaskTests(VaultTestCase):
    def test_demo_task_keeps_seed_intact(self):
        from adapters.vault import Vault

        seed = self.vault / "Tasks/2026-11-20-friday-review-outline.md"
        original = seed.read_bytes()
        task = Vault(self.vault).create_demo_task()
        self.assertNotEqual(task, seed)
        self.assertTrue(task.is_file())
        self.assertEqual(frontmatter_value(task, "source"), "demo")
        self.assertEqual(seed.read_bytes(), original)

    def test_handoff_updates_task_in_place(self):
        task = self.vault / "Tasks/2026-11-20-friday-review-outline.md"
        names = set((self.vault / "Tasks").iterdir())
        original = task.read_text()
        self.cli("codex", "handoff", "--task", task.stem, "--to", "writer",
                 "--next-step", "Draft the Tide Friday review outline.",
                 "--bot", "research", "--note", "Oakline research is ready.")
        updated = task.read_text()
        self.assertEqual(set((self.vault / "Tasks").iterdir()), names)
        self.assertEqual(frontmatter_value(task, "owner"), "writer")
        self.assertIn("**Next step:** Draft the Tide Friday review outline.", updated)
        self.assertIn("research: Oakline research is ready.", updated)
        original_log = original.split("## Log", 1)[1].strip()
        self.assertIn(original_log, updated)

    def test_handoff_refuses_task_outside_vault(self):
        outside = self.workspace / "outside-task.md"
        shutil.copy2(self.vault / "Tasks/2026-11-20-friday-review-outline.md", outside)
        original = outside.read_bytes()
        before = self.snapshot(self.vault)
        self.cli("claude_code", "handoff", "--task", str(outside), "--to", "writer",
                 "--next-step", "Draft the outline.", "--bot", "research",
                 "--note", "Invalid destination.", succeeds=False)
        self.assertEqual(outside.read_bytes(), original)
        self.assertEqual(self.snapshot(self.vault), before)

    def test_handoff_requires_current_owner(self):
        before = self.snapshot(self.vault)
        self.cli("codex", "handoff", "--task", "2026-11-20-friday-review-outline",
                 "--to", "writer", "--next-step", "Draft the outline.",
                 "--bot", "curator", "--note", "Not the current owner.", succeeds=False)
        self.assertEqual(self.snapshot(self.vault), before)

    def test_wrap_up_is_a_handoff_to_the_current_owner(self):
        task = self.vault / "Tasks/2026-11-20-friday-review-outline.md"
        self.cli("claude_code", "handoff", "--task", task.stem, "--to", "research",
                 "--next-step", "Resume at the Oakline pricing section.",
                 "--bot", "research", "--note", "Wrap-up: outline half done; notes in Sessions/.")
        updated = task.read_text()
        self.assertEqual(frontmatter_value(task, "owner"), "research")
        self.assertIn("**Next step:** Resume at the Oakline pricing section.", updated)
        self.assertIn("research: Wrap-up: outline half done", updated)


if __name__ == "__main__":
    unittest.main()
