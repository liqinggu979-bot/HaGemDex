"""Regression checks for the original workbench database and the plan-to-write boundary."""

import importlib.util
import json
from pathlib import Path
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock
import uuid

plugin = Path(__file__).resolve().parents[1] / "plugin"
spec = importlib.util.spec_from_file_location("workbench", plugin / "server.py")
board = importlib.util.module_from_spec(spec)
spec.loader.exec_module(board)
sys.modules["server"] = board
sys.path.insert(0, str(plugin))
import bind_chat


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        board.DATA = Path(self.tmp.name)
        self.client = Mock()
        self.client.run_task.side_effect = lambda **kw: {
            "text": "报告 " + str(self.client.run_task.call_count),
            "thread_id": kw["thread_id"] or str(uuid.uuid4()),
        }
        self.job = str(uuid.uuid4())
        self.conversation = str(uuid.uuid4())

    def prepare(self, mode):
        board.setup()
        args = dict(id=self.job, mode=mode, instruction="保留现有接口")
        self.assertEqual(board.prepare(args), board.prepare(args))
        with self.assertRaises(ValueError):
            board.prepare(dict(args, instruction="换了要求"))

        bind_chat.bind(self.job, {"conversationId": self.conversation})

    def new_job(self, mode, conversation=None):
        self.job = str(uuid.uuid4())
        if conversation:
            self.conversation = conversation
        self.prepare(mode)

    def run_round(self, attempt, brief):
        return board.execute(
            self.client, dict(id=self.job, attempt=attempt, title="测试", cwd=self.tmp.name, task=brief)
        )

    def review(self, attempt, verdict):
        return board.review(self.job, dict(attempt=attempt, verdict=verdict, summary="已核对"))

    def test_discussion_is_read_only_even_on_rework(self):
        self.prepare("discuss")
        self.run_round(1, "请改文件")
        self.review(1, "needs_changes")
        self.run_round(2, "再读一次")
        self.review(2, "passed")
        self.assertEqual(
            [c.kwargs["sandbox"] for c in self.client.run_task.call_args_list], ["read-only"] * 2
        )
        with self.assertRaises(ValueError):
            self.run_round(3, "开始执行")

    def test_only_approved_plan_can_write_on_the_same_thread(self):
        self.prepare("plan")
        first = self.run_round(1, "初始约束")
        with self.assertRaises(ValueError):
            self.run_round(2, "跳过审核")
        self.assertEqual(self.review(1, "blocked")["state"], "waiting_input")
        second = self.run_round(2, "用户澄清")
        self.assertEqual(self.client.run_task.call_args.kwargs["thread_id"], first["thread_id"])
        self.assertEqual(self.review(2, "passed")["state"], "approved")
        third = self.run_round(3, "实施")
        args = self.client.run_task.call_args.kwargs
        self.assertEqual(args["sandbox"], "workspace-network")
        self.assertEqual(args["thread_id"], first["thread_id"])
        for retained in ("初始约束", "用户澄清", "保留现有接口", second["text"], "已核对"):
            self.assertIn(retained, args["prompt"])
        self.assertEqual(self.run_round(3, "重复提交"), third)
        self.assertEqual(self.client.run_task.call_count, 3)
        self.review(3, "needs_changes")
        self.run_round(4, "补边界")
        self.assertEqual(self.client.run_task.call_args.kwargs["thread_id"], third["thread_id"])
        self.review(4, "passed")
        history = board.action(None, "hgd_workbench_report", {"id": self.job})["rounds"]
        self.assertEqual([r["stage"] for r in history], ["plan", "plan", "execute", "execute"])

    def test_new_tickets_reuse_worker_across_restart_and_modes(self):
        self.prepare("discuss")
        first = self.run_round(1, "记住约定")
        self.review(1, "passed")
        board.setup()
        self.new_job("execute")
        self.assertEqual(self.run_round(1, "落实约定")["thread_id"], first["thread_id"])
        self.new_job("discuss")
        self.assertEqual(self.run_round(1, "复核")["thread_id"], first["thread_id"])
        self.assertEqual(self.client.run_task.call_args.kwargs["sandbox"], "read-only")
        self.new_job("discuss", str(uuid.uuid4()))
        self.assertNotEqual(self.run_round(1, "另一条聊天")["thread_id"], first["thread_id"])

    def test_hook_ignores_unrelated_servers(self):
        args = {
            "ServerName": "other_dispatch",
            "ToolName": "hgd_execute_handoff",
            "Arguments": {"id": self.job},
        }
        call = {"name": "call_mcp_tool", "args": args}
        self.assertIsNone(bind_chat.ticket_from_call(call))
        args["ServerName"] = "hagemdex_dispatch"
        self.assertEqual(bind_chat.ticket_from_call(call), self.job)

    def test_first_turn_interruption_preserves_worker(self):
        self.prepare("discuss")

        def fail_after_start(**kw):
            kw["progress_cb"]("original-worker", None, None, None, "inProgress", "thread ready")
            raise RuntimeError("interrupted")

        self.client.run_task.side_effect = fail_after_start
        with self.assertRaises(RuntimeError):
            self.run_round(1, "第一单")
        self.new_job("discuss")
        self.client.run_task.side_effect = lambda **kw: {"thread_id": kw["thread_id"], "text": "接着说"}
        self.assertEqual(self.run_round(1, "重开面板")["thread_id"], "original-worker")

    def test_concurrent_tickets_cannot_start_two_workers(self):
        self.prepare("discuss")
        first = self.job
        self.new_job("execute")
        second = self.job
        entered, release = threading.Event(), threading.Event()

        def worker(**kw):
            entered.set()
            assert release.wait(3)
            return {"thread_id": "one-worker", "text": "完成"}

        self.client.run_task.side_effect = worker

        def run(job):
            return board.execute(
                self.client, dict(id=job, attempt=1, cwd=self.tmp.name, title="并发", task="测试")
            )

        with ThreadPoolExecutor() as pool:
            pending = pool.submit(run, first)
            self.assertTrue(entered.wait(3))
            try:
                with self.assertRaisesRegex(ValueError, "上一轮"):
                    run(second)
            finally:
                release.set()
            pending.result()
        self.assertEqual(run(second)["thread_id"], "one-worker")
        self.assertEqual(self.client.run_task.call_args.kwargs["thread_id"], "one-worker")

    def test_model_is_pinned_per_ticket_and_switches_on_same_thread(self):
        board.setup()

        def select(mode, model):
            board.prepare(dict(id=self.job, mode=mode, model=model))
            bind_chat.bind(self.job, {"conversationId": self.conversation})

        select("plan", "model-a")
        first = self.run_round(1, "计划")
        self.review(1, "passed")
        self.run_round(2, "实施")
        self.review(2, "needs_changes")
        self.run_round(3, "补测")
        self.review(3, "passed")
        with self.assertRaises(ValueError):
            select("plan", "model-b")
        self.job = str(uuid.uuid4())
        select("discuss", "model-b")
        result = self.run_round(1, "复核")
        self.assertEqual(first["thread_id"], result["thread_id"])
        self.assertEqual(
            [c.kwargs["model"] for c in self.client.run_task.call_args_list],
            ["model-a", "model-a", "model-a", "model-b"],
        )
        self.assertEqual(board.status(self.job)["current"]["model"], "model-b")

    def test_access_is_fixed_at_submission_and_resets_on_next_ticket(self):
        board.setup()
        with self.assertRaises(ValueError):
            board.prepare(dict(id=self.job, mode="discuss", access="full"))
        board.prepare(dict(id=self.job, mode="plan", access="full"))
        bind_chat.bind(self.job, {"conversationId": self.conversation})
        self.run_round(1, "只读计划")
        self.review(1, "passed")
        self.run_round(2, "使用显卡")
        self.review(2, "needs_changes")
        self.run_round(3, "补测")
        self.review(3, "passed")
        self.new_job("execute")
        self.run_round(1, "一般任务")
        with self.assertRaises(ValueError):
            board.prepare(dict(id=self.job, mode="execute", instruction="保留现有接口", access="full"))
        self.assertEqual(
            [call.kwargs["sandbox"] for call in self.client.run_task.call_args_list],
            ["read-only", "danger-full-access", "danger-full-access", "workspace-network"],
        )

    def routed(self, route, source=""):
        self.job = str(uuid.uuid4())
        board.prepare(dict(id=self.job, mode="discuss", route=route, source=source))
        bind_chat.bind(self.job, {"conversationId": self.conversation})
        return self.run_round(1, "新任务")

    def test_handover_restore_and_old_plan_pinning(self):
        self.prepare("plan")
        old_job = self.job
        old = self.run_round(1, "原计划")
        self.review(1, "blocked")
        preview = board.action(None, "hgd_worker_preview", {"id": old_job})["summary"]
        new = self.routed("handover")
        self.assertIn(preview, self.client.run_task.call_args.kwargs["prompt"])
        self.assertNotEqual(new["thread_id"], old["thread_id"])
        self.review(1, "passed")
        self.job = old_job
        self.assertEqual(self.run_round(2, "补充说明")["thread_id"], old["thread_id"])
        self.assertEqual(self.routed("continue")["thread_id"], new["thread_id"])
        self.assertEqual(self.routed("resume", old_job)["thread_id"], old["thread_id"])
        self.assertEqual(self.routed("continue")["thread_id"], old["thread_id"])
        self.assertEqual(len(board.action(None, "hgd_worker_options", {})["workers"]), 2)
        self.routed("fresh")
        self.assertNotIn("交接记录", self.client.run_task.call_args.kwargs["prompt"])
        self.assertIsNone(self.client.run_task.call_args.kwargs["thread_id"])

    def test_cross_chat_resume_refused_before_call(self):
        self.prepare("discuss")
        old = self.job
        self.run_round(1, "原聊天")
        self.conversation = str(uuid.uuid4())
        for route in ("resume", "handover"):
            self.routed(route, old)
            self.assertEqual(board.status(self.job)["current"]["state"], "blocked")
        self.assertEqual(self.client.run_task.call_count, 1)

    def test_failure_does_not_replace_existing_worker(self):
        self.prepare("discuss")
        original = self.run_round(1, "原聊天")

        def fail(**kw):
            kw["progress_cb"]("incomplete-worker")
            raise RuntimeError("interrupted")

        previous = self.client.run_task.side_effect
        self.client.run_task.side_effect = fail
        with self.assertRaises(RuntimeError):
            self.routed("handover")
        self.client.run_task.side_effect = previous
        self.assertEqual(self.routed("continue")["thread_id"], original["thread_id"])

    def test_saved_pane_addresses_have_registered_tools(self):
        tools = board.respond(None, {"method": "tools/list"})["tools"]
        metadata = [item.get("_meta", {}) for item in tools]
        addresses = {meta.get("ui", {}).get("resourceUri") for meta in metadata}
        self.assertEqual(sum("com.google.antigravity/ui" in meta for meta in metadata), 1)
        self.assertEqual(board.URI, "ui://hagemdex/board.html")
        for address in (board.URI,):
            self.assertIn(address, addresses)
            result = board.respond(None, {"method": "resources/read", "params": {"uri": address}})
            self.assertEqual(result["contents"][0]["uri"], address)
            self.assertIn("hgd_workbench_models", result["contents"][0]["text"])

    def test_effort_pinned_to_ticket(self):
        board.setup()
        args = dict(id=self.job, mode="plan", model="gpt-6.3-astra", effort="persistent")
        board.prepare(args)
        bind_chat.bind(self.job, {"conversationId": self.conversation})
        with self.assertRaises(ValueError):
            board.prepare(dict(args, effort="medium"))
        self.run_round(1, "plan")
        self.review(1, "passed")
        self.run_round(2, "run")
        self.review(2, "needs_changes")
        self.run_round(3, "revise")
        self.assertEqual(
            [c.kwargs["reasoning_effort"] for c in self.client.run_task.call_args_list], ["persistent"] * 3
        )
        self.assertEqual(board.status(self.job)["current"]["effort"], "persistent")

    def test_original_schema_migrates_once(self):
        with board.db() as db:
            db.execute("""CREATE TABLE tasks(id TEXT PRIMARY KEY,state TEXT,title TEXT,cwd TEXT,note TEXT,
                          attempt INTEGER,updated REAL,report TEXT,thread TEXT)""")
            db.execute(
                "INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    self.job,
                    "passed",
                    "旧任务",
                    self.tmp.name,
                    "旧验收",
                    1,
                    9,
                    json.dumps({"text": "旧报告"}),
                    "old",
                ),
            )
        board.setup()
        board.setup()
        self.assertEqual(board.status(self.job)["current"]["mode"], "execute")
        history = board.action(None, "hgd_workbench_report", {"id": self.job})["rounds"]
        self.assertEqual([(r["text"], r["summary"]) for r in history], [("旧报告", "旧验收")])
        self.assertEqual(board.status(board.prepare({})["id"])["current"]["mode"], "execute")


if __name__ == "__main__":
    unittest.main()
