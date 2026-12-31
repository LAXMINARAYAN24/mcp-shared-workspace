# Connect your own Windows folder to Claude

Use this guide on a Windows 10 or 11 PC you control. By the end, Claude will have created a file you can open in Explorer and a second chat will have read it back. Each person downloads their own copy and generates their own URL.

**What you need** — Internet access, permission to install software, a Claude account and a Tailscale account. The Python server makes no paid API calls. Claude's own message limits apply. [Claude's connector guide](https://support.claude.com/en/articles/11176164-use-connectors-to-extend-claude-s-capabilities) lists one custom connector for Free users. Check with your admin on a managed workspace.

**How access works** — Claude connects from the cloud. Tailscale Funnel gives your server a public HTTPS address. The random path is the only access secret. Anyone with the full URL can read and change workspace files and state. Keep it out of screenshots, chat messages and Git. Start with an empty workspace. Content Claude reads is sent to Claude.

## 1. Download the code

1. Open [MCP Shared Workspace on GitHub](https://github.com/LAXMINARAYAN24/mcp-shared-workspace). If you already have the setup ZIP, skip to step 3.
2. Click the green **Code** button above the file list → **Download ZIP**. If prompted, choose **Downloads** → **Save**.
3. Press **Win + E** → **Downloads**. Right-click the ZIP → **Extract All…** → **Extract**. Open the extracted folders until you see `server.py`, `requirements.txt`, `start_tailscale_mcp.ps1` and `shared_files` together.
4. Press **Alt + Up** once. Click the folder that contains those files → **Ctrl + C**. Click Explorer's address bar, type `%USERPROFILE%`, press **Enter**, then **Ctrl + V**. If Windows offers to replace an existing workspace, cancel and use a fresh folder name.
5. Select the copied folder → **F2** → type `ClaudeWorkspace` → **Enter**. Open it. This is the server folder. Keep the files together.
6. To see extensions on Windows 11, click **View → Show → File name extensions**. On Windows 10, use **View → File name extensions**.

Already have the ZIP extracted somewhere permanent? Keep that location and open PowerShell there in step 3.

## 2. Install Python

1. Open [Python releases for Windows](https://www.python.org/downloads/windows/). Under **Stable Releases**, find a **Python 3.13.x** release with a **Windows installer (64-bit)** link. Click that link for a typical Intel or AMD PC. For Windows on ARM choose the ARM64 installer.
2. Open **Downloads** and double-click the downloaded Python installer. On the first screen tick **Add python.exe to PATH**, leave the Python launcher selected if offered, then click **Install Now**.
3. Approve the Windows prompt if shown. Wait for installation to succeed → **Close**. If you already have Python 3.10 or later, try the version check below first.

## 3. Install the MCP dependency

1. In Explorer open the folder containing `server.py`. Click the address bar, type `powershell` and press **Enter**. A normal PowerShell window opens in that folder.
2. Paste each command separately and press **Enter**. Stop if a command reports an error.

```powershell
py -3 --version
```

Expect Python 3.10 or newer. If `py` is missing but `python --version` works, use `python -m venv .venv` instead of the next command.

```powershell
py -3 -m venv .venv
```

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

3. Wait for **Successfully installed** or **Requirement already satisfied** and the PowerShell prompt. Leave this window open. No virtual environment activation is required.

## 4. Connect Tailscale

1. Open [Tailscale for Windows](https://tailscale.com/download/windows). Click the Windows download button. Open **Downloads** → double-click the Tailscale installer → accept its terms if shown → **Install** → **Yes** if Windows asks → **Close** when finished.
2. Click the **^** arrow near the taskbar clock → click the Tailscale icon → **Log in**. If the browser already opened, continue there.
3. Choose your sign-in provider, complete sign-in and approve the device connection if asked. For a new account, follow the prompts to create your personal network. A second device is unnecessary for this guide.
4. Return to the tray icon. Check that it says **Connected**. Signing in to the website alone does not connect the Windows app.

## 5. Start the server and approve Funnel

1. Return to the PowerShell window from step 3. Run the following command. It applies the script policy only to this one process. Run it only for a copy of the [launcher](start_tailscale_mcp.ps1) you trust.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start_tailscale_mcp.ps1
```

2. On first launch, the script creates a random secret in `.mcp-secret`. It prints your full connector URL. **Wait for the Funnel result** before using it.
3. If the terminal prints a Tailscale authorization link, open that link in your browser. Check the account and device, then approve **Enable Funnel** or the equivalent consent button. Approve HTTPS certificates if requested. If your network requires an admin, ask that admin to enable Funnel for this device.
4. Return to PowerShell. If it returned to the prompt, run the same command again. Look for **Available on the internet** and a proxy to `127.0.0.1:8000`. Leave the window open.
5. Under **Private Claude connector URL**, select the complete line starting with `https://` and ending with the secret. Press **Ctrl + Shift + C** in Windows Terminal, or select and right-click in classic PowerShell. A wrapped line is still one URL.

Example format only — `https://your-pc.your-network.ts.net/mcp/<generated-secret>`. Use the real line from your terminal. The shorter hostname in the Funnel output, the approval link and localhost are all different.

## 6. Add the connector in Claude

1. Open [claude.ai](https://claude.ai/) → sign in → expand the left sidebar if collapsed.
2. Click **Customize → Connectors → Add**. Hover over **Custom** → click **Web**. If your interface instead shows **Settings → Connectors → Add custom connector**, use that entry.
3. Enter **My Workspace** for the name. Click the server URL field → **Ctrl + V** → **Continue**. Wait for Claude's check.
4. Review the detected settings. Choose **No sign in** under **Authentication**. Leave OAuth and request headers empty. Click **Continue** if shown, then **Add**. If the connector card shows **Connect**, click it.
5. Click **New chat** → **+** by the message box → **Tool access**. Choose **Always available** for the first check if offered, or enable **My Workspace** individually. If your interface lists **Connectors** under **+**, open it and turn on **My Workspace**.
6. Review each tool permission when prompted. Allow the requested demo action once. You can switch back to **Auto** after setup.

## 7. Confirm that Claude can save and resume

Use a fresh copy. The second prompt replaces the current project state. Skip that prompt if this workspace already has a handoff you need.

1. Paste this into the new chat and click **Send**.

   > Use My Workspace to create hello.txt with exactly the text "My first MCP file". Do not overwrite an existing file. Report the tool result in one sentence.

2. Approve the file creation. Open **Explorer → ClaudeWorkspace → shared_files**. Double-click **hello.txt**, choose **Notepad** if prompted and check the text. If it exists only in Claude's reply, the write has not been confirmed.
3. In the same chat send this prompt and approve the state update.

   > Use My Workspace to save project name Demo, status Started, completed work ["Created hello.txt"], and next step "Add a greeting". Leave notes empty.

4. Open **ClaudeWorkspace → data**. Confirm **state.json**, **checkpoint.json** and **journal.jsonl** exist. In Claude click **New chat** and enable the same connector if needed. Send this without pasting the previous chat.

   > Use My Workspace to call get_checkpoint and read hello.txt. Return only the file text and the saved next step.

5. Expect **My first MCP file** and **Add a greeting**. If both match and the tool calls succeeded, the handoff worked.

## 8. Use your own project

1. In Explorer, copy only the project text files you want Claude to access. Open **ClaudeWorkspace → shared_files** → **Ctrl + Shift + N** → name the folder **MyProject** → open it → **Ctrl + V**. Keep the original project separately. Edits affect the copy.
2. Leave the starter `WORKFLOW.md` in `shared_files`. In Claude, replace the demo state by asking it to save your real project name, goal and next action.
3. For future chats, try this prompt.

   > Continue MyProject using My Workspace. Read the saved next step, search only relevant files and read short sections. Use hash-checked patches for changes. Save a brief handoff after each completed change. If the connector fails, stop and tell me in one line.

4. Work with one writer at a time. A server copy has one shared state. Any account connected to its URL gets the same workspace. Only saved work transfers. For a separate workspace, use a fresh download with its own secret and state. The supplied launcher uses one fixed port, so run one copy at a time.

### Optional execution tools

All 18 tools are registered. The six runner tools require a separate host opt-in and a locally approved snapshot. Follow the [isolated Python runner walkthrough](RUNNER.md) to run a sample command, tests, a build and an offline console app. Skip this step to keep execution disabled.

### Optional low-token mode

1. If the server is running, click its PowerShell window and press **Ctrl + C**. Wait for the prompt.
2. In that same window, paste both lines and press **Enter**.

```powershell
$env:MCP_LOW_TOKEN = '1'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start_tailscale_mcp.ps1
```

3. Reuse the same connector URL. The server now returns shorter file pages, searches and state summaries. Repeat the setting for each new PowerShell window. To disable it, stop the server, run `$env:MCP_LOW_TOKEN = '0'` and launch again.
4. For a short handoff, ask Claude to save progress with `checkpoint_work`, then request `get_continuation_prompt` with budget `tiny`. Paste the result into another chat connected to the same server.

### Recover a deleted file

The connector can move a single file into local history. Ask for its `backup_path`. In Explorer open **ClaudeWorkspace → shared_files → .history**, then follow the returned subfolders. Copy the backup to its original folder and rename it to the original filename, removing the timestamp and `.bak`. If a newer file exists, save the restored copy under a different name first.

## 9. Stop and restart

- **Stop** — Click the server terminal, press **Ctrl + C** and wait for the prompt. This ends the foreground session. Tailscale may stay connected.
- **Restart after shutdown** — Check Tailscale is connected. Open **ClaudeWorkspace**, type `powershell` in the address bar, press **Enter** and run the step 5 command. Keep the PC awake. Reuse the saved connector while its hostname and secret stay the same.
- **Replace a leaked URL** — Stop the server. Move `.mcp-secret` out of the server folder. Restart to generate a new secret. In Claude open **Customize → Connectors**, select the old connector and edit its URL or remove and add it again. Update every authorized client.

## If something goes wrong

| Symptom | What to do |
|---|---|
| A .ps1 opens in Notepad | Use the Explorer address bar and step 5 command. Double-clicking the script can open an editor. |
| Cannot find requirements.txt or the launcher | Run `Get-Location` and `Get-ChildItem -Name`. Open the inner extracted folder containing both files. |
| Python or pip is missing | Reopen PowerShell after installation. Repeat step 3, including the dependency command if a previous install stopped halfway. |
| Tailscale has no hostname | Check the tray connection. Open [DNS settings](https://login.tailscale.com/admin/dns), check MagicDNS, then repeat step 5. |
| Port 8000 or 443 already in use | Look for an earlier launcher window. Stop your own previous session with Ctrl+C. Inspect `tailscale funnel status` before changing anything. Leave unrelated services alone. |
| Claude cannot reach the URL | Check Funnel is still running. Wait a few minutes for the first DNS update. Recopy the full secret URL and retry. If the terminal shows a host rejection or other error, resolve it before adding the connector. |
| Browser shows an event-stream error | A browser tab sends a different request from an MCP client. Use the two-chat check in step 7. |
| Tool unavailable in this turn | Check the connector in the chat's tool menu, then start a new chat. This message alone does not establish a server outage. |
| File too large or invalid section | Use UTF-8 files up to 500,000 bytes. Split larger files locally. Ask for 1–200 lines per section. |
| File changed since last read | Ask Claude to read the relevant section again and review the other edit before patching. Earlier file versions are in `shared_files/.history/`. |

## Source and reference

- [Python server and all 18 tools](server.py) · [Dependencies](requirements.txt) · [Optional runner](RUNNER.md) · [Remote launcher](start_tailscale_mcp.ps1) · [Starter workflow](shared_files/WORKFLOW.md)
- [Claude connectors](https://support.claude.com/en/articles/11176164-use-connectors-to-extend-claude-s-capabilities) · [Claude tool access](https://support.claude.com/en/articles/13730515-manage-claude-s-tool-access)
- [Windows installation](https://tailscale.com/docs/install/windows) · [Tailscale Funnel and consent](https://tailscale.com/docs/features/tailscale-funnel)
