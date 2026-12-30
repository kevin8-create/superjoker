"""In-memory local narration. One synthesis producer, an interruptible PCM sink."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, wait
import os
from pathlib import Path
import re
import threading
import wave

from tools import fetch_speaker

ZH_VOICE = 49  # zm_yunjian
EN_VOICE = 26  # bm_george
RATE = 24000
HAN = re.compile(r"[\u3400-\u9fff]")
ACK = {"我在": "zh", "I'm here": "en"}
PROMPTS = Path(__file__).resolve().parent / "hud" / "voice"
STYLES = ("butler", "natural", "system")


def spoken_text(text: str) -> str:
    """Read the visible answer, skip code blocks, links, formatting and markup."""
    value = str(text or "")
    value = re.sub(r"\x60\x60\x60[\s\S]*?(?:\x60\x60\x60|$)", " ", value)
    value = re.sub(r"!?\[([^\]\n]+)\]\([^)\n]+\)", r"\1", value)
    value = re.sub(r"https?://[^\s，。！？]+|<[^>\n]+>", " ", value)
    value = re.sub(r"(?m)^[ \t]*(?:#+|[-*>•])\s+", "", value)
    value = re.sub(r"[\x60*_~|]+", " ", value)
    value = re.sub(r"\bsuperjoker\b", "Super Joker", value, flags=re.I)
    value = re.sub(r"\bdeepseek\b", "Deep Seek", value, flags=re.I)
    value = re.sub(r"([a-zA-Z])([\u3400-\u9fff])", r"\1 \2", value)
    value = re.sub(r"([\u3400-\u9fff])([a-zA-Z])", r"\1 \2", value)
    return re.sub(r"[ \t]+", " ", value).strip()


def phrases(text: str):
    # Avoid splitting decimals/times or leaving punctuation as a separate utterance.
    parts = re.split(r"(?<=[。！？!?；;])\s*|(?<=\.)\s+|\n+", spoken_text(text))
    for part in parts:
        part = part.strip()
        while part:
            limit = 26 if HAN.search(part[:50]) else 115
            if len(part) > limit:
                marks = [m.end() for m in re.finditer(r"[，,、]|(?<!\d)[：:]|\s+", part[:limit])]
                index = marks[-1] if marks and marks[-1] >= limit // 3 else limit
                # Keep adjacent English syllables and numerical tokens together.
                join = re.match(r"[A-Za-z0-9.:/%°：-]{1,30}", part[index:])
                if join and re.search(r"[A-Za-z0-9.:/：-]$", part[:index]):
                    index += join.end()
                if index < len(part) and part[index] in "。！？,.!?，；;":
                    index += 1
            else:
                index = len(part)
            chunk, part = part[:index].strip(), part[index:].strip()
            if re.search(r"[A-Za-z0-9\u3400-\u9fff]", chunk):
                yield chunk


_SMALL = ("zero one two three four five six seven eight nine ten eleven twelve "
          "thirteen fourteen fifteen sixteen seventeen eighteen nineteen").split()
_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
_DAYS = ("_ first second third fourth fifth sixth seventh eighth ninth tenth eleventh "
         "twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth").split()


def _cardinal(n):
    if n < 20:
        return _SMALL[n]
    if n < 100:
        return _TENS[n // 10] + (" " + _SMALL[n % 10] if n % 10 else "")
    for scale, word in ((10**12, "trillion"), (10**9, "billion"), (10**6, "million"),
                        (1000, "thousand"), (100, "hundred")):
        if n >= scale:
            count, rest = divmod(n, scale)
            joiner = " and " if rest < 100 else " "
            return _cardinal(count) + " " + word + (joiner + _cardinal(rest) if rest else "")


def _english(text):
    # The included language-independent FSTs otherwise read English digits in Mandarin.
    def date(m):
        month, day = int(m[2]), int(m[3])
        months = "January February March April May June July August September October November December".split()
        if 1 <= month <= 12 and 1 <= day <= 31:
            ord_day = _DAYS[day] if day <= 20 else "thirtieth" if day == 30 else (
                _TENS[day // 10] + " " + _DAYS[day % 10])
            return f"{months[month-1]} {ord_day}, {m[1]}"
        return m[0]

    def clock(m):
        hour, minute = int(m[1]), int(m[2])
        prefix = _cardinal(hour % 12 or 12)
        minutes = ((" oh " if minute < 10 else " ") + _cardinal(minute)) if minute else ""
        seconds = (" and " + _cardinal(int(m[3])) + " seconds") if m[3] else ""
        return prefix + minutes + seconds + (" A M" if hour < 12 else " P M")

    def number(m):
        whole, _, decimal = m[0].partition(".")
        digits = lambda s: " ".join(_SMALL[int(d)] for d in s)
        base = digits(whole) if len(whole) > 15 or whole.startswith("0") else _cardinal(int(whole))
        return base + (" point " + digits(decimal) if decimal else "")

    text = text.replace("’", "'")
    text = re.sub(r"\b(today|tomorrow|yesterday)'s\b", r"\1s", text, flags=re.I)
    text = re.sub(r"\b(\d{4})-(\d{2})-(\d{2})\b", date, text)
    text = re.sub(r"\b([01]?\d|2[0-3]):([0-5]\d)(?::([0-5]\d))?\b(?!\s*[ap]\.?m\.?\b)", clock, text, flags=re.I)
    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", text)
    text = re.sub(r"(?<!\w)-(?=\d)", "minus ", text)
    text = re.sub(r"\d+(?:\.\d+)?", number, text)
    text = re.sub(r"\b(API|CPU|GPU|USB|XML|PDF|MCP|SSD|URL|RGB)\b", lambda m: " ".join(m[0]), text)
    return text.replace("°C", " degrees Celsius").replace("°", " degrees").replace("%", " percent")


def pronunciation(text: str, lang: str) -> tuple[str, int]:
    zh = HAN.search(text) is not None or (lang == "zh" and not re.search("[A-Za-z]", text))
    if zh:
        def clock(match):
            h, m = int(match[1]), int(match[2])
            if match[3]:
                return f"{h}点{m}分{int(match[3])}秒"
            return f"{h}点" + (f"{m}分" if m else "整")
        text = re.sub(r"(?<![\d:：])([01]?\d|2[0-3])[:：]([0-5]\d)(?:[:：]([0-5]\d))?(?![\d:：])", clock, text)
        text = re.sub(r"([+-]?\d+(?:\.\d+)?)\s*[%％]", r"百分之\1", text)
        text = text.replace("°C", "摄氏度").replace("℃", "摄氏度").replace("°", "度")
    else:
        text = _english(text)
    if not text.endswith(tuple("。！？，,.?!;；:：")):
        text += "。" if zh else "."
    return text, ZH_VOICE if zh else EN_VOICE


def finish_pcm(samples, rate=RATE, style="butler"):
    """Small parallel reflections, restrained warmth and consistent phrase loudness."""
    import numpy as np
    a = np.asarray(samples, dtype=np.float32).reshape(-1)
    if not len(a) or not np.isfinite(a).all() or np.max(np.abs(a)) < 1e-5:
        raise ValueError("Empty speech")
    a = a - np.mean(a)
    if style == "butler":
        # Broad low shelf and a quiet pair of early reflections. No formant shifting.
        window = np.hanning(2 * round(rate * .0017) + 1).astype("float32")
        warm = np.convolve(a, window / np.sum(window), "same")
        if warm.shape == a.shape:
            a = a + .17 * warm
        a = np.pad(a, (0, round(.045 * rate)))
        dry = a.copy()
        for seconds, gain in ((.011, .052), (.026, -.036), (.041, .023)):
            d = max(1, round(rate * seconds))
            a[d:] += gain * dry[:-d]
    rms = float(np.sqrt(np.mean(a * a)))
    a *= min(2.4, .117 / max(.00001, rms), .94 / float(np.max(np.abs(a))))
    a = np.tanh(a * 1.1).astype("float32")
    fade = min(round(.004 * rate), len(a) // 2)
    if fade:
        ramp = np.linspace(0, 1, fade)
        a[:fade] *= ramp
        a[-fade:] *= ramp[::-1]
    return np.pad(a, (round(rate * .024), round(rate * .115))).astype("float32")


def _model(folder: Path):
    import sherpa_onnx as so
    def paths(*names):
        return ",".join(str(folder / n) for n in names)
    if not fetch_speaker.ready(folder, full=True):
        raise ValueError("The local voice pack could not be verified")
    model = so.OfflineTtsKokoroModelConfig(
        model=paths("model.onnx"), voices=paths("voices.bin"), tokens=paths("tokens.txt"),
        lexicon=paths("lexicon-gb-en.txt", "lexicon-zh.txt"))
    config = so.OfflineTtsConfig(
        model=so.OfflineTtsModelConfig(kokoro=model, num_threads=min(6, max(1, (os.cpu_count() or 4) // 2)),
                                       provider="cpu", debug=False),
        rule_fsts=paths("date-zh.fst", "phone-zh.fst", "number-zh.fst"))
    if not config.validate():
        raise ValueError("Invalid speech model configuration")
    return so.OfflineTts(config)


class Narrator:
    """Async preloading never opens an audio device. Only fixed phrases are cached."""
    def __init__(self, folder=None):
        self.folder = Path(folder) if folder else fetch_speaker.directory()
        self._model = None
        self._guard = threading.Lock()
        self._warm = None

    def _ready_model(self):
        if self._model is None:
            self._model = _model(self.folder)
        return self._model

    def preload(self):
        if self._model is not None or (self._warm and self._warm.is_alive()):
            return
        def warm():
            try:
                with self._guard:
                    self._ready_model()
            except Exception:
                pass  # The user can still use Windows voices.
        self._warm = threading.Thread(target=warm, name="superjoker-voice-warm", daemon=True)
        self._warm.start()

    def generate(self, text, lang, style, active=lambda: True):
        value, sid = pronunciation(text, lang)
        with self._guard:
            if not active():
                return None
            model = self._ready_model()
            if not active():
                return None
            audio = model.generate(value, sid=sid, speed=.98 if style == "butler" else 1.0,
                                   callback=lambda _a, _p: int(active()))
        if active():
            return finish_pcm(audio.samples, audio.sample_rate, style), int(audio.sample_rate)

    @staticmethod
    def prompt(text, style):
        import numpy as np
        with wave.open(str(PROMPTS / (ACK[text] + "-" + style + ".wav")), "rb") as f:
            if (f.getnchannels(), f.getframerate(), f.getsampwidth()) != (1, RATE, 2):
                raise ValueError("Invalid prompt")
            pcm = np.frombuffer(f.readframes(3 * RATE), dtype="<i2").astype("float32") / 32768
        return pcm, RATE

    def render(self, text, lang, style, active):
        if text in ACK and active():
            try:
                yield self.prompt(text, style)
                return
            except (OSError, KeyError, wave.Error, ValueError):
                pass
        segments = iter(phrases(text))
        first = next(segments, None)
        if not first or not active():
            return
        # One phrase ahead limits memory while hiding most CPU inference behind playback.
        pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="superjoker-narrate")
        try:
            future = pool.submit(self.generate, first, lang, style, active)
            while active():
                if not wait((future,), timeout=.03).done:
                    continue
                block = future.result()
                if block is None or not active():
                    return
                next_text = next(segments, None)
                if next_text:
                    future = pool.submit(self.generate, next_text, lang, style, active)
                yield block
                if not next_text:
                    return
        finally:
            pool.shutdown(wait=False, cancel_futures=True)


def play_pcm(blocks, active, report, device=None):
    """Write in 25 ms chunks and report the actual waveform, never microphone echo."""
    import numpy as np
    if device is None:
        import sounddevice as device
    stream = None
    done = False
    try:
        for samples, rate in blocks:
            if not active():
                return
            if stream is None:
                info = device.query_devices(kind="output")
                hz = int(info.get("default_samplerate", 0) or rate)
                channels = 1
                try:
                    device.check_output_settings(samplerate=hz, channels=1, dtype="float32")
                except Exception:
                    channels = 2
                stream = device.OutputStream(samplerate=hz, channels=channels, dtype="float32",
                                             latency="low", blocksize=0)
                stream.start()
            mono = np.asarray(samples, dtype=np.float32).reshape(-1)
            if rate != hz and len(mono):
                mono = np.interp(np.arange(round(len(mono) * hz / rate)) * rate / hz,
                                 np.arange(len(mono)), mono).astype("float32")
            step = max(1, round(hz * .025))
            for start in range(0, len(mono), step):
                if not active():
                    return
                part = mono[start:start + step]
                block = part[:, None] if channels == 1 else np.repeat(part[:, None], channels, axis=1)
                stream.write(block)
                report(min(1., float(np.sqrt(np.mean(part * part))) * 5.2))
            report(0.)
        if stream is None and active():
            raise ValueError("No speech was produced")
        done = True
    finally:
        try:
            report(0.)
            if hasattr(blocks, "close"):
                blocks.close()
        finally:
            if stream is not None:
                try:
                    if done and active():
                        stream.stop()
                    else:
                        stream.abort()
                finally:
                    stream.close()
