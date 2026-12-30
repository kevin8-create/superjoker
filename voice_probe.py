"""Opt-in, local speech self-test for Windows. No physical input or output.

Run superjoker.exe --voice-test. In a temporary profile the normal engine
receives synthetic samples from a queue. SAPI writes each response into a
memory stream on its owning COM thread. No real audio device is opened.
"""
from __future__ import annotations
import os
import queue
import sys
import time
import tempfile
from pathlib import Path
from voice import Voice


def _synth(name: str, text: str, rate: int):
    import numpy as np
    from win32com.client import Dispatch
    speaker = Dispatch("SAPI.SpVoice")
    speaker.Voice = next(v for v in speaker.GetVoices() if name in v.GetDescription())
    mem = Dispatch("SAPI.SpMemoryStream")
    mem.Format.Type = 18
    speaker.AudioOutputStream = mem
    speaker.Speak(text, 16)
    assert mem.Format.Type == 18
    samples = np.frombuffer(mem.GetData(), dtype="<i2").astype("float32") / 32768.0
    samples = np.pad(samples, (7200, 17600))
    return np.interp(np.arange(round(len(samples) * rate / 16000)) * 16000 / rate,
                     np.arange(len(samples)), samples).astype("float32")


class _SyntheticInput:
    def __init__(self):
        self.audio = queue.Queue()

    def read(self, size):
        try:
            block = self.audio.get(timeout=.05)
        except queue.Empty:
            import numpy as np
            block = np.zeros(size, dtype="float32")
        return block.reshape(-1, 1), False

    def stop(self):
        pass

    def close(self):
        pass


class OfflineVoice(Voice):
    def __init__(self, folder, callback, hz):
        super().__init__(folder, callback)
        self.hz = hz
        self.input = _SyntheticInput()
        self.output = []
        self.events = []
        self.input_peak = 0.
        self.output_peaks = []

    def _accept_vad(self, samples):
        self.input_peak = max(self.input_peak, self.snapshot()["level"])
        return super()._accept_vad(samples)

    def _open_input(self, generation):
        # Closed input source. This test never delegates to Voice._open_input.
        with self._lock:
            self._stream = self.input
            self._input_rate = self.hz
            self._state = "waiting"

    def feed(self, speaker, text):
        import numpy as np
        samples = _synth(speaker, text, self.hz)
        step = int(self.hz * .03)
        for offset in range(0, len(samples), step):
            block = samples[offset:offset + step]
            self.input.audio.put(np.pad(block, (0, step - len(block))))

    def _handle_transcript(self, text):
        self.events.append(text)
        super()._handle_transcript(text)

    def _play_pcm(self, blocks, current, report):
        # Exercise the real resampler, cancellation loop and meter but substitute
        # a closed sink so PortAudio can never reach the physical speaker.
        from speaker import play_pcm
        import numpy as np
        probe = self
        class Sink:
            def __init__(self, **settings):
                assert settings["samplerate"] == probe.hz
            @staticmethod
            def query_devices(**_):
                return {"default_samplerate": probe.hz}
            @staticmethod
            def check_output_settings(**_):
                return True
            def start(self):
                pass
            def write(self, part):
                probe._pcm_count += len(part)
                probe._pcm_peak = max(probe._pcm_peak, float(np.max(np.abs(part))))
            def stop(self):
                pass
            abort = close = stop
        Sink.OutputStream = Sink
        def meter(value):
            report(value)
            self.output_peaks.append(self.snapshot()["outputLevel"])
        play_pcm(blocks, current, meter, device=Sink)

    def _speak(self, text, token):
        import pythoncom
        import numpy as np
        from win32com.client import Dispatch
        pythoncom.CoInitialize()
        try:
            self._pcm_count, self._pcm_peak = 0, 0.
            mem = Dispatch("SAPI.SpMemoryStream")
            mem.Format.Type = 18
            speaker = Dispatch("SAPI.SpVoice")
            speaker.AudioOutputStream = mem
            self._speaker = speaker
            super()._speak(text, token)
            if self._pcm_count:
                self.output.append((text, self._pcm_count, int(self._pcm_peak * 32767)))
                return
            samples = np.frombuffer(mem.GetData(), dtype="<i2")
            count = len(samples)
            peak = int(abs(samples.astype("int32")).max()) if count else 0
            self.output.append((text, count, peak))
        finally:
            self._speaker = None
            speaker = mem = None
            pythoncom.CoUninitialize()


def _wait(condition, timeout=14):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        if condition():
            return True
        time.sleep(.035)
    return False


def run(Host, folder: Path, neural: bool = False) -> int:
    """Exit codes 20-29 identify a failed stage, 0 is success."""
    from tools.fetch_models import ready
    if not ready(folder, full=True):
        return 20
    with tempfile.TemporaryDirectory(prefix="sj-audio-") as profile:
        os.environ["SJ_TEST_ROOT"] = profile
        host = Host()
        if neural and not host._speaker_ready:
            host.shutdown()
            return 29
        # No service thread or network startup. No key, live data, or history.
        host.services.snapshot_extra = lambda: {"weather": None}
        stage = 21
        try:
            for lang, hz, actor, question, ack, expected in (
                    ("zh", 44100, "Huihui", "现在几点了？", "我在", "现在是"),
                    ("en", 48000, "Zira", "What time is it?", "I'm here", "It is")):
                host.change("settings", {"lang": lang, "speak": True,
                                         "voiceStyle": "butler" if neural else "system"})
                voice = OfflineVoice(folder, host._on_voice_text, hz)
                host.voice_engine = voice
                host._sync_voice(host.store.snapshot()["settings"])
                try:
                    stage = 21
                    assert not voice.snapshot()["enabled"] and not host.store.get_key()
                    voice.enable(True)
                    assert _wait(lambda: voice.snapshot()["state"] == "waiting")
                    stage = 22
                    voice.feed(actor, "Hey superjoker")
                    assert _wait(lambda: voice.events or voice.snapshot()["state"] == "error")
                    stage = 23
                    assert _wait(lambda: voice.snapshot()["state"] == "listening")
                    stage = 24
                    assert len(voice.output) == 1 and voice.output[0][0] == ack
                    assert all(n > 1600 and peak > 128 for _, n, peak in voice.output)
                    assert voice.input_peak > .01
                    if neural:
                        assert max(voice.output_peaks, default=0) > .08
                        voice.output_peaks.clear()
                    assert not host.store.snapshot()["history"]
                    stage = 25
                    voice.feed(actor, question)
                    assert _wait(lambda: len(voice.events) >= 2)
                    stage = 26
                    assert _wait(lambda: len(voice.output) >= 2 and voice.snapshot()["state"] == "listening")
                    stage = 27
                    result, count, peak = voice.output[-1]
                    assert result.startswith(expected) and count > 3200 and peak > 128
                    if neural:
                        assert max(voice.output_peaks, default=0) > .08
                    assert voice.snapshot()["outputLevel"] == 0
                    assert len(host.store.snapshot()["history"]) == 2
                    stage = 28
                    if sys.stdout is not None:
                        print(lang, hz, "wake and reply", [(n, p) for _, n, p in voice.output])
                    host.change("clear_history")
                finally:
                    voice.close()
                assert not voice.snapshot()["enabled"]
            return 0
        except Exception:
            if sys.stdout is not None:
                print("Speech test failed at stage", stage, "events", getattr(host.voice_engine, "events", []),
                      "output", getattr(host.voice_engine, "output", []))
            return stage
        finally:
            host.shutdown()
