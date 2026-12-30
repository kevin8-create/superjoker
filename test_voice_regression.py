"""Off-device wake regressions. No mic, speaker, key or network access."""
from pathlib import Path
import threading
import time
import unittest
from unittest.mock import patch, MagicMock
from voice import Voice, detect_wake

class WakeRegressions(unittest.TestCase):
    def setUp(self):
        self.sent = []
        self.v = Voice(Path('unused'), self.sent.append)
        self.addCleanup(self.v.close)
        self.v._enabled = True
        self.v._state = 'waiting'
        self.v.speak_enabled = False

    def test_real_sensevoice_variants(self):
        for item in ('HE SUPER JOKER','HEY SUPER JUGER','H SUPER JOKER','EY SUPER JOGER',
                     'EY SUPER JOKER','嘿EY SUPER JOKER','嘿E SUPER JOGER','HEY SUPER JOGGER',
                     'HeySuperJoker!', 'Hey super joe ker', 'HY SUPER JOKER'):
            with self.subTest(item=item):
                self.assertEqual(detect_wake(item),(True, ''))

    def test_only_addressed_wakes(self):
        for phrase in ('we said hey superjoker already', '他刚说嘿超级小丑',
                       'she said hey super joker to him','hey superhero','hey super',
                       'tell me a super joke','super jogger', 'hey super joke',
                       'hey super jokers', 'super joker is a movie', 'HEY SUPER JOKERISH',
                       '超级小丑这个电影', 'he likes a super joker', 'hey Siri', 'joker'):
            with self.subTest(phrase=phrase):
                self.assertFalse(detect_wake(phrase)[0])

    def test_command_survives_mixed_writing(self):
        for intro in ('嘿E SUPER JOGER', 'HEY SUPER JOKER', 'HeySuperJoker', '嘿，超级小丑'):
            self.assertEqual(detect_wake(intro+'，现在几点了？'),(True,'现在几点了？'))
        self.assertEqual(detect_wake('Hey Superjoker, remember NASA & 中文!'),(True,'remember NASA & 中文!'))

    def test_recent_split_and_close(self):
        self.v.ingest_transcript('嘿')
        self.assertFalse(self.v._conversation)
        self.v.ingest_transcript('SUPER JOKGER')
        self.assertEqual(self.v.snapshot()['state'],'listening')
        self.assertFalse(self.sent)
        self.v.enable(False)
        self.assertEqual(self.v.snapshot()['last'],'')
        self.assertFalse(self.v.wake_now())
        self.assertFalse(self.v.snapshot()['enabled'])

    def test_old_intro_not_reused(self):
        with patch('voice.time.monotonic',return_value=10.0):
            self.v.ingest_transcript('Hey')
        with patch('voice.time.monotonic',return_value=18.0):
            self.v.ingest_transcript('SUPER JOGER')
        self.assertEqual(self.v.snapshot()['state'],'waiting')
        self.assertFalse(self.sent)

    def test_pair_has_one_command(self):
        self.v.ingest_transcript('Hey')
        self.v.ingest_transcript('Super Joker, what time is it?')
        self.assertEqual(self.sent,['what time is it?'])
        self.assertEqual(self.v.snapshot()['state'],'thinking')

    def test_repeat_wake_replies_and_renews(self):
        self.v._conversation=True
        self.v._state='listening'
        self.v._listen_deadline=1
        self.v.speak_enabled=True
        called=threading.Event()
        self.v._speak=lambda msg,token: called.set() if msg=='我在' else None
        self.v.ingest_transcript('Hey superjoker')
        self.assertTrue(called.wait(.6))
        self.assertFalse(self.sent)

    def test_interrupted_stream_can_be_retried(self):
        self.v._read_chunk=MagicMock(side_effect=OSError("no device"))
        self.v._listen_loop(self.v._generation)
        self.assertFalse(self.v.snapshot()['enabled'])
        self.assertEqual(self.v.snapshot()['state'],'error')
        self.assertFalse(self.v.wake_now())

    def test_no_raw_transcript_before_wake(self):
        private='please leave this private'
        self.v.ingest_transcript(private)
        self.assertEqual(self.sent,[])
        self.assertNotIn(private,str(self.v.snapshot()))
        self.assertTrue(self.v.snapshot()['message'])
        self.assertEqual(self.v.snapshot()['state'],'waiting')

    def test_talk_now_only_when_user_has_enabled(self):
        self.assertTrue(self.v.wake_now())
        self.assertEqual(self.v.snapshot()['state'],'listening')
        self.assertFalse(self.v.wake_now())
        self.v.enable(False)
        self.assertFalse(self.v.wake_now())
        self.assertFalse(self.v.snapshot()['enabled'])

    def test_failed_output_has_feedback(self):
        self.v._speak=MagicMock(side_effect=OSError('unavailable'))
        self.v._conversation=True
        self.v._state='speaking'
        self.v._speak_then_listen('我在',self.v._speak_token)
        self.assertEqual(self.v.snapshot()['state'],'listening')
        self.assertIn('播报',self.v.snapshot()['message'])

    def test_stopped_session_does_not_accept_stale_work(self):
        def read():
            self.v.enable(False)
            return [0.2]*480,16000
        self.v._read_chunk=read
        self.v._listen_loop(self.v._generation)
        self.assertEqual(self.sent,[])
        self.assertEqual(self.v.snapshot()['level'],0.0)

if __name__=='__main__':unittest.main()