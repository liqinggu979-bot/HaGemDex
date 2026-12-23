"""HaGemDex installer. Only the official agy CLI modifies the host registration."""

import argparse
import contextlib
import json
import locale
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parent
PLUGIN = ROOT / "plugin"
NAME = "hagemdex"
VERSION = "1.0.0"
sys.dont_write_bytecode = True
sys.path.insert(0, str(PLUGIN / "vendor"))


class Failure(Exception):
    def __init__(self, code, reason):
        super().__init__(reason)
        self.code = code


def invoke(cmd, *, data=None, env=None, timeout=45):
    try:
        p = subprocess.run(
            cmd,
            input=data,
            env=env,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            stdin=subprocess.DEVNULL if data is None else None,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Failure(3, "process_failed") from exc
    if p.returncode:
        raise Failure(3, "command_failed")
    return p.stdout


def discover():
    home = Path.home()
    cli = "agy.exe" if os.name == "nt" else "agy"
    agy = os.getenv("AGY_BIN") or shutil.which(cli) or str(home / ".gemini" / "bin" / cli)
    if not Path(agy).is_file():
        agy = None
    codex = None
    if sys.version_info >= (3, 11):
        from codex_mcp.discovery import find_codex_exe

        with contextlib.suppress(FileNotFoundError):
            codex = find_codex_exe()
    return agy, codex


def capabilities(agy, codex):
    gpu = "unknown"
    if shutil.which("nvidia-smi"):
        with contextlib.suppress(Failure):
            if invoke(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], timeout=6).strip():
                gpu = "nvidia-detected"
    checks = {
        "python": sys.version_info >= (3, 11),
        "agy": bool(agy),
        "codex": bool(codex),
        "app_server": False,
        "plugin_validation": False,
        "gpu": gpu,
    }
    if agy:
        with contextlib.suppress(Failure):
            invoke([agy, "plugin", "validate", str(PLUGIN), "--strict"])
            checks["plugin_validation"] = True
    if codex:
        with contextlib.suppress(Failure):
            invoke([codex, "app-server", "--help"])
            checks["app_server"] = True
    return checks


def lookup(agy):
    items = json.loads(invoke([agy, "plugin", "list", "--json"]))
    return next((item for item in items if item["name"] == NAME), None)


def configure(target, codex):
    shutil.copytree(PLUGIN, target, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    shutil.copytree(ROOT / "licenses", target / "licenses")
    for name in ("LICENSE", "THIRD_PARTY_NOTICES.md", "PRIVACY.md"):
        shutil.copy2(ROOT / name, target / name)
    config = target / "mcp_config.json"
    settings = json.loads(config.read_text(encoding="utf-8"))
    dispatch = settings["mcpServers"]["dispatch"]
    dispatch["command"] = sys.executable
    dispatch["env"]["CODEX_BIN"] = codex
    config.write_text(json.dumps(settings, indent=2), encoding="utf-8")
    path = target / "hooks.json"
    hooks = json.loads(path.read_text(encoding="utf-8"))
    cmd = [sys.executable, "-B", "-X", "utf8", "./bind_chat.py"]
    if os.name == "nt":
        # Antigravity uses cmd.exe. Always quote the executable, including paths containing &.
        command = '"' + sys.executable + '" -B -X utf8 ./bind_chat.py'
    else:
        command = shlex.join(cmd)
    hooks["hagemdex-chat"]["PreToolUse"][0]["hooks"][0]["command"] = command
    path.write_text(json.dumps(hooks, indent=2), encoding="utf-8")


def verify(agy, entry):
    if not entry or not entry.get("enabled"):
        raise Failure(4, "not_enabled")
    path = Path(entry["path"])
    invoke([agy, "plugin", "validate", str(path), "--strict"])
    dispatch = json.loads((path / "mcp_config.json").read_text(encoding="utf-8"))["mcpServers"]["dispatch"]
    calls = [
        ("initialize", {"protocolVersion": "2025-11-25"}),
        ("tools/list", {}),
        ("resources/read", {"uri": "ui://hagemdex/board.html"}),
        ("tools/call", {"name": "hgd_workbench_models", "arguments": {}}),
    ]
    data = "".join(
        json.dumps(dict(jsonrpc="2.0", id=i, method=name, params=args)) + "\n"
        for i, (name, args) in enumerate(calls)
    )
    with tempfile.TemporaryDirectory() as tmp:
        env = {**os.environ, **dispatch["env"], "HAGEMDEX_DATA": tmp}
        args = [arg.replace("${PLUGIN_ROOT}", str(path)) for arg in dispatch["args"]]
        output = invoke([dispatch["command"], *args], env=env, data=data, timeout=65)
    replies = {row["id"]: row.get("result", {}) for row in map(json.loads, output.splitlines())}
    if (
        replies[0]["serverInfo"]["name"] != NAME
        or not replies[2].get("contents")
        or "hgd_execute_handoff" not in {t["name"] for t in replies[1]["tools"]}
    ):
        raise Failure(4, "protocol_error")
    models = replies[3].get("structuredContent", {}).get("models", [])
    if not models:
        raise Failure(4, "check_codex_login")
    return len(models)


def deploy(action, agy, codex, result):
    old = lookup(agy)
    if action == "uninstall":
        if old:
            invoke([agy, "plugin", "uninstall", NAME])
        if lookup(agy):
            raise Failure(3, "uninstall_failed")
        return
    if action == "verify":
        result["models"] = verify(agy, old)
        return
    if action == "update" and not old:
        raise Failure(4, "not_installed")
    if old and Path(old["path"]).resolve() == PLUGIN:
        raise Failure(3, "source_is_installation")
    with tempfile.TemporaryDirectory() as temp:
        staged = Path(temp) / NAME
        configure(staged, codex)
        invoke([agy, "plugin", "validate", str(staged), "--strict"])
        if old:
            backup = Path.home() / ".hagemdex-backups" / str(time.time_ns()) / NAME
            backup.parent.mkdir(mode=0o700, parents=True)
            shutil.copytree(old["path"], backup)
            result["backup"] = backup.parent.name
        try:
            invoke([agy, "plugin", "install", str(staged)])
            invoke([agy, "plugin", "enable", NAME])
            result["models"] = verify(agy, lookup(agy))
        except Exception:
            try:
                if old:
                    invoke([agy, "plugin", "install", str(backup)])
                    invoke([agy, "plugin", "enable" if old.get("enabled") else "disable", NAME])
                elif lookup(agy):
                    invoke([agy, "plugin", "uninstall", NAME])
                result["rollback"] = "restored"
            except Exception as exc:
                result["rollback"] = "failed"
                raise Failure(5, "restore_backup") from exc
            raise


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["doctor", "install", "verify", "update", "uninstall"])
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--non-interactive", action="store_true")
    parser.add_argument("--lang", choices=["en", "zh"])
    args = parser.parse_args()
    zh = (args.lang or os.getenv("LANG") or locale.getlocale()[0] or "en").lower().startswith("zh")
    result = {"action": args.action, "version": VERSION, "ok": False, "code": 0}

    def progress(en, cn):
        if not args.json and not args.non_interactive:
            print(cn if zh else en, flush=True)

    try:
        progress("Checking local tools…", "正在检查本机环境…")
        agy, codex = discover()
        checks = capabilities(agy, codex)
        result["checks"] = checks
        missing = [
            k for k, v in checks.items() if v is False and (args.action != "uninstall" or k == "agy")
        ]
        if missing:
            raise Failure(2, "missing_or_incompatible:" + ",".join(missing))
        if args.action != "doctor":
            progress("Checking HaGemDex registration…", "正在检查 HaGemDex 插件注册和连接…")
            if args.action == "verify":
                deploy(args.action, agy, codex, result)
            else:
                # Use the same cross-platform OS lock as the server, without touching its database.
                sys.path.insert(0, str(PLUGIN))
                from server import DATA, job_lock

                DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
                with job_lock("install") as acquired:
                    if not acquired:
                        raise Failure(3, "installation_in_progress")
                    deploy(args.action, agy, codex, result)
        result["ok"] = True
    except Failure as exc:
        result.update(code=exc.code, error=str(exc))
    except (OSError, KeyError, ValueError, TypeError) as exc:
        result.update(code=3, error=type(exc).__name__)
    if result["ok"]:
        msg = {
            "doctor": ("Tools detected. Run install.", "环境可用，可以安装。"),
            "uninstall": ("Removed. Local history retained.", "已卸载，保留本地历史。"),
        }.get(args.action, ("Open a Gemini chat → Plugins → HaGemDex.", "进入 Gemini 聊天 → 插件 → HaGemDex。"))
    else:
        msg = (
            "Check Python 3.11+, agy, Codex and codex login. See README troubleshooting.",
            "检查 Python 3.11+、agy 和 Codex，运行 codex login 登录。详见中文说明中的故障排查。",
        )
    result["message"] = msg[int(zh)]
    if args.json:
        print(json.dumps(result))
    else:
        print(result.get("error", ""), result["message"])
        if "rollback" in result:
            print("恢复状态 / Rollback:", result["rollback"])
        if "backup" in result:
            print("备份 / Backup:", "~/.hagemdex-backups/" + result["backup"] + "/hagemdex")
        if "checks" in result:
            print("GPU:", result["checks"]["gpu"])
    return result["code"]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
