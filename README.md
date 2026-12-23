<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.png">
  <img src="assets/banner-light.png" alt="HaGemDex — Two Minds, One Workspace.">
</picture>

[简体中文](README.zh-CN.md) · [Agent installation](AGENTS.md) · [Privacy](PRIVACY.md) · [Credits](THIRD_PARTY_NOTICES.md)

# HaGemDex

Keep the discussion in Google Antigravity. Ask Gemini to compare approaches with a local Codex worker, review a plan or send code back for another pass. Each Gemini conversation keeps its own worker and each ticket keeps its own model and permissions.

| Gemini checks the result | The team finishes a task |
|---|---|
| ![Chinese review view](docs/dark.png) | ![English verified view](docs/light.png) |

*Simulated map project. The UI follows the language and theme of the host.*

## Install

1. Install Google Antigravity with MCP Apps and plugin hooks, its `agy` command, Python 3.11+ and a Codex CLI with app-server support. Sign in to Antigravity and run `codex login` with ChatGPT. Git enables change summaries.
2. Extract the **install ZIP** to a writable folder and open a terminal there. Run **`bash install.sh`** on Linux/macOS or **`.\install.ps1`** in Windows PowerShell. The panel ships prebuilt. No npm or administrator rights required.
3. Open a project chat in Antigravity, then **+ or ⋯ → Plugins → HaGemDex**. The global plugin page shows local history. Use the chat pane to send work.

For an agent, ask “Read AGENTS.md in this extracted folder. Install and verify HaGemDex without sending a task.” [Installer commands and recovery](AGENTS.md).

**Support status** · Linux installer tested with an isolated Antigravity CLI and simulated Codex. Windows 10/11 and macOS on Apple Silicon and Intel are validation targets. See [test scope](docs/VALIDATION.md). [Google MCP Apps](https://antigravity.google/docs/mcp-apps/) · [Google hooks](https://antigravity.google/docs/hooks)

## Try a small task

Start with “Compare two ways to cache tiles offline. Focus on eviction and disk use.” Select **Discuss**. After choosing a strategy, select **Plan & run** and add “Keep the public API and test cache expiry.” Use **Execute** for a change you have already agreed on.

| Mode | Flow |
|---|---|
| Discuss | Gemini proposes options → read-only Codex inspection → Gemini compares |
| Plan & run | Codex drafts read-only → Gemini reviews → automatic implementation on approval → Gemini checks |
| Execute | Gemini briefs → Codex implements and tests → Gemini checks changes and requests revisions |

Leave the prompt blank to use chat context. Ctrl+Enter sends. Choose a model and keep the current worker, start fresh, pass a summary of up to six project rounds or resume a worker from this chat and project. A replacement takes over after its first report. A fresh worker still receives Gemini’s brief. Click a ticket for reports, files and review notes.

**Execution defaults to project writes and network access.** The project-only option disables normal Codex network access. Full access also allows commands outside the project without per-command approval. It applies to implementation and revisions of that ticket only. Planning and discussion request read-only Codex turns. See [security limits](SECURITY.md).

## Troubleshooting

- **Missing plugin** · Reopen the pane. Use `python install.py doctor --json` with Python 3.11+. Check the CLI belongs to your desktop profile. [Plugin documentation](https://antigravity.google/docs/plugins/).
- **Model list unavailable** · Check `codex login status`, connectivity and the binary selection. Retry ↻ or reinstall after correcting paths.
- **No conversation binding** · Check the plugin hook is allowed and the project chat is active. Retry the same ticket. Cross-chat restores are rejected.
- **Interrupted run** · Inspect the project and logs before submitting again. The host timeout is 45 minutes and the worker idle timeout is 35 minutes. Keep the host connected. Model review is best effort. Inspect its evidence before relying on it.
- **Update / remove** · From an extracted release run `python install.py update` or `python install.py uninstall`. History survives removal.

## Credits

Built on [poliucode’s antigravity-codex-mcp 2.2.0](https://github.com/poliucode/antigravity-codex-mcp/tree/4850614bcdd4e0bddf4156c004c6462a4382a20c). Thank you for the local Codex client and Git audit implementation. Copyright (c) 2026 poliucode, [MIT](plugin/vendor/LICENSE). HaGemDex is independently maintained. [Project license](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md) · [Contributing](CONTRIBUTING.md).
