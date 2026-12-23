---
name: homelab-mem
description: Sync and retrieve shared cross-machine coding memory and session handoffs from the central homelab database.
---

# Cross-Machine Memory Rules
- **Check recent context** when resuming work or switching machines:
  `python3 ~/.claude/skills/homelab-mem/client.py recent`
- **Search past decisions or fixes** when troubleshooting:
  `python3 ~/.claude/skills/homelab-mem/client.py search "<keyword>"`
- **Save progress & handoff state** whenever you finish a feature, fix a bug, or before ending a session:
  `python3 ~/.claude/skills/homelab-mem/client.py save handoff "<what was done, current status, and next step>"`
