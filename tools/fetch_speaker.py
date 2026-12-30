"""Explicit, hash-verified install of the optional Kokoro English/Mandarin voice."""
from __future__ import annotations

import os
from pathlib import Path

from tools.archive_pack import VerifiedPack

PACK = "kokoro-multi-lang-v1_0"
URL = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/{PACK}.tar.bz2"
SIZE = 349894751
SHA = "554078e536e7f426be00f3bda601307dbc26b3baa3607af962abe61fe167c25c"
# sherpa-onnx 2.x uses lexicons directly. No eSpeak binary or data required.
FILES = {
    "model.onnx": (325560556, "b40f62b166ac8164b0627ef48a0b358eda0985e272fb03ef5252e7206305da11"),
    "voices.bin": (28200960, "1c5a5b983d3d50d8586d437a51f3faa2da7919ce76a013c081e65671a3447c29"),
    "tokens.txt": (687, "6ebb6bb288f20f3ae8d004d3c2ca27697da27c037d75e81a60e2a6a663f95425"),
    "lexicon-gb-en.txt": (6366635, "c4cbb37316f62210dff52718a7afcaae24f50c032cc75ab47ae67b831d1049e7"),
    "lexicon-zh.txt": (2367843, "5d099518aaa253253f4d65ea4a7d09cda204102fa2a44f929babc2ec3da3725c"),
    "date-zh.fst": (59154, "eb8aa079ae3cb81d8f4404992f39d61a0cb990947512b5b8d1e54d1f6980e718"),
    "phone-zh.fst": (88630, "1ac2b6fa56b1442320c4de7db08353bab8963a2b57f365eebcdd3a2d3562f8d7"),
    "number-zh.fst": (64482, "743f402181fcfebf76cc2f0546b71fa26476e626fbe4e460fb7b4c3a7a8bd5bd"),
    "LICENSE": (11358, "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"),
}


def directory() -> Path:
    root = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    return root / "Superjoker" / "Speech" / PACK


def package():
    return VerifiedPack(PACK, URL, SIZE, SHA, FILES)


def ready(folder, full=False):
    return package().ready(folder, full)


def install(folder, report=lambda pct: None, cancelled=lambda: False, *, archive=None):
    package().install(folder, report, cancelled, archive=archive)


if __name__ == "__main__":
    install(directory())
    print("Local speech pack verified.")
