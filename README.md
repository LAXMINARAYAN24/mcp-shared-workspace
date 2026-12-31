# MCP Shared Workspace

**Pick up a coding task in a fresh AI session without pasting the previous conversation.**

A Python server that gives MCP clients access to a shared folder and a saved project handoff. Each session can look up the relevant lines, make a targeted edit, and leave the next session a concrete task. The server runs on your computer and makes no model API calls.

**[Start here · Set up your own server for Claude on Windows](SETUP.md)**

Download the code, generate your own connector URL, connect Claude and confirm a file was saved. No Git, Visual Studio or API key required.

[Server source](server.py) · [Windows launcher](start_tailscale_mcp.ps1) · [Tool reference](#eight-mcp-tools) · [MIT license](LICENSE)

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

## Setup options

For **Claude in a browser**, follow the [complete Windows walkthrough](SETUP.md). The launcher uses Tailscale Funnel to reach this PC over HTTPS.

For **a local stdio client**, follow steps 1–3 of the walkthrough, then use this configuration instead of starting Funnel.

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
