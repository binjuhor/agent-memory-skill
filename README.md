# homelab-mem

A lightweight Claude Code skill for syncing persistent coding memories, architectural decisions, and session handoffs across multiple machines using a self-hosted central database.

## Features

- **Cross-Machine Continuity:** Seamlessly switch between your laptop, desktop, and remote servers as if working on a single machine.
- **Zero Dependencies:** Uses only Python 3 standard libraries (`urllib`, `json`, `sqlite3`)—no `pip install` required on client machines.
- **Auto-Context Injection:** Automatically fetches recent project memories when starting a new Claude Code session via `SessionStart` hooks.
- **Project-Scoped & Searchable:** Isolates memories by project folder name while tagging which machine recorded each entry.

---

## Installation

### 1. Clone the Skill Repository

Clone this repository directly into your Claude Code skills directory on every machine you use:

```bash
mkdir -p ~/.claude/skills
git clone https://github.com/binjuhor/homelab-mem.git ~/.claude/skills/homelab-mem
```


### 2. Configure Credentials & Auto-Load Hook

Add your central server URL, API token, and the `SessionStart` hook to `~/.claude/settings.json`:

```json
{
  "env": {
    "CLAUDE_MEM_SERVER": "https://claude-mem.kumix.app",
    "CLAUDE_MEM_TOKEN": "your_secret_bearer_token"
  },
  "hooks": {
    "SessionStart": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 ~/.claude/skills/homelab-mem/client.py recent"
          }
        ]
      }
    ]
  }
}
```

*(Note: `client.py` automatically reads `CLAUDE_MEM_SERVER` and `CLAUDE_MEM_TOKEN` from `~/.claude/settings.json`, or from shell environment variables if exported in `~/.zshrc` / `~/.bashrc`.)*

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

---

## Updating

To pull the latest changes on any configured machine:

```bash
git -C ~/.claude/skills/homelab-mem pull
```

