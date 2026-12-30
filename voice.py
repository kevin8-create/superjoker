"""Local voice core for superjoker. Audio stays in memory; devices load lazily."""

from __future__ import annotations

import re
from array import array
from collections import deque
import threading
import time
from pathlib import Path
from typing import Any, Callable

from wake_match import detect_wake, is_greeting
from speaker import Narrator, STYLES, play_pcm
import keyword_check

TARGET_RATE = 16000
CONVERSATION_TIMEOUT = 25.0
SPLIT_WINDOW = 3.5
END_PATTERNS = (
    r"结束对话",
    r"退出对话",
    r"停止对话",
    r"再见",
    r"没事了",
    r"先这样",
    r"endconversation",
    r"stopconversation",
    r"goodbye",
    r"thatisall",
)


def normalize_text(text: str) -> str:
    value = "" if text is None else str(text)
    value = value.strip().lower()
    value = re.sub(r"[，。！？、,.!?;；:：\"'“”‘’]", " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    return value


def is_end_command(text: str) -> bool:
    compact = normalize_text(text).replace(" ", "")
    return any(re.fullmatch(pattern, compact) for pattern in END_PATTERNS)


def resample_mono(samples: list[float] | Any, src_rate: int, dst_rate: int = TARGET_RATE) -> list[float]:
    data = [float(x) for x in list(samples)]
    if src_rate <= 0 or not data:
        return []
    if src_rate == dst_rate:
        return data
    ratio = dst_rate / float(src_rate)
    out_len = max(1, int(round(len(data) * ratio)))
    out: list[float] = []
    last = len(data) - 1
    for i in range(out_len):
        pos = i / ratio
        left = int(pos)
        right = min(last, left + 1)
        frac = pos - left
        out.append(data[left] * (1.0 - frac) + data[right] * frac)
    return out


def rms_level(samples: list[float] | Any) -> float:
    data = list(samples)
    if not data:
        return 0.0
    acc = 0.0
    for item in data:
        value = float(item)
        acc += value * value
    return max(0.0, min(1.0, (acc / len(data)) ** 0.5 * 4.0))


def _clean_wake_audio(segment: Any) -> list[float]:
    """A second pass for short, noisy name candidates, using local audio only."""
    import numpy as np

    size, hop = 512, 128
    signal = np.asarray(segment, dtype=np.float32)
    if len(signal) < size * 3 or not np.isfinite(signal).all():
        return []
    padded = np.pad(signal, (size, size))
    window = np.hanning(size)
    frames = np.lib.stride_tricks.sliding_window_view(padded, size)[::hop]
    spectrum = np.fft.rfft(frames * window)
    power = np.abs(spectrum) ** 2
    # Estimate the stationary noise floor in each frequency band, ignoring
    # the padding. Keep a small floor to avoid removing soft consonants.
    noise = np.quantile(power[4:-4], .25, axis=0)
    gain = np.maximum(.06, 1 - 4 * noise / (power + 1e-12))
    clean = np.zeros_like(padded, dtype=np.float64)
    for i, frame in enumerate(np.fft.irfft(spectrum * gain)):
        clean[i*hop:i*hop+size] += frame * window
    clean = clean[size:-size]
    peak = float(np.max(np.abs(clean)))
    if peak < .0001:
        return []
    # Slightly slow down the name for a second, complementary decode.
    adjusted = np.interp(np.arange(0, len(clean), .94), np.arange(len(clean)), clean / peak)
    return np.pad(adjusted * .68, (1600, 2400)).tolist()


class Voice:
    def __init__(self, models_dir: Path, on_text: Callable[[str], None]):
        self.models_dir = Path(models_dir)
        self.on_text = on_text
        self._lock = threading.RLock()
        self._enabled = False
        self._state = "off"
        self._message = ""
        self._level = 0.0
        self._output_level = 0.0
        self.voice_style = "system"
        self.narrator: Narrator | None = None
        self._output_guard = threading.Lock()
        self._last = ""
        self._generation = 0
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._conversation = False
        self._listen_deadline = 0.0
        self._recognizer = None
        self._keyword = None
        self._vad = None
        self._stream = None
        self._speaker = None
        self._speak_token = 0
        self.lang = "zh"
        self.speak_enabled = True
        self._audio_guard = threading.Lock()
        self._prebuffer = deque()
        self._samples = 0
        self._reset_pending = True
        self._greeting_at = None
        self._silent_samples = 0
        self._hint_until = 0.0
        self._hint = ""

    def _txt(self, zh: str, en: str) -> str:
        return en if self.lang == "en" else zh

    def _status(self) -> str:
        # Waiting never carries a transcription. Resolve labels on each read so
        # the language toggle works while the audio thread is running.
        if self._state == "loading":
            return self._txt("正在加载语音模型", "Loading voice models")
        if self._state == "waiting":
            if self._silent_samples >= 6 * TARGET_RATE:
                return self._txt("未收到声音，请检查麦克风", "No signal. Check your microphone")
            if time.monotonic() < self._hint_until:
                if self._hint == "miss":
                    return self._txt("听到了，请说 Hey superjoker 或 嘿，超级小丑", "Sound detected. Say Hey superjoker")
                if self._hint == "end":
                    return self._txt("已结束对话", "Conversation ended")
                if self._hint == "prefix":
                    return self._txt("请继续说 superjoker", "Now say superjoker")
            return self._txt("等待唤醒词 Hey superjoker", "Waiting for Hey superjoker")
        if self._state == "listening" and self._hint == "tts":
            return self._txt("已唤醒，播报失败，请检查语音包和输出", "Listening. Check speech voices and output")
        if self._state == "listening" and self._hint == "ready":
            return self._txt("我在，请讲", "I'm here. Go ahead")
        return self._message

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "enabled": self._enabled,
                "state": self._state,
                "message": self._status(),
                "level": float(self._level),
                "outputLevel": self._output_level if self._enabled and self._state == "speaking" else 0.,
                "last": self._last,
            }

    def enable(self, enabled: bool) -> None:
        with self._lock:
            if enabled and self._enabled:
                return
            self._generation += 1
            generation = self._generation
            self._greeting_at = None
            self._hint = ""
            self._last = ""
            self._listen_deadline = 0.0
            self._silent_samples = 0
            self._output_level = 0.
            if not enabled:
                self._enabled = False
                self._state = "off"
                self._message = ""
                self._conversation = False
                self._stop.set()
                self._speak_token += 1
                self._level = 0.0
                self._reset_pending = True
                return
            self._enabled = True
            self._state = "loading"
            self._message = self._txt("正在加载语音模型", "Loading voice models")
            self._stop = threading.Event()
            thread = threading.Thread(
                target=self._run,
                args=(generation,),
                name="superjoker-voice",
                daemon=True,
            )
            self._thread = thread
        thread.start()

    def finish(self, text: str, speak: bool) -> None:
        payload = "" if text is None else str(text)
        with self._lock:
            if not self._enabled:
                return
            self._hint = ""
            self._state = "speaking" if speak and payload else "listening"
            self._output_level = 0.
            self._message = payload
            token = self._speak_token + 1
            self._speak_token = token
            enabled = self._enabled
        if speak and payload and enabled:
            worker = threading.Thread(
                target=self._speak_then_listen,
                args=(payload, token),
                name="superjoker-tts",
                daemon=True,
            )
            worker.start()
            return
        self._resume_listening()

    def interrupt(self) -> None:
        with self._lock:
            self._speak_token += 1
            self._output_level = 0.
            self._hint = ""
            if self._enabled:
                self._state = "listening" if self._conversation else "waiting"
                self._message = self._txt("已打断", "Interrupted")
        if self.snapshot()["enabled"]:
            self._resume_listening()

    def close(self) -> None:
        self.enable(False)
        thread = None
        with self._lock:
            thread = self._thread
        if thread and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=1.5)
        with self._lock:
            self._recognizer = None
            self._keyword = None
            self._vad = None
            self._speaker = None

    def parse_audio(self, samples: Any, sample_rate: int = TARGET_RATE) -> str:
        """Recognize in-memory mono samples. Used to inspect real recordings."""
        mono = resample_mono(samples, int(sample_rate), TARGET_RATE)
        self._ensure_models()
        return self._recognize(mono)

    def ingest_transcript(self, text: str) -> None:
        """Pure-logic entry for tests and offline inspection."""
        self._handle_transcript(text)

    def _run(self, generation: int) -> None:
        # A single owner reads/closes PortAudio even during rapid switching.
        with self._audio_guard:
            try:
                if not self._still_current(generation):
                    return
                self._ensure_models()
                if not self._still_current(generation):
                    return
                self._reset_vad()
                self._open_input(generation)
                if self.narrator and self.speak_enabled and self.voice_style != "system":
                    self.narrator.preload()
                self._listen_loop(generation)
            except Exception:
                with self._lock:
                    if self._generation == generation:
                        self._state, self._enabled = "error", False
                        self._conversation = False
                        self._level = 0.0
                        self._speak_token += 1
                        self._message = ("Check the input device, microphone permission and local models."
                                         if self.lang=="en" else "请检查录音设备、麦克风权限和本地语音模型。")
            finally:
                self._close_stream()
                self._reset_vad()

    def _reset_vad(self):
        if hasattr(self._vad, "reset"):
            self._vad.reset()
        self._prebuffer.clear()
        self._samples = 0
        self._reset_pending = False

    def _listen_loop(self, generation: int) -> None:
        while self._still_current(generation) and not self._stop.is_set():
            try:
                chunk, rate = self._read_chunk()
            except Exception:
                with self._lock:
                    if generation == self._generation:
                        self._state, self._enabled = "error", False
                        self._conversation = False
                        self._level = 0.0
                        self._speak_token += 1
                        self._message = self._txt("录音中断", "Microphone interrupted")
                break
            if chunk is None:
                time.sleep(0.02)
                continue
            mono = resample_mono(chunk, rate, TARGET_RATE)
            with self._lock:
                if generation != self._generation or not self._enabled:
                    break
                self._level = rms_level(mono)
                if self._state == "waiting" and self._level < 0.0004:
                    self._silent_samples += len(mono)
                else:
                    self._silent_samples = 0
                state = self._state
                conversation = self._conversation
                deadline = self._listen_deadline
            if state in ("thinking", "speaking", "loading", "off", "error"):
                self._reset_pending = True
                continue
            if self._reset_pending:
                self._reset_vad()
            if conversation and deadline and time.monotonic() > deadline:
                with self._lock:
                    if generation != self._generation or not self._enabled:
                        break
                    self._conversation = False
                    self._state = "waiting"
                    self._message = self._last = self._hint = ""
                    self._reset_pending = True
                continue
            text = self._accept_vad(mono)
            if text and self._still_current(generation):
                self._handle_transcript(text)

    def wake_now(self) -> bool:
        """Explicit talk shortcut. It can never open a disabled microphone."""
        with self._lock:
            if not self._enabled or self._state != "waiting":
                return False
            self._reset_pending = True
            self._conversation = True
            self._hint = "ready"
            self._greeting_at = None
            self._resume_listening()
            return True

    def _handle_transcript(self, text: str) -> None:
        cleaned = "" if text is None else str(text).strip()
        if not cleaned:
            return
        with self._lock:
            if not self._enabled or self._state not in ("waiting", "listening"):
                return
            now = time.monotonic()
            if self._conversation and is_end_command(cleaned):
                self._conversation = False
                self._state, self._hint, self._hint_until = "waiting", "end", now + 2
                self._last = self._message = ""
                self._greeting_at = None
                self._reset_pending = True
                return

            woke, leftover = detect_wake(cleaned)
            if not self._conversation:
                previous, self._greeting_at = self._greeting_at, None
                if is_greeting(cleaned):
                    # The detector may close a segment during the pause after
                    # "Hey". Keep only the clocks and inspect just the next turn.
                    self._greeting_at = (now, self._samples)
                    self._hint, self._hint_until = "prefix", now + SPLIT_WINDOW
                    return
                if not woke and previous is not None:
                    when, tick = previous
                    if now - when <= SPLIT_WINDOW and 0 <= self._samples - tick <= SPLIT_WINDOW * TARGET_RATE:
                        woke, leftover = detect_wake("Hey " + cleaned)
                if not woke:
                    self._hint, self._hint_until = "miss", now + 4
                    return

            self._conversation = True
            self._hint = ""
            if woke and not leftover:
                # A repeated wake should also acknowledge and renew the timer.
                self._last = ""
                self._reset_pending = True
                self._hint = "ready"
                if not self.speak_enabled:
                    self._resume_listening()
                    return
                self.finish(self._txt("我在", "I'm here"), True)
                return

            command = leftover if woke else cleaned
            self._state = "thinking"
            self._message = self._last = command
            self._reset_pending = True
            generation = self._generation
        # Call the host outside the voice lock to avoid a host/voice lock cycle.
        try:
            if self._still_current(generation):
                self.on_text(command)
        except Exception:
            with self._lock:
                if self._enabled and generation == self._generation:
                    self._state = "listening"
                    self._message = self._txt("答复启动失败", "Could not start the reply")
                    self._listen_deadline = time.monotonic() + CONVERSATION_TIMEOUT

    def _speak_then_listen(self, text: str, token: int) -> None:
        failed = False
        try:
            self._speak(text, token)
        except Exception:
            failed = True
        with self._lock:
            if token != self._speak_token or not self._enabled:
                return
        time.sleep(.18)
        with self._lock:
            if self._speak_token == token and self._enabled:
                if failed:
                    self._hint = "tts"
                elif text in ("我在", "I'm here"):
                    self._hint = "ready"
                self._resume_listening()

    def _resume_listening(self) -> None:
        with self._lock:
            if not self._enabled:
                return
            if self._conversation:
                self._state = "listening"
                self._message = self._txt("请讲", "Go ahead")
                self._listen_deadline = time.monotonic() + CONVERSATION_TIMEOUT
            else:
                self._state = "waiting"
                self._message = self._txt("等待唤醒词 Hey superjoker", "Waiting for Hey superjoker")

    def _ensure_models(self) -> None:
        with self._lock:
            if self._recognizer is not None and self._vad is not None:
                return
        recognizer, vad = _load_models(self.models_dir)
        with self._lock:
            self._recognizer = recognizer
            self._vad = vad
        self.refresh_keyword()

    def refresh_keyword(self):
        """Load data only. This entry point never activates a capture device."""
        try:
            keyword = keyword_check.load(self.models_dir)
        except Exception:
            keyword = None
        with self._lock:
            self._keyword = keyword

    def _recognize(self, samples: list[float]) -> str:
        recognizer = self._recognizer
        if recognizer is None or not samples:
            return ""
        if hasattr(recognizer, "recognize"):
            return str(recognizer.recognize(samples) or "").strip()
        stream = recognizer.create_stream()
        stream.accept_waveform(TARGET_RATE, samples)
        recognizer.decode_stream(stream)
        result = getattr(stream, "result", None)
        return str(getattr(result, "text", "") or "").strip()

    def _accept_vad(self, samples: list[float]) -> str:
        vad = self._vad
        if vad is None:
            return self._recognize(samples) if rms_level(samples) > 0.08 else ""
        if hasattr(vad, "accept"):
            segments = vad.accept(samples) or []
        else:
            # Preserve 0.39 s of pre-roll. Silero can cut the vowel in "Hey".
            self._prebuffer.append((self._samples, array('f', samples)))
            self._samples += len(samples)
            while self._prebuffer and self._prebuffer[0][0] < self._samples - 23 * TARGET_RATE:
                self._prebuffer.popleft()
            vad.accept_waveform(samples)
            segments = []
            while not vad.empty():
                front = vad.front
                start = int(front.start)
                oldest = max(0, start-6200)
                pre = array('f')
                for origin, block in self._prebuffer:
                    if origin >= start:
                        break
                    if origin + len(block) > oldest:
                        pre.extend(block[max(0,oldest-origin):start-origin])
                pre.extend(front.samples)
                segments.append(pre)
                vad.pop()
        texts = []
        for segment in segments:
            piece = self._recognize(list(segment))
            if self._state == "waiting" and self._keyword is not None and not detect_wake(piece)[0]:
                try:
                    if keyword_check.confirms(self._keyword, segment, piece):
                        piece = "Hey superjoker"
                except Exception:
                    self._keyword = None  # Optional detector failures never stop ASR.
            if (self._state == "waiting" and len(segment) <= TARGET_RATE * 3
                    and not detect_wake(piece)[0]
                    and re.fullmatch(r"[a-z]{1,4} *super *j[a-z]{3,7}", piece, re.I)):
                # One extra local decode for a short, noisy near-match. Never
                # recover instructions or pass background speech to the host.
                adjusted = _clean_wake_audio(segment)
                if adjusted:
                    alt = self._recognize(adjusted)
                    if detect_wake(alt) == (True, ""):
                        piece = alt
            if piece:
                texts.append(piece)
        return "".join(texts).strip()

    def _open_input(self, generation: int) -> None:
        sounddevice = _import_sounddevice()
        device = sounddevice.default.device[0] if hasattr(sounddevice, "default") else None
        rate = TARGET_RATE
        try:
            info = sounddevice.query_devices(device, "input")
            rate = int(info.get("default_samplerate") or TARGET_RATE)
        except Exception:
            rate = TARGET_RATE
        stream = sounddevice.InputStream(
            samplerate=rate,
            channels=1,
            dtype="float32",
            device=device,
            blocksize=int(rate * 0.03),
        )
        try:
            stream.start()
        except Exception:
            stream.close()
            raise
        with self._lock:
            if generation != self._generation:
                stream.stop()
                stream.close()
                return
            self._stream = stream
            self._input_rate = rate
            self._state = "waiting"
            self._message = self._txt("等待唤醒词 Hey superjoker", "Waiting for Hey superjoker")

    def _read_chunk(self) -> tuple[Any, int]:
        stream = self._stream
        rate = getattr(self, "_input_rate", TARGET_RATE)
        if stream is None:
            return None, rate
        frames = max(1, int(rate * 0.03))
        data, _overflow = stream.read(frames)
        if hasattr(data, "reshape"):
            data = data.reshape(-1)
        return data, rate

    def _speak(self, text: str, token: int) -> None:
        def current():
            with self._lock:
                return self._enabled and self._speak_token == token

        def report(value):
            with self._lock:
                if self._speak_token == token:
                    self._output_level = value

        with self._output_guard:
            if not current():
                return
            style, narrator = self.voice_style, self.narrator
            if narrator and style in STYLES and style != "system":
                heard = False
                def meter(value):
                    nonlocal heard
                    heard = heard or value > .01
                    report(value)
                try:
                    self._play_pcm(narrator.render(text, self.lang, style, current), current, meter)
                    return
                except Exception:
                    # Do not replay already-spoken paragraphs on a partial failure.
                    if heard:
                        raise
                    if not current():
                        return
            self._speak_system(text, token)

    def _play_pcm(self, blocks, current, report):
        play_pcm(blocks, current, report)

    def _speak_system(self, text: str, token: int) -> None:
        pythoncom = None
        try:
            import pythoncom as _pythoncom

            _pythoncom.CoInitialize()
            pythoncom = _pythoncom
        except Exception:
            pythoncom = None
        try:
            with self._lock:
                if token != self._speak_token or not self._enabled:
                    return
            speaker = self._ensure_speaker()
            if speaker is None:
                raise RuntimeError("Speech synthesis is unavailable")
            plain = re.sub(r"<[^>]+>", "", str(text))
            self._select_voice(speaker, plain)
            if hasattr(speaker, "Speak"):
                speaker.Speak(plain[:4000], 17)
                timeout = time.monotonic() + max(12, len(plain[:4000]) * 0.55)
                while True:
                    with self._lock:
                        if token != self._speak_token:
                            self._stop_speaker(speaker)
                            return
                    if time.monotonic() > timeout:
                        self._stop_speaker(speaker)
                        raise TimeoutError("Speech synthesis timed out")
                    # SAPI's status can still be idle just after async Speak.
                    # Wait for completion on the COM thread that owns the voice.
                    if hasattr(speaker, "WaitUntilDone"):
                        if speaker.WaitUntilDone(65):
                            break
                    elif getattr(getattr(speaker, "Status", None), "RunningState", 1) == 1:
                        break
                    else:
                        time.sleep(0.05)
            elif hasattr(speaker, "speak"):
                speaker.speak(plain)
        finally:
            speaker = None
            if pythoncom is not None:
                try:
                    pythoncom.CoUninitialize()
                except Exception:
                    pass

    def _ensure_speaker(self) -> Any:
        with self._lock:
            if self._speaker is not None:
                return self._speaker
        return _load_sapi()

    def _select_voice(self, speaker: Any, text: str) -> None:
        if not hasattr(speaker, "GetVoices"):
            return
        want_zh = bool(re.search(r"[\u4e00-\u9fff]", text))
        try:
            voices = speaker.GetVoices()
            chosen = None
            for index in range(voices.Count):
                voice = voices.Item(index)
                desc = str(voice.GetDescription())
                if want_zh and ("Chinese" in desc or "中文" in desc or "Huihui" in desc):
                    chosen = voice
                    break
                if not want_zh and ("English" in desc or "Zira" in desc or "David" in desc):
                    chosen = voice
                    break
            if chosen is not None:
                speaker.Voice = chosen
        except Exception:
            return

    def _stop_speaker(self, speaker: Any) -> None:
        if speaker is None:
            return
        try:
            if hasattr(speaker, "Speak"):
                speaker.Speak("", 3)
        except Exception:
            return

    def _close_audio_locked(self) -> None:
        self._close_stream()
        self._stop_speaker(self._speaker)

    def _close_stream(self) -> None:
        stream = None
        with self._lock:
            stream = self._stream
            self._stream = None
        if stream is None:
            return
        try:
            stream.stop()
            stream.close()
        except Exception:
            return

    def _still_current(self, generation: int) -> bool:
        with self._lock:
            return self._enabled and generation == self._generation


def _load_models(models_dir: Path) -> tuple[Any, Any]:
    import sherpa_onnx

    model = str(Path(models_dir) / "model.int8.onnx")
    tokens = str(Path(models_dir) / "tokens.txt")
    vad_model = str(Path(models_dir) / "silero_vad.onnx")
    recognizer = sherpa_onnx.OfflineRecognizer.from_sense_voice(
        model=model,
        tokens=tokens,
        num_threads=2,
        use_itn=True,
        debug=False,
    )
    config = sherpa_onnx.VadModelConfig()
    config.silero_vad.model = vad_model
    config.silero_vad.threshold = 0.42
    config.silero_vad.min_silence_duration = 0.54
    config.silero_vad.max_speech_duration = 20.0
    config.silero_vad.min_speech_duration = 0.15
    config.sample_rate = TARGET_RATE
    vad = sherpa_onnx.VoiceActivityDetector(config, buffer_size_in_seconds=30)
    return recognizer, vad


def _import_sounddevice() -> Any:
    import sounddevice

    return sounddevice


def _load_sapi() -> Any:
    import win32com.client

    return win32com.client.Dispatch("SAPI.SpVoice")
