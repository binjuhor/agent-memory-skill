// Sends OpenCode sessions to the shared memory server shortly after the assistant goes quiet.
// `client.py setup` links this file into ~/.config/opencode/plugins.
import { spawn } from "node:child_process"
import { homedir } from "node:os"
import { join } from "node:path"

const CLIENT = join(homedir(), ".agents", "skills", "agent-memory", "client.py")
const QUIET_MS = 30_000
const RECONNECT_MS = 5_000
// OpenCode also lists "session.idle", but 2.6.7 does not send it.
const FINISHED = ["session.execution.succeeded", "session.execution.failed", "session.execution.interrupted"]

function sync() {
  const child = spawn("python3", [CLIENT, "sync", "--background"], { detached: true, stdio: "ignore" })
  child.on("error", () => {}) // Without python3 there is nothing to sync with, and OpenCode must keep working.
  child.unref()
}

export default {
  id: "agent-memory",
  setup(ctx) {
    const stop = new AbortController()
    let timer

    const syncWhenQuiet = () => {
      clearTimeout(timer)
      timer = setTimeout(() => {
        timer = undefined
        sync()
      }, QUIET_MS)
    }

    const listen = async () => {
      while (!stop.signal.aborted) {
        try {
          for await (const event of ctx.event.subscribe({ types: FINISHED, signal: stop.signal })) {
            if (FINISHED.includes(event.type)) syncWhenQuiet()
          }
        } catch {
          // OpenCode drops slow listeners, so subscribe again below.
        }
        if (!stop.signal.aborted) await new Promise((resolve) => setTimeout(resolve, RECONNECT_MS))
      }
    }
    void listen()

    return () => {
      stop.abort()
      if (timer) {
        clearTimeout(timer)
        sync() // OpenCode is closing: send now instead of losing the pending sync.
      }
    }
  },
}
