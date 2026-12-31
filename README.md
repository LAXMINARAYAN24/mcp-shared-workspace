# MCP Shared Workspace

**Pick up a coding task in a fresh AI session without pasting the previous conversation.**

A Python server that gives MCP clients access to a shared folder and a saved project handoff. Each session can look up the relevant lines, make a targeted edit, and leave the next session a concrete task. The server runs on your computer and makes no model API calls.

**[Start here · Set up your own server for Claude on Windows](SETUP.md)**

Download the code, generate your own connector URL, connect Claude and confirm a file was saved. No Git, Visual Studio or API key required.

[Server source](server.py) · [Windows launcher](start_tailscale_mcp.ps1) · [18 tools](#18-mcp-tools) · [Isolated runner](RUNNER.md) · [Contribute](#contributing) · [MIT license](LICENSE)

## How a handoff works

```mermaid
flowchart LR
    A["Session A · save progress"] --> M["Python · FastMCP"]
    B["Session B · resume"] --> M
    M <-->|"Status and next step"| S[("data/state.json")]
    M <-->|"Search, read, patch"| F["shared_files/"]
    M -->|"Record progress"| C[("data/checkpoint.json")]
    M -->|"Append activity"| J[("data/journal.jsonl")]
    F -->|"Replace or delete"| H[".history/"]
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

## 18 MCP tools

The original 12 workspace tools work without a runner. Six more tools support offline Python execution with [Wasmtime](https://docs.wasmtime.dev/security.html). Execution is **off by default**. The host installs the runtime and approves an exact source snapshot outside MCP. No command is passed to the host shell.

| Task | Tools | Behavior |
|---|---|---|
| Resume | `get_project_state`, `update_project_state` | Read or replace the JSON handoff with status, completed work, next step and notes. |
| Locate | `list_project_files`, `search_project_file` | Find paths and return matching lines with context. |
| Inspect | `read_project_section`, `read_project_file` | Read a section or a UTF-8 file. Follow `next_offset` when a file response is truncated. |
| Edit | `patch_project_file`, `write_project_file` | Check the SHA-256 and expected match count for patches. Create a file or explicitly request a full overwrite. |
| Checkpoint | `get_checkpoint`, `checkpoint_work` | Resume the active task or save its status, summary, recent paths and next steps. |
| Hand off | `get_continuation_prompt` | Generate a prompt for the next session from the saved checkpoint. |
| Delete | `delete_project_file` | Move one text file to `.history/` if its current SHA-256 matches. |
| Command | `run_command` | Run a named, approved Python command, a syntax check or the guest version. |
| Test | `run_tests` | Discover and execute standard-library unit tests in the isolated guest. |
| Build | `build_project` | Compile-check the snapshot and package a local Python zip application. |
| App | `start_app`, `stop_app` | Launch a time-limited console app and stop only that server's app by job ID. |
| Logs | `get_logs` | Read bounded recent output, status and exit code by job ID. |

The runner supports Python console projects using the bundled WASI standard library. The guest has read-only access to staged sources and the guest library. It has no host shell, network, desktop or writable project mount. Anyone with the connector secret can request approved jobs while enabled. Use a trusted group and keep secrets out of source and logs. [Try all six tools with the included counter example](RUNNER.md).

## Resume an interrupted task

1. Ask your agent to call `checkpoint_work` with a short `task`, a `done_summary` and one remaining action per line in `next_step`. Use `in_progress`, `blocked` or `done` for `status`.
2. Each successful MCP create, overwrite, patch or deletion updates the timestamp, last action and recent paths in `data/checkpoint.json`. The agent supplies the meaning of the work. Ask it to refresh the summary and remaining steps after each milestone. A full `update_project_state` also refreshes the checkpoint from the project handoff.
3. In a fresh chat, ask for `get_checkpoint`. To move just a few steps to another session, ask for `get_continuation_prompt` with `budget` set to `tiny`, `small`, `medium` or `large` for up to 2, 5, 10 or 25 steps. Generating a prompt leaves progress unchanged.

The local activity journal at `data/journal.jsonl` appends one entry per successful edit or progress save. It records UTC time, operation and applicable paths or status. It excludes file bodies and prompt text. Checkpoints and journals stay out of Git. Direct edits made outside MCP do not trigger them.

## Low-token mode

Set `MCP_LOW_TOKEN=1` in the server environment before launch. See the [PowerShell steps](SETUP.md#optional-low-token-mode). For stdio, put `"env": {"MCP_LOW_TOKEN": "1"}` alongside `command` and `args` in the client configuration.

| Response | Default | Low-token mode |
|---|---|---|
| File | Entire file up to 500,000 bytes | 2,000 characters per request |
| Section | Up to 200 lines or 20,000 characters | Up to 30 lines or 1,200 characters |
| Search | Up to 50 matches | Up to 4 matches with one context line per side |
| File list | 500 paths per page | 50 paths per page |
| State | Full handoff | Short fields and 5 recent completed items |

Use `offset` for the next file or directory page. For a truncated state, call `get_project_state(full=true)` before replacing the handoff. File hashes always cover the entire file. These limits change response size only. Actual token use depends on the client.

## Customize the tools with an agent

Any coding agent you grant source access to can adapt your copy under the [MIT license](LICENSE). For example, ask it to tune search limits for large logs, adjust the handoff format or add a project-specific tool in [server.py](server.py). Customize agent behavior in [shared_files/WORKFLOW.md](shared_files/WORKFLOW.md). Review the diff and restart the server after code changes. A connector on its own only exposes the workspace tools, so keep the server source outside `shared_files/`.

## Design tradeoffs

- **Context size.** Search and section reads let the client request less text. Actual token usage depends on the client and task.
- **Conflicting edits.** A stale patch is rejected if the file changed before the hash check. Full overwrites and state updates lack that guard. Use one writer at a time.
- **Storage.** Project tools handle UTF-8 files up to 500,000 bytes. Replacements back up the old version and deletions move the file into local history. Anyone with the connector URL can request these operations. Restore a file locally using the returned `backup_path`.
- **Privacy.** Keep only intended files in `shared_files/`. Git exclusions control publication, not what connected clients can read. Text requested by a remote client leaves your machine.
- **Availability.** Remote access depends on the host and tunnel being online. Client subscription and usage limits still apply.

## Contributing

**Open source contributions are welcome.** If you’ve found a way to use fewer tokens, speed up file searches, improve checkpoint recovery or simplify setup, please share it. Bug reports, documentation fixes and first-time contributions are welcome too.

- **Have an idea?** [Open an issue](https://github.com/LAXMINARAYAN24/mcp-shared-workspace/issues/new) describing the task, what happens today and what you’d improve. A small example is enough.
- **Have a working change?** [Fork the repository](https://github.com/LAXMINARAYAN24/mcp-shared-workspace/fork), make the change on a branch and [open a pull request](https://github.com/LAXMINARAYAN24/mcp-shared-workspace/compare) against `main`. Include how you checked it and any tradeoffs.

For optimizations, a before-and-after comparison on the same sample helps reviewers reproduce the result. For example, report how many characters a search returned and whether it still found the relevant lines. Keep private connector URLs, credentials and personal workspace files out of examples and screenshots.
