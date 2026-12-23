# homelab-mem

A lightweight Claude Code and OpenCode skill for syncing persistent coding memories, architectural decisions, and session handoffs across multiple machines using a self-hosted central database.

## Features

- **Cross-Machine Continuity:** Seamlessly switch between your laptop, desktop, and remote servers as if working on a single machine.
- **Zero Dependencies:** Uses only Python 3 standard libraries (`urllib`, `json`, `sqlite3`)—no `pip install` required on client machines.
- **Automatic Sync:** Sends sessions to the server when a Claude Code session ends, one memory per session.
- **OpenCode Support:** Syncs OpenCode v2 sessions into the same project memory.
- **Gap Check:** Lists sessions on a machine that are not on the server yet.
- **Project-Scoped & Searchable:** Isolates memories by project folder name while tagging which machine recorded each entry.

---

| | Claude Code | OpenCode v2 |
|---|---|---|
| Finds this skill in `~/.claude/skills` | Yes | Yes |
| `recent`, `search`, `save` | Yes | Yes |
| Included in `sync` and `check` | Yes | Yes |
| Starts a sync by itself | Yes, when a session ends | No, see [OpenCode](#5-opencode) |

---

## Installation

You need Python 3.9 or newer, plus the URL and token of a running memory server.

### 1. Clone the Skill Repository

Clone this repository directly into your Claude Code skills directory on every machine you use:

```bash
mkdir -p ~/.claude/skills
git clone https://github.com/binjuhor/homelab-mem.git ~/.claude/skills/homelab-mem
```


### 2. Configure Credentials

Add these to `~/.zshrc` (or `~/.bashrc`):

```bash
export CLAUDE_MEM_SERVER="https://your-server.example.com"
export CLAUDE_MEM_TOKEN="your_secret_bearer_token"
```

Terminals that are already open do not have these yet. Load them and check the connection before restarting Claude Code
**from the same terminal**:

```bash
source ~/.zshrc
python3 ~/.claude/skills/homelab-mem/client.py check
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

### 5. OpenCode

There is nothing extra to install: OpenCode loads skills from `~/.claude/skills`, and `sync` reads its sessions from
`~/.local/share/opencode/opencode.db` (or under `$XDG_DATA_HOME`). The database is only read, never changed.

OpenCode runs a background server that keeps the environment it started with. After setting the credentials, restart
it from a terminal that has them. This interrupts any OpenCode session that is running:

```bash
opencode service restart
```

OpenCode sessions are sent whenever `sync` runs:

- **You also use Claude Code on this machine:** step 3 is enough. Each time a Claude Code session ends, OpenCode
  sessions from the last 7 days are sent too.
- **You only use OpenCode:** skip step 3 and run `client.py sync` when you finish working.

Subagent sessions and sessions in temporary folders are left out. OpenCode v1 sessions are not supported.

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

* **List Claude Code and OpenCode sessions missing from the server, then send them:**
  ```bash
  python3 ~/.claude/skills/homelab-mem/client.py check
  python3 ~/.claude/skills/homelab-mem/client.py sync
  ```

A synced session holds your requests and the assistant's final answer, not the full conversation. Recognizable passwords,
tokens and keys are masked before sending, but masking cannot catch every secret.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `Not configured: set CLAUDE_MEM_SERVER and CLAUDE_MEM_TOKEN` | The terminal was opened before the variables were added. Exit, run `source ~/.zshrc`, and start Claude Code again. For OpenCode, also run `opencode service restart`. |
| `Server answered 401` | `CLAUDE_MEM_TOKEN` does not match the server's token. |
| `Skipped OpenCode sessions` | The OpenCode database could not be read, or it is from v1. Claude Code sessions are still synced. |
| Sessions do not show up | Read `~/.claude/homelab-mem.log`, then run `client.py check`. |

---

## Updating

To pull the latest changes on any configured machine:

```bash
git -C ~/.claude/skills/homelab-mem pull
```

