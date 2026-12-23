# Privacy / 隐私

HaGemDex runs as a local plugin. Clicking send passes your request, mode and ticket identifier into the owning Antigravity conversation. Gemini receives the chat and can read project files. The brief, chosen directory, user instruction and optional handover are provided to the local Codex process. Each provider processes its own requests under your account. Gemini receives the worker's summary, thread ID, changed file names and statistics, and can inspect code and run tests. The plugin does not forward the worker's intermediate command stream to Gemini. Account, model discovery and provider calls may contact their services.

A local hook examines the current tool call and conversation ID to bind HaGemDex tickets. It ignores unrelated calls and does not parse conversation archives. History, paths, worker IDs, briefs, reports, revisions and review notes are stored in plaintext SQLite. The global view and worker menu are local-user views spanning projects. Other people using your OS account may see these records. A selected worker is checked against the conversation and project before reuse.

| Platform | Local state |
|---|---|
| Linux | `$XDG_STATE_HOME/hagemdex` or `~/.local/state/hagemdex` |
| macOS | `~/Library/Application Support/HaGemDex` |
| Windows | `%LOCALAPPDATA%\HaGemDex` |

If overriding `HAGEMDEX_DATA`, set the same absolute directory for both the hook and server. Choose an empty dedicated directory. Diagnostics are off by default. Set `HAGEMDEX_DIAGNOSTICS=1` on the MCP server and reload for local status, timestamp, duration, tool, model and access metadata. No external analytics. The plugin installation and `~/.hagemdex-backups` contain local executable paths. Keep them private.

To clear your data, stop the plugin after active jobs finish. Back up the dedicated directory if needed, then remove that directory and unwanted HaGemDex backup folders. This loses worker associations. Manage the separate Antigravity and Codex chat histories through their own products. Uninstallation keeps these records.

点击发送后，Gemini 会收到当轮要求，Codex 会收到整理后的任务和可选交接内容。项目、报告、审核意见和会话绑定以明文保存在上表位置。本机全局历史跨项目可见。清理前先停用插件并备份，按需删除专用目录及备份。两端各自的聊天记录需要分别管理。
