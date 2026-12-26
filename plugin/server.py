"""MCP Apps entrypoints and the local Gemini-to-Codex handoff."""

import contextlib
import errno
import json
import os
from pathlib import Path
import sqlite3
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "vendor"))
from codex_mcp.client import CodexAppServerClient


def state_path():
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local") / "HaGemDex"
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/HaGemDex"
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "hagemdex"


DATA = Path(os.environ.get("HAGEMDEX_DATA") or state_path())
URI = "ui://hagemdex/board.html"
PANE_URIS = (URI,)
MIME = "text/html;profile=mcp-app"
VERSION = "1.0.0"
DISPLAY_FIELDS = "id, thread, model, effort, access, mode, stage, state, title, cwd, note, attempt, updated"
EXECUTION_ACCESS = {
    "project": "workspace-write",
    "network": "workspace-network",
    "full": "danger-full-access",
}
ROUTES = ["continue", "handover", "fresh", "resume"]
FIRST_STAGE = {"discuss": "discuss", "plan": "plan", "execute": "execute"}
STAGE_PROMPTS = {
    "discuss": "本轮是只读推演。结合项目核实 Gemini 的想法，比较可行性、成本与风险，简短给出建议；仅讨论，不改文件。",
    "plan": "本轮只读。根据项目实际情况，给出实施步骤、验收与测试方法，单列需要用户取舍的事项。不要实施。",
    "execute": "在当前项目落实任务，自行测试和调试。最后简短说明实际改动、测试结果与遗留问题。",
}
TEXT = {"type": "string", "minLength": 1}
VERDICTS = ["passed", "needs_changes", "blocked"]


def tool(name, description, properties=None, *, required=None, meta=None):
    fields = properties or {}
    item = {
        "name": name,
        "description": description,
        "inputSchema": {
            "type": "object",
            "properties": fields,
            "required": list(fields) if required is None else required,
            "additionalProperties": False,
        },
    }
    if meta:
        item["_meta"] = meta
    return item


APP_ONLY = {"ui": {"visibility": ["app"]}}
PANELS = {
    "ui": {"resourceUri": URI},
    "com.google.antigravity/ui": {
        "entrypoints": [{"type": "aux_pane", "title": "HaGemDex"}, {"type": "global", "title": "HaGemDex"}]
    },
}
TOOLS = [
    tool(
        "hgd_open_workbench", "打开 HaGemDex，查看状态；用户在当前对话的侧栏按钮决定何时派工。", meta=PANELS
    ),
    tool("hgd_workbench_models", "读取本机 Codex 的可选模型与默认模型。", meta=APP_ONLY),
    tool("hgd_worker_options", "查看可接续的本机执行者。", meta=APP_ONLY),
    tool("hgd_worker_preview", "从指定执行者的本机任务记录中整理交接摘要。", {"id": TEXT}, meta=APP_ONLY),
    tool(
        "hgd_prepare_handoff",
        "为当前面板提交保存模式和本轮要求；重试使用相同编号。",
        {
            "id": TEXT,
            "route": {"type": "string", "enum": ROUTES},
            "source": TEXT,
            "access": {"type": "string", "enum": list(EXECUTION_ACCESS)},
            "model": TEXT,
            "effort": TEXT,
            "mode": {"type": "string", "enum": list(FIRST_STAGE)},
            "instruction": {"type": "string"},
        },
        required=[],
        meta=APP_ONLY,
    ),
    tool(
        "hgd_workbench_status", "读取本机最近任务和当前任务状态。", {"id": TEXT}, required=[], meta=APP_ONLY
    ),
    tool(
        "hgd_workbench_report",
        "查看所选任务最近一次 Codex 最终报告与改动文件。",
        {"id": TEXT},
        meta=APP_ONLY,
    ),
    tool("hgd_cancel_pending", "取消尚未开始执行的派工单。", {"id": TEXT}, meta=APP_ONLY),
    tool(
        "hgd_execute_handoff",
        "使用面板单号、项目绝对目录、简短标题及结合当前对话整理的任务调用 Codex。首次 attempt=1，后续遵循 next。沿用当前 Gemini 对话绑定的 Codex 执行者。模式与本轮读写权限取自任务单。",
        {
            "id": TEXT,
            "cwd": TEXT,
            "title": TEXT,
            "task": TEXT,
            "attempt": {"type": "integer", "minimum": 1},
        },
    ),
    tool(
        "hgd_review_handoff",
        "审核刚返回的这一轮。讨论时综合双方建议，拟计划时对照需求和验收条件，执行时核对实际改动（含新增文件）和关键测试。summary 记录理由。passed 接受，needs_changes 指出缺口，blocked 写明阻塞或必须由用户决定的取舍。继续遵循 next。",
        {
            "id": TEXT,
            "attempt": {"type": "integer", "minimum": 1},
            "verdict": {"type": "string", "enum": VERDICTS},
            "summary": TEXT,
        },
    ),
]


@contextlib.contextmanager
def db():
    with contextlib.closing(sqlite3.connect(DATA / "hagemdex.sqlite3", timeout=10)) as conn:
        conn.row_factory = sqlite3.Row
        with conn:
            yield conn


def setup():
    DATA.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.environ["CODEX_TELEMETRY_FILE"] = str(DATA / "codex-events.jsonl")
    with db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("""CREATE TABLE IF NOT EXISTS tasks (
            id TEXT PRIMARY KEY, state TEXT NOT NULL, title TEXT DEFAULT '', cwd TEXT DEFAULT '',
            note TEXT DEFAULT '', attempt INTEGER DEFAULT 0, updated REAL NOT NULL,
            report TEXT DEFAULT '', thread TEXT DEFAULT '')""")
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(tasks)")}
        for name, default in (
            ("mode", "execute"),
            ("stage", "execute"),
            ("instruction", ""),
            ("conversation", ""),
            ("model", ""),
            ("effort", ""),
            ("access", "project"),
            ("route", "continue"),
            ("source", ""),
            ("handover", ""),
        ):
            if name not in columns:
                conn.execute(f"ALTER TABLE tasks ADD COLUMN {name} TEXT NOT NULL DEFAULT '{default}'")
        conn.execute("""CREATE TABLE IF NOT EXISTS workers (
            conversation TEXT PRIMARY KEY, thread TEXT NOT NULL UNIQUE)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS rounds (
            job TEXT NOT NULL, attempt INTEGER NOT NULL, stage TEXT NOT NULL, brief TEXT NOT NULL,
            report TEXT NOT NULL, verdict TEXT DEFAULT '', summary TEXT DEFAULT '',
            PRIMARY KEY (job, attempt))""")
        # Preserve the latest report and review available in the original database.
        conn.execute("""INSERT OR IGNORE INTO rounds(job, attempt, stage, brief, report, verdict, summary)
                        SELECT id, attempt, stage, '', report,
                               CASE WHEN state IN ('passed','needs_changes','blocked') THEN state ELSE '' END, note
                        FROM tasks WHERE attempt>0 AND report!=''""")


def checked_id(args):
    value = args.get("id")
    if not isinstance(value, str) or str(uuid.UUID(value)) != value:
        raise ValueError("派工编号无效")
    return value


def get_task(conn, job):
    row = conn.execute("SELECT * FROM tasks WHERE id=?", (job,)).fetchone()
    if row is None:
        raise ValueError(
            "找不到任务单，请在当前聊天侧栏重新派工。 / Ticket not found. Submit from this chat."
        )
    return row


@contextlib.contextmanager
def job_lock(job):
    # One byte range per lock file on Windows. Closing releases the OS lock on both platforms.
    with (DATA / (job + ".lock")).open("a+b") as guard:
        try:
            if os.name == "nt":
                import msvcrt

                guard.seek(0)
                msvcrt.locking(guard.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise
            yield False
        else:
            yield True


def status(job=None):
    with db() as conn:
        # A disconnected UI can re-open; distinguish an interrupted worker from one in another process.
        active = conn.execute("SELECT id FROM tasks WHERE state='running'").fetchall()
        for record in active:
            with job_lock(record["id"]) as free:
                if free:
                    conn.execute(
                        """UPDATE tasks SET state='blocked',note=?,updated=?
                        WHERE id=? AND state='running'""",
                        (
                            "执行连接中断，请检查改动。 / Interrupted. Check changes before retrying.",
                            time.time(),
                            record["id"],
                        ),
                    )
        rows = conn.execute(f"SELECT {DISPLAY_FIELDS} FROM tasks ORDER BY updated DESC LIMIT 12").fetchall()
        current = dict(get_task(conn, job)) if job else None
        if current:
            current = {k: current[k] for k in DISPLAY_FIELDS.split(", ")}
        return {"current": current, "recent": [dict(row) for row in rows]}


def handover_summary(conn, conversation, thread, cwd):
    rows = conn.execute(
        """SELECT t.title,t.state,t.note,r.stage,r.report,r.summary,r.verdict
        FROM tasks t JOIN rounds r ON t.id=r.job
        WHERE t.conversation=? AND t.thread=? AND t.cwd=?
        ORDER BY t.updated DESC,r.attempt DESC LIMIT 6""",
        (conversation, thread, cwd),
    ).fetchall()
    if not rows:
        return ""
    lines = ["项目目录：" + cwd, "最近六轮以内的交接记录（从旧到新，仅作背景，按当前任务核对代码）："]
    for item in reversed(rows):
        report = json.loads(item["report"])
        outcome = {"passed": "通过", "blocked": "阻塞", "needs_changes": "需修正"}.get(
            item["verdict"], "待审核"
        )
        stage = {"plan": "方案", "execute": "实施", "discuss": "推演"}[item["stage"]]
        lines.append(f"【{stage} · {outcome}】{item['title']}")
        lines.append((report.get("text") or "")[:500])
        if item["summary"]:
            lines.append("Gemini 结论与待办：" + item["summary"][:300])
        files = [f["path"] for f in (report.get("changed_files") or []) if f.get("path")]
        if files:
            lines.append("涉及文件：" + "、".join(files[:10])[:300])
    return "\n".join(lines)


def hgd_worker_options(conn):
    rows = conn.execute("""SELECT t.id,t.thread,t.title,t.cwd,w.thread=t.thread AS current
        FROM tasks t JOIN workers w ON t.conversation=w.conversation
        WHERE t.thread!='' AND t.report!='' ORDER BY t.updated DESC""")
    choices = {}
    for row in rows:
        choices.setdefault((row["thread"], row["cwd"]), dict(row))
    return {"workers": list(choices.values())}


def prepare(args):
    job = checked_id(args) if "id" in args else str(uuid.uuid4())
    mode = args.get("mode", "execute")  # compatibility with the original button
    instruction = args.get("instruction", "")
    route, source = args.get("route", "continue"), args.get("source", "")
    if (
        route not in ROUTES
        or (route == "resume" and not source)
        or (source and route not in ("handover", "resume"))
    ):
        raise ValueError("请选择有效的执行者。")
    if source:
        checked_id({"id": source})
    access = args.get("access", "project" if mode == "discuss" else "network")
    if access not in EXECUTION_ACCESS or (mode == "discuss" and access != "project"):
        raise ValueError("无效的执行权限，推演仅支持只读。")
    effort = args.get("effort", "")
    model = args.get("model", "")
    if not isinstance(effort, str) or (
        effort and (not model or not effort.isidentifier() or len(effort) > 48)
    ):
        raise ValueError("无效的思考程度，请刷新模型列表。")
    if not isinstance(model, str) or model.strip() != model or len(model) > 200:
        raise ValueError("模型编号无效，请刷新列表。")
    if mode not in FIRST_STAGE or not isinstance(instruction, str):
        raise ValueError("协作模式或本轮要求无效。")
    with db() as conn:
        conn.execute(
            """INSERT OR IGNORE INTO tasks(id,mode,stage,instruction,model,effort,access,route,source,state,updated)
                        VALUES(?,?,?,?,?,?,?,?,?, 'requested',?)""",
            (job, mode, FIRST_STAGE[mode], instruction, model, effort, access, route, source, time.time()),
        )
        row = get_task(conn, job)
        if row["effort"] != effort:
            raise ValueError("重发时不能更换思考程度。")
        if row["route"] != route or row["source"] != source:
            raise ValueError("重发时不能更换执行者。")
        if (
            row["access"] != access
            or row["model"] != model
            or row["mode"] != mode
            or row["instruction"] != instruction
        ):
            raise ValueError("此编号已用于另一份任务。")
    return {"id": job}


def after_review(stage, verdict, attempt):
    if verdict == "blocked":
        if stage == "plan":
            return "先问用户需要决定的取舍，收到答案后以同一编号、下一轮次重新拟计划。"
        return "用用户当前的语言说明具体阻塞与需要决定的事项。"
    if verdict == "needs_changes":
        return f"根据刚登记的具体差距立即调用 hgd_execute_handoff，attempt={attempt+1}，再审核。"
    if stage == "plan":
        return f"计划已审过。现在自动调用 hgd_execute_handoff，attempt={attempt+1}，沿用项目目录开始实施，然后核对代码和测试。"
    return "用用户当前的语言自然地汇总本轮结论。"


def execute(client, args):
    job = checked_id(args)
    attempt = args["attempt"]
    folder = Path(args["cwd"])
    if not folder.is_absolute() or not folder.is_dir():
        raise ValueError("任务需要当前项目的绝对目录。")
    cwd = str(folder.resolve())
    title, task = args["title"].strip(), args["task"].strip()
    if not title or not task or type(attempt) is not int or attempt < 1:
        raise ValueError("任务名称、任务单或执行轮次无效。")
    with db() as conn:
        conversation = get_task(conn, job)["conversation"]
    if not conversation:
        raise ValueError(
            "缺少对话编号，请检查钩子后重试。 / Check the HaGemDex hook and retry this ticket."
        )
    with job_lock("chat-" + conversation) as available:
        if not available:
            raise ValueError("此对话的 Codex 正处理上一轮，请在它完成后重试原任务单。")
        return run_handoff(client, job, conversation, attempt, cwd, title, task)


def run_handoff(client, job, conversation, attempt, cwd, title, task):
    with job_lock(job) as acquired:
        if not acquired:
            raise ValueError("此任务正在执行，请等待原调用。")
        with db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = get_task(conn, job)
            if row["cwd"] and row["cwd"] != cwd:
                raise ValueError("同一派工单不能切换项目。")
            cached = conn.execute(
                "SELECT report FROM rounds WHERE job=? AND attempt=?", (job, attempt)
            ).fetchone()
            if cached:
                return json.loads(cached["report"])
            if (
                row["state"] not in ("requested", "needs_changes", "approved", "waiting_input")
                or attempt != row["attempt"] + 1
            ):
                raise ValueError("当前阶段或轮次不允许派工，请先审核上一轮。")
            start_implementation = row["state"] == "approved"
            stage = "execute" if start_implementation else row["stage"]
            worker = conn.execute(
                "SELECT thread FROM workers WHERE conversation=?", (conversation,)
            ).fetchone()
            current = worker["thread"] if worker else None
            # A ticket stays pinned even if another task later changes the active worker.
            thread = row["thread"] or current
            route = row["route"]
            summary = row["handover"]
            if attempt == 1 and route != "continue":
                source = get_task(conn, row["source"]) if row["source"] else None
                if source and (
                    source["conversation"] != conversation or source["cwd"] != cwd or not source["thread"]
                ):
                    reason = "请回到原对话和项目。 / Resume this worker in its original chat and project."
                    conn.execute(
                        "UPDATE tasks SET state='blocked',note=?,updated=? WHERE id=?",
                        (reason, time.time(), job),
                    )
                    return {"stage": stage, "text": reason, "next": "请告知用户重新选择，本单已停止。"}
                thread = source["thread"] if route == "resume" else None
                if route == "handover":
                    summary = handover_summary(
                        conn, conversation, source["thread"] if source else current, cwd
                    )
                    conn.execute("UPDATE tasks SET handover=? WHERE id=?", (summary, job))
            parts = [STAGE_PROMPTS[stage], "Gemini 整理的当轮任务单\n" + task]
            if summary and attempt == 1:
                parts.append(summary)
            if stage == "execute" and row["access"] != "project":
                parts.append(
                    "本次执行可联网下载任务所需资源。"
                    + (
                        "已允许本机完全访问，可使用 GPU。仅进行任务范围内的操作。"
                        if row["access"] == "full"
                        else "写入范围仍限定为工作区。"
                    )
                )
            if row["instruction"]:
                parts.append("用户在侧栏写下的原话\n" + row["instruction"])
            if start_implementation:
                plan = conn.execute(
                    """SELECT brief,report,summary FROM rounds WHERE job=? AND attempt=?
                                       AND stage='plan' AND verdict='passed'""",
                    (job, row["attempt"]),
                ).fetchone()
                if not plan:
                    raise ValueError("缺少已审核的计划。")
                original = conn.execute(
                    "SELECT brief FROM rounds WHERE job=? AND attempt=1", (job,)
                ).fetchone()
                parts += [
                    "初始任务与约束\n" + original["brief"],
                    "本版计划的要求\n" + plan["brief"],
                    "已审核的计划\n" + json.loads(plan["report"])["text"],
                    "Gemini 审核意见\n" + plan["summary"],
                ]
            conn.execute(
                """UPDATE tasks SET stage=?,state='running',title=?,cwd=?,attempt=?,note='',
                            report='',thread=?,updated=? WHERE id=?""",
                (stage, title[:140], cwd, attempt, thread or "", time.time(), job),
            )

        def remember_thread(tid, *_):
            nonlocal thread
            if not tid or (thread and tid != thread):
                raise ValueError("Codex 返回的会话编号与原执行者不一致。")
            if thread == tid:
                return
            # Persist before turn/start, so cancellation or a lost final report keeps the worker.
            with db() as conn:
                if not current:
                    conn.execute(
                        "INSERT INTO workers(conversation,thread) VALUES(?,?)", (conversation, tid)
                    )
                conn.execute("UPDATE tasks SET thread=? WHERE id=?", (tid, job))
            thread = tid

        try:
            result = client.run_task(
                prompt="\n\n".join(parts),
                cwd=cwd,
                sandbox=EXECUTION_ACCESS[row["access"]] if stage == "execute" else "read-only",
                model=row["model"] or None,
                reasoning_effort=row["effort"] or None,
                thread_id=thread,
                timeout_sec=2100,
                progress_cb=remember_thread,
            )
            remember_thread(result.get("thread_id"))
            report = {
                key: result.get(key) for key in ("text", "changed_files", "diff_stat", "thread_id", "model")
            }
            if not (report["text"] or "").strip():
                raise ValueError("Codex 未返回本轮报告，请核对任务记录。")
            instructions = {
                "discuss": "结合自己的思路与本轮建议，向用户说明具体取舍。",
                "plan": "对照原需求核验实施步骤、边界和验收条件，判断是否可以开工。",
                "execute": "在登记验收前，先用你自己的读文件或终端工具检查本次实际改动（包括新增文件），"
                "再独立复跑与要求相关的测试。若没有适用的自动测试，亲自验证关键行为。"
                "在审核意见中写明看到的文件及测试结果；证据不足时记录缺口或阻塞。",
            }
            report.update(
                stage=stage, next=f"{instructions[stage]} 然后调用 hgd_review_handoff，attempt={attempt}。"
            )
            encoded = json.dumps(report, ensure_ascii=False)
            with db() as conn:
                if attempt == 1 and route != "continue":
                    conn.execute(
                        """INSERT INTO workers(conversation,thread) VALUES(?,?)
                                    ON CONFLICT(conversation) DO UPDATE SET thread=excluded.thread""",
                        (conversation, thread),
                    )
                conn.execute(
                    """INSERT INTO rounds(job,attempt,stage,brief,report) VALUES(?,?,?,?,?)""",
                    (job, attempt, stage, task, encoded),
                )
                conn.execute(
                    """UPDATE tasks SET state='review',thread=?,report=?,updated=? WHERE id=?""",
                    (report["thread_id"] or "", encoded, time.time(), job),
                )
            return report
        except Exception as err:
            with db() as conn:
                conn.execute(
                    "UPDATE tasks SET state='blocked',note=?,updated=? WHERE id=?",
                    (str(err)[:300], time.time(), job),
                )
            raise


def review(job, args):
    verdict, summary, attempt = args["verdict"], args["summary"].strip(), args["attempt"]
    if verdict not in VERDICTS or not summary or type(attempt) is not int:
        raise ValueError("审核结论或轮次无效。")
    with db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = get_task(conn, job)
        record = conn.execute("SELECT * FROM rounds WHERE job=? AND attempt=?", (job, attempt)).fetchone()
        if not record or row["attempt"] != attempt:
            raise ValueError("请审核当前轮次的报告。")
        stage = record["stage"]
        if record["verdict"]:
            if (verdict, summary) != (record["verdict"], record["summary"]):
                raise ValueError("这一轮已经审核。")
            return {"state": row["state"], "next": after_review(stage, verdict, attempt)}
        if row["state"] != "review":
            raise ValueError("只有已交回报告的轮次可以审核。")
        state = verdict
        if stage == "plan":
            state = {"passed": "approved", "blocked": "waiting_input"}.get(verdict, verdict)
        conn.execute(
            "UPDATE rounds SET verdict=?,summary=? WHERE job=? AND attempt=?",
            (verdict, summary, job, attempt),
        )
        conn.execute(
            "UPDATE tasks SET state=?,note=?,updated=? WHERE id=?", (state, summary, time.time(), job)
        )
    return {"state": state, "next": after_review(stage, verdict, attempt)}


def action(client, name, args):
    if name == "hgd_open_workbench":
        return {"message": "在当前对话的侧栏选协作模式、补充本轮要求并发送。"}
    if name == "hgd_worker_options":
        with db() as conn:
            return hgd_worker_options(conn)
    if name == "hgd_worker_preview":
        with db() as conn:
            source = get_task(conn, checked_id(args))
            return {
                "summary": handover_summary(conn, source["conversation"], source["thread"], source["cwd"])
            }
    if name == "hgd_workbench_models":
        listing = client.list_models()
        models = listing["models"]
        default = listing["configured_default_model"] or next(
            (entry["id"] for entry in models if entry["is_cli_default"]), None
        )
        options = []
        for entry in models:
            levels = entry.get("supported_reasoning_efforts") or []
            preferred = (
                listing.get("configured_default_reasoning_effort") if entry["id"] == default else None
            )
            if preferred not in levels:
                preferred = entry.get("default_reasoning_effort")
            options.append(
                {
                    "id": entry["id"],
                    "label": entry["display_name"],
                    "efforts": levels,
                    "defaultEffort": preferred if preferred in levels else None,
                }
            )
        return {"default": default, "models": options}
    if name == "hgd_prepare_handoff":
        return prepare(args)
    if name == "hgd_workbench_status":
        return status(checked_id(args) if "id" in args else None)
    if name == "hgd_execute_handoff":
        return execute(client, args)
    job = checked_id(args)
    if name == "hgd_review_handoff":
        return review(job, args)
    with db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = get_task(conn, job)
        if name == "hgd_workbench_report":
            rounds = conn.execute(
                "SELECT stage,attempt,report,summary,verdict FROM rounds WHERE job=? ORDER BY attempt",
                (job,),
            )
            history = [
                {
                    **json.loads(r["report"]),
                    "stage": r["stage"],
                    "attempt": r["attempt"],
                    "summary": r["summary"],
                    "verdict": r["verdict"],
                }
                for r in rounds
            ]
            return {
                **(history[-1] if history else {}),
                "rounds": history,
                "instruction": row["instruction"],
                "handover": row["handover"],
            }
        if name == "hgd_cancel_pending" and row["state"] == "requested":
            conn.execute(
                "UPDATE tasks SET state='cancelled',note='已撤回',updated=? WHERE id=?", (time.time(), job)
            )
            return {"state": "cancelled"}
        raise ValueError("当前任务无法撤回或操作无效。")


def respond(client, req):
    method, params = req["method"], req.get("params") or {}
    if method == "initialize":
        requested = params.get("protocolVersion")
        versions = {"2025-03-26", "2025-06-18", "2025-11-25", "2026-07-28"}
        return {
            "protocolVersion": requested if requested in versions else "2025-11-25",
            "capabilities": {"tools": {}, "resources": {}},
            "serverInfo": {"name": "hagemdex", "version": VERSION},
        }
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "resources/list":
        return {
            "resources": [{"uri": address, "name": "HaGemDex", "mimeType": MIME} for address in PANE_URIS]
        }
    if method == "resources/templates/list":
        return {"resourceTemplates": []}
    if method == "resources/read" and params.get("uri") in PANE_URIS:
        return {
            "contents": [
                {
                    "uri": params["uri"],
                    "mimeType": MIME,
                    "text": (ROOT / "board.html").read_text(encoding="utf-8"),
                }
            ]
        }
    if method == "tools/call":
        try:
            result = action(client, params["name"], params.get("arguments") or {})
            return {
                "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
                "structuredContent": result,
            }
        except Exception as err:
            return {"isError": True, "content": [{"type": "text", "text": str(err)[:1800]}]}
    raise LookupError("Unsupported MCP method or resource")


def main():
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    setup()
    client = CodexAppServerClient()
    output = threading.Lock()

    def dispatch(req):
        reply = {"jsonrpc": "2.0", "id": req["id"]}
        try:
            reply["result"] = respond(client, req)
        except LookupError as err:
            reply["error"] = {"code": -32601, "message": str(err)}
        except Exception as err:
            reply["error"] = {"code": -32603, "message": str(err)}
        with output:
            sys.stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            sys.stdout.flush()

    with ThreadPoolExecutor(max_workers=12) as pool:
        for line in sys.stdin:
            try:
                req = json.loads(line)
            except ValueError:
                continue
            if isinstance(req, dict) and "id" in req:
                pool.submit(dispatch, req)


if __name__ == "__main__":
    main()
