# Installing HaGemDex with an agent

Use the extracted archive as working directory. Use an existing Python 3.11+ interpreter in place of `python`. Only use the current user's environment. The installer has no pip dependencies. Use the supplied panel.

1. Run `python install.py doctor --json`. Parse stdout as one UTF-8 JSON object. Check `code`, `ok` and `checks`. GPU discovery is informational.
2. If a dependency is missing, identify it and give the corresponding repair. Install missing software only when authorized. Use `AGY_BIN` and `CODEX_BIN` for absolute executable paths in a nonstandard layout. The shell wrappers also accept `HAGEMDEX_PYTHON`. For authentication direct the operator to the local Codex login flow. Keep tokens and credentials out of the chat.
3. Run `python install.py install --non-interactive --json`. This registers and enables the plugin and verifies it. When upgrading from a new archive use `python install.py update --non-interactive --json`. Wait for active work to finish first.
4. Run `python install.py verify --json` for independent confirmation. Report version, model count, checks, and the chat's Plugins → HaGemDex entry. Check application visibility manually if the desktop is available.
5. Only on a removal request run `python install.py uninstall --json`. Keep local history. Never send a model task during installation or verification. A separate live trial requires the operator to opt in, as it creates chats and consumes quota.

All actions accept `--lang en` or `--lang zh`. On a successful operation the process exits 0. Code 2 means missing prerequisites or invalid CLI usage, 3 command or I/O failure, 4 failed health checks or missing installation, 5 rollback failure. Invalid argparse syntax prints usage to stderr. Valid invocations return `action,version,ok,code,message` plus available `checks,models,error,backup,rollback`. `backup` is an opaque directory name under `~/.hagemdex-backups/`. After failed rollback use `agy plugin install <backup-directory>/hagemdex` then restore the previous enabled/disabled setting. Correct the reported cause before retrying.

示例指令：请检查依赖、安装并验证，返回版本和模型数量。验证只读模型列表，不派工。安装失败时检查 rollback 字段，保留备份。
