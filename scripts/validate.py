"""Check the distribution without credentials. Also run the host validator if available."""

from pathlib import Path
import sys, json, subprocess, shutil, os, tempfile

pkg = Path(__file__).resolve().parents[1] / "plugin"
manifest = json.loads((pkg / "plugin.json").read_text())
assert manifest["name"] == "hagemdex" and (pkg / manifest["logo"]).is_file()
assert "hagemdex-chat" in json.loads((pkg / "hooks.json").read_text())
assert "dispatch" in json.loads((pkg / "mcp_config.json").read_text())["mcpServers"]
with tempfile.TemporaryDirectory() as tmp:
    payload = json.dumps(dict(jsonrpc="2.0", id=1, method="tools/list")) + "\n"
    result = subprocess.run(
        [sys.executable, "-B", str(pkg / "server.py")],
        input=payload,
        capture_output=True,
        env=dict(os.environ, HAGEMDEX_DATA=tmp),
        timeout=15,
        check=True,
        encoding="utf-8",
    )
    tools = json.loads(result.stdout)["result"]["tools"]
    assert all(t["name"].startswith("hgd_") for t in tools)
    assert tools[0]["_meta"]["ui"]["resourceUri"] == "ui://hagemdex/board.html"
    assert all(t["_meta"]["ui"]["visibility"] == ["app"] for t in tools[1:-2])
    assert "access" not in tools[-2]["inputSchema"]["properties"]
if shutil.which("agy"):
    subprocess.run(["agy", "plugin", "validate", str(pkg), "--strict"], check=True)
print("Manifest, isolated MCP and tool visibility passed")
