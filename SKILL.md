---
name: homelab-mem
description: Sync and retrieve shared cross-machine coding memory and session handoffs from the central homelab database.
---

# Cross-Machine Memory Rules
- **Check recent context** when resuming work or switching machines:
  `python3 ~/.claude/skills/homelab-mem/client.py recent`
- **Search past decisions or fixes** when troubleshooting:
  `python3 ~/.claude/skills/homelab-mem/client.py search "<keyword>"`
- **Save decisions and handoff state** that a later session needs, in your own words:
  `python3 ~/.claude/skills/homelab-mem/client.py save handoff "<what was done, current status, and next step>"`
- **When asked whether anything is missing from the server**, run `check`, then `sync` if sessions are missing:
  `python3 ~/.claude/skills/homelab-mem/client.py check`
  `python3 ~/.claude/skills/homelab-mem/client.py sync`
- Never save passwords, tokens or keys.
