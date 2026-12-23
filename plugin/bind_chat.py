"""Bind a workbench ticket to its owning Antigravity chat before the MCP call."""

import json
import sys
import uuid


def unpack(value):
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            pass
    return value


def ticket_from_call(call):
    name, args = call.get("name", ""), call.get("args", {})
    if not isinstance(args, dict):
        return None
    if name in ("call_mcp_tool", "mcp_tool"):
        if (
            unpack(args.get("ServerName")) != "hagemdex_dispatch"
            or unpack(args.get("ToolName")) != "hgd_execute_handoff"
        ):
            return None
        args = unpack(args.get("Arguments"))
    elif name.replace("-", "_") not in (
        "mcp_hagemdex_dispatch_hgd_execute_handoff",
        "mcp__hagemdex_dispatch__hgd_execute_handoff",
    ):
        return None
    job = args.get("id") if isinstance(args, dict) else None
    try:
        return str(uuid.UUID(job)) if isinstance(job, str) else None
    except ValueError:
        return None


def bind(job, event):
    from server import db, get_task

    conversation = str(uuid.UUID(event["conversationId"]))
    with db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = get_task(conn, job)
        if row["conversation"] == conversation:
            return
        if row["conversation"]:
            raise ValueError("这张任务单属于另一条 Gemini 对话。")
        conn.execute("UPDATE tasks SET conversation=? WHERE id=?", (conversation, job))


def main():
    event = json.load(sys.stdin)
    job = ticket_from_call(event.get("toolCall", {}))
    result = {"decision": "allow"}
    if job:
        try:
            bind(job, event)
        except Exception as err:
            result = {"decision": "deny", "reason": "工作台无法绑定当前对话：" + str(err)}
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
