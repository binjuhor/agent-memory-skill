# agent-memory

A lightweight Claude Code, OpenCode and Codex skill for syncing persistent coding memories, architectural decisions, and session handoffs across multiple machines using a self-hosted central database.

## Features

- **Cross-Machine Continuity:** Seamlessly switch between your laptop, desktop, and remote servers as if working on a single machine.
- **Zero Dependencies:** Uses only Python 3 standard libraries (`urllib`, `json`, `sqlite3`)—no `pip install` required on client machines.
- **Automatic Sync:** Sends sessions to the server when they finish, one memory per session.
- **OpenCode and Codex Support:** Syncs OpenCode v2 and Codex sessions into the same project memory.
- **Tool Labels:** Shows whether a memory came from `claude-code`, `opencode` or `codex`. All tools still see every memory.
- **Gap Check:** Lists sessions on a machine that are not on the server yet.
- **Project-Scoped & Searchable:** Isolates memories by project folder name while tagging which machine recorded each entry.

---

| | Claude Code | OpenCode v2 | Codex |
|---|---|---|---|
| Finds this skill | After `setup` | Yes | Yes |
| `recent`, `search`, `save` | Yes | Yes | Yes, needs network access |
| Included in `sync` and `check` | Yes | Yes | Yes |
| Syncs by itself after `setup` | When a session ends | 30 seconds after the assistant finishes | When a session ends |
| Told to use memory by `setup` | No, uses `SKILL.md` | Yes, in `AGENTS.md` | Yes, in `AGENTS.md` |

---

## Installation

You need Python 3.9 or newer, plus the URL and token of a running memory server.

### 1. Clone the Skill Repository

Clone this repository into `~/.agents/skills`, the folder shared by coding agents, on every machine you use:

```bash
mkdir -p ~/.agents/skills
git clone https://github.com/binjuhor/agent-memory-skill.git ~/.agents/skills/agent-memory
```

Codex and OpenCode read that folder. Claude Code only reads `~/.claude/skills`, so `setup` adds a link there. You can also
clone it anywhere else: run `setup` from that folder, and it links both places to it.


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
python3 ~/.agents/skills/agent-memory/client.py check
```

If you start Claude Code from an IDE or desktop app, put both under `env` in `~/.claude/settings.json` instead.

### 3. Turn On Automatic Sync

```bash
python3 ~/.agents/skills/agent-memory/client.py setup
```

This sets up every supported tool it finds. Run it again after installing another one; it never adds anything twice.

| Tool | What `setup` changes |
|---|---|
| Claude Code | Links this skill into `~/.claude/skills`, adds a `SessionEnd` hook to `~/.claude/settings.json`, and keeps local session files for 365 days (`cleanupPeriodDays`) unless you already set a value |
| OpenCode | Links the sync plugin into `~/.config/opencode/plugins`, and adds a memory rule to `~/.config/opencode/AGENTS.md` |
| Codex | Adds a `SessionEnd` hook to `~/.codex/hooks.json`, and adds a memory rule to `~/.codex/AGENTS.md` |

Before changing an existing hook file, it saves a copy next to it ending in `.before-agent-memory`. In `AGENTS.md` it only
touches the text between the `agent-memory` markers. The result of the last background sync is in
`~/.claude/agent-memory.log`.

### 4. Send Existing History

Automatic sync only covers recent sessions, so send the older ones once on each machine. One `sync` covers Claude Code,
OpenCode v2 and Codex:

```bash
python3 ~/.agents/skills/agent-memory/client.py check   # list what is missing
python3 ~/.agents/skills/agent-memory/client.py sync
```

If you used [claude-mem](https://github.com/thedotmack/claude-mem), import its database (`~/.claude-mem/claude-mem.db`)
after that. You can then uninstall the claude-mem plugin, because this skill replaces it:

```bash
python3 ~/.agents/skills/agent-memory/client.py import-claude-mem --dry-run
python3 ~/.agents/skills/agent-memory/client.py import-claude-mem
```

`sync` is safe to run again. So is the import, **unless you have merged projects in the dashboard**: importing the same
database after a merge adds its memories again under the old project name. It also brings back claude-mem memories you
permanently deleted, but not those in the trash.

### 5. OpenCode

OpenCode loads skills from `~/.agents/skills`, and `sync` reads its sessions from `~/.local/share/opencode/opencode.db`
(or under `$XDG_DATA_HOME`). The database is only read, never changed.

OpenCode runs a background server that keeps the environment it started with. After setting the credentials, restart
it from a terminal that has them. This interrupts any OpenCode session that is running:

```bash
opencode service restart
```

If you have a `~/.claude/CLAUDE.md` but no `~/.config/opencode/AGENTS.md`, `setup` does not add the memory rule, because
a new `AGENTS.md` would stop OpenCode from reading your `CLAUDE.md`. Copy the text of `agents-rule.md` into it instead.

Subagent sessions and sessions in temporary folders are left out. OpenCode v1 sessions are not supported.

### 6. Codex

1. After `setup`, open Codex and run `/hooks` to trust the new hook. Codex skips it until you do.
2. Codex blocks network access for commands in its default sandbox, so it may ask for approval to run `recent`, `search`
   or `save`. To allow network access for **all** sandboxed commands, add this to `~/.codex/config.toml`:

   ```toml
   [sandbox_workspace_write]
   network_access = true
   ```

`sync` reads sessions from `~/.codex/sessions` and `~/.codex/archived_sessions` (or under `$CODEX_HOME`). Subagent sessions
and sessions in temporary folders are left out. Codex compresses old session files; reading those needs the `zstd` command.

---

## Usage

Your assistant uses this skill based on the instructions in `SKILL.md` and the `AGENTS.md` rule. You can also run the CLI manually inside any project directory:

* **Fetch recent memories for the current project:**
  ```bash
  python3 ~/.agents/skills/agent-memory/client.py recent
  ```

* **Save a note or session handoff:**
  ```bash
  python3 ~/.agents/skills/agent-memory/client.py save handoff "Completed JWT auth; next step is adding unit tests"
  ```

* **Search past memories by keyword:**
  ```bash
  python3 ~/.agents/skills/agent-memory/client.py search "nginx"
  ```

* **List sessions missing from the server, then send them:**
  ```bash
  python3 ~/.agents/skills/agent-memory/client.py check
  python3 ~/.agents/skills/agent-memory/client.py sync
  ```

A synced session holds your requests and the assistant's final answer, not the full conversation. Recognizable passwords,
tokens and keys are masked before sending, but masking cannot catch every secret.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `Not configured: set CLAUDE_MEM_SERVER and CLAUDE_MEM_TOKEN` | The terminal was opened before the variables were added. Exit, run `source ~/.zshrc`, and start your coding tool again. For OpenCode, also run `opencode service restart`. |
| `Server answered 401` | `CLAUDE_MEM_TOKEN` does not match the server's token. |
| `Skipped OpenCode sessions` | The OpenCode database could not be read, or it is from v1. Claude Code sessions are still synced. |
| `Skipped …: another file is already there` | `setup` found your own file where it wanted to add a link. Move that file and run `setup` again. |
| Codex sessions do not sync by themselves | Run `/hooks` in Codex and trust the hook. |
| Sessions do not show up | Read `~/.claude/agent-memory.log`, then run `client.py check`. |

---

## Updating

Update the server first. Sessions sent to an older server are stored without a tool label.

To pull the latest changes on any configured machine:

```bash
git -C ~/.agents/skills/agent-memory pull
python3 ~/.agents/skills/agent-memory/client.py setup
```

### Moving from ~/.claude/skills

If a machine has the skill in `~/.claude/skills/agent-memory`, leave the folder there. Run this once, and `setup` links the new
path to it:

```bash
git -C ~/.claude/skills/agent-memory pull
python3 ~/.claude/skills/agent-memory/client.py setup
```

Then restart your coding tools, and in Codex run `/hooks` to trust the changed hook.

### Moving from homelab-mem

This skill used to be called `homelab-mem`. Move it once on each machine that still has the old folder:

```bash
git -C ~/.claude/skills/homelab-mem pull
mkdir -p ~/.agents/skills
mv ~/.claude/skills/homelab-mem ~/.agents/skills/agent-memory
git -C ~/.agents/skills/agent-memory remote set-url origin git@github.com:binjuhor/agent-memory-skill.git
python3 ~/.agents/skills/agent-memory/client.py setup
```

`setup` replaces the old hooks, links and memory rules. Restart your coding tools afterwards, and in Codex run `/hooks`
to trust the new hook. For OpenCode, run `opencode service restart`. The server address, token and memories stay the same.

## Contact

Binjuhor - [hi@binjuhor.com](mailto:hi@binjuhor.com)

## License

[MIT](LICENSE.md)
