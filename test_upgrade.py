"""Acceptance tests with disposable user data. No network, microphone or speakers."""
from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

import app
import brain
import keyword_check
from speaker import pronunciation, EN_VOICE
from services import RuntimeServices
from store import Store
from tools import fetch_keyword, fetch_speaker


class UpgradeChecks(unittest.TestCase):
    def test_english_numbers_stay_english_for_bilingual_model(self):
        value, sid = pronunciation("It is 16:30 on 2026-12-30.", "en")
        self.assertEqual(sid, EN_VOICE)
        self.assertNotRegex(value, r"[0-9]")
        self.assertIn("four thirty P M", value)
        self.assertIn("December thirtieth", value)
        self.assertIn("twelve oh five A M", pronunciation("00:05", "en")[0])
        self.assertIn("todays", pronunciation("Today's schedule", "en")[0].lower())
        self.assertIn("eighty five point six percent", pronunciation("85.6%", "en")[0])

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.file = self.root / "store.json"
        local = patch.dict(os.environ, SJ_TEST_ROOT=scratch.name, LOCALAPPDATA=scratch.name)
        local.start()
        self.addCleanup(local.stop)
        self.store = Store(self.root)

    def test_in_place_profile_upgrade_changes_no_existing_fields(self):
        data = dict(settings=dict(lang="en", speak=False, skin=3, city="Tokyo"),
                    memories=[dict(id="1", text="test")], history=[], tasks=[])
        self.file.write_text(json.dumps(data), encoding="utf8")
        before = self.file.read_bytes()
        updated = Store(self.root)
        snap = updated.snapshot()
        self.assertEqual(before, self.file.read_bytes())
        self.assertEqual(snap["settings"]["voiceStyle"], "butler")
        self.assertEqual(snap["memories"], data["memories"])
        for key, value in data["settings"].items():
            self.assertEqual(snap["settings"][key], value)
        for value in ("natural", "system", "butler"):
            updated.change("settings", {"voiceStyle": value})
            self.assertEqual(Store(self.root).snapshot()["settings"]["voiceStyle"], value)
        with self.assertRaises(ValueError):
            updated.change("settings", {"voiceStyle": "invalid"})
        self.assertEqual(updated.snapshot()["settings"]["voiceStyle"], "butler")

    def test_recovery_preserves_each_distinct_backup(self):
        malformed = [b'{"settings":', b"\xff\xfe\x00x", b"[]"]
        for blob in malformed:
            self.file.write_bytes(blob)
            self.assertEqual(Store(self.root).snapshot()["tasks"], [])
        self.assertCountEqual([p.read_bytes() for p in self.root.glob("store.json.corrupt*")], malformed)

    def test_temporary_io_error_cannot_clear_profile(self):
        self.store.change("memory_add", {"text": "keep"})
        before = self.file.read_bytes()
        with patch.object(Path, "read_bytes", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                Store(self.root)
        self.assertEqual(before, self.file.read_bytes())
        self.assertFalse(list(self.root.glob("store.json.corrupt*")))

    def test_overdue_queue_and_restart(self):
        today = datetime.now().strftime("%Y-%m-%d")
        for label in ("one", "two"):
            self.store.change("task_add", dict(date=today, time="00:00", title=label))
        svc = RuntimeServices(self.store)
        first = svc.due_reminder()
        self.assertTrue(first)
        svc.dismiss_reminder("unknown")
        self.assertEqual(svc.due_reminder(), first)
        svc.dismiss_reminder(first["key"])
        svc = RuntimeServices(Store(self.root))
        second = svc.due_reminder()
        self.assertNotEqual(first["id"], second["id"])
        svc.dismiss_reminder(second["key"])
        self.assertIsNone(RuntimeServices(Store(self.root)).due_reminder())

    def test_token_free_common_phrases_and_title_preservation(self):
        with patch.object(self.store, "get_key", side_effect=AssertionError("No cloud work allowed")):
            for value in ("在几点了", "请问现在几点钟了", "现在是几点", "What time is it right now?",
                          "天气", "记住：", "明天八点提醒我", "remind me today at 13pm to study"):
                self.assertTrue(brain.reply(self.store, value, None, None))
            self.assertFalse(self.store.snapshot()["tasks"])
            self.assertFalse(self.store.snapshot()["memories"])
            brain.reply(self.store, "Remind me at 8 am tomorrow to go to class at college", None, None)
            self.assertEqual(self.store.snapshot()["tasks"][0]["title"], "go to class at college")

    def test_failed_optional_installs_leave_mic_off(self):
        with patch.object(app, "MODELS_DIR", self.root / "Models"):
            host = app.AppHost()
            self.addCleanup(host.shutdown)
            api = app.JsApi(host)
            with patch.object(fetch_speaker, "install", side_effect=OSError), \
                    patch.object(type(fetch_keyword.MODEL), "install", side_effect=OSError), \
                    patch.object(host.voice_engine, "enable") as open_mic:
                self.assertFalse(api.prepare_speaker()["ok"])
                self.assertFalse(api.prepare_keyword()["ok"])
                open_mic.assert_not_called()
            self.assertFalse(api.voice_level()["enabled"])
            self.assertEqual(api.voice_level()["outputLevel"], 0.)
            self.assertIsNone(host._speaker_progress)
            self.assertIsNone(host._keyword_progress)

    def test_recovery_ignores_quoted_or_unrelated_commands(self):
        class Fake:
            def create_stream(self):
                return SimpleNamespace(accept_waveform=lambda *args: None, input_finished=lambda: None)
            def is_ready(self, stream):
                return True
            def decode_stream(self, stream):
                pass
        recognizer = Fake()
        def confirm(text, start=.5, name="UK"):
            result = SimpleNamespace(keyword=name, timestamps=[start, start + .8])
            recognizer.keyword_spotter = SimpleNamespace(get_result=lambda _: result)
            return keyword_check.confirms(recognizer, [0.] * 10000, text)
        self.assertTrue(confirm("HEY SUPER JOER"))
        self.assertFalse(confirm("HEY SUPER JOER", start=1.3))
        self.assertFalse(confirm("HEY SUPER JOER", name="ZH"))
        self.assertTrue(confirm("黑日超级小丑", name="ZH"))
        for phrase in ("a super joke", "hey super job", "he said hey super joer",
                       "Hey super joer send this", "Do not say Hey super joker", "我说嘿超级小丑"):
            self.assertFalse(confirm(phrase), phrase)

    def test_voice_styles_and_levels_do_not_expose_raw_audio(self):
        host = app.AppHost()
        self.addCleanup(host.shutdown)
        api = app.JsApi(host)
        self.assertEqual(set(api.voice_level()), {"enabled", "state", "message", "level", "outputLevel"})
        self.assertFalse(api.wake_now()["ok"])
        self.assertEqual(host.voice_engine.voice_style, "butler")
        self.assertTrue(host.change("settings", {"voiceStyle": "system"})["ok"])
        self.assertEqual(host.voice_engine.voice_style, "system")


if __name__ == "__main__":
    unittest.main()
