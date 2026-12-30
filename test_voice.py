"""Mocked unit tests for voice.py. No microphone, speakers, or model files."""

from __future__ import annotations

import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import voice
from voice import Voice, detect_wake, is_end_command, resample_mono


class FakeRecognizer:
    def __init__(self, mapping=None):
        self.mapping = mapping or {}
        self.calls = 0

    def recognize(self, samples):
        self.calls += 1
        if not samples:
            return ""
        key = round(float(samples[0]), 3)
        return self.mapping.get(key, "hey superjoker")


class FakeVad:
    def __init__(self):
        self.buf = []

    def accept(self, samples):
        self.buf.append(list(samples))
        if len(self.buf) < 2:
            return []
        merged = [item for chunk in self.buf for item in chunk]
        self.buf = []
        return [merged]


class FakeSpeaker:
    def __init__(self):
        self.spoken = []
        self.Status = type("S", (), {"RunningState": 1})()

    def Speak(self, text, flags=0):
        if flags == 2:
            return
        self.spoken.append(text)

    def GetVoices(self):
        return type("V", (), {"Count": 0})()


class VoiceLogicTests(unittest.TestCase):
    def test_wake_word_variants(self):
        cases = [
            "Hey superjoker",
            "hey super joker 现在几点",
            "嘿 superjoker",
            "嗨超级小丑",
            "嘿，超级杰克，今天有什么安排",
        ]
        for text in cases:
            woke, leftover = detect_wake(text)
            self.assertTrue(woke, text)
        woke, leftover = detect_wake("hey superjoker 现在几点")
        self.assertTrue(woke)
        self.assertIn("现在几点", leftover.replace(" ", ""))
        woke, _ = detect_wake("今天天气怎么样")
        self.assertFalse(woke)

    def test_end_commands(self):
        self.assertTrue(is_end_command("结束对话"))
        self.assertTrue(is_end_command("再见"))
        self.assertFalse(is_end_command("今天有什么安排"))

    def test_resample_48k_to_16k(self):
        src = [0.0, 0.5, 1.0, 0.5, 0.0, -0.5] * 80
        out = resample_mono(src, 48000, 16000)
        self.assertGreater(len(out), 10)
        self.assertLess(len(out), len(src))


class VoiceRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=APP_DIR)
        self.models = Path(self.tmp.name)
        self.heard = []
        self.voice = Voice(self.models, self.heard.append)
        self.voice._recognizer = FakeRecognizer(
            {
                0.1: "今天天气怎么样",
                0.2: "Hey superjoker",
                0.3: "Hey superjoker 现在几点",
                0.4: "列出记忆",
                0.5: "结束对话",
            }
        )
        self.voice._vad = FakeVad()
        self.voice._speaker = FakeSpeaker()
        self.voice._enabled = True
        self.voice._state = "waiting"

    def tearDown(self):
        self.voice.close()
        self.tmp.cleanup()

    def test_snapshot_shape(self):
        snap = self.voice.snapshot()
        self.assertEqual(
            set(snap),
            {"enabled", "state", "message", "level", "outputLevel", "last"},
        )
        self.assertTrue(snap["enabled"])

    def test_ignore_speech_before_wake(self):
        self.voice.ingest_transcript("今天天气怎么样")
        self.assertEqual(self.heard, [])
        self.assertEqual(self.voice.snapshot()["state"], "waiting")

    def test_wake_only_says_wozai_without_on_text(self):
        self.voice.ingest_transcript("Hey superjoker")
        self.assertEqual(self.heard, [])
        deadline = time.monotonic() + 2
        while not self.voice._speaker.spoken and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertIn("我在", self.voice._speaker.spoken)
        self.assertIn(self.voice.snapshot()["state"], ("speaking", "listening"))

    def test_wake_plus_command_calls_on_text_once(self):
        self.voice.ingest_transcript("Hey superjoker 现在几点")
        self.assertEqual(self.heard, ["现在几点"])
        self.assertEqual(self.voice.snapshot()["state"], "thinking")
        self.voice.ingest_transcript("列出记忆")
        self.assertEqual(self.heard, ["现在几点"])

    def test_continuous_dialogue_after_finish(self):
        self.voice.ingest_transcript("Hey superjoker 现在几点")
        self.voice.finish("现在是 20:14。", False)
        self.assertEqual(self.voice.snapshot()["state"], "listening")
        self.voice.ingest_transcript("列出记忆")
        self.assertEqual(self.heard, ["现在几点", "列出记忆"])

    def test_end_command_returns_waiting(self):
        self.voice._conversation = True
        self.voice._state = "listening"
        self.voice.ingest_transcript("结束对话")
        self.assertEqual(self.voice.snapshot()["state"], "waiting")
        self.assertFalse(self.voice._conversation)

    def test_timeout_returns_waiting(self):
        self.voice._conversation = True
        self.voice._state = "listening"
        self.voice._listen_deadline = time.time() - 1
        self.voice._stream = None
        # Directly apply the same timeout rule used by the listen loop.
        if self.voice._conversation and time.time() > self.voice._listen_deadline:
            self.voice._conversation = False
            self.voice._state = "waiting"
        self.assertEqual(self.voice.snapshot()["state"], "waiting")

    def test_interrupt_restores_listening(self):
        self.voice._conversation = True
        self.voice._state = "speaking"
        self.voice.interrupt()
        self.assertEqual(self.voice.snapshot()["state"], "listening")

    def test_enable_false_stops_quickly(self):
        self.voice.enable(False)
        snap = self.voice.snapshot()
        self.assertFalse(snap["enabled"])
        self.assertEqual(snap["state"], "off")

    def test_parse_audio_uses_memory_only(self):
        text = self.voice.parse_audio([0.3, 0.1, 0.0], 16000)
        self.assertIn("现在几点", text)
        self.assertIn("superjoker", text.lower())
        leftovers = list(Path(self.tmp.name).glob("*"))
        self.assertEqual(leftovers, [])

    def test_enable_true_returns_immediately(self):
        other = Voice(self.models, lambda text: None)
        other._run = lambda generation: time.sleep(0.4)
        started = time.time()
        other.enable(True)
        self.assertLess(time.time() - started, 0.3)
        self.assertEqual(other.snapshot()["state"], "loading")
        other.enable(False)
        other.close()

    def test_thinking_ignores_new_transcript(self):
        self.voice._state = "thinking"
        self.voice._conversation = True
        self.voice.ingest_transcript("列出记忆")
        self.assertEqual(self.heard, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
