import json
import re
import unittest
from unittest import mock

from adapters.vault import Vault
from tests.test_vault import VaultTestCase, frontmatter_value


def read_payload(path):
    lines = path.read_text().splitlines()
    start = lines.index("payload: |") + 1
    block = []
    for line in lines[start:]:
        if not line.startswith("  "):
            break
        block.append(line[2:])
    return json.loads("\n".join(block))


class ApprovalTests(VaultTestCase):
    def request_send(self, harness="claude_code"):
        draft = {
            "recipients": ["ops@oakline.example", "alex@northshore.example"],
            "subject": 'Tide review: "Friday"',
            "body": "Hello Oakline,\nPlease share the changelog notes.\nThank you.",
        }
        result = self.cli(harness, "request", "send", "--bot", "writer",
                          "--recipient", draft["recipients"][0],
                          "--recipient", draft["recipients"][1],
                          "--subject", draft["subject"], "--body", draft["body"])
        match = re.search(r"^Requested (\S+)$", result.stdout, re.MULTILINE)
        self.assertIsNotNone(match, result.stdout)
        return match.group(1), draft

    def test_request_preserves_exact_draft_and_stays_pending(self):
        approval_id, draft = self.request_send()
        pending = self.vault / "Approvals/pending" / (approval_id + ".md")
        self.assertEqual(read_payload(pending), draft)
        text = pending.read_text()
        for field, value in {"action": "send", "requested_by": "writer",
                             "harness": "claude-code", "status": "pending"}.items():
            self.assertEqual(frontmatter_value(pending, field), value)
        self.assertNotIn("Action recorded:", text)
        self.assertFalse((self.vault / "Approvals/approved" / pending.name).exists())

    def test_perform_requires_approval_then_records_once_without_network(self):
        approval_id, draft = self.request_send()
        pending = self.vault / "Approvals/pending" / (approval_id + ".md")
        original = pending.read_bytes()
        self.cli("codex", "perform", "--id", approval_id, succeeds=False)
        self.assertEqual(pending.read_bytes(), original)
        self.cli("codex", "approve", "--id", approval_id, "--operator")
        approved = self.vault / "Approvals/approved" / pending.name
        self.assertFalse(pending.exists())
        self.assertEqual(read_payload(approved), draft)
        self.assertNotIn("Action recorded:", approved.read_text())
        with mock.patch("socket.socket", side_effect=AssertionError("Network use forbidden")):
            Vault(self.vault).perform(approval_id)
        self.assertEqual(read_payload(approved), draft)
        self.assertEqual(approved.read_text().count("Action recorded:"), 1)
        first = approved.read_bytes()
        self.cli("claude_code", "perform", "--id", approval_id)
        self.assertEqual(approved.read_bytes(), first)

    def test_operator_signal_is_required(self):
        approval_id, _ = self.request_send()
        before = self.snapshot(self.vault / "Approvals")
        for command in ("approve", "deny"):
            with self.subTest(command=command):
                self.cli("codex", command, "--id", approval_id, succeeds=False)
                self.assertEqual(self.snapshot(self.vault / "Approvals"), before)

    def test_denied_request_cannot_be_performed(self):
        approval_id, _ = self.request_send("codex")
        self.cli("claude_code", "deny", "--id", approval_id, "--operator")
        denied = self.vault / "Approvals/denied" / (approval_id + ".md")
        self.assertTrue(denied.exists())
        self.assertEqual(frontmatter_value(denied, "status"), "denied")
        before = self.snapshot(self.vault / "Approvals")
        self.cli("codex", "perform", "--id", approval_id, succeeds=False)
        self.assertEqual(self.snapshot(self.vault / "Approvals"), before)

    def test_pending_status_cannot_be_bypassed_by_moving_file(self):
        approval_id, _ = self.request_send()
        pending = self.vault / "Approvals/pending" / (approval_id + ".md")
        misplaced = self.vault / "Approvals/approved" / pending.name
        pending.rename(misplaced)
        before = misplaced.read_bytes()
        self.cli("codex", "perform", "--id", approval_id, succeeds=False)
        self.assertEqual(misplaced.read_bytes(), before)

    def test_approved_delete_records_action_without_deleting_target(self):
        target = self.vault / "Tasks/demo-target.md"
        target.write_text("Keep this fictional file.\n")
        before = target.read_bytes()
        vault = Vault(self.vault)
        request = vault.request("delete", "writer", "codex",
                                {"text": "Delete Tasks/demo-target.md"})
        approved = vault.decide(request.stem, "approved", operator=True)
        vault.perform(request.stem)
        self.assertEqual(target.read_bytes(), before)
        self.assertEqual(read_payload(approved), {"text": "Delete Tasks/demo-target.md"})
        self.assertIn("Action recorded:", approved.read_text())

    def test_buy_and_delete_are_also_gated(self):
        for action in ("buy", "delete"):
            with self.subTest(action=action):
                payload = "Fictional " + action + " request; simulation only."
                result = self.cli("codex", "request", action, "--bot", "writer",
                                  "--payload", payload)
                approval_id = re.search(r"^Requested (\S+)$", result.stdout,
                                        re.MULTILINE).group(1)
                pending = self.vault / "Approvals/pending" / (approval_id + ".md")
                self.assertEqual(read_payload(pending), {"text": payload})
                self.cli("claude_code", "perform", "--id", approval_id, succeeds=False)
                self.assertTrue(pending.exists())


if __name__ == "__main__":
    unittest.main()
