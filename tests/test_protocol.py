"""Isolated stdio, hook and Codex transport loop. No real agent runs."""

from pathlib import Path
import sys, json, subprocess, tempfile, os, uuid, unittest

PKG = Path(__file__).resolve().parents[1] / "plugin"
STUB = """#!/usr/bin/env python3
import sys,json
def send(**fields):
    print(json.dumps(fields),flush=True)
for line in sys.stdin:
    q=json.loads(line)
    if "id" not in q:continue
    op=q["method"]
    params=q["params"]
    if op=="turn/start":
        assert params["threadId"]=="fixture-worker"
        assert params["effort"]=="persistent"
        policy=params["sandboxPolicy"]
        send(id=q["id"],result={"turn":{"id":"demo"}})
        send(method="item/completed",params={"threadId":"fixture-worker","turnId":"demo","item":{
            "type":"agentMessage","phase":"final_answer","text":json.dumps(policy)}})
        send(method="turn/completed",params={"threadId":"fixture-worker","turn":{"id":"demo","status":"completed"}})
    else:
        result={"initialize":{"userAgent":"simulation"},"account/read":{"account":{"type":"chatgpt"}},
                "thread/start":{"thread":{"id":"fixture-worker"}}}[op]
        send(id=q["id"],result=result)
"""


@unittest.skipIf(os.name == "nt", "The fake executable uses a POSIX shebang")
class ProtocolTests(unittest.TestCase):
    def test_real_hook_and_turn_policy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "测试 folder"
            root.mkdir()
            fake = root / "fake-codex"
            fake.write_text(STUB, encoding="utf-8")
            fake.chmod(0o700)
            env = dict(
                os.environ,
                HOME=tmp,
                HAGEMDEX_DATA=str(root / "state"),
                CODEX_BIN=str(fake),
                CODEX_HOME=str(root / "codex"),
                CODEX_ALLOW_API_KEY="0",
                PYTHONUTF8="1",
            )
            with subprocess.Popen(
                [sys.executable, "-B", str(PKG / "server.py")],
                cwd=root,
                env=env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
                encoding="utf-8",
            ) as proc:

                def call(name, **args):
                    msg = dict(
                        jsonrpc="2.0",
                        id=1,
                        method="tools/call",
                        params=dict(name="hgd_" + name, arguments=args),
                    )
                    proc.stdin.write(json.dumps(msg) + "\n")
                    proc.stdin.flush()
                    data = json.loads(proc.stdout.readline())["result"]
                    self.assertFalse(data.get("isError"), data)
                    return data["structuredContent"]

                try:
                    job = call("prepare_handoff", mode="plan", model="gpt-6.3-astra", effort="persistent")["id"]
                    event = {
                        "conversationId": str(uuid.uuid4()),
                        "toolCall": {
                            "name": "call_mcp_tool",
                            "args": {
                                "ServerName": "hagemdex_dispatch",
                                "ToolName": "hgd_execute_handoff",
                                "Arguments": json.dumps({"id": job}),
                            },
                        },
                    }
                    hook = subprocess.run(
                        [sys.executable, "-B", str(PKG / "bind_chat.py")],
                        input=json.dumps(event),
                        text=True,
                        capture_output=True,
                        env=env,
                        cwd=root,
                        timeout=10,
                        check=True,
                    )
                    self.assertEqual(json.loads(hook.stdout)["decision"], "allow")
                    for attempt in [1, 2]:
                        report = call(
                            "execute_handoff",
                            id=job,
                            cwd=str(root),
                            task="fixture",
                            title="demo",
                            attempt=attempt,
                        )
                        policy = json.loads(report["text"])
                        self.assertEqual(policy["type"], "readOnly" if attempt == 1 else "workspaceWrite")
                        if attempt == 2:
                            self.assertTrue(policy["networkAccess"])
                        call("review_handoff", id=job, attempt=attempt, verdict="passed", summary="ok")
                    self.assertEqual(call("workbench_status", id=job)["current"]["state"], "passed")
                    self.assertFalse((root / "state" / "codex-events.jsonl").exists())
                finally:
                    proc.stdin.close()
                    proc.wait(timeout=12)
