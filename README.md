# homelab-mem

A lightweight Claude Code skill for syncing persistent coding memories, architectural decisions, and session handoffs across multiple machines using a self-hosted central database.

## Features

- **Cross-Machine Continuity:** Seamlessly switch between your laptop, desktop, and remote servers as if working on a single machine.
- **Zero Dependencies:** Uses only Python 3 standard libraries (`urllib`, `json`, `sqlite3`)—no `pip install` required on client machines.
- **Automatic Sync:** Sends each Claude Code session to the server when it ends, one memory per session.
- **Gap Check:** Lists sessions on a machine that are not on the server yet.
- **Project-Scoped & Searchable:** Isolates memories by project folder name while tagging which machine recorded each entry.

---

## Installation

### 1. Clone the Skill Repository

Clone this repository directly into your Claude Code skills directory on every machine you use:

```bash
mkdir -p ~/.claude/skills
git clone https://github.com/binjuhor/homelab-mem.git ~/.claude/skills/homelab-mem
```


### 2. Configure Credentials

Add these to `~/.zshrc` (or `~/.bashrc`), then open a new terminal and restart Claude Code:

```bash
export CLAUDE_MEM_SERVER="https://your-server.example.com"
export CLAUDE_MEM_TOKEN="your_secret_bearer_token"
```

If you start Claude Code from an IDE or desktop app, put both under `env` in `~/.claude/settings.json` instead.

### 3. Turn On Automatic Sync

```bash
python3 ~/.claude/skills/homelab-mem/client.py setup
```

This adds a `SessionEnd` hook to `~/.claude/settings.json` that syncs in the background, and keeps local session
files for 365 days (`cleanupPeriodDays`) unless you already set a value. The previous settings are saved next to it
as `settings.json.before-homelab-mem`. The result of the last background sync is in `~/.claude/homelab-mem.log`.

### 4. Send Existing History

```bash
python3 ~/.claude/skills/homelab-mem/client.py check
python3 ~/.claude/skills/homelab-mem/client.py sync
python3 ~/.claude/skills/homelab-mem/client.py import-claude-mem --dry-run   # only if you used claude-mem before
python3 ~/.claude/skills/homelab-mem/client.py import-claude-mem
```

All of these are safe to run again: existing memories are recognized and not duplicated. Run `sync` before the import.

---

## Usage

Claude Code will automatically invoke this skill based on the instructions in `SKILL.md`. You can also run the CLI manually inside any project directory:

* **Fetch recent memories for the current project:**
  ```bash
  python3 ~/.claude/skills/homelab-mem/client.py recent
  ```

* **Save a note or session handoff:**
  ```bash
  python3 ~/.claude/skills/homelab-mem/client.py save handoff "Completed JWT auth; next step is adding unit tests"
  ```

* **Search past memories by keyword:**
  ```bash
  python3 ~/.claude/skills/homelab-mem/client.py search "nginx"
  ```

* **List sessions missing from the server, then send them:**
  ```bash
  python3 ~/.claude/skills/homelab-mem/client.py check
  python3 ~/.claude/skills/homelab-mem/client.py sync
  ```

A synced session holds your requests and Claude's final answer, not the full conversation. Recognizable passwords,
tokens and keys are masked before sending, but masking cannot catch every secret.

---

## Updating

To pull the latest changes on any configured machine:

```bash
git -C ~/.claude/skills/homelab-mem pull
```

