# SketchUp MCP on Nimo

Purpose: let local Codex on the canonical 9950x hub create and edit native models
in Jeremy's interactive Nimo SketchUp desktop. This is a commissioned pilot,
with no web interface. It uses the existing authenticated Nimo SSH route and
adds no public access, forwarding listener, Windows service or scheduled task.

## Pinned runtime

- Upstream: [2ez4gcx/sketchup-mcp v1.4.0](https://github.com/2ez4gcx/sketchup-mcp/releases/tag/v1.4.0), MIT.
- Package: `sketchup-mcp-1.4.0.mcpb`, SHA-256
  `0ebf252da6d83ec000a16cb9637174989fef55352ad3d4205166f3128db0ea95`.
- Its unmodified `bridge/su_mcp.rb` and `bridge/su_mcp/main.rb` live in Nimo's
  SketchUp 2026 per-user Plugins folder. Bridge auto-starts when SketchUp loads
  it; it binds only `127.0.0.1:9876`.
- The extracted package is under `%LOCALAPPDATA%\EdSys\SketchUpMCP\v1.4.0`.
  Existing `C:\Program Files\nodejs\node.exe` launches `server\index.mjs`.
- `edsys-sketchup-mcp` is linked in `~/.local/bin` on 9950x and reads the private
  existing `~/.local/share/edsys-nimo-desktop-control/config.json` SSH route.
  It execs SSH without a PTY and carries Node's MCP stdio unchanged.
- Codex server name: `sketchup-nimo`; startup timeout 40 seconds, tool timeout
  180 seconds. The upstream bridge timeout is 120 seconds. All 34 tools are
  available. Existing Codex settings and server definitions are preserved.

Run Node on **Nimo**, because the screenshot tool writes a temporary image
through the Ruby bridge and then reads it using Node's local filesystem.
An otherwise functioning Linux Node-to-Windows socket tunnel is insufficient.
The upstream runtime contains a bundled dependency graph, so this install
requires no separate npm install or Claude installation.

## Use and checks

Keep Nimo awake, signed in, and SketchUp open in its modeling window. Check
`Extensions > SU MCP Bridge > Status` and use the MCP `ping`/`model_info` before
editing. The first SketchUp process owning port 9876 receives commands; confirm
its model identity if several windows/processes are open.

```sh
codex mcp get sketchup-nimo
```

A fresh Codex client loads the new server. An existing chat may require a
reload/new chat for tool discovery; installing does not restart the desktop
app or change its sign-in state.

Prefer dedicated tools for routine modeling, selection, materials and exports.
Every modeling call is one Undo step. `run_ruby` also wraps an operation, so do
not use it for readback between an edit and the Undo intended to revert that
edit. The asynchronous `undo` response requires a later geometry readback.
Check `save_model.ok`, the native file and its reopened geometry; parent output
directories must exist. `new_model`/`open_model` can display save prompts if the
current model is modified. Never discard unrelated unsaved work.

The bridge executes arbitrary Ruby with the SketchUp user's permissions.
It remains loopback-only and is reached through the existing SSH boundary.
No firewall or extension-loading-policy changes are part of this setup.
Models, captures, receipts, configuration backups and raw Codex events stay
private outside Git, Obsidian and RAG.

## Recovery

Retain the original package/hash and private pre-change Codex config backup.
To disable, set only `mcp_servers.sketchup-nimo.enabled = false` in the private
Codex config. Remove only that server table and the `~/.local/bin` link when
uninstalling; do not replace the whole config if unrelated changes followed.
Stop the bridge from its SketchUp menu, remove only `su_mcp.rb` and `su_mcp/`
from the affected per-user Plugins directory, and remove the dedicated extracted
runtime when no longer needed. Preserve all user models and all other extensions.
The Node process is connection-scoped; SSH stdin closure stops it. No service
or scheduled automation is involved.

Verification results are recorded in the owning EdSys-Master SketchUp MCP note.
