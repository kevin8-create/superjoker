"""Offline tests for wake_match.detect_wake. No microphone or model files."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from wake_match import detect_wake


class WakeMatchTests(unittest.TestCase):
    def assert_wake(self, text, leftover=None):
        woke, rest = detect_wake(text)
        self.assertTrue(woke, text)
        if leftover is not None:
            self.assertEqual(rest, leftover, text)
        return rest

    def assert_silent(self, text):
        woke, rest = detect_wake(text)
        self.assertFalse(woke, text)
        self.assertEqual(rest, "" if text is None else str(text).strip())

    def test_basic_english_and_chinese(self):
        self.assert_wake("Hey superjoker", "")
        self.assert_wake("hey super joker", "")
        self.assert_wake("嗨超级小丑", "")
        self.assert_wake("嘿 superjoker", "")

    def test_punctuation_and_joined_name(self):
        self.assert_wake("Hey, Super Joker.", "")
        self.assert_wake("Hey SuperJoker!", "")
        self.assert_wake("嘿，超级小丑。", "")
        self.assert_wake("Ｈｅｙ　ｓｕｐｅｒｊｏｋｅｒ", "")
        self.assert_wake("hey super-joker 现在几点", "现在几点")

    def test_keeps_original_question(self):
        self.assert_wake("hey superjoker 现在几点", "现在几点")
        self.assert_wake("hey super joker 现在几点", "现在几点")
        self.assert_wake("Hey superjoker, 现在几点？", "现在几点？")
        self.assert_wake("嘿，超级杰克，今天有什么安排", "今天有什么安排")
        self.assert_wake("Hey SuperJoker, what time is it?", "what time is it?")
        self.assert_wake("hey superjoker现在几点", "现在几点")

    def test_mixed_language_and_asr_variants(self):
        self.assert_wake("hey 超级小丑", "")
        self.assert_wake("嘿 super joker", "")
        self.assert_wake("hey super jokar", "")
        self.assert_wake("hey super jocker", "")
        self.assert_wake("嘿超级乔克", "")
        self.assert_wake("嗨超级卓克", "")
        self.assert_wake("嘿苏泊杰克", "")
        self.assert_wake("hey super jogger", "")

    def test_name_only_when_hey_was_cut(self):
        self.assert_wake("superjoker", "")
        self.assert_wake("超级小丑", "")
        self.assert_silent("superjoker 现在几点")

    def test_ordinary_talk_does_not_wake(self):
        self.assert_silent("今天天气怎么样")
        self.assert_silent("我觉得超级小丑这个名字挺有趣")
        self.assert_silent("super joker is a movie")
        self.assert_silent("the super joker costume")
        self.assert_silent("请告诉我现在几点")

    def test_negation_does_not_wake(self):
        self.assert_silent("不要喊 hey superjoker")
        self.assert_silent("don't say hey superjoker")
        self.assert_silent("do not say hey super joker")
        self.assert_silent("不是超级小丑")
        self.assert_silent("别叫嘿超级小丑")

    def test_homophones_and_near_misses_do_not_wake(self):
        self.assert_silent("嘿超级玩家")
        self.assert_silent("hey superstar")
        self.assert_silent("hey joker")
        self.assert_silent("嘿小丑")
        self.assert_silent("hey super")
        self.assert_silent("超级夹克")
        self.assert_silent("hey superjok")

    def test_empty_and_none(self):
        self.assertEqual(detect_wake(""), (False, ""))
        self.assertEqual(detect_wake(None), (False, ""))

    def test_clipped_name_cannot_submit_speech(self):
        self.assert_silent("Super Joker what are you doing")
        self.assert_silent("Super Joker, show my files")
        self.assert_silent("a super joker is funny")

    def test_sensevoice_offline_synth_outputs(self):
        self.assert_wake("EY SUPER JOGER", "")
        self.assert_wake("HEY SUPER JUGER", "")
        self.assert_wake("HEY SUPER JOGGER", "")
        self.assert_wake("EY SUPER JOKER", "")
        self.assert_wake("HE SUPER JOKER", "")
        self.assert_wake("H SUPER JOKER", "")
        self.assert_wake("嘿EY SUPER JOKER", "")
        self.assert_wake("嘿 SUPER JOKER 现在几点了", "现在几点了")
        self.assert_wake("黑超级小丑", "")
        self.assert_wake("你好超级小丑", "")
        self.assert_wake("Hey super jokger", "")

    def test_wake_must_be_at_start(self):
        self.assert_silent("They call this hey super joker")
        self.assert_silent("He said hey super joker but I said no")
        self.assert_silent("please say hey super joker")
        self.assert_silent("后来他说嘿超级小丑")

    def test_near_sound_needs_complete_wake_structure(self):
        self.assert_silent("EY")
        self.assert_silent("HE SUPER")
        self.assert_silent("H JOKER")
        self.assert_silent("SUPER JOGER")
        self.assert_silent("你好")
        self.assert_silent("你好吗超级小丑")
        self.assert_silent("hey joger")
        self.assert_wake("hey super joger costume please", "costume please")


if __name__ == "__main__":
    unittest.main()
