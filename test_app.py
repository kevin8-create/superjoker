"""Unit tests for store.py and brain.py. No real network or secrets."""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import types
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))


class _FakeResponse:
    def __init__(self, status_code=200, lines=None, payload=None):
        self.status_code = status_code
        self._lines = lines or []
        self._payload = payload or {}
        self.closed = False

    def iter_lines(self, decode_unicode=True):
        for line in self._lines:
            yield line

    def json(self):
        return self._payload

    def close(self):
        self.closed = True


def _install_fakes():
    if "requests" not in sys.modules:
        fake = types.ModuleType("requests")

        class Timeout(Exception):
            pass

        class RequestException(Exception):
            pass

        fake.Timeout = Timeout
        fake.RequestException = RequestException
        fake.get = Mock()
        fake.post = Mock()
        sys.modules["requests"] = fake
    if "win32crypt" not in sys.modules:
        crypt = types.ModuleType("win32crypt")

        def protect(data, *args, **kwargs):
            return b"DPAPI" + data

        def unprotect(blob, *args, **kwargs):
            if not blob.startswith(b"DPAPI"):
                raise ValueError("bad blob")
            return ("superjoker", blob[5:])

        crypt.CryptProtectData = protect
        crypt.CryptUnprotectData = unprotect
        sys.modules["win32crypt"] = crypt


_install_fakes()

import brain  # noqa: E402
import store as store_mod  # noqa: E402
from store import Store  # noqa: E402


class StoreTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(dir=APP_DIR)
        self.root = Path(self._tmp.name)
        self.store = Store(self.root)

    def tearDown(self):
        self._tmp.cleanup()

    def test_snapshot_defaults_and_hides_key(self):
        snap = self.store.snapshot()
        self.assertEqual(snap["settings"]["city"], "南京")
        self.assertEqual(snap["settings"]["model"], "deepseek-flash")
        self.assertEqual(snap["settings"]["rings"], 3)
        self.assertEqual(snap["settings"]["lang"], "zh")
        self.assertTrue(snap["settings"]["speak"])
        self.assertEqual(snap["tasks"], [])
        self.assertEqual(snap["memories"], [])
        self.assertEqual(snap["history"], [])
        self.assertFalse(snap["hasKey"])
        dumped = json.dumps(snap, ensure_ascii=False)
        self.assertNotIn("sk-", dumped)
        self.assertNotIn("api_key", dumped)

    def test_settings_whitelist(self):
        self.store.change("settings", {"city": "南京", "skin": 2, "rings": 1, "speak": False, "lang": "en"})
        snap = self.store.snapshot()
        self.assertEqual(snap["settings"]["city"], "南京")
        self.assertEqual(snap["settings"]["skin"], 2)
        self.assertEqual(snap["settings"]["rings"], 1)
        self.assertEqual(snap["settings"]["lang"], "en")
        self.assertFalse(snap["settings"]["speak"])
        with self.assertRaises(ValueError):
            self.store.change("settings", {"lang": "fr"})
        with self.assertRaises(ValueError):
            self.store.change("settings", {"model": "gpt-x"})
        with self.assertRaises(ValueError):
            self.store.change("settings", {"secret": "nope"})

    def test_tasks_memories_history(self):
        today = datetime.now().strftime("%Y-%m-%d")
        self.store.change("task_add", {"title": "整理笔记", "time": "14:00", "date": today})
        task_id = self.store.snapshot()["tasks"][0]["id"]
        self.store.change("task_toggle", {"id": task_id})
        self.assertTrue(self.store.snapshot()["tasks"][0]["done"])
        self.store.change("memory_add", {"text": "喜欢夜跑"})
        mem_id = self.store.snapshot()["memories"][0]["id"]
        self.store.append("user", "你好")
        self.store.append("assistant", "我在")
        self.assertEqual(len(self.store.snapshot()["history"]), 2)
        self.store.change("memory_delete", {"id": mem_id})
        self.store.change("task_delete", {"id": task_id})
        self.store.change("clear_history", {})
        snap = self.store.snapshot()
        self.assertEqual(snap["tasks"], [])
        self.assertEqual(snap["memories"], [])
        self.assertEqual(snap["history"], [])

    def test_history_caps_at_200(self):
        for i in range(210):
            self.store.append("user", f"m{i}")
        history = self.store.snapshot()["history"]
        self.assertEqual(len(history), 200)
        self.assertEqual(history[0]["content"], "m10")
        self.assertEqual(history[-1]["content"], "m209")

    def test_key_roundtrip_and_clear(self):
        self.store.change("key", {"value": "test-secret-not-real"})
        self.assertTrue(self.store.snapshot()["hasKey"])
        self.assertEqual(self.store.get_key(), "test-secret-not-real")
        dumped = json.dumps(self.store.snapshot(), ensure_ascii=False)
        self.assertNotIn("test-secret-not-real", dumped)
        raw = (self.root / "store.json").read_text(encoding="utf-8")
        self.assertNotIn("test-secret-not-real", raw)
        blob = (self.root / "key.dpapi").read_bytes()
        self.assertTrue(blob.startswith(b"DPAPI"))
        self.store.change("key", {"value": ""})
        self.assertFalse(self.store.snapshot()["hasKey"])
        self.assertEqual(self.store.get_key(), "")

    def test_persistence_and_thread_safety(self):
        self.store.change("settings", {"city": "上海"})
        again = Store(self.root)
        self.assertEqual(again.snapshot()["settings"]["city"], "上海")

        errors = []

        def worker(n):
            try:
                self.store.append("user", f"t{n}")
            except Exception as exc:  # pragma: no cover
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(20)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(errors, [])
        self.assertEqual(len(self.store.snapshot()["history"]), 20)

    def test_invalid_task_rejected(self):
        with self.assertRaises(ValueError):
            self.store.change("task_add", {"title": "x", "time": "25:00", "date": "2026-12-29"})
        with self.assertRaises(ValueError):
            self.store.change("task_add", {"title": "x", "time": "08:00", "date": "29-12-2026"})

    def test_permission_error_retries_then_saves(self):
        calls = {"n": 0}
        real_replace = store_mod.os.replace

        def flaky(src, dst):
            calls["n"] += 1
            if calls["n"] < 3:
                raise PermissionError(5, "Access denied")
            return real_replace(src, dst)

        with patch.object(store_mod.os, "replace", side_effect=flaky):
            self.store.change("settings", {"city": "上海"})
        self.assertEqual(self.store.snapshot()["settings"]["city"], "上海")
        self.assertGreaterEqual(calls["n"], 3)


class BrainTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(dir=APP_DIR)
        self.store = Store(Path(self._tmp.name))
        self.deltas = []

    def tearDown(self):
        self._tmp.cleanup()

    def on_delta(self, text):
        self.deltas.append(text)

    def test_local_time_and_agenda_without_key(self):
        answer = brain.reply(self.store, "现在几点", self.on_delta, threading.Event())
        self.assertIn("现在是", answer)
        today = datetime.now().strftime("%Y-%m-%d")
        self.store.change("task_add", {"title": "英语口语", "time": "16:30", "date": today})
        agenda = brain.reply(self.store, "今天有什么安排", self.on_delta, None)
        self.assertIn("英语口语", agenda)
        self.assertIn("16:30", agenda)

    def test_local_memory_and_reminder_and_complete(self):
        remembered = brain.reply(self.store, "记住我晚上要跑步", self.on_delta, None)
        self.assertIn("跑步", remembered)
        listed = brain.reply(self.store, "列出记忆", self.on_delta, None)
        self.assertIn("跑步", listed)
        added = brain.reply(self.store, "明天8点提醒我交作业", self.on_delta, None)
        self.assertIn("交作业", added)
        tomorrow = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
        tasks = self.store.snapshot()["tasks"]
        self.assertEqual(tasks[0]["date"], tomorrow)
        self.assertEqual(tasks[0]["time"], "08:00")
        today = datetime.now().strftime("%Y-%m-%d")
        self.store.change("task_add", {"title": "整理视频素材", "time": "20:00", "date": today})
        done = brain.reply(self.store, "完成整理视频素材", self.on_delta, None)
        self.assertIn("已完成", done)
        today_tasks = [item for item in self.store.snapshot()["tasks"] if item["date"] == today]
        self.assertTrue(today_tasks[0]["done"])

    def test_ba_chat_is_not_complete_and_half_hour_reminder(self):
        today = datetime.now().strftime("%Y-%m-%d")
        self.store.change("task_add", {"title": "整理视频素材", "time": "20:00", "date": today})
        answer = brain.reply(self.store, "把杯子放到桌上", self.on_delta, None)
        self.assertIn("密钥", answer)
        self.assertFalse(self.store.snapshot()["tasks"][0]["done"])
        added = brain.reply(self.store, "明天晚上八点半提醒我跑步。", self.on_delta, None)
        self.assertIn("跑步", added)
        tomorrow = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
        match = [item for item in self.store.snapshot()["tasks"] if item["title"] == "跑步"]
        self.assertEqual(match[0]["date"], tomorrow)
        self.assertEqual(match[0]["time"], "20:30")

    def test_english_local_commands(self):
        self.store.change("settings", {"lang": "en"})
        answer = brain.reply(self.store, "time", self.on_delta, None)
        self.assertIn("It is", answer)
        remembered = brain.reply(self.store, "remember buy milk", self.on_delta, None)
        self.assertIn("buy milk", remembered)
        listed = brain.reply(self.store, "list memories", self.on_delta, None)
        self.assertIn("buy milk", listed)
        added = brain.reply(self.store, "remind me tomorrow at 09:30 to call home", self.on_delta, None)
        self.assertIn("call home", added)
        today = datetime.now().strftime("%Y-%m-%d")
        self.store.change("task_add", {"title": "write notes", "time": "10:00", "date": today})
        done = brain.reply(self.store, "complete task 1", self.on_delta, None)
        self.assertIn("Completed", done)
        weather = brain.reply(self.store, "weather", self.on_delta, None)
        self.assertTrue("Weather" in weather or "weather" in weather.lower() or "not available" in weather)

    def test_no_key_ordinary_question(self):
        answer = brain.reply(self.store, "给我讲讲黑洞", self.on_delta, None)
        self.assertIn("密钥", answer)
        self.assertEqual(self.deltas[-1], answer)

    def test_sse_stream_and_request_shape(self):
        self.store.change("key", {"value": "fake-key"})
        self.store.change("settings", {"model": "deepseek-v4-pro"})
        lines = [
            b'data: {"choices":[]}',
            'data: {"choices":[{"delta":{"content":"你好"}}]}'.encode("utf-8"),
            'data: {"choices":[{"delta":{"content":"，我是 superjoker"}}]}'.encode("utf-8"),
            b"data: [DONE]",
        ]
        response = _FakeResponse(200, lines)
        with patch.object(brain.requests, "post", return_value=response) as post:
            answer = brain.reply(self.store, "你是谁", self.on_delta, threading.Event())
        self.assertEqual(answer, "你好，我是 superjoker")
        self.assertEqual(self.deltas[-1], answer)
        kwargs = post.call_args.kwargs
        self.assertEqual(kwargs["allow_redirects"], False)
        self.assertTrue(kwargs["stream"])
        self.assertEqual(kwargs["json"]["model"], "deepseek-v4-pro")
        self.assertEqual(kwargs["json"]["thinking"], {"type": "disabled"})
        self.assertEqual(kwargs["json"]["stream"], True)
        self.assertNotIn("fake-key", json.dumps(kwargs["json"]))
        history = self.store.snapshot()["history"]
        self.assertEqual(history[-1]["content"], answer)

    def test_cancel_stops_stream(self):
        self.store.change("key", {"value": "fake-key"})
        stop = threading.Event()

        class CancelResponse(_FakeResponse):
            def iter_lines(self, decode_unicode=True):
                yield 'data: {"choices":[{"delta":{"content":"先说一半"}}]}'
                stop.set()
                yield 'data: {"choices":[{"delta":{"content":"不该出现"}}]}'
                yield "data: [DONE]"

        with patch.object(brain.requests, "post", return_value=CancelResponse(200)):
            answer = brain.reply(self.store, "继续", self.on_delta, stop)
        self.assertEqual(answer, "先说一半")
        self.assertNotIn("不该出现", answer)

    def test_http_errors_are_safe(self):
        self.store.change("key", {"value": "fake-key"})
        cases = {
            401: "密钥无效",
            402: "余额不足",
            429: "过于频繁",
        }
        for status, fragment in cases.items():
            with patch.object(brain.requests, "post", return_value=_FakeResponse(status)):
                answer = brain.reply(self.store, "你好", self.on_delta, None)
            self.assertIn(fragment, answer)
            self.assertNotIn("fake-key", answer)

    def test_redirect_rejected(self):
        self.store.change("key", {"value": "fake-key"})
        with patch.object(brain.requests, "post", return_value=_FakeResponse(302)):
            answer = brain.reply(self.store, "你好", self.on_delta, None)
        self.assertIn("重定向", answer)

    def test_timeout(self):
        self.store.change("key", {"value": "fake-key"})
        with patch.object(brain.requests, "post", side_effect=brain.requests.Timeout()):
            answer = brain.reply(self.store, "你好", self.on_delta, None)
        self.assertIn("超时", answer)

    def test_key_check_uses_models_endpoint(self):
        self.assertIn("没有保存", brain.test_key(self.store))
        self.store.change("key", {"value": "fake-key"})
        with patch.object(brain.requests, "get", return_value=_FakeResponse(200)) as get:
            message = brain.test_key(self.store)
        self.assertIn("可用", message)
        self.assertEqual(get.call_args.args[0], "https://api.deepseek.com/models")
        self.assertEqual(get.call_args.kwargs["allow_redirects"], False)
        with patch.object(brain.requests, "get", return_value=_FakeResponse(401)):
            self.assertIn("密钥无效", brain.test_key(self.store))


if __name__ == "__main__":
    unittest.main(verbosity=2)
