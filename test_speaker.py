"""Offline speaker/TTS regressions. Mock devices, models, downloads and profiles."""

from __future__ import annotations

import hashlib
import io
import os
import sys
import tarfile
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))


import speaker  # noqa: E402
from tools import fetch_speaker, archive_pack  # noqa: E402
import voice as voice_mod  # noqa: E402
from voice import Voice  # noqa: E402


class FakeStream:
    def __init__(self, owner, **settings):
        self.owner = owner
        self.settings = settings
        self.writes = []
        self.started = False
        self.stopped = False
        self.aborted = False
        self.closed = False
        self.fail_write = owner.fail_write
        self.fail_start = owner.fail_start

    def start(self):
        if self.fail_start:
            raise OSError("start failed")
        self.started = True

    def write(self, block):
        if self.fail_write:
            raise OSError("write failed")
        if self.owner.on_write:
            self.owner.on_write(self)
        self.writes.append(np.array(block, copy=True))

    def stop(self):
        self.stopped = True

    def abort(self):
        self.aborted = True

    def close(self):
        self.closed = True


class FakeDevice:
    def __init__(self, hz=48000, mono=True, fail_write=False, fail_start=False):
        self.hz = hz
        self.mono = mono
        self.fail_write = fail_write
        self.fail_start = fail_start
        self.on_write = None
        self.stream = None
        self.opened = 0

    def query_devices(self, kind="output"):
        return {"default_samplerate": self.hz}

    def check_output_settings(self, **_kwargs):
        if not self.mono:
            raise RuntimeError("mono unsupported")
        return True

    def OutputStream(self, **settings):
        self.opened += 1
        self.stream = FakeStream(self, **settings)
        return self.stream


def _tone(n=2400, rate_unused=24000):
    t = np.linspace(0, 8 * np.pi, n, dtype=np.float32)
    return (0.2 * np.sin(t)).astype(np.float32)


def _frames(stream):
    return sum(len(block) for block in stream.writes)


class PlayPcmTests(unittest.TestCase):
    def test_play_pcm_resamples_44100_and_48000(self):
        samples = _tone(2400)
        for hz in (44100, 48000):
            device = FakeDevice(hz=hz, mono=True)
            levels = []
            speaker.play_pcm([(samples, 24000)], lambda: True, levels.append, device=device)
            self.assertIsNotNone(device.stream)
            self.assertEqual(device.stream.settings["samplerate"], hz)
            self.assertEqual(_frames(device.stream), round(len(samples) * hz / 24000))
            self.assertGreater(float(np.max(np.abs(device.stream.writes[0]))), 0.05)
            self.assertTrue(device.stream.closed)
            self.assertEqual(levels[-1], 0.0)

    def test_play_pcm_mono_and_stereo(self):
        samples = _tone(480)
        mono = FakeDevice(hz=48000, mono=True)
        speaker.play_pcm([(samples, 24000)], lambda: True, lambda _v: None, device=mono)
        self.assertEqual(mono.stream.settings["channels"], 1)
        self.assertEqual(mono.stream.writes[0].shape[1], 1)

        stereo = FakeDevice(hz=48000, mono=False)
        speaker.play_pcm([(samples, 24000)], lambda: True, lambda _v: None, device=stereo)
        self.assertEqual(stereo.stream.settings["channels"], 2)
        block = stereo.stream.writes[0]
        self.assertEqual(block.shape[1], 2)
        np.testing.assert_array_equal(block[:, 0], block[:, 1])

    def test_play_pcm_reports_real_level_then_zeros(self):
        device = FakeDevice(hz=48000, mono=True)
        levels = []
        speaker.play_pcm([(_tone(2400), 24000)], lambda: True, levels.append, device=device)
        self.assertTrue(any(value > 0.05 for value in levels))
        self.assertEqual(levels[-1], 0.0)
        self.assertTrue(all(0.0 <= value <= 1.0 for value in levels))

    def test_play_pcm_interrupt_aborts_and_closes(self):
        device = FakeDevice(hz=48000, mono=True)
        active = {"on": True}

        def on_write(stream):
            if len(stream.writes) >= 1:
                active["on"] = False

        device.on_write = on_write
        levels = []
        speaker.play_pcm([(_tone(24000), 24000)], lambda: active["on"], levels.append, device=device)
        self.assertLess(len(device.stream.writes), 10)
        self.assertTrue(device.stream.aborted)
        self.assertTrue(device.stream.closed)
        self.assertEqual(levels[-1], 0.0)

    def test_play_pcm_write_error_closes_stream(self):
        device = FakeDevice(hz=44100, mono=True, fail_write=True)
        levels = []
        with self.assertRaises(OSError):
            speaker.play_pcm([(_tone(480), 24000)], lambda: True, levels.append, device=device)
        self.assertTrue(device.stream.closed)
        self.assertTrue(device.stream.aborted)
        self.assertEqual(levels[-1], 0.0)

    def test_play_pcm_start_error_closes_stream(self):
        device = FakeDevice(hz=44100, mono=True, fail_start=True)
        levels = []
        with self.assertRaises(OSError):
            speaker.play_pcm([(_tone(480), 24000)], lambda: True, levels.append, device=device)
        self.assertTrue(device.stream.closed)
        self.assertEqual(levels[-1], 0.0)


class TextAndPhraseTests(unittest.TestCase):
    def test_spoken_text_strips_markup_links_and_code(self):
        raw = "先看 `code` 和 ```secret\nblock``` 以及 [说明](https://example.invalid/a) https://example.invalid/b superjoker"
        cleaned = speaker.spoken_text(raw)
        self.assertNotIn("secret", cleaned)
        self.assertNotIn("https://", cleaned)
        self.assertNotIn("`", cleaned)
        self.assertIn("说明", cleaned)
        self.assertIn("Super Joker", cleaned)

    def test_short_sentence_and_long_passage_keep_content(self):
        self.assertEqual(list(speaker.phrases("我在。")), ["我在。"])
        text = "这是一段很长的中文回答，需要被切开，否则后面的内容可能一次合成太久。后面还有第二句！外加 English words 和 3.14 以及 15:00。"
        parts = list(speaker.phrases(text))
        self.assertGreater(len(parts), 2)
        joined = "".join(parts)
        for token in ("很长的中文回答", "第二句", "English", "3.14", "15:00"):
            self.assertIn(token, joined)
        long_en = "This is a short lead. " + ("Please keep every clause in the spoken answer. " * 8)
        en_parts = list(speaker.phrases(long_en))
        self.assertGreater(len(en_parts), 1)
        self.assertIn("every clause", " ".join(en_parts))

    def test_chinese_clock_percent_and_celsius(self):
        spoken, sid = speaker.pronunciation("现在是 08:30，完成 85%，气温 21°C", "zh")
        self.assertEqual(sid, speaker.ZH_VOICE)
        self.assertIn("8点30分", spoken)
        self.assertIn("百分之85", spoken)
        self.assertIn("摄氏度", spoken)
        whole, _sid = speaker.pronunciation("现在是 15:00", "zh")
        self.assertIn("15点整", whole)

    def test_hms_clock_is_not_partially_rewritten(self):
        spoken, _sid = speaker.pronunciation("时长 12:30:45", "zh")
        self.assertNotIn("12点30分:45", spoken)
        self.assertNotRegex(spoken, r"\d点\d+分:\d+")

    def test_long_answer_keeps_the_ending(self):
        text = "开头说明。" + ("中间内容。" * 900) + "结尾必须读到。"
        cleaned = speaker.spoken_text(text)
        self.assertGreater(len(text), 4000)
        self.assertIn("结尾必须读到", cleaned)


class NarratorCancelTests(unittest.TestCase):
    def _narrator(self, model):
        narrator = speaker.Narrator(folder=APP_DIR / "unused-voice-pack")
        narrator._ready_model = lambda: model
        return narrator

    def test_cancel_presynthesis_when_callback_honored(self):
        started = threading.Event()

        class HonorModel:
            def generate(self, text, sid=0, speed=1.0, callback=None):
                started.set()
                for _ in range(50):
                    if callback and not callback(None, 0.0):
                        audio = types.SimpleNamespace(samples=_tone(240), sample_rate=24000)
                        return audio
                    time.sleep(0.01)
                audio = types.SimpleNamespace(samples=_tone(2400), sample_rate=24000)
                return audio

        narrator = self._narrator(HonorModel())
        active = {"on": True}
        blocks = []

        def run():
            blocks.extend(narrator.render("第一句要合成。第二句也要合成。", "zh", "natural", lambda: active["on"]))

        worker = threading.Thread(target=run)
        worker.start()
        self.assertTrue(started.wait(1))
        active["on"] = False
        worker.join(1)
        self.assertFalse(worker.is_alive())
        self.assertEqual(blocks, [])

    def test_cancel_presynthesis_returns_promptly_if_model_ignores_callback(self):
        started = threading.Event()
        finished = threading.Event()

        class DeafModel:
            def generate(self, text, sid=0, speed=1.0, callback=None):
                started.set()
                time.sleep(0.45)
                finished.set()
                return types.SimpleNamespace(samples=_tone(2400), sample_rate=24000)

        narrator = self._narrator(DeafModel())
        active = {"on": True}
        errors = []

        def run():
            try:
                list(narrator.render("第一句要合成。第二句也要合成。", "zh", "natural", lambda: active["on"]))
            except Exception as exc:
                errors.append(exc)

        worker = threading.Thread(target=run)
        worker.start()
        self.assertTrue(started.wait(1))
        t0 = time.monotonic()
        active["on"] = False
        worker.join(1)
        waited = time.monotonic() - t0
        self.assertEqual(errors, [])
        self.assertFalse(worker.is_alive())
        self.assertFalse(finished.is_set(), "cancel returned only after ignored synthesis finished")
        self.assertLess(waited, 0.2, f"cancel waited {waited:.3f}s for ignored synthesis")


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.files = {
            "model.onnx": b"model-bytes-ok",
            "voices.bin": b"voices-ok",
            "tokens.txt": b"tokens!",
            "lexicon-gb-en.txt": b"enlex!!",
            "lexicon-zh.txt": b"zhlex!!",
            "date-zh.fst": b"datefst",
            "phone-zh.fst": b"phonef!",
            "number-zh.fst": b"numfst!",
            "LICENSE": b"license",
        }
        self.files_meta = {name: (len(data), hashlib.sha256(data).hexdigest()) for name, data in self.files.items()}

    def tearDown(self):
        self._tmp.cleanup()

    def _archive(self, path, payload):
        with tarfile.open(path, "w:bz2") as tar:
            for name, data in payload.items():
                info = tarfile.TarInfo(fetch_speaker.PACK + "/" + name)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
        blob = path.read_bytes()
        return len(blob), hashlib.sha256(blob).hexdigest()

    def test_bad_hash_packet_does_not_overwrite_existing_file(self):
        folder = self.root / "pack"
        folder.mkdir()
        (folder / "tokens.txt").write_bytes(b"tokens!")
        bad_payload = dict(self.files)
        bad_payload["tokens.txt"] = b"TOKENS!"
        archive = self.root / "bad.tar.bz2"
        size, sha = self._archive(archive, bad_payload)
        with patch.object(fetch_speaker, "FILES", self.files_meta), patch.object(fetch_speaker, "SIZE", size), patch.object(
            fetch_speaker, "SHA", sha
        ):
            with self.assertRaises(ValueError):
                fetch_speaker.install(folder, archive=archive)
        self.assertEqual((folder / "tokens.txt").read_bytes(), b"tokens!")

    def test_wrong_archive_digest_does_not_overwrite(self):
        folder = self.root / "pack"
        folder.mkdir()
        (folder / "tokens.txt").write_bytes(b"tokens!")
        archive = self.root / "good.tar.bz2"
        size, _sha = self._archive(archive, self.files)
        with patch.object(fetch_speaker, "FILES", self.files_meta), patch.object(fetch_speaker, "SIZE", size), patch.object(
            fetch_speaker, "SHA", "0" * 64
        ):
            with self.assertRaises(ValueError):
                fetch_speaker.install(folder, archive=archive)
        self.assertEqual((folder / "tokens.txt").read_bytes(), b"tokens!")

    def test_download_rejects_short_body(self):
        class Resp:
            url = "https://example.invalid/pack.tar.bz2"

            def raise_for_status(self):
                return None

            def iter_content(self, _n):
                yield b"abc"

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

        dest = self.root / "pack.tar.bz2"
        with patch.object(archive_pack.requests, "get", return_value=Resp()), patch.object(fetch_speaker, "SIZE", 100):
            with self.assertRaises(ValueError):
                fetch_speaker.package()._download(dest, lambda _pct: None, lambda: False)

    def test_download_cancel_stops_before_full_write(self):
        class Resp:
            url = "https://example.invalid/pack.tar.bz2"

            def raise_for_status(self):
                return None

            def iter_content(self, _n):
                yield b"abcd"
                yield b"efgh"

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

        dest = self.root / "cancel.tar.bz2"
        seen = {"n": 0}

        def cancelled():
            seen["n"] += 1
            return seen["n"] > 1

        with patch.object(archive_pack.requests, "get", return_value=Resp()), patch.object(fetch_speaker, "SIZE", 100):
            with self.assertRaises(InterruptedError):
                fetch_speaker.package()._download(dest, lambda _pct: None, cancelled)


class VoiceBoundaryTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.played = []
        self.voice = Voice(Path(self._tmp.name), lambda _text: None)
        self.voice._ensure_models = lambda: None
        self.voice._open_input = self._open_input
        self.voice._read_chunk = lambda: (None, 16000)
        self.voice._speak_system = lambda text, token: self.played.append(("system", text, token))
        self.addCleanup(self._cleanup)

    def _cleanup(self):
        self.voice.close()
        self._tmp.cleanup()

    def _open_input(self, generation):
        with self.voice._lock:
            if generation != self.voice._generation:
                return
            self.voice._stream = types.SimpleNamespace(stop=lambda: None, close=lambda: None, read=lambda _n: ([0.0] * 480, False))
            self.voice._input_rate = 16000
            self.voice._state = "waiting"

    def test_finish_after_mic_off_does_not_speak(self):
        self.voice._speak = lambda text, token: self.played.append(("speak", text, token))
        self.voice.enable(True)
        self.assertTrue(self._wait(lambda: self.voice.snapshot()["state"] == "waiting"))
        self.voice.enable(False)
        self.voice.finish("关麦后不该播", True)
        time.sleep(0.08)
        self.assertEqual(self.played, [])
        self.assertFalse(self.voice.snapshot()["enabled"])
        self.assertEqual(self.voice.snapshot()["outputLevel"], 0.0)

    def test_rapid_enable_disable_ends_off(self):
        workers = []
        for _ in range(8):
            self.voice.enable(True)
            workers.append(self.voice._thread)
            time.sleep(0.02)
            self.voice.enable(False)
            snapshot = self.voice.snapshot()
            self.assertFalse(snapshot["enabled"])
            self.assertEqual(snapshot["state"], "off")
            self.assertEqual(snapshot["level"], 0.0)
            self.assertEqual(snapshot["outputLevel"], 0.0)
            self.assertFalse(self.voice.wake_now())
        # An empty read polls at 20 ms. Check immediate cancellation above,
        # then wait for every owner to close, independent of scheduler order.
        deadline = time.monotonic() + 0.25
        for thread in workers:
            thread.join(max(0.0, deadline - time.monotonic()))
            self.assertFalse(thread.is_alive())
        self.assertIsNone(self.voice._stream)
        self.assertEqual(self.voice.snapshot()["state"], "off")

    def test_disable_during_playback_stops_and_zeros_level(self):
        device = FakeDevice(hz=48000, mono=True)
        started = threading.Event()

        def fake_play(blocks, current, report):
            speaker.play_pcm(blocks, current, report, device=device)

        def on_write(stream):
            started.set()
            if len(stream.writes) >= 1:
                self.voice.enable(False)

        device.on_write = on_write
        self.voice.voice_style = "butler"
        self.voice.speak_enabled = True
        narrator = speaker.Narrator(folder=Path(self._tmp.name))
        narrator.render = lambda text, lang, style, active: iter([(_tone(24000), 24000)])
        self.voice.narrator = narrator
        with patch.object(voice_mod, "play_pcm", fake_play):
            self.voice.enable(True)
            self.assertTrue(self._wait(lambda: self.voice.snapshot()["state"] == "waiting"))
            self.voice.finish("正在播报一段较长的内容", True)
            self.assertTrue(started.wait(1))
            self.assertTrue(self._wait(lambda: not self.voice.snapshot()["enabled"]))
            self.assertTrue(self._wait(lambda: device.stream.closed, timeout=.25))
        self.assertTrue(device.stream.closed)
        self.assertEqual(self.voice.snapshot()["outputLevel"], 0.0)
        self.assertEqual(self.played, [])

    def test_interrupt_during_slow_synthesis_returns_promptly(self):
        started = threading.Event()

        class DeafModel:
            def generate(self, text, sid=0, speed=1.0, callback=None):
                started.set()
                time.sleep(0.45)
                return types.SimpleNamespace(samples=_tone(2400), sample_rate=24000)

        narrator = speaker.Narrator(folder=Path(self._tmp.name))
        narrator._ready_model = lambda: DeafModel()
        self.voice.narrator = narrator
        self.voice.voice_style = "natural"
        self.voice.speak_enabled = True

        def fake_play(blocks, current, report):
            speaker.play_pcm(blocks, current, report, device=FakeDevice())

        with patch.object(voice_mod, "play_pcm", fake_play):
            self.voice.enable(True)
            self.assertTrue(self._wait(lambda: self.voice.snapshot()["state"] == "waiting"))
            self.voice._conversation = True
            self.voice.finish("第一句要合成。第二句也要合成。", True)
            self.assertTrue(started.wait(1))
            t0 = time.monotonic()
            self.voice.interrupt()
            tts_alive = lambda: any(thread.name == "superjoker-tts" and thread.is_alive() for thread in threading.enumerate())
            self.assertTrue(self._wait(lambda: not tts_alive(), timeout=0.25), "tts thread still running after interrupt")
            waited = time.monotonic() - t0
            self.assertLess(waited, 0.25, f"interrupt waited {waited:.3f}s")
            self.assertIn(self.voice.snapshot()["state"], ("listening", "waiting"))

    def _wait(self, predicate, timeout=1.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return True
            time.sleep(0.01)
        return False


if __name__ == "__main__":
    unittest.main(verbosity=2)
