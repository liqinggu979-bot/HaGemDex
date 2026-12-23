# HaGemDex 1.0.0 · validation record

Release candidate checked locally on Linux, 2026-12-23. The screenshots show synthetic tasks. No model-generated trial conversations were requested.

| Area | Evidence | Result |
|---|---|---|
| Backend and installer | 18 Python unittest cases including a stdio MCP process, real hook process and simulated Codex transport | Passed locally |
| Routing and permissions | Read-only discussion and plan, review gate, default project + network, opt-in full access, retry, interrupted turns, isolation and handover | Passed with fixtures |
| Installation | Real Antigravity CLI in a temporary home with spaces and non-ASCII characters, fake app-server with model list | Install, repeat install, verify, update, uninstall passed |
| Failure recovery | Injected missing login on update | Exit 4, previous package restored, subsequent verification passed |
| Panel | Built document in Chrome with local MCP Apps test host, English and Chinese, dark and light, 320 and 472 CSS-pixel targets | Passed. Screenshots in this directory |
| Native Linux plugin | agy plugin validate --strict | Passed |
| Windows, macOS Intel and Apple Silicon | See the Test and package workflow for runner results | Windows skips the POSIX-only fake transport test. Native desktop integration remains unverified |
| Live providers | No account-linked prompt or chat test | Requires operator opt-in |

## Privacy and isolation

A separate initial repository was built from selected source files. The original installation and host settings were fingerprinted locally. Database table digests for tasks, workers and rounds matched the baseline during release checks. Raw records and digests stay outside this repository. The public package uses its own hook, tool namespace, state path and database name. There is no transcript import.

The release tool checks tracked files, index equality, reachable Git commits and blobs, generated HTML and both ZIP files. Checks include home directory patterns, private markers supplied locally, UUIDs, common token formats, local database, log and source-map files, personal email patterns and PNG metadata chunks. License attributions and intentionally anonymous addresses are exempt from email matching. UI screenshots were reviewed manually. Pattern checking has limits. Inspect the final files again before publishing.

## Reproduce

Run the commands in CONTRIBUTING.md. For the Linux installation test use a disposable OS account or isolated home with an explicit AGY_BIN and a simulated CODEX_BIN. Never mount personal credentials in CI. The validation script uses agy when installed and checks the manifest, protocol and visibility independently. Before advertising additional OS support, run the wrappers, model discovery, binding, handover, file locking, rollback and uninstall on the corresponding desktop.
