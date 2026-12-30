"""Offline local-intent tests. Fake store only. No mic, window, or network."""

from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import brain
from store import Store


class LocalIntentTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self._tmp.name))
        self.post = patch.object(brain.requests, "post", side_effect=AssertionError("network blocked"))
        self.get = patch.object(brain.requests, "get", side_effect=AssertionError("network blocked"))
        self.post.start()
        self.get.start()
        self.addCleanup(self.post.stop)
        self.addCleanup(self.get.stop)

    def tearDown(self):
        self._tmp.cleanup()

    def _reply(self, text, lang="zh"):
        if lang == "en":
            self.store.change("settings", {"lang": "en"})
        return brain.reply(self.store, text, None, None)

    def _tasks(self):
        return self.store.snapshot()["tasks"]

    def _assert_one_task(self, title, stamp, day_offset):
        tasks = self._tasks()
        self.assertEqual(len(tasks), 1, tasks)
        self.assertEqual(tasks[0]["title"], title)
        self.assertEqual(tasks[0]["time"], stamp)
        expected = (datetime.now() + timedelta(days=day_offset)).strftime("%Y-%m-%d")
        self.assertEqual(tasks[0]["date"], expected)

    def test_user_examples_stay_local(self):
        cases = [
            ("提醒我明天上午八点半交作业", "交作业", "08:30", 1, "zh"),
            ("明天8点提醒我开会", "开会", "08:00", 1, "zh"),
            ("明天下午两点十五分提醒我去图书馆", "去图书馆", "14:15", 1, "zh"),
            ("remind me at 8 am tomorrow to study", "study", "08:00", 1, "en"),
        ]
        for text, title, stamp, offset, lang in cases:
            self.store.change("settings", {"lang": lang})
            before = list(self._tasks())
            answer = brain.reply(self.store, text, None, None)
            self.assertIn(title, answer, text)
            match = [item for item in self._tasks() if item["title"] == title]
            self.assertTrue(match, text)
            self.assertEqual(match[-1]["time"], stamp, text)
            expected = (datetime.now() + timedelta(days=offset)).strftime("%Y-%m-%d")
            self.assertEqual(match[-1]["date"], expected, text)
            self.assertEqual(len(self._tasks()), len(before) + 1, text)

    def test_time_queries_stay_local(self):
        zh = self._reply("现在是几点")
        self.assertIn("现在是", zh)
        self.assertNotIn("密钥", zh)
        self.store.change("settings", {"lang": "en"})
        en = brain.reply(self.store, "what time is it now", None, None)
        self.assertIn("It is", en)
        self.assertNotIn("DeepSeek", en)
        asked = brain.reply(self.store, "What time is it?", None, None)
        self.assertIn("It is", asked)
        self.assertEqual(self._tasks(), [])

    def test_previous_reminder_commands_still_work(self):
        cases = [
            ("明天8点提醒我交作业", "交作业", "08:00", 1),
            ("今天晚上八点提醒我开会", "开会", "20:00", 0),
            ("今天下午3点提醒我取快递", "取快递", "15:00", 0),
            ("今天 15:00 提醒我写代码", "写代码", "15:00", 0),
            ("明天晚上八点半提醒我跑步", "跑步", "20:30", 1),
        ]
        for text, title, stamp, offset in cases:
            answer = self._reply(text)
            self.assertIn(title, answer, text)
            match = [item for item in self._tasks() if item["title"] == title]
            self.assertEqual(match[-1]["time"], stamp, text)
            expected = (datetime.now() + timedelta(days=offset)).strftime("%Y-%m-%d")
            self.assertEqual(match[-1]["date"], expected, text)

        self.store.change("settings", {"lang": "en"})
        english = [
            ("remind me tomorrow at 09:30 to call home", "call home", "09:30", 1),
            ("remind me today at 3 pm to stretch", "stretch", "15:00", 0),
            ("remind me today at 3pm to stretch", "stretch", "15:00", 0),
            ("remind me tomorrow at 12 am to sleep", "sleep", "00:00", 1),
            ("remind me tomorrow at 12 pm to eat", "eat", "12:00", 1),
        ]
        for text, title, stamp, offset in english:
            answer = brain.reply(self.store, text, None, None)
            self.assertIn(title, answer, text)
            match = [item for item in self._tasks() if item["title"] == title and item["time"] == stamp]
            self.assertTrue(match, text)
            expected = (datetime.now() + timedelta(days=offset)).strftime("%Y-%m-%d")
            self.assertEqual(match[-1]["date"], expected, text)

    def test_narration_negation_and_questions_are_not_tasks(self):
        phrases = [
            "我明天8点要开会",
            "明天上午我去图书馆",
            "不要明天8点提醒我开会",
            "别提醒我明天8点开会",
            "明天8点提醒我开会吗",
            "会不会明天8点提醒我开会",
            "现在几点开会",
            "what time is the meeting",
            "don't remind me tomorrow at 8 am to study",
            "will you remind me tomorrow at 8 am to study",
            "I have a meeting tomorrow at 8",
        ]
        for text in phrases:
            lang = "en" if text[:1].isascii() else "zh"
            self.store.change("settings", {"lang": lang})
            answer = brain.reply(self.store, text, None, None)
            self.assertEqual(self._tasks(), [], text)
            self.assertTrue(answer, text)
            self.assertNotIn("已记下", answer, text)
            self.assertNotIn("Saved a reminder", answer, text)

    def test_illegal_time_and_empty_task_are_not_written(self):
        rejects = [
            "今天25点提醒我无效",
            "今天8点60分提醒我无效分钟",
            "明天8点提醒我",
            "提醒我明天8点",
            "remind me tomorrow at 25:00 to fail",
            "remind me tomorrow at 8 am",
            "remind me at 8 am tomorrow",
        ]
        for text in rejects:
            lang = "en" if text[:1].isascii() else "zh"
            self.store.change("settings", {"lang": lang})
            answer = brain.reply(self.store, text, None, None)
            self.assertEqual(self._tasks(), [], text)
            self.assertTrue(answer, text)
            self.assertNotIn("密钥", answer, text)
            self.assertNotIn("DeepSeek key", answer, text)

    def test_no_key_does_not_call_api_or_write_on_chat(self):
        answer = self._reply("给我讲讲黑洞")
        self.assertIn("密钥", answer)
        self.assertEqual(self._tasks(), [])
        self.assertEqual(self.store.snapshot()["memories"], [])
        history = self.store.snapshot()["history"]
        self.assertEqual(history[0]["content"], "给我讲讲黑洞")

    def test_local_commands_skip_api_even_if_fake_key_exists(self):
        self.store.change("key", {"value": "fake-key-not-real"})
        answer = self._reply("现在是几点")
        self.assertIn("现在是", answer)
        added = self._reply("提醒我明天上午八点半交作业")
        self.assertIn("交作业", added)
        self._assert_one_task("交作业", "08:30", 1)

    def test_offline_stress_mixed_utterances(self):
        valid = [
            ("请明天早上八点提醒我取快递", "取快递", "08:00", 1),
            ("别忘了明天8点提醒我交作业", "交作业", "08:00", 1),
            ("今天晚上八点半提醒我跑步", "跑步", "20:30", 0),
            ("明天中午十二点提醒我吃饭", "吃饭", "12:00", 1),
            ("remind me to stretch today at 3 pm", "stretch", "15:00", 0),
            ("please remind me tomorrow at 9:05 to call home", "call home", "09:05", 1),
        ]
        noise = [
            "今天天气真好",
            "把杯子放到桌上",
            "remember the meeting tomorrow",
            "明天八点开会这件事我记下了",
            "取消提醒",
            "remind me",
            "what time is it in Tokyo",
            "现在是几点上课",
        ]
        for text, title, stamp, offset in valid:
            lang = "en" if text[:1].isascii() else "zh"
            self.store.change("settings", {"lang": lang})
            answer = brain.reply(self.store, text, None, None)
            self.assertIn(title, answer, text)
            match = [item for item in self._tasks() if item["title"] == title and item["time"] == stamp]
            self.assertTrue(match, (text, self._tasks()))
            expected = (datetime.now() + timedelta(days=offset)).strftime("%Y-%m-%d")
            self.assertEqual(match[-1]["date"], expected, text)

        written = len(self._tasks())
        for text in noise:
            lang = "en" if any("a" <= ch.lower() <= "z" for ch in text) and not any("\u4e00" <= ch <= "\u9fff" for ch in text) else "zh"
            self.store.change("settings", {"lang": lang})
            brain.reply(self.store, text, None, None)
            self.assertEqual(len(self._tasks()), written, text)

        for index in range(40):
            text = f"明天{(index % 9) + 1}点提醒我复习第{index}章"
            answer = brain.reply(self.store, text, None, None)
            self.assertIn(f"复习第{index}章", answer, text)
        self.assertEqual(len(self._tasks()), written + 40)

        for index in range(20):
            brain.reply(self.store, f"我明天{(index % 9) + 1}点要复习第{index}章", None, None)
        self.assertEqual(len(self._tasks()), written + 40)


if __name__ == "__main__":
    unittest.main(verbosity=2)
