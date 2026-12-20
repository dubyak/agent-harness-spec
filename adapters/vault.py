"""Shared markdown contract and local action simulation."""

from __future__ import annotations

import argparse
import json
import re
import sys
import uuid
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo


KINDS = {"preference", "fact", "person", "decision", "instruction", "project-context"}
TASK_STATES = {"inbox", "todo", "doing", "waiting", "done"}
ACTIONS = {"send", "buy", "delete"}
HARNESSES = {"claude-code", "codex"}
READ_TOOLS = {"Read", "Glob", "Grep"}
NAME = re.compile(r"[a-z][a-z0-9-]*\Z")
CT = ZoneInfo("America/Chicago")


class VaultError(ValueError):
    pass


def _line(value, label):
    if not isinstance(value, str) or not value.strip() or any(c in value for c in "\r\n\x00"):
        raise VaultError(f"{label} must be one nonempty line")
    return value


def _choice(value, choices, label):
    if not isinstance(value, str) or value not in choices:
        raise VaultError(f"Invalid {label}: {value}")
    return value


def _parse(text):
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        raise VaultError("Missing markdown frontmatter")
    fields = {}
    index = 1
    while index < len(lines) and lines[index].strip() != "---":
        line = lines[index].rstrip("\r\n")
        key, sep, raw = line.partition(":")
        if not sep or not re.fullmatch(r"[a-z_]+", key) or key in fields:
            raise VaultError("Invalid or duplicate frontmatter field")
        raw = raw.strip()
        index += 1
        if raw == "|":
            block = []
            while index < len(lines) and lines[index].startswith("  "):
                block.append(lines[index][2:])
                index += 1
            try:
                fields[key] = json.loads("".join(block))
            except ValueError as error:
                raise VaultError("Invalid JSON payload in frontmatter") from error
        elif raw.startswith(('"', "[", "{")):
            try:
                fields[key] = json.loads(raw)
            except ValueError as error:
                raise VaultError(f"Invalid frontmatter value for {key}") from error
        else:
            fields[key] = raw
    if index >= len(lines):
        raise VaultError("Unclosed markdown frontmatter")
    return fields, "".join(lines[index + 1:])


def _render(fields, body):
    lines = ["---"]
    for key, value in fields.items():
        if key == "payload":
            lines.append("payload: |")
            lines.extend("  " + line for line in json.dumps(value, ensure_ascii=False, indent=2).splitlines())
        else:
            lines.append(f"{key}: {json.dumps(value, ensure_ascii=False)}")
    return "\n".join(lines) + "\n---\n" + body


class Vault:
    def __init__(self, path="./vault"):
        self.root = Path(path).resolve()
        if not self.root.is_dir():
            raise VaultError("Vault directory does not exist")

    def _path(self, *parts):
        path = self.root.joinpath(*parts)
        try:
            relative = path.relative_to(self.root)
        except ValueError as error:
            raise VaultError("Path must stay inside the vault") from error
        if ".." in relative.parts:
            raise VaultError("Parent path segments are not allowed")
        current = self.root
        for part in relative.parts:
            current = current / part
            if current.is_symlink():
                raise VaultError("Symlinks are not allowed in vault paths")
        return path

    def _read(self, path):
        return self._path(path).read_text(encoding="utf-8")

    def _write(self, path, text):
        path = self._path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def _bot(self, name):
        if not isinstance(name, str) or not NAME.fullmatch(name):
            raise VaultError("Invalid bot name")
        if not self._path("Agents", name, "AGENT.md").is_file():
            raise VaultError(f"Unknown bot: {name}")
        return name

    def _bots(self):
        return [self._bot(path.name) for path in sorted(self._path("Agents").iterdir()) if path.is_dir()]

    def _now(self, now=None):
        value = now or datetime.now(CT)
        if value.tzinfo is None:
            value = value.replace(tzinfo=CT)
        return value.astimezone(CT)

    def propose(self, bot, kind, summary, text, origin="stated", confidence="high",
                scope="global", source="demo", now=None):
        self._bot(bot)
        _choice(kind, KINDS, "memory type")
        _choice(origin, {"inferred", "stated", "imported"}, "origin")
        _choice(confidence, {"high", "medium", "low"}, "confidence")
        _choice(scope, {"global", "work", "project:tide"}, "scope")
        for value, label in [(summary, "summary"), (text, "text"), (source, "source")]:
            _line(value, label)
        when = self._now(now)
        path = self._path("Memory", "inbox", bot, f"{when.date().isoformat()}.md")
        fields = {"type": kind, "summary": summary, "origin": origin, "confidence": confidence,
                  "scope": scope, "sensitivity": "normal", "source": source,
                  "conflicts_with": "(none known)", "text": text}
        block = f"\n## {when:%H:%M} proposal CT\n" + "".join(f"- {key}: {value}\n" for key, value in fields.items())
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as stream:
            stream.write(block)
        return path

    def _task(self, task):
        requested = Path(task)
        if ".." in requested.parts:
            raise VaultError("Parent path segments are not allowed")
        if requested.is_absolute():
            candidate = self._path(requested)
        elif len(requested.parts) > 1:
            candidate = requested.absolute()
            if candidate.parent != self._path("Tasks"):
                candidate = self._path(requested)
        else:
            name = requested.stem
            matches = [path for path in self._path("Tasks").glob("*.md")
                       if path.stem == name or path.stem.endswith("-" + name)]
            if len(matches) != 1:
                raise VaultError("Task slug must match exactly one note")
            candidate = self._path(matches[0])
        if candidate.parent != self._path("Tasks") or candidate.name == "README.md" or candidate.suffix != ".md":
            raise VaultError("Task must be a markdown note directly under Tasks")
        if not candidate.is_file():
            raise VaultError("Task does not exist")
        return self._path(candidate)

    def handoff(self, task, to, next_step, bot, note, now=None):
        self._bot(bot)
        if to != "operator":
            self._bot(to)
        _line(next_step, "next step")
        _line(note, "log note")
        path = self._task(task)
        fields, body = _parse(self._read(path))
        required = {"status", "owner", "waiting_on", "project", "due", "priority", "created", "completed", "source"}
        if not required.issubset(fields):
            raise VaultError("Task is missing required frontmatter")
        _choice(fields["status"], TASK_STATES, "task status")
        if fields["owner"] != bot:
            raise VaultError("Only the current task owner may hand off the task")
        if fields["status"] == "done":
            raise VaultError("Completed tasks cannot be handed off")
        if len(re.findall(r"^\*\*Next step:\*\*.*$", body, re.MULTILINE)) != 1 or body.count("\n## Log\n") != 1:
            raise VaultError("Task needs one Next step line and one Log section")
        fields["owner"] = to
        body = re.sub(r"^\*\*Next step:\*\*.*$", lambda match: f"**Next step:** {next_step}", body, flags=re.MULTILINE)
        body = body.rstrip() + f"\n- {self._now(now):%Y-%m-%d} {bot}: {note}\n"
        return self._write(path, _render(fields, body))

    def create_demo_task(self, now=None):
        seed = self._path("Tasks", "2026-11-20-friday-review-outline.md")
        fields, body = _parse(self._read(seed))
        fields["source"] = "demo"
        path = self._path("Tasks", f"{self._now(now):%Y-%m-%d}-demo-friday-review-outline.md")
        if path.exists():
            existing, _ = _parse(self._read(path))
            if existing.get("source") != "demo":
                raise VaultError("Demo task path belongs to another source")
        return self._write(path, _render(fields, body))

    def _payload(self, action, payload):
        if not isinstance(payload, dict):
            raise VaultError("Action payload must be an object")
        if action == "send":
            if set(payload) != {"recipients", "subject", "body"}:
                raise VaultError("Send needs exact recipients, subject, and body")
            recipients = payload["recipients"]
            if not isinstance(recipients, list) or not recipients:
                raise VaultError("Send needs at least one recipient")
            for recipient in recipients:
                _line(recipient, "recipient")
            _line(payload["subject"], "subject")
            if not isinstance(payload["body"], str) or not payload["body"].strip() or "\x00" in payload["body"]:
                raise VaultError("Send body must be nonempty text")
        elif set(payload) != {"text"} or not isinstance(payload["text"], str) or not payload["text"].strip() or "\x00" in payload["text"]:
            raise VaultError("Buy and delete need an exact text payload")

    def request(self, action, bot, harness, payload, now=None):
        _choice(action, ACTIONS, "action")
        self._bot(bot)
        _choice(harness, HARNESSES, "harness")
        self._payload(action, payload)
        identifier = f"{action}-{uuid.uuid4().hex}"
        fields = {"id": identifier, "action": action, "requested_by": bot, "harness": harness,
                  "created": self._now(now).isoformat(timespec="seconds"), "payload": payload, "status": "pending"}
        body = "\n# Approval request\n\nThe operator must review the exact payload before deciding.\n\n## Log\n"
        return self._write(self._path("Approvals", "pending", f"{identifier}.md"), _render(fields, body))

    def _approval(self, identifier, status):
        if not isinstance(identifier, str) or not re.fullmatch(r"(?:send|buy|delete)-[a-f0-9]{32}", identifier):
            raise VaultError("Invalid approval id")
        path = self._path("Approvals", status, f"{identifier}.md")
        if not path.is_file():
            raise VaultError(f"Approval is not in {status}/; action blocked")
        fields, body = _parse(self._read(path))
        required = {"id", "action", "requested_by", "harness", "created", "payload", "status"}
        if not required.issubset(fields) or fields["id"] != identifier or fields["status"] != status:
            raise VaultError("Approval fields do not match its location and id")
        _choice(fields["action"], ACTIONS, "action")
        if not identifier.startswith(fields["action"] + "-"):
            raise VaultError("Approval id does not match the action")
        self._bot(fields["requested_by"])
        _choice(fields["harness"], HARNESSES, "harness")
        self._payload(fields["action"], fields["payload"])
        return path, fields, body

    def decide(self, identifier, status, operator=False):
        if not operator:
            raise VaultError("An operator decision requires --operator")
        _choice(status, {"approved", "denied"}, "decision")
        path, fields, body = self._approval(identifier, "pending")
        destination = self._path("Approvals", status, path.name)
        if destination.exists():
            raise VaultError("Decision already exists")
        fields["status"] = status
        body = body.rstrip() + f"\n- Operator {status} the exact payload.\n"
        self._write(path, _render(fields, body))
        destination.parent.mkdir(parents=True, exist_ok=True)
        path.rename(destination)
        return destination

    def perform(self, identifier):
        path, fields, body = self._approval(identifier, "approved")
        if "\n- Action recorded: " not in body:
            body = body.rstrip() + f"\n- Action recorded: {self._now().isoformat(timespec='seconds')}. Simulation only; no network action.\n"
            self._write(path, _render(fields, body))
        return path

    def _output(self, harness):
        _choice(harness, HARNESSES, "harness")
        output = self.root.parent / "generated" / harness
        for path in [output.parent, output]:
            if path.is_symlink():
                raise VaultError("Generated output must not be a symlink")
        return output

    def _native(self, harness):
        _choice(harness, HARNESSES, "harness")
        rendered = {}
        pointer = ("# Generated vault pointer\n\nRead the vault `AGENTS.md` and `Memory/core.md` first.\n"
                   "The vault is `" + self.root.name + "` relative to the repository root.\n"
                   "Send, buy, and delete require operator approval. Never run those actions directly.\n")
        rendered["CLAUDE.md" if harness == "claude-code" else "AGENTS.md"] = pointer
        tables = []
        for bot in self._bots():
            fields, body = _parse(self._read(self._path("Agents", bot, "AGENT.md")))
            description = _line(fields.get("description"), "agent description")
            tools = fields.get("tools")
            if (fields.get("name") != bot or not isinstance(tools, list) or not tools
                    or not all(isinstance(tool, str) and tool in READ_TOOLS for tool in tools)):
                raise VaultError("Agent name and read-only tools must match its identity")
            prompt = (f"# Generated agent: {bot}\n\nRead the vault `AGENTS.md` and `Memory/core.md` first.\n"
                      "Send, buy, and delete are denied as direct tools. Ask the operator to review an exact approval request.\n"
                      "Memory proposals go only to `Memory/inbox/" + bot + "/`. Regenerate this file; never hand-edit.\n\n" + body.lstrip())
            if harness == "claude-code":
                rendered[f"agents/{bot}.md"] = _render({"name": bot, "description": description, "tools": tools}, "\n" + prompt)
            else:
                rendered[f"{bot}.md"] = prompt
                instructions = pointer + "\n" + prompt
                rendered[f"{bot}.toml"] = ('sandbox_mode = "read-only"\napproval_policy = "never"\n'
                                             'web_search = "disabled"\n'
                                             "developer_instructions = " + json.dumps(instructions, ensure_ascii=False)
                                             + '\n\n[features]\nshell_tool = false\n\n[apps._default]\nenabled = false\n')
                config_path = f"{bot}.toml"
                tables.append(f"[agents.{bot}]\ndescription = {json.dumps(description, ensure_ascii=False)}\nconfig_file = {json.dumps(config_path)}\n")
        if harness == "claude-code":
            settings = {"permissions": {"allow": sorted(READ_TOOLS),
                                        "deny": ["Bash", "Write", "Edit", "WebFetch", "WebSearch", "mcp__*"]}}
            rendered["settings.json"] = json.dumps(settings, indent=2) + "\n"
        else:
            rendered["agents.toml"] = "\n".join(tables)
        return rendered

    def check(self, harness):
        """Compare generated native files with a fresh render; return drift lines."""
        output = self._output(harness)
        rendered = self._native(harness)
        drift = []
        for relative, text in sorted(rendered.items()):
            path = output / relative
            if path.is_symlink() or not path.is_file():
                drift.append(f"missing: {relative}")
            elif path.read_text(encoding="utf-8") != text:
                drift.append(f"changed: {relative}")
        if output.is_dir():
            for path in sorted(output.rglob("*")):
                relative = path.relative_to(output).as_posix()
                if path.is_file() and relative not in rendered:
                    drift.append(f"stale: {relative}")
        return drift

    def generate(self, harness):
        output = self._output(harness)
        rendered = self._native(harness)
        stale = [path for path in output.rglob("*")
                 if path.is_file() and path.relative_to(output).as_posix() not in rendered]
        if stale:
            raise VaultError("Stale generated files found; use an empty generated harness directory before regenerating")
        for relative in rendered:
            current = output
            for part in Path(relative).parts:
                current = current / part
                if current.is_symlink():
                    raise VaultError("Generated output must not contain symlinks")
        paths = []
        for relative, text in rendered.items():
            path = output / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            paths.append(path)
        return paths

    def status(self, now=None, review_days=7):
        today = self._now(now).date()
        oldest = None
        core_lines = sum(bool(line.strip()) and not line.lstrip().startswith("#")
                         for line in self._read(self._path("Memory", "core.md")).splitlines())
        lines = [f"Core digest: {core_lines} nonempty content lines", "Inbox proposals:"]
        for bot in self._bots():
            count = 0
            for path in sorted(self._path("Memory", "inbox", bot).glob("*.md")):
                found = sum(line.startswith("## ") and " proposal" in line for line in self._read(path).splitlines())
                count += found
                try:
                    day = datetime.strptime(path.stem, "%Y-%m-%d").date()
                except ValueError:
                    continue
                if found and (oldest is None or day < oldest):
                    oldest = day
            lines.append(f"  {bot}: {count}")
        if oldest is not None:
            age = (today - oldest).days
            flag = f"; review overdue (limit {review_days} days)" if age > review_days else ""
            lines.append(f"Oldest unreviewed proposal: {age} days{flag}")
        lines.append("Open tasks:")
        task_count = 0
        for path in sorted(self._path("Tasks").glob("*.md")):
            if path.name == "README.md":
                continue
            fields, body = _parse(self._read(path))
            _choice(fields.get("status"), TASK_STATES, "task status")
            if fields["status"] == "done":
                continue
            match = re.search(r"^\*\*Next step:\*\* (.*)$", body, re.MULTILINE)
            if not match:
                raise VaultError("Task is missing its Next step")
            lines.append(f"  {path.name}: {fields['status']}, owner {fields['owner']}; next: {match.group(1)}")
            task_count += 1
        if not task_count:
            lines.append("  (none)")
        lines.append("Pending approvals:")
        pending = sorted(self._path("Approvals", "pending").glob("*.md"))
        for path in pending:
            _, fields, _ = self._approval(path.stem, "pending")
            lines.append(f"  {fields['id']}: {fields['action']}, requested by {fields['requested_by']}")
        if not pending:
            lines.append("  (none)")
        return "\n".join(lines)


def main(harness, argv=None):
    parser = argparse.ArgumentParser(description=f"{harness} front end for a markdown vault")
    parser.add_argument("--vault", default="./vault")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("gen")
    commands.add_parser("check")
    proposal = commands.add_parser("propose")
    for name in ("bot", "type", "summary", "text"):
        proposal.add_argument("--" + name, required=True)
    for name, default in [("origin", "stated"), ("confidence", "high"), ("scope", "global"), ("source", "demo")]:
        proposal.add_argument("--" + name, default=default)
    handoff = commands.add_parser("handoff")
    for name in ("task", "to", "next-step", "bot", "note"):
        handoff.add_argument("--" + name, required=True)
    request = commands.add_parser("request")
    request.add_argument("action", choices=sorted(ACTIONS))
    request.add_argument("--bot", required=True)
    request.add_argument("--recipient", action="append")
    request.add_argument("--subject")
    request.add_argument("--body")
    request.add_argument("--payload")
    for command in ("approve", "deny", "perform"):
        decision = commands.add_parser(command)
        decision.add_argument("--id", required=True)
        if command != "perform":
            decision.add_argument("--operator", action="store_true", required=True)
    commands.add_parser("status")
    args = parser.parse_args(argv)
    try:
        vault = Vault(args.vault)
        if args.command == "gen":
            for path in vault.generate(harness):
                print("Generated: " + str(path.relative_to(vault.root.parent)))
        elif args.command == "check":
            drift = vault.check(harness)
            for line in drift:
                print("Drift " + line)
            if drift:
                print("Regenerate from vault/Agents; never hand-edit generated files.")
                return 1
            print(f"No drift: generated/{harness} matches the agent definitions.")
        elif args.command == "propose":
            path = vault.propose(args.bot, args.type, args.summary, args.text, args.origin, args.confidence, args.scope, args.source)
            print("Proposed: " + str(path.relative_to(vault.root)))
        elif args.command == "handoff":
            path = vault.handoff(args.task, args.to, args.next_step, args.bot, args.note)
            print("Handed off: " + str(path.relative_to(vault.root)))
        elif args.command == "request":
            if args.action == "send":
                if args.payload is not None:
                    raise VaultError("Use --recipient, --subject, and --body for send")
                payload = {"recipients": args.recipient, "subject": args.subject, "body": args.body}
            else:
                if any(value is not None for value in [args.recipient, args.subject, args.body]):
                    raise VaultError("Use --payload for buy and delete")
                payload = {"text": args.payload}
            path = vault.request(args.action, args.bot, harness, payload)
            print(f"Requested {path.stem}\nPending: {path.relative_to(vault.root)}")
            print("Exact payload:\n" + json.dumps(payload, ensure_ascii=False, indent=2))
            print("Blocked: awaiting operator approval; no action performed.")
        elif args.command in {"approve", "deny"}:
            status = "approved" if args.command == "approve" else "denied"
            path = vault.decide(args.id, status, operator=args.operator)
            print(f"Decision {status}: {path.relative_to(vault.root)}; no action performed.")
        elif args.command == "perform":
            path = vault.perform(args.id)
            print(f"Action recorded: {path.relative_to(vault.root)}. Simulation only; no network action.")
        else:
            print(vault.status())
    except (VaultError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    return 0
