import json
import re
import shutil
import unittest
from pathlib import Path

from tests.test_vault import VaultTestCase, frontmatter_value

try:
    import tomllib
except ImportError:
    tomllib = None


class AdapterTests(VaultTestCase):
    def test_generation_is_deterministic_and_includes_approval_rules(self):
        for harness, destination in (("claude_code", "claude-code"), ("codex", "codex")):
            with self.subTest(harness=harness):
                self.cli(harness, "gen")
                generated = self.workspace / "generated" / destination
                first = self.snapshot(generated)
                self.assertTrue(first)
                self.cli(harness, "gen")
                self.assertEqual(self.snapshot(generated), first)
                text = "\n".join(value.decode() for value in first.values()).lower()
                for bot in ("research", "writer", "curator"):
                    self.assertIn(bot, text)
                for action in ("send", "buy", "delete"):
                    self.assertIn(action, text)
                self.assertRegex(text, r"deny|ask|approval")
                self.assertTrue(any(path.name == "AGENTS.md" or path.name == "CLAUDE.md"
                                    for path in first))
                if harness == "claude_code":
                    permissions = json.loads((generated / "settings.json").read_text())["permissions"]
                    self.assertEqual(set(permissions["allow"]), {"Read", "Glob", "Grep"})
                    for tool in ("Bash", "Write", "Edit", "WebFetch", "WebSearch", "mcp__*"):
                        self.assertIn(tool, permissions["deny"])
                    for bot in ("research", "writer", "curator"):
                        self.assertEqual(frontmatter_value(
                            generated / "agents" / (bot + ".md"), "name"), bot)
                else:
                    config = (generated / "agents.toml").read_text()
                    for bot in ("research", "writer", "curator"):
                        self.assertIn("[agents." + bot + "]", config)

    def test_codex_role_paths_resolve_and_disable_action_tools(self):
        self.cli("codex", "gen")
        generated = self.workspace / "generated/codex"
        config = (generated / "agents.toml").read_text()
        if tomllib is not None:
            tomllib.loads(config)
        paths = re.findall(r'(?m)^config_file = (".*")$', config)
        self.assertEqual(len(paths), 3)
        for raw in paths:
            relative = json.loads(raw)
            self.assertFalse(Path(relative).is_absolute())
            role = generated / relative
            self.assertEqual(role.resolve().parent, generated.resolve())
            self.assertEqual(role.suffix, ".toml")
            self.assertTrue(role.is_file())
            content = role.read_text()
            if tomllib is not None:
                tomllib.loads(content)
            for field, value in (("sandbox_mode", "read-only"), ("approval_policy", "never"),
                                 ("web_search", "disabled")):
                self.assertRegex(content, r"(?m)^" + field + ' = "' + value + '"$')
            self.assertRegex(content, r"\[features\]\s+shell_tool = false(?:\s|$)")
            self.assertRegex(content, r"\[apps\._default\]\s+enabled = false(?:\s|$)")

    def test_removed_agent_requires_empty_generation_destination(self):
        for harness in ("claude_code", "codex"):
            self.cli(harness, "gen")
        before = self.snapshot(self.workspace / "generated")
        shutil.rmtree(self.vault / "Agents/research")
        for harness in ("claude_code", "codex"):
            with self.subTest(harness=harness):
                result = self.cli(harness, "gen", succeeds=False)
                self.assertIn("stale", result.stderr.lower())
                self.assertEqual(self.snapshot(self.workspace / "generated"), before)

    def test_adapters_see_each_others_proposals(self):
        baseline = self.cli("codex", "status").stdout
        counts = {}
        for bot in ("research", "writer"):
            match = re.search(r"(?m)^\s*" + bot + r": (\d+)$", baseline)
            self.assertIsNotNone(match, baseline)
            counts[bot] = int(match.group(1))
        self.cli("claude_code", "propose", "--bot", "research", "--type", "fact",
                 "--summary", "Oakline published a changelog", "--text", "Review it Friday.")
        first = self.cli("codex", "status").stdout
        self.assertRegex(first, r"(?m)^\s*research: " + str(counts["research"] + 1) + r"$")
        self.cli("codex", "propose", "--bot", "writer", "--type", "fact",
                 "--summary", "Review draft is ready", "--text", "The outline has evidence.")
        claude = self.cli("claude_code", "status").stdout
        codex = self.cli("codex", "status").stdout
        self.assertEqual(claude, codex)
        for bot in ("research", "writer"):
            self.assertRegex(claude, r"(?m)^\s*" + bot + ": " + str(counts[bot] + 1) + r"$")
        self.assertIn("Collect the Oakline changelog notes", claude)


    def test_check_reports_hand_edits_missing_and_stale_files(self):
        for harness, destination, pointer in (("claude_code", "claude-code", "CLAUDE.md"),
                                              ("codex", "codex", "AGENTS.md")):
            with self.subTest(harness=harness):
                generated = self.workspace / "generated" / destination
                self.assertIn("missing: " + pointer, self.cli(harness, "check", succeeds=False).stdout)
                self.cli(harness, "gen")
                self.assertIn("No drift", self.cli(harness, "check").stdout)
                with (generated / pointer).open("a") as stream:
                    stream.write("Hand-copied rule.\n")
                (generated / "extra.md").write_text("leftover\n")
                before = self.snapshot(generated)
                result = self.cli(harness, "check", succeeds=False)
                self.assertEqual(result.returncode, 1)
                self.assertIn("changed: " + pointer, result.stdout)
                self.assertIn("stale: extra.md", result.stdout)
                self.assertEqual(self.snapshot(generated), before)

if __name__ == "__main__":
    unittest.main()
