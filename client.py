import os, sys, socket, urllib.request, urllib.parse, json

SERVER = os.environ.get("CLAUDE_MEM_SERVER", "").rstrip("/")
TOKEN = os.environ.get("CLAUDE_MEM_TOKEN", "")
PROJECT = os.path.basename(os.getcwd())
MACHINE = socket.gethostname()

if not SERVER or not TOKEN:
    sys.exit(0)

def req(path, data=None):
    headers = {"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"}
    body = json.dumps(data).encode() if data else None
    r = urllib.request.Request(f"{SERVER}{path}", data=body, headers=headers, method="POST" if data else "GET")
    with urllib.request.urlopen(r, timeout=5) as resp:
        return json.loads(resp.read().decode())

cmd = sys.argv[1] if len(sys.argv) > 1 else "recent"
try:
    if cmd == "save":
        kind = sys.argv[2] if len(sys.argv) > 3 else "note"
        text = sys.argv[3] if len(sys.argv) > 3 else sys.argv[2]
        req("/memories", {"project": PROJECT, "machine": MACHINE, "kind": kind, "content": text})
        print("Synced to homelab memory.")
    elif cmd == "recent":
        rows = req(f"/memories/recent?project={urllib.parse.quote(PROJECT)}&limit=8")
        if rows:
            print("=== SHARED HOMELAB MEMORY (RECENT) ===")
            for r in reversed(rows):
                print(f"[{str(r['created_at'])[:16]} | {r['machine']} | {r['kind']}] {r['content']}")
    elif cmd == "search":
        q = urllib.parse.quote(sys.argv[2])
        rows = req(f"/memories/search?project={urllib.parse.quote(PROJECT)}&q={q}")
        for r in rows:
            print(f"[{str(r['created_at'])[:16]} | {r['machine']}] {r['content']}")
except Exception as e:
    print(f"[homelab-mem warning: {e}]", file=sys.stderr)
