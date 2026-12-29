"""Install optional, externally licensed voice weights, with SHA-256 verification."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import tempfile
from typing import Callable
import requests

BASE = "csukuangfj/"
SENSE = BASE + "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2025-09-09"
VAD = BASE + "sherpa-onnx-silero-vad"
FILES = {
    "tokens.txt": (SENSE, 315894, "f449eb28dc567533d7fa59be34e2abca8784f771850c78a47fb731a31429a1dc"),
    "silero_vad.onnx": (VAD, 643854, "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6"),
    "model.int8.onnx": (SENSE, 237115547, "12ca1a2ae7ecf3e0019ef2822307ee0b5cadc9196569e379b4c4026f8205276d"),
}
SIZE = sum(size for _, size, _ in FILES.values())


def model_directory() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Superjoker" / "Models"


def valid(path: Path, full: bool = True) -> bool:
    _, size, digest = FILES[path.name]
    try:
        if not path.is_file() or path.stat().st_size != size:
            return False
        if not full:
            return True
        with path.open("rb") as source:
            return hashlib.file_digest(source, "sha256").hexdigest() == digest
    except OSError:
        return False


def ready(directory: Path, full: bool = False) -> bool:
    return all(valid(directory / name, full) for name in FILES)


def install(directory: Path, report: Callable[[int], None] = lambda pct: None,
            cancelled: Callable[[], bool] = lambda: False) -> None:
    """Only install three known files. Failed downloads leave existing files in place."""
    directory.mkdir(parents=True, exist_ok=True)
    completed = 0
    for name, (repo, size, digest) in FILES.items():
        dest = directory / name
        if not valid(dest):
            for host in ("huggingface.co", "hf-mirror.com"):
                temp = None
                try:
                    if cancelled():
                        raise InterruptedError
                    url = f"https://{host}/{repo}/resolve/main/{name}"
                    with requests.get(url, stream=True, timeout=(9, 38)) as response:
                        response.raise_for_status()
                        if not response.url.startswith("https://"):
                            raise ValueError("An HTTPS download is required")
                        hasher = hashlib.sha256()
                        total = 0
                        with tempfile.NamedTemporaryFile(dir=directory, suffix=".part", delete=False) as output:
                            temp = Path(output.name)
                            for chunk in response.iter_content(256 * 1024):
                                if cancelled():
                                    raise InterruptedError
                                total += len(chunk)
                                if total > size:
                                    raise ValueError("Unexpected file size")
                                hasher.update(chunk)
                                output.write(chunk)
                                report(int(100 * (completed + total) / SIZE))
                        if total != size or hasher.hexdigest() != digest:
                            raise ValueError("File integrity check failed")
                        temp.replace(dest)
                        break
                except InterruptedError:
                    raise
                except (OSError, ValueError, requests.RequestException):
                    if host == "hf-mirror.com":
                        raise RuntimeError(f"Unable to verify {name}. Please retry.") from None
                finally:
                    if temp:
                        temp.unlink(missing_ok=True)
        completed += size
        report(int(completed * 100 / SIZE))


if __name__ == "__main__":
    print("Optional speech recognition / 可选本地语音识别")
    print("SenseVoiceSmall · FunASR Model License · https://huggingface.co/FunAudioLLM/SenseVoiceSmall")
    print("Silero VAD · MIT · https://github.com/snakers4/silero-vad")
    install(model_directory(), lambda pct: print(f"\r{pct:3d}%", end="", flush=True))
    print("\nVerified / 校验通过")
