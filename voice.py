"""Local voice core for superjoker. Audio stays in memory; devices load lazily."""

from __future__ import annotations

import re
from array import array
from collections import deque
import threading
import time
from pathlib import Path
from typing import Any, Callable

TARGET_RATE = 16000
CONVERSATION_TIMEOUT = 25.0
WAKE_PATTERNS = (
    r"^(?:hey|hi|嘿|嗨|黑)\s*super\s*jo(?:k|g)er\b",
    r"^[黑嘿嗨]\s*超级\s*小丑",
    r"hey\s*super\s*joker",
    r"hey\s*superjoker",
    r"hi\s*super\s*joker",
    r"嘿+\s*super\s*joker",
    r"嗨+\s*super\s*joker",
    r"嘿+\s*超级\s*(小丑|杰克|卓克|纠克)",
    r"嗨+\s*超级\s*(小丑|杰克|卓克|纠克)",
    r"嘿+\s*苏泊\s*杰克",
)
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


def detect_wake(text: str) -> tuple[bool, str]:
    raw = "" if text is None else str(text).strip()
    compact = normalize_text(raw)
    joined = compact.replace(" ", "")
    for pattern in WAKE_PATTERNS:
        match = re.search(pattern, compact, flags=re.IGNORECASE)
        if not match:
            match = re.search(pattern.replace(r"\s*", ""), joined, flags=re.IGNORECASE)
        if match:
            leftover = (compact[: match.start()] + " " + compact[match.end() :]).strip()
            leftover = re.sub(r"\s+", " ", leftover)
            return True, leftover
    return False, raw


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


class Voice:
    def __init__(self, models_dir: Path, on_text: Callable[[str], None]):
        self.models_dir = Path(models_dir)
        self.on_text = on_text
        self._lock = threading.RLock()
        self._enabled = False
        self._state = "off"
        self._message = ""
        self._level = 0.0
        self._last = ""
        self._generation = 0
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._conversation = False
        self._listen_deadline = 0.0
        self._recognizer = None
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

    def _txt(self, zh: str, en: str) -> str:
        return en if self.lang == "en" else zh

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "enabled": self._enabled,
                "state": self._state,
                "message": self._message,
                "level": float(self._level),
                "last": self._last,
            }

    def enable(self, enabled: bool) -> None:
        with self._lock:
            if enabled and self._enabled:
                return
            self._generation += 1
            generation = self._generation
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
            self._state = "speaking" if speak and payload else "listening"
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
            speaker = self._speaker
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
                self._listen_loop(generation)
            except Exception:
                with self._lock:
                    if self._generation == generation:
                        self._state, self._enabled = "error", False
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
                        self._state = "error"
                        self._message = self._txt("录音中断", "Microphone interrupted")
                break
            if chunk is None:
                time.sleep(0.02)
                continue
            mono = resample_mono(chunk, rate, TARGET_RATE)
            with self._lock:
                self._level = rms_level(mono)
                state = self._state
                conversation = self._conversation
                deadline = self._listen_deadline
            if state in ("thinking", "speaking", "loading", "off", "error"):
                self._reset_pending = True
                continue
            if self._reset_pending:
                self._reset_vad()
            if conversation and deadline and time.time() > deadline:
                with self._lock:
                    self._conversation = False
                    self._state = "waiting"
                    self._message = self._txt("等待唤醒词 Hey superjoker", "Waiting for Hey superjoker")
                continue
            text = self._accept_vad(mono)
            if text and self._still_current(generation):
                self._handle_transcript(text)
        self._close_stream()

    def _handle_transcript(self, text: str) -> None:
        cleaned = "" if text is None else str(text).strip()
        if not cleaned:
            return
        with self._lock:
            if not self._enabled or self._state in ("thinking", "speaking", "off", "loading"):
                return
            conversation = self._conversation
        if conversation and is_end_command(cleaned):
            with self._lock:
                self._conversation = False
                self._state = "waiting"
                self._message = self._txt("已结束对话", "Conversation ended")
                self._last = cleaned
            return
        woke, leftover = detect_wake(cleaned)
        if not conversation:
            if not woke:
                return
            if leftover:
                self._begin_thinking(leftover)
                return
            with self._lock:
                self._conversation = True
                if not self.speak_enabled:
                    self._resume_listening()
                    return
                self._state = "speaking"
                self._message = self._txt("我在", "I'm here")
                self._last = cleaned
                token = self._speak_token + 1
                self._speak_token = token
            worker = threading.Thread(
                target=self._speak_then_listen,
                args=(self._txt("我在", "I'm here"), token),
                name="superjoker-tts",
                daemon=True,
            )
            worker.start()
            return
        command = leftover if woke and leftover else cleaned
        if woke and not leftover:
            return
        self._begin_thinking(command)

    def _begin_thinking(self, text: str) -> None:
        with self._lock:
            self._conversation = True
            self._state = "thinking"
            self._message = text
            self._last = text
        try:
            self.on_text(text)
        except Exception:
            with self._lock:
                self._state = "listening"
                self._message = self._txt("答复启动失败", "Could not start the reply")
                self._listen_deadline = time.time() + CONVERSATION_TIMEOUT

    def _speak_then_listen(self, text: str, token: int) -> None:
        try:
            self._speak(text, token)
        except Exception:
            pass
        with self._lock:
            if token != self._speak_token or not self._enabled:
                return
        time.sleep(.18)
        with self._lock:
            if self._speak_token == token:
                self._resume_listening()

    def _resume_listening(self) -> None:
        with self._lock:
            if not self._enabled:
                return
            if self._conversation:
                self._state = "listening"
                self._message = self._txt("请讲", "Go ahead")
                self._listen_deadline = time.time() + CONVERSATION_TIMEOUT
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
        stream.start()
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
                return
            plain = re.sub(r"<[^>]+>", "", str(text))
            self._select_voice(speaker, plain)
            if hasattr(speaker, "Speak"):
                speaker.Speak(plain[:4000], 17)
                while True:
                    with self._lock:
                        if token != self._speak_token:
                            self._stop_speaker(speaker)
                            return
                    status = getattr(getattr(speaker, "Status", None), "RunningState", 1)
                    if status == 1:
                        break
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
