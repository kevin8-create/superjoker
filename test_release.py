"""Regression checks for the desktop host, persistence, and speech model downloads."""
from __future__ import annotations
import os
from pathlib import Path
import tempfile
import threading
from unittest import TestCase, mock

import app
import brain
from tools import fetch_models


class DesktopTests(TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        patch = mock.patch.dict(os.environ, SJ_TEST_ROOT=self.temp.name)
        patch.start()
        self.addCleanup(patch.stop)
        self.host = app.AppHost()
        self.addCleanup(self.host.shutdown)

    def test_new_profile(self):
        self.assertFalse(self.host.voice_engine.snapshot()["enabled"])
        self.assertEqual(self.host.store.snapshot()["settings"]["rings"], 3)
        self.assertEqual(self.host.store.snapshot()["settings"]["skin"], 0)
        self.assertFalse(self.host.store.snapshot()["hasKey"])

    def test_settings_transaction(self):
        self.assertFalse(self.host.change("settings", {"city":"Example", "skin":22})["ok"])
        self.assertEqual(self.host.store.snapshot()["settings"]["city"], "南京")
        self.assertTrue(self.host.change("settings", {"speak":False, "lang":"en"})["ok"])
        self.assertFalse(self.host.voice_engine.speak_enabled)
        self.assertEqual(self.host.voice_engine.lang, "en")

    def test_abandoned_reply_cannot_replace_newer_reply(self):
        started, resume = threading.Event(), threading.Event()
        def artificial(_store, text, notify, _stop):
            if text == "first":
                started.set()
                resume.wait(3)
            notify(text)
            return text
        with mock.patch.object(app, "reply", artificial):
            self.host.send("first")
            self.assertTrue(started.wait(2))
            first = self.host._worker
            self.host.interrupt()
            self.host.send("second")
            self.host._worker.join(2)
            resume.set()
            first.join(2)
        self.assertEqual(self.host._last_reply, "second")
        self.assertEqual(self.host._partial, "second")
        self.assertFalse(self.host._busy)

    def test_local_question_is_saved_intact(self):
        with mock.patch.object(brain.requests, "post", side_effect=AssertionError):
            brain.reply(self.host.store,"What time is it?",None,None)
        history = self.host.store.snapshot()["history"]
        self.assertEqual(history[0]["content"], "What time is it?")
        self.assertEqual([x["role"] for x in history], ["user", "assistant"])

    def test_failed_save_does_not_leave_half_a_turn(self):
        with mock.patch.object(self.host.store, "_persist", side_effect=OSError):
            with self.assertRaises(OSError):
                self.host.store.append_turn("test", "reply")
        self.assertEqual(self.host.store.snapshot()["history"], [])

    def test_prepare_never_starts_mic(self):
        with mock.patch.object(app.fetch_models, "install") as install:
            self.assertTrue(self.host.prepare_voice()["ok"])
            install.assert_called_once()
        self.assertFalse(app.JsApi(self.host).voice_level()["enabled"])

    def test_missing_models_do_not_enable_microphone(self):
        with mock.patch.object(app.fetch_models,"ready",return_value=False):
            self.assertTrue(self.host.voice(True)["download"])
        self.assertFalse(self.host.voice_engine.snapshot()["enabled"])

    def test_do_not_keep_unverified_model(self):
        path = Path(self.temp.name) / "Models"
        res = mock.MagicMock()
        res.__enter__.return_value = res
        res.url = "https://huggingface.co/example"
        res.iter_content.return_value = [b"bad model"]
        with mock.patch.object(fetch_models.requests, "get", return_value=res):
            with self.assertRaises(RuntimeError):
                fetch_models.install(path)
        self.assertEqual(list(path.iterdir()), [])

    def test_widget_start_restores_dashboard_size(self):
        self.host.window = mock.MagicMock()
        self.host.widget_mode = True
        self.host._normal_geom = (1248,780,40,28)
        self.host.widget(True)
        self.host.window.resize.assert_not_called()
        self.host.widget(False)
        self.host.window.resize.assert_called_once_with(1248,780)
        self.host.window.move.assert_called_once_with(40,28)
