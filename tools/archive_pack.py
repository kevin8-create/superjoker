"""Streaming installer for optional SHA-256 pinned, allow-listed data archives."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path, PurePosixPath
import tarfile
import tempfile

import requests


@dataclass(frozen=True)
class VerifiedPack:
    name: str
    url: str
    size: int
    digest: str
    files: dict[str, tuple[int, str]]

    def valid(self, path: Path, full: bool) -> bool:
        try:
            size, digest = self.files[path.name]
            if path.is_symlink() or not path.is_file() or path.stat().st_size != size:
                return False
            if full:
                with path.open("rb") as stream:
                    return hashlib.file_digest(stream, "sha256").hexdigest() == digest
            return True
        except (OSError, KeyError):
            return False


    def ready(self, folder: Path, full: bool = False) -> bool:
        return all(self.valid(folder / name, full) for name in self.files)


    def _download(self, path, report, cancelled):
        with requests.get(self.url, stream=True, timeout=(12, 45)) as response:
            response.raise_for_status()
            if not response.url.startswith("https://"):
                raise ValueError("Expected secure transport")
            with path.open("xb") as out:
                for chunk in response.iter_content(256 * 1024):
                    if cancelled():
                        raise InterruptedError
                    if out.tell() + len(chunk) > self.size:
                        raise ValueError("Unexpected download size")
                    out.write(chunk)
                    report(int(out.tell() * 72 / self.size))
                if out.tell() != self.size:
                    raise ValueError("Incomplete download")


    def _unpack(self, archive: Path, staging: Path, report, cancelled) -> None:
        with archive.open("rb") as source:
            if archive.stat().st_size != self.size or hashlib.file_digest(source, "sha256").hexdigest() != self.digest:
                raise ValueError("Unexpected voice archive")
            source.seek(0)
            # Never use the archive's paths, executable bits or links on the host.
            seen = set()
            with tarfile.open(fileobj=source, mode="r|bz2", bufsize=256 * 1024) as tar:
                for entry in tar:
                    if cancelled():
                        raise InterruptedError
                    name = PurePosixPath(entry.name).name
                    if name not in self.files or entry.name != self.name + "/" + name:
                        continue
                    if not entry.isfile() or entry.size != self.files[name][0] or name in seen:
                        raise ValueError("Unexpected entry")
                    seen.add(name)
                    with tar.extractfile(entry) as src, (staging / name).open("xb") as dst:
                        while chunk := src.read(512 * 1024):
                            if cancelled():
                                raise InterruptedError
                            dst.write(chunk)
                            report(73 + min(25, int(source.tell() * 25 / self.size)))
        if not self.ready(staging, full=True):
            raise ValueError("Incomplete speech model")


    def install(self, folder: Path, report=lambda pct: None, cancelled=lambda: False, *, archive=None):
        if self.ready(folder, full=True):
            report(100)
            return
        if cancelled():
            raise InterruptedError
        folder.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=folder.parent, prefix=".voice-") as temp:
            staging = Path(temp)
            if archive is None:
                archive = staging / "pack.tar.bz2"
                self._download(archive, report, cancelled)
            self._unpack(Path(archive), staging, report, cancelled)
            if cancelled():
                raise InterruptedError
            folder.mkdir(exist_ok=True)
            for name in self.files:
                if not self.valid(folder / name, full=True):
                    (staging / name).replace(folder / name)
            report(100)
