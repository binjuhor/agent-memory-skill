#!/usr/bin/env python3
"""Shared memory client for Claude Code, OpenCode and Codex. Standard library only; works on Python 3.9+."""
import argparse
import glob
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

SERVER = os.environ.get("CLAUDE_MEM_SERVER", "").rstrip("/")
TOKEN = os.environ.get("CLAUDE_MEM_TOKEN", "")
PROJECT = os.path.basename(os.getcwd())
MACHINE = socket.gethostname()

CLAUDE_DIR = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
SETTINGS = os.path.join(CLAUDE_DIR, "settings.json")
LOG = os.path.join(CLAUDE_DIR, "agent-memory.log")
OPENCODE_DB = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "opencode", "opencode.db")
OPENCODE_CONFIG = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "opencode")
CODEX_DIR = os.environ.get("CODEX_HOME") or os.path.expanduser("~/.codex")
SKILL_DIR = os.path.dirname(os.path.realpath(__file__))
CLAUDE_MEM_DB = os.path.expanduser("~/.claude-mem/claude-mem.db")
HOOK_COMMAND = "python3 ~/.agents/skills/agent-memory/client.py sync --background"
# Commands that earlier versions of setup installed. setup replaces them with the one above.
OLD_HOOK_COMMANDS = tuple(f"python3 ~/.claude/skills/{name}/client.py sync --background" for name in ("agent-memory", "homelab-mem"))

RULE_START = "<!-- agent-memory:start -->"
RULE_END = "<!-- agent-memory:end -->"
# The name this skill had before. setup replaces what it installed under that name.
OLD_NAME = "homelab-mem"
CODEX_REQUEST_MARK = "## My request for Codex:"

BATCH_SIZE = 100
MAX_REQUESTS = 40
MAX_REQUEST_CHARS = 500
MAX_OUTCOME_CHARS = 4000
MAX_RECENT_CHARS = 1500
TEMP_DIRS = ("/tmp/", "/private/tmp/", "/var/folders/", "/private/var/folders/")

# Best effort: catches recognizable secrets, not every possible one.
SECRET_PATTERNS = [
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S), "[masked]"),
    (re.compile(
        r"\b(?:(?:sk|pk|rk)[-_][\w-]{16,}|gh[pousr]_\w{20,}|github_pat_\w{20,}|glpat-[\w-]{16,}"
        r"|xox[abeprs]-[\w-]{10,}|(?:AKIA|ASIA)[A-Z0-9]{16}|AIza[\w-]{30,}|npm_\w{30,}|hf_\w{20,}"
        r"|eyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]{4,}|[0-9a-fA-F]{48,})"), "[masked]"),
    (re.compile(r"(://[^\s:/@]+:)[^\s@/]+(?=@)"), r"\1[masked]"),
    (re.compile(r"(\bbearer\s+)[\w.~+/=-]{12,}", re.I), r"\1[masked]"),
    (re.compile(
        r"((?:password|passwd|passphrase|pwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key)"
        r"[\"']?\s*(?:=>|[:=])\s*[\"']?)[^\s\"',;)]{4,}", re.I), r"\1[masked]"),
    (re.compile(r"(\b(?:password|passwd|pass|mật khẩu)\s+(?:is|là)\s+)\S{4,}", re.I), r"\1[masked]"),
]


def clean(text):
    """Mask secrets and drop characters the database cannot store."""
    text = text.replace("\x00", "").encode("utf-8", "replace").decode("utf-8")
    if TOKEN:
        text = text.replace(TOKEN, "[masked]")
    for pattern, replacement in SECRET_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def shorten(text, limit):
    text = text.strip()
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


def request(path, data=None, timeout=5):
    headers = {"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"}
    body = None if data is None else json.dumps(data).encode()
    req = urllib.request.Request(f"{SERVER}{path}", data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def send(memories, dry_run=False, only_missing=False):
    """Send memories in batches and return the server's status for each one."""
    statuses = []
    for start in range(0, len(memories), BATCH_SIZE):
        batch = {"items": memories[start:start + BATCH_SIZE], "dry_run": dry_run, "only_missing": only_missing}
        statuses += request("/memories/batch", batch, timeout=60)["statuses"]
    return statuses


def session_memory(session_id, project, machine, last_active, requests, outcome="", tool=None):
    parts = [shorten(" ".join(requests[0].split()), 120), "", f"Requests ({len(requests)}):"]
    if len(requests) > MAX_REQUESTS:
        parts.append(f"- … {len(requests) - MAX_REQUESTS} earlier requests left out")
    parts += [f"- {shorten(text, MAX_REQUEST_CHARS)}" for text in requests[-MAX_REQUESTS:]]
    if outcome:
        parts += ["", "Outcome:", shorten(outcome, MAX_OUTCOME_CHARS)]
    return {
        "session_id": session_id, "project": project, "machine": machine, "kind": "session", "tool": tool,
        "created_at": last_active, "content": "\n".join(parts),
    }


def message_text(entry):
    message = entry.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return ""


def typed_request(text):
    """Return what the user typed, or an empty string for text added by Claude Code."""
    text = re.sub(r"<system-reminder[^>]*>.*?</system-reminder[^>]*>", "", text, flags=re.S)
    command = re.search(r"<command-name>(.*?)</command-name>", text, re.S)
    if command:
        args = re.search(r"<command-args>(.*?)</command-args>", text, re.S)
        return f"{command.group(1).strip()} {args.group(1).strip()}" if args and args.group(1).strip() else ""
    text = re.sub(r"</?pasted_content[^>]*>", "", text).strip()
    if text.startswith(("<task-notification", "<local-command", "<bash-", "[Request interrupted", "Caveat: ")):
        return ""
    return text


def read_transcript(path):
    cwd = last_active = None
    requests, outcome = [], ""
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            try:
                entry = json.loads(line)
            except ValueError:
                continue  # A session still being written can end in half a line.
            if not isinstance(entry, dict) or entry.get("isSidechain"):
                continue
            cwd = cwd or entry.get("cwd")
            if entry.get("type") == "user" and not entry.get("isMeta") and not entry.get("isCompactSummary"):
                text = typed_request(message_text(entry))
                if text:
                    requests.append(clean(text))
            elif entry.get("type") == "assistant" and not entry.get("isApiErrorMessage"):
                outcome = message_text(entry).strip() or outcome
            else:
                continue
            last_active = entry.get("timestamp") or last_active
    if not requests or not cwd or not last_active or f"{cwd}/".startswith(TEMP_DIRS):
        return None
    session_id = os.path.splitext(os.path.basename(path))[0]
    project = os.path.basename(cwd.rstrip("/")) or "root"
    return session_memory(session_id, project, MACHINE, last_active, requests, clean(outcome), "claude-code")


def read_transcripts(recent_days=None):
    memories = []
    for path in glob.glob(os.path.join(glob.escape(CLAUDE_DIR), "projects", "*", "*.jsonl")):
        try:
            if recent_days and time.time() - os.path.getmtime(path) > recent_days * 86400:
                continue
            memory = read_transcript(path)
        except OSError as error:
            print(f"Skipped {path}: {error}", file=sys.stderr)
            continue
        if memory:
            memories.append(memory)
    return memories


def open_read_only(path):
    db = sqlite3.connect(f"file:{urllib.parse.quote(path)}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return db


def json_text(data):
    """Return the text field of a stored OpenCode record, or an empty string."""
    try:
        text = json.loads(data).get("text")
    except (ValueError, AttributeError):
        return ""
    return text.strip() if isinstance(text, str) else ""


def read_opencode_session(db, session):
    directory = session["directory"]
    if f"{directory}/".startswith(TEMP_DIRS):
        return None
    requests, outcome, last_active = [], "", None
    for message in db.execute(
        "SELECT id, type, time_created, data FROM session_message "
        "WHERE session_id = ? AND type IN ('user', 'assistant') ORDER BY seq", (session["id"],)
    ):
        last_active = message["time_created"]
        if message["type"] == "user":
            text = json_text(message["data"])
            if text:
                requests.append(clean(text))
        else:
            parts = db.execute("SELECT data FROM session_part WHERE message_id = ? AND type = 'text' ORDER BY ordinal",
                               (message["id"],))
            outcome = "\n".join(filter(None, (json_text(part["data"]) for part in parts))) or outcome
    if not requests:
        return None
    project = os.path.basename(directory.rstrip("/")) or "root"
    created_at = datetime.fromtimestamp(last_active / 1000, timezone.utc).isoformat()
    return session_memory(session["id"], project, MACHINE, created_at, requests, clean(outcome), "opencode")


def read_opencode_sessions(recent_days=None):
    """Read OpenCode v2 sessions. A problem here is reported but never stops Claude Code sessions from syncing."""
    if not os.path.exists(OPENCODE_DB):
        return []
    since = (time.time() - recent_days * 86400) * 1000 if recent_days else 0
    db = None
    try:
        db = open_read_only(OPENCODE_DB)
        # Sessions with a parent are subagent runs, which the parent session already covers.
        sessions = db.execute("SELECT id, directory FROM session_v2 WHERE parent_id IS NULL AND time_updated >= ? "
                              "ORDER BY time_created", (since,)).fetchall()
        return [memory for memory in (read_opencode_session(db, session) for session in sessions) if memory]
    except sqlite3.Error as error:
        print(f"Skipped OpenCode sessions (v2 is required): {error}", file=sys.stderr)
        return []
    finally:
        if db:
            db.close()


def codex_lines(path):
    if not path.endswith(".zst"):
        with open(path, encoding="utf-8", errors="replace") as handle:
            yield from handle
        return
    # Codex compresses old session files, and Python before 3.14 cannot read them by itself.
    result = subprocess.run(["zstd", "-dcq", path], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    if result.returncode:
        raise OSError("zstd could not decompress it")
    yield from result.stdout.decode("utf-8", "replace").splitlines()


def codex_message(payload):
    """Return (role, text) for a stored Codex message, or (None, "") for anything else."""
    kind = payload.get("type")
    if kind in ("user_message", "agent_message"):
        role, text = kind.split("_")[0], payload.get("message")
    elif kind == "item_completed" and isinstance(payload.get("item"), dict):
        # Newer Codex versions store messages as completed items instead.
        item = payload["item"]
        role = {"UserMessage": "user", "AgentMessage": "agent"}.get(item.get("type"))
        text = "\n".join(part.get("text") or "" for part in item.get("content") or [] if isinstance(part, dict)) if role else ""
    else:
        return None, ""
    text = text if isinstance(text, str) else ""
    if role == "user":
        text = text.split(CODEX_REQUEST_MARK, 1)[-1]  # IDE extensions put editor context before the request.
    return role, text.strip()


def read_codex_session(path):
    meta = last_active = None
    requests, outcome = [], ""
    for line in codex_lines(path):
        try:
            entry = json.loads(line)
        except ValueError:
            continue  # A session still being written can end in half a line.
        payload = entry.get("payload") if isinstance(entry, dict) else None
        if not isinstance(payload, dict):
            continue
        if entry.get("type") == "session_meta" and meta is None:
            meta = payload
            source = meta.get("source")
            # Subagent and internal runs are covered by the session that started them.
            if meta.get("parent_thread_id") or isinstance(source, dict) and ("subagent" in source or "internal" in source):
                return None
        elif entry.get("type") == "event_msg":
            role, text = codex_message(payload)
            if not text:
                continue
            if role == "user":
                requests.append(clean(text))
            else:
                outcome = text
            last_active = entry.get("timestamp") or last_active
    if not meta or not meta.get("id") or not requests or not last_active:
        return None
    cwd = meta.get("cwd") or ""
    if not cwd or f"{cwd}/".startswith(TEMP_DIRS):
        return None
    project = os.path.basename(cwd.rstrip("/")) or "root"
    return session_memory(meta["id"], project, MACHINE, last_active, requests, clean(outcome), "codex")


def read_codex_sessions(recent_days=None):
    memories = {}
    for folder in ("archived_sessions", "sessions"):
        for path in glob.glob(os.path.join(glob.escape(CODEX_DIR), folder, "**", "rollout-*.jsonl*"), recursive=True):
            if not path.endswith((".jsonl", ".jsonl.zst")):
                continue
            try:
                if recent_days and time.time() - os.path.getmtime(path) > recent_days * 86400:
                    continue
                memory = read_codex_session(path)
            except OSError as error:
                print(f"Skipped {path}: {error}", file=sys.stderr)
                continue
            if memory:
                memories[memory["session_id"]] = memory
    return list(memories.values())


def read_sessions(recent_days=None):
    return read_transcripts(recent_days) + read_opencode_sessions(recent_days) + read_codex_sessions(recent_days)


def count_statuses(statuses):
    names = {"saved": "new", "updated": "updated", "unchanged": "already there", "purged": "deleted on the dashboard"}
    return ", ".join(f"{statuses.count(s)} {name}" for s, name in names.items() if s in statuses) or "nothing found"


def cmd_check(args):
    memories = read_sessions()
    statuses = send(memories, dry_run=True)
    projects = {}
    for memory, status in zip(memories, statuses):
        row = projects.setdefault(memory["project"], {"last": "", "total": 0, "saved": 0, "updated": 0})
        row["total"] += 1
        row["last"] = max(row["last"], memory["created_at"][:10])
        if status in row:
            row[status] += 1
    print(f"{'project':<32}{'last active':<13}{'sessions':>8}{'missing':>9}{'outdated':>10}")
    for name, row in sorted(projects.items(), key=lambda item: item[1]["last"], reverse=True):
        print(f"{name[:31]:<32}{row['last']:<13}{row['total']:>8}{row['saved']:>9}{row['updated']:>10}")
    behind = statuses.count("saved") + statuses.count("updated")
    print(f"\n{behind} of {len(memories)} sessions on {MACHINE} need syncing. Run: client.py sync"
          if behind else f"\nAll {len(memories)} sessions on {MACHINE} are on the server.")


def cmd_sync(args):
    if args.background:
        # Hooks at session end get about a second, so the work continues in a separate process.
        with open(LOG, "w") as log:
            subprocess.Popen([sys.executable, os.path.abspath(__file__), "sync", "--recent-days", "7"],
                             stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
        return
    print(f"Sessions on {MACHINE}: {count_statuses(send(read_sessions(args.recent_days)))}")


def iso_minute(value):
    return str(value)[:16]


def finished_memories(db, machine):
    for row in db.execute("SELECT * FROM observations"):
        parts = [row["title"], row["subtitle"], row["narrative"]]
        parts += [f"Facts: {row['facts']}" if row["facts"] else "", f"Files: {row['files_modified']}" if row["files_modified"] else ""]
        yield row, row["type"], " | ".join(p for p in parts if p)
    for row in db.execute("SELECT * FROM session_summaries"):
        fields = ("request", "investigated", "learned", "completed", "next_steps", "notes")
        yield row, "handoff", " | ".join(f"{f}: {row[f]}" for f in fields if row[f])


def cmd_import(args):
    if not os.path.exists(args.path):
        sys.exit(f"No claude-mem database at {args.path}")
    db = open_read_only(args.path)
    finished, newest = [], ""
    for row, kind, content in finished_memories(db, args.machine):
        newest = max(newest, row["created_at"])
        if content:
            finished.append({"project": row["project"], "machine": args.machine, "kind": kind,
                             "created_at": row["created_at"], "content": clean(content)})
    print(f"Finished memories: {count_statuses(send(finished, dry_run=args.dry_run))}")

    # Later sessions have prompts but no finished memories. Column names differ between claude-mem versions.
    columns = {row["name"] for row in db.execute("PRAGMA table_info(user_prompts)")}
    key = "claude_session_id" if "claude_session_id" in columns else "content_session_id"
    sessions = {}
    for row in db.execute(
        f"SELECT p.{key} AS session_id, s.project, p.prompt_text, p.created_at FROM user_prompts p "
        f"JOIN sdk_sessions s ON s.{key} = p.{key} WHERE s.started_at > ? ORDER BY p.created_at_epoch, p.id", (newest,)
    ):
        text = typed_request(row["prompt_text"] or "")
        if text:
            session = sessions.setdefault(row["session_id"], {"project": row["project"], "requests": []})
            session["requests"].append(clean(text))
            session["last"] = row["created_at"]
    prompts_only = [session_memory(sid, s["project"], args.machine, s["last"], s["requests"])
                    for sid, s in sessions.items()]
    print(f"Sessions with prompts only: {count_statuses(send(prompts_only, args.dry_run, only_missing=True))}")
    if args.dry_run:
        print("Dry run: nothing was saved.")


def replace_file(path, text):
    """Write a file in one step, keeping its permissions and any symlink that points to it."""
    path = os.path.realpath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    partial = path + ".partial"
    with open(partial, "w", encoding="utf-8") as handle:
        handle.write(text)
    if os.path.exists(path):
        shutil.copymode(path, partial)
    os.replace(partial, path)


def add_session_end_hook(path, defaults=None, **options):
    """Add the sync hook to a settings file. Claude Code and Codex use the same hook format."""
    settings = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as handle:
            settings = json.load(handle)
    before = json.dumps(settings)
    groups = settings.setdefault("hooks", {}).setdefault("SessionEnd", [])
    for hook in (h for g in groups for h in g.get("hooks", [])):
        if hook.get("command") in OLD_HOOK_COMMANDS:
            hook["command"] = HOOK_COMMAND
    if not any(h.get("command") == HOOK_COMMAND for g in groups for h in g.get("hooks", [])):
        groups.append({"hooks": [{"type": "command", "command": HOOK_COMMAND, **options}]})
    for key, value in (defaults or {}).items():
        settings.setdefault(key, value)
    if json.dumps(settings) != before:
        if os.path.exists(path):
            shutil.copy2(path, path + ".before-agent-memory")
        replace_file(path, json.dumps(settings, indent=2, ensure_ascii=False) + "\n")
    return settings


def add_rule(path):
    """Add the memory rule to an AGENTS.md file, or refresh it, leaving the rest of the file alone."""
    with open(os.path.join(SKILL_DIR, "agents-rule.md"), encoding="utf-8") as handle:
        rule = f"{RULE_START}\n{handle.read().strip()}\n{RULE_END}"
    text = ""
    if os.path.exists(path):
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
    current = text
    for marker in (RULE_START, RULE_END):
        current = current.replace(marker.replace("agent-memory", OLD_NAME), marker)
    start, end = current.find(RULE_START), current.find(RULE_END)
    if start != -1 and end > start:
        updated = current[:start] + rule + current[end + len(RULE_END):]
    else:
        updated = (text.rstrip() + "\n\n" if text.strip() else "") + rule + "\n"
    if updated != text:
        replace_file(path, updated)


def link(target, path):
    """Point path at target, so updating the skill updates it too. Files that are not ours are left alone."""
    if os.path.realpath(path) == os.path.realpath(target):
        return True
    if os.path.exists(path):
        print(f"  Skipped {path}: another file is already there.")
        return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.islink(path):
        os.remove(path)  # A broken link, for example after the skill was moved.
    os.symlink(target, path)
    return True


def remove_old_link(path):
    """Remove a link made under the skill's old name. Real files and links to other places are left alone."""
    if os.path.islink(path) and OLD_NAME in os.readlink(path).split(os.sep):
        os.remove(path)


def setup_opencode():
    remove_old_link(os.path.join(OPENCODE_CONFIG, "plugins", f"{OLD_NAME}.js"))
    if link(os.path.join(SKILL_DIR, "opencode-plugin.js"), os.path.join(OPENCODE_CONFIG, "plugins", "agent-memory.js")):
        print("OpenCode: sessions sync about 30 seconds after the assistant finishes.")
    rules, claude_rules = os.path.join(OPENCODE_CONFIG, "AGENTS.md"), os.path.expanduser("~/.claude/CLAUDE.md")
    if not os.path.exists(rules) and os.path.exists(claude_rules):
        # OpenCode reads CLAUDE.md only while AGENTS.md does not exist, so creating one would hide the user's rules.
        print(f"  Memory rule not added: OpenCode uses {claude_rules} here, and a new AGENTS.md would replace it.\n"
              f"  Copy the text of {os.path.join(SKILL_DIR, 'agents-rule.md')} into that file instead.")
        return
    add_rule(rules)


def setup_codex():
    add_session_end_hook(os.path.join(CODEX_DIR, "hooks.json"), timeout=3)
    add_rule(os.path.join(CODEX_DIR, "AGENTS.md"))
    print("Codex: sessions sync when they end. Open Codex and run /hooks once to trust the new hook.")


def cmd_setup(args):
    # Hooks and rules use the ~/.agents path, which Codex and OpenCode read. Claude Code only reads its own folder.
    remove_old_link(os.path.expanduser(f"~/.agents/skills/{OLD_NAME}"))
    if not link(SKILL_DIR, os.path.expanduser("~/.agents/skills/agent-memory")):
        sys.exit("[agent-memory] Setup stopped: move that file or folder, then run setup again.")
    link(SKILL_DIR, os.path.join(CLAUDE_DIR, "skills", "agent-memory"))
    settings = add_session_end_hook(SETTINGS, defaults={"cleanupPeriodDays": 365})
    print(f"Claude Code: sessions sync when they end. Session files are kept for {settings['cleanupPeriodDays']} days.")
    for name, folder, install in (("opencode", OPENCODE_CONFIG, setup_opencode), ("codex", CODEX_DIR, setup_codex)):
        if shutil.which(name) or os.path.isdir(folder):
            install()
        else:
            print(f"{name}: not found on this machine. Run setup again after installing it.")


def current_tool():
    """Name the coding tool running this command, or None in a plain terminal."""
    # Claude Code comes last: a tool started from its terminal inherits its variable.
    for variable, tool in (("CODEX_THREAD_ID", "codex"), ("OPENCODE_SESSION_ID", "opencode"), ("CLAUDECODE", "claude-code")):
        if os.environ.get(variable):
            return tool
    return None


def cmd_save(args):
    kind, text = (args.words[0], " ".join(args.words[1:])) if len(args.words) > 1 else ("note", args.words[0])
    request("/memories", {"project": PROJECT, "machine": MACHINE, "kind": kind, "tool": current_tool(), "content": text})
    print("Synced to shared memory.")


def source(row):
    """Say where a memory came from. Servers that are not updated yet send no tool."""
    return " | ".join(filter(None, (row.get("tool"), row["kind"])))


def cmd_recent(args):
    rows = request(f"/memories/recent?project={urllib.parse.quote(PROJECT)}&limit=8")
    if rows:
        print("=== SHARED MEMORY (RECENT) ===")
        for r in reversed(rows):
            print(f"[{iso_minute(r['created_at'])} | {r['machine']} | {source(r)}] {shorten(r['content'], MAX_RECENT_CHARS)}")


def cmd_search(args):
    query = urllib.parse.urlencode({"project": PROJECT, "q": " ".join(args.words)})
    for r in request(f"/memories/search?{query}"):
        print(f"[{iso_minute(r['created_at'])} | {r['machine']} | {source(r)}] {r['content']}")


def main():
    parser = argparse.ArgumentParser(description="Shared Claude Code, OpenCode and Codex memory across machines.")
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("recent", help="show this project's latest memories").set_defaults(run=cmd_recent)
    search = commands.add_parser("search", help="search this project's memories")
    search.add_argument("words", nargs="+")
    search.set_defaults(run=cmd_search)
    save = commands.add_parser("save", help="save a memory: save [kind] TEXT")
    save.add_argument("words", nargs="+")
    save.set_defaults(run=cmd_save)
    commands.add_parser("check", help="list sessions on this machine missing from the server").set_defaults(run=cmd_check)
    sync = commands.add_parser("sync", help="send this machine's sessions to the server")
    sync.add_argument("--background", action="store_true", help="return at once and sync recent sessions")
    sync.add_argument("--recent-days", type=int, help="only sessions active in the last N days")
    sync.set_defaults(run=cmd_sync)
    imp = commands.add_parser("import-claude-mem", help="import an old claude-mem SQLite database")
    imp.add_argument("path", nargs="?", default=CLAUDE_MEM_DB)
    imp.add_argument("--machine", default=MACHINE, help="machine name to record")
    imp.add_argument("--dry-run", action="store_true")
    imp.set_defaults(run=cmd_import)
    commands.add_parser("setup", help="turn on automatic sync in Claude Code, OpenCode and Codex").set_defaults(run=cmd_setup)
    args = parser.parse_args(sys.argv[1:] or ["recent"])

    if not SERVER or not TOKEN:
        sys.exit("[agent-memory] Not configured: set CLAUDE_MEM_SERVER and CLAUDE_MEM_TOKEN, then restart your coding tool.")
    try:
        args.run(args)
    except urllib.error.HTTPError as error:
        hint = " Check CLAUDE_MEM_TOKEN." if error.code == 401 else " Update the server." if error.code in (404, 405) else ""
        sys.exit(f"[agent-memory] Server answered {error.code}.{hint}")
    except (OSError, ValueError, sqlite3.Error) as error:
        sys.exit(f"[agent-memory] {error}")


if __name__ == "__main__":
    main()
