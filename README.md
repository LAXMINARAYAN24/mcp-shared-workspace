# MCP Shared Workspace

**Pick up a coding task in a fresh AI session without pasting the previous conversation.**

A Python server that gives MCP clients access to a shared folder and a saved project handoff. Each session can look up the relevant lines, make a targeted edit, and leave the next session a concrete task. The server runs on your computer and makes no model API calls.

[Try the demo](#two-session-demo) · [Windows setup](#windows-setup) · [Tool reference](#eight-mcp-tools) · [MIT license](LICENSE)

## How a handoff works

```mermaid
flowchart LR
    A["Session A · save progress"] --> M["Python · FastMCP"]
    B["Session B · resume"] --> M
    M <-->|"Status and next step"| S[("data/state.json")]
    M <-->|"Search, read, patch"| F["shared_files/"]
    F -->|"Before replacement"| H[".history/"]
```

Only saved files and the latest handoff carry over. If a session stops mid-response, a new session can resume from the last successful save. Unsaved edits and chat history stay with the original client.

## Two-session demo

Use a fresh workspace for this example. Updating the handoff replaces its previous contents.

**Session A** — Ask a connected client to save a small task.

> Create greeting.py with a function greet(name) that returns "Hello, " + name. Save a handoff for the Greeting project. The next task is to return "Hello, guest" when the name is empty.

**Session B** — Start a fresh chat connected to the same server.

> Read the handoff and find greet in greeting.py. Patch just the return statement using the current file hash. Save a short handoff with the change and one check still to run.

Look in `shared_files/greeting.py` for the change, `shared_files/.history/` for the earlier version and `data/state.json` for the next step. The example shows the intended workflow. The client decides which tools to invoke.

## Windows setup

Install Git and Python 3.10+ with the Windows Python launcher. In PowerShell run

```powershell
git clone https://github.com/LAXMINARAYAN24/mcp-shared-workspace.git
Set-Location mcp-shared-workspace
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### Local client over stdio

Configure your MCP client to launch the virtual environment's Python with the absolute path to `server.py`. Replace the example paths with your clone location.

```json
{
  "mcpServers": {
    "workspace": {
      "command": "C:/projects/mcp-shared-workspace/.venv/Scripts/python.exe",
      "args": ["C:/projects/mcp-shared-workspace/server.py"]
    }
  }
}
```

Running `.\start_local.ps1` directly starts a stdio process that waits for protocol messages. It does not open a web page.

### Optional remote client over Streamable HTTP

1. Install Tailscale, sign in and enable Funnel for this device. Open an administrator PowerShell in the clone directory.
2. Run `.\start_tailscale_mcp.ps1`. It starts the backend on loopback port 8000 and runs Funnel in the foreground.
3. Combine the HTTPS hostname printed by Funnel with the private `/mcp/<secret>` path printed by the launcher. Enter the full URL in your remote MCP client.
4. Keep the window open. Press **Ctrl+C** to stop the session. Reuse the same URL while the hostname and saved secret remain unchanged.

**Treat the complete URL like a password.** Funnel makes the endpoint public. Anyone with the URL can read and change shared content. There is no per-user authorization. Keep the URL out of screenshots, issues and commits. To rotate it, stop the launcher, move the old `.mcp-secret` outside the repository, restart and update connected clients.

## Eight MCP tools

| Task | Tools | Behavior |
|---|---|---|
| Resume | `get_project_state`, `update_project_state` | Read or replace the JSON handoff with status, completed work, next step and notes. |
| Locate | `list_project_files`, `search_project_file` | Find paths and return matching lines with context. |
| Inspect | `read_project_section`, `read_project_file` | Read a section of up to 200 lines and 20,000 characters, or a complete small file. |
| Edit | `patch_project_file`, `write_project_file` | Check the SHA-256 and expected match count for patches. Create a file or explicitly request a full overwrite. |

## Design tradeoffs

- **Context size.** Search and section reads let the client request less text. Actual token usage depends on the client and task.
- **Conflicting edits.** A stale patch is rejected if the file changed before the hash check. Full overwrites and state updates lack that guard. Use one writer at a time.
- **Storage.** Project tools handle UTF-8 files up to 500,000 bytes. Replacements save a local backup, then swap in a temporary file. Backups share the same disk.
- **Privacy.** Keep only intended files in `shared_files/`. Git exclusions control publication, not what connected clients can read. Text requested by a remote client leaves your machine.
- **Availability.** Remote access depends on the host and tunnel being online. Client subscription and usage limits still apply.
