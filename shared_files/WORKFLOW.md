# Shared project workflow

For a request to continue or change the shared project:

1. Resume with get_checkpoint. If it has no task, read get_project_state. List files only for discovery.
2. Search first and read relevant sections. Follow next_offset on partial file reads. Never overwrite from a preview.
3. Patch with the current full-file SHA-256. Delete only a single file explicitly requested by the user, with its current hash. Report the backup path.
4. Save a task with checkpoint_work before starting. Refresh it after each milestone with a summary and one remaining step per line. Automatic tracking records file changes only.
5. Use update_project_state for a full project handoff. Read full=true before replacing truncated state. Save the active task checkpoint last.
6. For a new chat, generate a short handoff with get_continuation_prompt. Keep unfinished steps in the next checkpoint. Report only verified results.

The server handles UTF-8 text files only and does not provide access to binary assets.
