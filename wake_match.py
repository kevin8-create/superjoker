"""Match an addressed wake phrase and preserve the original command exactly.

Use only a closed set of common SenseVoice spellings at the start of a turn.
A quoted or mid-sentence name is not an instruction. A clipped greeting can
recover an isolated exact name, but cannot dispatch an arbitrary command.
"""
from __future__ import annotations
import re

# Width conversion stays one-to-one so match offsets work on the original text.
_HALF = {i: i-0xfee0 for i in range(0xff01, 0xff5f)}
_HALF[0x3000] = 32
_SEP = r"[\s，。！？、,.!?;；:：\"'“”‘’…~—–\-_/]*"
_FILL = rf"(?:[嗯啊呃]|(?:uh|um|well)\b){_SEP}"
_HEY = r"(?:hey|hi|hay|hei|hy|ey|he|h|嘿+(?:ey|e)?|嗨+|黑|你好)"
_NAME = rf"(?:super{_SEP}(?:joker|joger|jokger|juger|jogger|jocker|jokar|joka|jokco|jokor|jokker|jolker|joe{_SEP}ker)|超级{_SEP}(?:小丑|杰克|卓克|纠克|乔克|焦克|joker)|苏泊{_SEP}杰克)"
_ADDRESSED = re.compile(
    rf"^{_SEP}(?:{_FILL})?{_HEY}{_SEP}{_NAME}(?![A-Za-z0-9]){_SEP}",re.I)
# English 'Hey' in very short clips can lose its first consonant. Only
# acknowledge a stand-alone call here. Never send text from this recovery path.
_ISOLATED = re.compile(
    rf"^{_SEP}(?:(?:a|e){_SEP})?(?:super{_SEP}joker|超级{_SEP}小丑){_SEP}$",re.I)
_INTRO = re.compile(rf"^{_SEP}(?:{_HEY}|e|系|气){_SEP}$",re.I)


def is_greeting(text: str) -> bool:
    """A clipped 'hey' is held only as a short-lived flag, never as a recording."""
    return bool(_INTRO.fullmatch(text.translate(_HALF)))


def detect_wake(text: str) -> tuple[bool, str]:
    raw = "" if text is None else str(text).strip()
    normalized = raw.translate(_HALF)
    match = _ADDRESSED.match(normalized)
    if match:
        return True, raw[match.end():].strip()
    if _ISOLATED.fullmatch(normalized):
        return True, ""
    return False, raw
