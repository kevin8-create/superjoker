"""superjoker reply engine: local commands plus DeepSeek streaming."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from typing import Any, Callable
from urllib.parse import urlparse

import requests

from i18n import lang_of, t

CHAT_URL = "https://api.deepseek.com/chat/completions"
MODELS_URL = "https://api.deepseek.com/models"
ALLOWED_HOST = "api.deepseek.com"
ALLOWED_MODELS = ("deepseek-flash", "deepseek-v4-pro")
TIMEOUT = (10, 60)

CN_NUM = {
    "零": 0,
    "〇": 0,
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
    "十": 10,
}

# After the wake response, a short initial 现 can fall before the first VAD
# frame. Only the standalone time question accepts that missing syllable.
TIME_NOW_RE = re.compile(
    r"^(?:(?:请问|请告诉我)?(?:(?:现在|当前|在)是?)?(?:几点钟?了?|什么时间|当前时间)(?:啊|呀)?"
    r"|(?:please )?(?:what(?:'?s| is) the time|what time is it|current time|time)(?: now| right now)?)[？?]?$", re.I)
AGENDA_RE = re.compile(r"^(今天有什么安排|今日安排|今天的日程|今天日程|today'?s agenda|agenda)[？?]?$", re.I)
MEMORY_LIST_RE = re.compile(r"^(列出记忆|我的记忆|记忆列表|看看记忆|list memories|memories)[？?]?$", re.I)
REMEMBER_RE = re.compile(r"^(请)?记住[:：\s]*(.*)$|^(please )?remember(?:[:\s]+(.*))?$", re.I)
WEATHER_RE = re.compile(r"^(天气|今天天气|天气怎么样|weather|what'?s the weather)[？?]?$", re.I)
# Anchor to an explicit request. Reordering a reminder should never remove
# prepositions or day labels inside the task itself.
_CN_CLOCK = (
    r"(今天|今日|明天|明日)\s*(凌晨|早上|早晨|上午|中午|下午|傍晚|晚上)?\s*"
    r"(\d{1,2}|[零〇一二两三四五六七八九十]{1,3})\s*"
    r"(?:[:：](?=\d{2})|[点时])\s*"
    r"(\d{1,2}|半|一刻|三刻|[零〇一二两三四五六七八九十]{1,3})?\s*分?\s*[,，]?\s*")
_CN_MARK = r"提醒(?:我|一下我)\s*[,，]?\s*"
_CN_PREFIX = r"^(?:请你|请帮我|帮我|麻烦你|麻烦|请|别忘了)?\s*"
REMIND_CN = (re.compile(_CN_PREFIX + _CN_CLOCK + _CN_MARK + r"(.*)$"),
             re.compile(_CN_PREFIX + _CN_MARK + _CN_CLOCK + r"(.*)$"))
_EN_PREFIX = r"^(?:please\s+|kindly\s+)?remind me\s+"
_EN_CLOCK = r"at\s+(\d{1,2})(?::(\d{2}))?\s*([ap]\.?m\.?)?"
_EN_DAY = r"(today|tomorrow)"
_EN_TASK = r"(?:\s+to(?:\s+(.*))?)?"
REMIND_EN = tuple(re.compile(_EN_PREFIX + pattern + "$", re.I) for pattern in (
    _EN_DAY + r"\s+" + _EN_CLOCK + _EN_TASK,
    _EN_CLOCK + r"\s+" + _EN_DAY + _EN_TASK,
    r"to\s+(.+?)\s+" + _EN_DAY + r"\s+" + _EN_CLOCK))
DONE_INDEX_RE = re.compile(r"^(完成第\s*(\d+)\s*条(日程|安排)?|complete task\s*(\d+))$", re.I)
DONE_TITLE_RE = re.compile(r"^(完成\s*(.+)|把\s*(.+?)\s*(标为完成|完成)|complete\s+(.+))$", re.I)


def reply(store: Any, text: str, on_delta: Callable[[str], None] | None, stop_event: Any) -> str:
    lang = lang_of(store)
    user_text = "" if text is None else str(text).strip()
    if not user_text:
        return t(lang, "need_input")

    if _cancelled(stop_event):
        return t(lang, "cancelled")
    local = _local_reply(store, _clean_input(user_text), lang)
    if local is not None:
        _save_turn(store, user_text, local)
        if on_delta:
            on_delta(local)
        return local

    try:
        key = store.get_key() or ""
    except Exception:
        return t(lang, "key_read_fail")

    if not key:
        message = t(lang, "no_key_chat")
        _save_turn(store, user_text, message)
        if on_delta:
            on_delta(message)
        return message

    if _cancelled(stop_event):
        return t(lang, "cancelled")

    try:
        answer = _stream_chat(store, user_text, key, on_delta, stop_event, lang)
    except requests.Timeout:
        return t(lang, "timeout")
    except requests.RequestException:
        return t(lang, "network")
    except _SafeError as exc:
        return str(exc)

    if _cancelled(stop_event):
        return answer or t(lang, "cancelled")
    if answer:
        _save_turn(store, user_text, answer)
    return answer


def test_key(store: Any) -> str:
    lang = lang_of(store)
    try:
        key = store.get_key() or ""
    except Exception:
        return t(lang, "key_read_fail")
    if not key:
        return t(lang, "no_key")
    _assert_official(MODELS_URL)
    try:
        response = requests.get(
            MODELS_URL,
            headers=_headers(key),
            timeout=TIMEOUT,
            allow_redirects=False,
        )
    except requests.Timeout:
        return t(lang, "test_timeout")
    except requests.RequestException:
        return t(lang, "test_fail")
    try:
        if _is_redirect(response):
            return t(lang, "redirect")
        if response.status_code == 200:
            return t(lang, "key_ok")
        return _http_error(response.status_code, lang)
    finally:
        response.close()


def _stream_chat(store, user_text, key, on_delta, stop_event, lang) -> str:
    snap = store.snapshot()
    model = snap.get("settings", {}).get("model") or "deepseek-flash"
    if model not in ALLOWED_MODELS:
        model = "deepseek-flash"
    payload = {
        "model": model,
        "messages": _build_messages(snap, user_text, lang),
        "stream": True,
        "thinking": {"type": "disabled"},
    }
    _assert_official(CHAT_URL)
    response = requests.post(
        CHAT_URL,
        headers=_headers(key),
        json=payload,
        stream=True,
        timeout=TIMEOUT,
        allow_redirects=False,
    )
    try:
        if _is_redirect(response):
            raise _SafeError(t(lang, "redirect"))
        if response.status_code != 200:
            raise _SafeError(_http_error(response.status_code, lang))
        pieces: list[str] = []
        for raw in response.iter_lines(decode_unicode=False):
            if _cancelled(stop_event):
                break
            if not raw:
                continue
            if isinstance(raw, bytes):
                line = raw.decode("utf-8", errors="replace").strip()
            else:
                line = str(raw).strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                obj = json.loads(data)
            except json.JSONDecodeError:
                continue
            choices = obj.get("choices") or []
            if not choices:
                continue
            delta = (choices[0].get("delta") or {}).get("content")
            if not delta:
                continue
            pieces.append(str(delta))
            if on_delta:
                on_delta("".join(pieces))
        if not pieces and not _cancelled(stop_event):
            raise _SafeError(t(lang, "network"))
        return "".join(pieces)
    finally:
        response.close()


def _build_messages(snap: dict[str, Any], user_text: str, lang: str) -> list[dict[str, str]]:
    now = datetime.now()
    today = now.strftime("%Y-%m-%d")
    settings = snap.get("settings") or {}
    tasks = [item for item in snap.get("tasks") or [] if item.get("date") == today]
    memories = snap.get("memories") or []
    history = snap.get("history") or []
    agenda = "; ".join(
        f"{item.get('time') or t(lang, 'untimed')} {item.get('title')}"
        f"{' (' + t(lang, 'done') + ')' if item.get('done') else ''}"
        for item in tasks
    ) or t(lang, "no_agenda")
    memory_text = "; ".join(str(item.get("text") or "") for item in memories[-20:]) or t(lang, "no_memory")
    weather = snap.get("weather")
    weather_text = ""
    if isinstance(weather, dict):
        weather_text = t(
            lang,
            "weather_line",
            city=weather.get("city") or settings.get("city") or "",
            temp=weather.get("temp"),
            desc=weather.get("desc") or "",
            low=weather.get("low"),
            high=weather.get("high"),
        )
    system = (
        t(lang, "system")
        + f" Local time: {now.strftime('%Y-%m-%d %H:%M')}."
        + f" City: {settings.get('city') or '南京'}."
        + f" Today's tasks: {agenda}."
        + f" Memories: {memory_text}."
        + (f" Weather: {weather_text}" if weather_text else "")
    )
    messages = [{"role": "system", "content": system}]
    for item in history[-20:]:
        role = item.get("role")
        content = str(item.get("content") or "")
        if role in ("user", "assistant") and content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": user_text})
    return messages


def _local_reply(store: Any, text: str, lang: str) -> str | None:
    compact = re.sub(r"\s+", "", text)
    if TIME_NOW_RE.match(compact) or TIME_NOW_RE.match(text):
        now = datetime.now()
        date = now.strftime("%Y-%m-%d") if lang == "en" else now.strftime("%Y年%m月%d日")
        return t(lang, "time_now", hm=now.strftime("%H:%M"), date=date)

    if AGENDA_RE.match(compact) or AGENDA_RE.match(text):
        return _format_today(store, lang)

    if MEMORY_LIST_RE.match(compact) or MEMORY_LIST_RE.match(text):
        memories = store.snapshot().get("memories") or []
        if not memories:
            return t(lang, "no_memory")
        lines = [f"{index}. {item.get('text')}" for index, item in enumerate(memories, 1)]
        return t(lang, "memory_head") + "\n" + "\n".join(lines)

    if WEATHER_RE.match(compact) or WEATHER_RE.match(text):
        weather = store.snapshot().get("weather")
        if not isinstance(weather, dict):
            return t(lang, "weather_none")
        return t(
            lang,
            "weather_line",
            city=weather.get("city") or "",
            temp=weather.get("temp"),
            desc=weather.get("desc") or "",
            low=weather.get("low"),
            high=weather.get("high"),
        )

    remembered = REMEMBER_RE.match(text)
    if remembered:
        content = (remembered.group(2) or remembered.group(4) or "").strip()
        if not content.strip(" ：:，,。.!！？?"):
            return t(lang, "empty_memory")
        store.change("memory_add", {"text": content[:200]})
        return t(lang, "remembered", text=content[:200])

    if "提醒" in text:
        for pattern in REMIND_CN:
            match = pattern.fullmatch(text)
            if match:
                if re.search(r"(吗|么|是否|好不好|可以吗)$", compact):
                    return t(lang, "no_reminder")
                return _add_cn_reminder(store, match, lang)
        if re.match(_CN_PREFIX + _CN_MARK, text):
            return t(lang, "reminder_format")
    if re.match(r"^(?:please |kindly )?remind me\b", text, re.I):
        for order, pattern in enumerate(REMIND_EN):
            match = pattern.fullmatch(text)
            if match:
                fields = match.groups()
                if order == 1:
                    fields = (fields[3], *fields[:3], fields[4])
                elif order == 2:
                    fields = (*fields[1:], fields[0])
                return _add_en_reminder(store, fields, lang)
        return t(lang, "reminder_format")

    done_index = DONE_INDEX_RE.match(compact) or DONE_INDEX_RE.match(text)
    if done_index:
        index = int(done_index.group(2) or done_index.group(4))
        return _complete_index(store, index, lang)

    done_title = DONE_TITLE_RE.match(text)
    if done_title:
        title = (done_title.group(2) or done_title.group(3) or done_title.group(5) or "").strip(" 《》\"'")
        if title:
            return _complete_title(store, title, lang)
    return None


def _format_today(store: Any, lang: str) -> str:
    today = datetime.now().strftime("%Y-%m-%d")
    tasks = [item for item in store.snapshot().get("tasks") or [] if item.get("date") == today]
    if not tasks:
        return t(lang, "no_agenda")
    lines = []
    for item in tasks:
        mark = t(lang, "done") if item.get("done") else t(lang, "todo")
        stamp = item.get("time") or t(lang, "untimed")
        lines.append(f"{stamp} {item.get('title')} ({mark})")
    return t(lang, "agenda_head") + "\n" + "\n".join(lines)


def _parse_cn_number(text: str | None) -> int | None:
    if text is None or text == "":
        return None
    if text in ("半", "一刻", "三刻"):
        return {"半": 30, "一刻": 15, "三刻": 45}[text]
    if len(text) == 2 and text[0] in ("零", "〇"):
        return CN_NUM.get(text[1])
    if text.isdigit():
        return int(text)
    if text == "十":
        return 10
    if text.startswith("十"):
        return 10 + CN_NUM.get(text[1:], 0)
    if text.endswith("十") and len(text) == 2:
        return CN_NUM.get(text[0], 0) * 10
    if "十" in text:
        left, right = text.split("十", 1)
        return CN_NUM.get(left, 1) * 10 + CN_NUM.get(right, 0)
    if text in CN_NUM:
        return CN_NUM[text]
    return None


def _add_cn_reminder(store: Any, match: re.Match[str], lang: str) -> str:
    day_word, period, hour_text, minute_text, title = match.groups()
    hour = _parse_cn_number(hour_text)
    minute = _parse_cn_number(minute_text) if minute_text else 0
    if hour is None or minute is None or (period and hour > 12):
        return t(lang, "bad_time")
    if period in ("下午", "傍晚", "晚上") and hour < 12:
        hour += 12
    elif period == "中午" and hour in (1, 2):
        hour += 12
    elif period == "凌晨" and hour == 12:
        hour = 0
    tomorrow = day_word in ("明天", "明日")
    return _save_reminder(store, tomorrow, hour, minute, title, lang, t(lang, "tomorrow" if tomorrow else "today"))


def _add_en_reminder(store: Any, fields: tuple, lang: str) -> str:
    day_word, hour_text, minute_text, ampm, title = fields
    hour = int(hour_text)
    minute = int(minute_text or 0)
    if ampm:
        if not 1 <= hour <= 12:
            return t(lang, "bad_time")
        flag = ampm.lower().replace(".", "")
        if flag == "pm" and hour < 12:
            hour += 12
        if flag == "am" and hour == 12:
            hour = 0
    day_label = t(lang, "tomorrow" if day_word.lower() == "tomorrow" else "today")
    return _save_reminder(store, day_word.lower() == "tomorrow", hour, minute, title, lang, day_label)


def _save_reminder(store, tomorrow: bool, hour: int, minute: int, title: str, lang: str, day_label: str) -> str:
    if hour > 23 or minute > 59 or hour < 0:
        return t(lang, "bad_time")
    day = datetime.now().date() + (timedelta(days=1) if tomorrow else timedelta())
    stamp = f"{hour:02d}:{minute:02d}"
    title = (title or "").strip(" ：:，,。.!！？?")
    if not title or title[:1].isdigit() and re.match(r"^\d+分", title):
        return t(lang, "reminder_format")
    store.change("task_add", {"title": title[:80], "time": stamp, "date": day.strftime("%Y-%m-%d")})
    return t(lang, "reminded", day=day_label, stamp=stamp, title=title[:80])


def _complete_index(store: Any, index: int, lang: str) -> str:
    today = datetime.now().strftime("%Y-%m-%d")
    tasks = [item for item in store.snapshot().get("tasks") or [] if item.get("date") == today]
    if index < 1 or index > len(tasks):
        return t(lang, "no_task")
    task = tasks[index - 1]
    if not task.get("done"):
        store.change("task_toggle", {"id": task["id"]})
    return t(lang, "completed", title=task.get("title"))


def _complete_title(store: Any, title: str, lang: str) -> str:
    today = datetime.now().strftime("%Y-%m-%d")
    tasks = store.snapshot().get("tasks") or []
    matches = [item for item in tasks if title in str(item.get("title") or "") and item.get("date") == today]
    if not matches:
        matches = [item for item in tasks if title in str(item.get("title") or "")]
    if not matches:
        return t(lang, "no_task")
    task = matches[0]
    if not task.get("done"):
        store.change("task_toggle", {"id": task["id"]})
    return t(lang, "completed", title=task.get("title"))


def _save_turn(store: Any, user_text: str, answer: str) -> None:
    if hasattr(store, "append_turn"):
        return store.append_turn(user_text, answer)
    store.append("user", user_text)
    store.append("assistant", answer)


def _headers(key: str) -> dict[str, str]:
    return {"Authorization": "Bearer " + key, "Content-Type": "application/json"}


def _http_error(status: int, lang: str) -> str:
    mapping = {401: "http_401", 402: "http_402", 429: "http_429", 500: "http_5xx", 503: "http_5xx"}
    key = mapping.get(status)
    return t(lang, key) if key else t(lang, "http_other", status=status)


def _is_redirect(response: Any) -> bool:
    return 300 <= int(getattr(response, "status_code", 0) or 0) < 400


def _cancelled(stop_event: Any) -> bool:
    return bool(stop_event is not None and getattr(stop_event, "is_set", lambda: False)())


def _clean_input(text: Any) -> str:
    value = "" if text is None else str(text).strip()
    value = re.sub(r"[。．.！!？?]+$", "", value).strip()
    return value


def _assert_official(url: str) -> None:
    host = urlparse(url).hostname or ""
    if host != ALLOWED_HOST:
        raise _SafeError("拒绝访问非官方接口。")


class _SafeError(Exception):
    pass
