"""Thread-safe local store for superjoker user data."""

from __future__ import annotations

import json
import os
import re
import threading
import time
import uuid
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Any

DEFAULT_SETTINGS = {
    "city": "南京",
    "skin": 0,
    "model": "deepseek-flash",
    "speak": True,
    "voiceStyle": "butler",
    "rings": 3,
    "lang": "zh",
}
ALLOWED_MODELS = ("deepseek-flash", "deepseek-v4-pro")
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MAX_HISTORY = 200
KEY_FILE = "key.dpapi"
DATA_FILE = "store.json"


class Store:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._data_path = self.root / DATA_FILE
        self._key_path = self.root / KEY_FILE
        self._data = self._load()

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "settings": deepcopy(self._data["settings"]),
                "tasks": deepcopy(self._data["tasks"]),
                "memories": deepcopy(self._data["memories"]),
                "history": deepcopy(self._data["history"]),
                "hasKey": self._key_path.is_file() and self._key_path.stat().st_size > 0,
            }

    def change(self, action: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = data or {}
        if not isinstance(payload, dict):
            raise ValueError("data 必须是对象")
        with self._lock:
            previous = deepcopy(self._data)
            if action == "settings":
                try:
                    self._update_settings(payload)
                except Exception:
                    self._data = previous
                    raise
            elif action == "task_add":
                self._task_add(payload)
            elif action == "task_toggle":
                self._task_toggle(payload)
            elif action == "task_dismiss":
                task = self._find_task(payload.get("id"))
                if not task.get("time") or payload.get("key") != f"{task['id']}:{task['date']}:{task['time']}":
                    raise ValueError("Invalid reminder")
                task["dismissed"] = True
            elif action == "task_delete":
                self._task_delete(payload)
            elif action == "memory_add":
                self._memory_add(payload)
            elif action == "memory_delete":
                self._memory_delete(payload)
            elif action == "clear_history":
                self._data["history"] = []
            elif action == "key":
                self._set_key(payload)
            else:
                raise ValueError("不支持的操作")
            if action != "key":
                try:
                    self._persist()
                except Exception:
                    self._data = previous
                    raise
            return self.snapshot()

    def get_key(self) -> str:
        with self._lock:
            if not self._key_path.is_file():
                return ""
            blob = self._key_path.read_bytes()
            if not blob:
                return ""
            try:
                plain = _unprotect(blob)
            except Exception as exc:
                raise RuntimeError("无法读取本机密钥") from exc
            return plain.decode("utf-8")

    def append(self, role: str, content: str) -> None:
        if role not in ("user", "assistant"):
            raise ValueError("role 只能是 user 或 assistant")
        text = "" if content is None else str(content)
        self._append_entries([{"role": role, "content": text}])

    def append_turn(self, question: str, answer: str) -> None:
        self._append_entries([{"role": "user", "content": question},
                              {"role": "assistant", "content": answer}])

    def _append_entries(self, entries: list[dict[str, str]]) -> None:
        with self._lock:
            previous = self._data["history"]
            self._data["history"] = (previous + entries)[-MAX_HISTORY:]
            try:
                self._persist()
            except Exception:
                self._data["history"] = previous
                raise

    def _load(self) -> dict[str, Any]:
        data = {
            "settings": deepcopy(DEFAULT_SETTINGS),
            "tasks": [],
            "memories": [],
            "history": [],
        }
        if not self._data_path.is_file():
            self._atomic_write(self._data_path, _dumps(data))
            return data
        # An I/O error is not evidence of corruption. Never replace unreadable
        # data with an empty profile. Back up malformed bytes before recovery.
        original = self._data_path.read_bytes()
        try:
            raw = json.loads(original.decode("utf-8-sig"))
            if not isinstance(raw, dict):
                raise ValueError("Invalid profile root")
        except ValueError:
            backup = self._data_path.with_name(DATA_FILE + ".corrupt")
            if backup.exists():
                backup = backup.with_name(backup.name + "." + uuid.uuid4().hex)
            with backup.open("xb") as target:
                target.write(original)
                target.flush()
                os.fsync(target.fileno())
            self._atomic_write(self._data_path, _dumps(data))
            return data
        if isinstance(raw, dict):
            settings = raw.get("settings") if isinstance(raw.get("settings"), dict) else {}
            merged = deepcopy(DEFAULT_SETTINGS)
            for key in DEFAULT_SETTINGS:
                if key in settings:
                    merged[key] = settings[key]
            data["settings"] = merged
            if isinstance(raw.get("tasks"), list):
                data["tasks"] = [item for item in raw["tasks"] if isinstance(item, dict)]
            if isinstance(raw.get("memories"), list):
                data["memories"] = [item for item in raw["memories"] if isinstance(item, dict)]
            if isinstance(raw.get("history"), list):
                data["history"] = [
                    item
                    for item in raw["history"]
                    if isinstance(item, dict) and item.get("role") in ("user", "assistant")
                ][-MAX_HISTORY:]
        return data

    def _persist(self) -> None:
        self._atomic_write(self._data_path, _dumps(self._data))

    def _atomic_write(self, path: Path, payload: bytes) -> None:
        tmp = path.with_name(path.name + ".tmp")
        last_error: Exception | None = None
        for attempt in range(6):
            try:
                with open(tmp, "wb") as handle:
                    handle.write(payload)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(tmp, path)
                return
            except PermissionError as exc:
                last_error = exc
                time.sleep(0.04 * (attempt + 1))
            except OSError as exc:
                last_error = exc
                break
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
        raise RuntimeError("无法保存本地数据") from last_error

    def _update_settings(self, payload: dict[str, Any]) -> None:
        unknown = set(payload) - set(DEFAULT_SETTINGS)
        if unknown:
            raise ValueError("包含不允许的设置项")
        settings = self._data["settings"]
        if "city" in payload:
            city = str(payload["city"]).strip()
            if not city or len(city) > 40:
                raise ValueError("城市名称无效")
            settings["city"] = city
        if "skin" in payload:
            skin = payload["skin"]
            if isinstance(skin, bool) or not isinstance(skin, int) or skin < 0 or skin > 4:
                raise ValueError("皮肤编号无效")
            settings["skin"] = skin
        if "model" in payload:
            model = str(payload["model"])
            if model not in ALLOWED_MODELS:
                raise ValueError("模型无效")
            settings["model"] = model
        if "speak" in payload:
            if not isinstance(payload["speak"], bool):
                raise ValueError("语音播报开关无效")
            settings["speak"] = payload["speak"]
        if "voiceStyle" in payload:
            if payload["voiceStyle"] not in ("butler", "natural", "system"):
                raise ValueError("Invalid voice style")
            settings["voiceStyle"] = payload["voiceStyle"]
        if "rings" in payload:
            rings = payload["rings"]
            if isinstance(rings, bool) or not isinstance(rings, int) or rings not in (1, 3):
                raise ValueError("星环数量只能是 1 或 3")
            settings["rings"] = rings
        if "lang" in payload:
            lang = str(payload["lang"])
            if lang not in ("zh", "en"):
                raise ValueError("语言只能是 zh 或 en")
            settings["lang"] = lang

    def _task_add(self, payload: dict[str, Any]) -> None:
        title = str(payload.get("title") or "").strip()
        if not title or len(title) > 80:
            raise ValueError("日程标题无效")
        time_text = str(payload.get("time") or "").strip()
        if time_text and not TIME_RE.match(time_text):
            raise ValueError("时间格式应为 HH:MM")
        date_text = str(payload.get("date") or "").strip()
        if not DATE_RE.match(date_text):
            raise ValueError("日期格式应为 YYYY-MM-DD")
        try:
            datetime.strptime(date_text, "%Y-%m-%d")
        except ValueError as exc:
            raise ValueError("日期无效") from exc
        self._data["tasks"].append(
            {
                "id": uuid.uuid4().hex,
                "title": title,
                "time": time_text,
                "date": date_text,
                "done": False,
            }
        )

    def _task_toggle(self, payload: dict[str, Any]) -> None:
        task = self._find_task(payload.get("id"))
        task["done"] = not bool(task.get("done"))

    def _task_delete(self, payload: dict[str, Any]) -> None:
        task_id = str(payload.get("id") or "")
        before = len(self._data["tasks"])
        self._data["tasks"] = [item for item in self._data["tasks"] if item.get("id") != task_id]
        if len(self._data["tasks"]) == before:
            raise ValueError("找不到这条日程")

    def _memory_add(self, payload: dict[str, Any]) -> None:
        text = str(payload.get("text") or "").strip()
        if not text or len(text) > 200:
            raise ValueError("记忆内容无效")
        self._data["memories"].append({"id": uuid.uuid4().hex, "text": text})

    def _memory_delete(self, payload: dict[str, Any]) -> None:
        mem_id = str(payload.get("id") or "")
        before = len(self._data["memories"])
        self._data["memories"] = [item for item in self._data["memories"] if item.get("id") != mem_id]
        if len(self._data["memories"]) == before:
            raise ValueError("找不到这条记忆")

    def _find_task(self, task_id: Any) -> dict[str, Any]:
        wanted = str(task_id or "")
        for item in self._data["tasks"]:
            if item.get("id") == wanted:
                return item
        raise ValueError("找不到这条日程")

    def _set_key(self, payload: dict[str, Any]) -> None:
        value = payload.get("value")
        if value is None:
            raise ValueError("密钥无效")
        text = str(value).strip()
        if text == "":
            if self._key_path.exists():
                self._key_path.unlink()
            return
        if len(text) > 256:
            raise ValueError("密钥过长")
        blob = _protect(text.encode("utf-8"))
        self._atomic_write(self._key_path, blob)


def _dumps(data: dict[str, Any]) -> bytes:
    return json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")


def _protect(data: bytes) -> bytes:
    import win32crypt

    return win32crypt.CryptProtectData(data, "superjoker", None, None, None, 0)


def _unprotect(blob: bytes) -> bytes:
    import win32crypt

    return win32crypt.CryptUnprotectData(blob, None, None, None, 0)[1]
