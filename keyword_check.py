"""Ask a small local acoustic model to confirm a likely, isolated wake mishearing.

No transcript from this rescue path is dispatched as a command. A name heard in
the middle of a sentence is ignored, even if the acoustic model found it.
"""
from __future__ import annotations
import re
from pathlib import Path

from tools import fetch_keyword as pack

PHONEMES = Path(__file__).resolve().parent / "hud" / "voice" / "wake.txt"
# The missing final /r/ is common in UK English. Precise command parsing is
# separate: these weak candidates never carry an instruction.
_EN = re.compile(r"(?:hey|hi|hay|hei|hy|ey|he|h|t|ta|a|e|嘿e?|嗨|黑)?superj[a-z]{2,7}", re.I)
_ZH = re.compile(r"[嘿嗨黑可][\u3400-\u9fff]?[超潮好耗][级极几][小笑][丑臭]")
_SEP = re.compile(r"[\s，。！？、,.'!?;；:：…~—–\-_/]+")


def load(root):
    folder = pack.directory(root)
    if not pack.MODEL.ready(folder, full=True) or not PHONEMES.is_file():
        return None
    import sherpa_onnx as so
    return so.KeywordSpotter(
        tokens=str(folder / "tokens.txt"), keywords_file=str(PHONEMES),
        encoder=str(folder / pack.ENC), decoder=str(folder / pack.DEC),
        joiner=str(folder / pack.JOIN), keywords_score=1.35,
        keywords_threshold=.2, max_active_paths=8, num_threads=1)


def confirms(engine, segment, transcript) -> bool:
    if not engine or len(segment) > 3.5 * 16000:
        return False
    compact = _SEP.sub("", transcript)
    if _EN.fullmatch(compact):
        if compact.casefold().endswith(("joke", "jokes", "jokers", "job", "jobs", "joint")):
            return False
        english = True
    elif _ZH.fullmatch(compact):
        english = False
    else:
        return False
    import numpy as np
    stream = engine.create_stream()
    stream.accept_waveform(16000, np.pad(np.asarray(segment, dtype="float32"), (0, 9600)))
    stream.input_finished()
    while engine.is_ready(stream):
        engine.decode_stream(stream)
        # Retrieve both fields once. The native method consumes a detection.
        result = engine.keyword_spotter.get_result(stream)
        if not result.keyword:
            continue
        stamps = result.timestamps
        if not stamps or not 0 <= stamps[0] <= .95:
            return False
        return result.keyword.startswith(("EN", "UK") if english else "ZH")
    return False