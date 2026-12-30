"""UI and assistant strings for superjoker."""

from __future__ import annotations

STRINGS = {
    "zh": {
        "need_input": "请先输入内容。",
        "cancelled": "已取消。",
        "no_key_chat": "还没有接入 DeepSeek 密钥。你可以先用本地指令，例如「现在几点」「今天有什么安排」「记住……」「列出记忆」。要聊更开放的问题，请在设置里填入密钥。",
        "key_read_fail": "无法读取本机密钥，请重新保存后再试。",
        "timeout": "请求超时，请稍后重试。",
        "network": "网络请求失败，请检查连接后重试。",
        "redirect": "接口返回了重定向，已拒绝跟随。",
        "no_key": "还没有保存密钥。",
        "test_timeout": "测试超时，请稍后重试。",
        "test_fail": "测试失败，请检查网络后重试。",
        "key_ok": "密钥可用。",
        "http_401": "密钥无效或未授权。",
        "http_402": "账户余额不足。",
        "http_429": "请求过于频繁，请稍后再试。",
        "http_5xx": "服务暂时不可用，请稍后重试。",
        "http_other": "服务返回错误（{status}）。",
        "no_reminder": "未添加提醒。",
        "reminder_format": "请说清楚今天或明天、时间和提醒内容。例如，明天八点提醒我开会。",
        "time_now": "现在是 {hm}，{date}。",
        "no_agenda": "今天没有安排。",
        "agenda_head": "今天的安排：",
        "done": "已完成",
        "todo": "未完成",
        "untimed": "未定时",
        "no_memory": "目前还没有长期记忆。",
        "memory_head": "当前记忆：",
        "remembered": "已记住：{text}",
        "empty_memory": "要记住的内容是空的。",
        "bad_time": "这个时间我没法记下来，请换成 24 小时内的时刻。",
        "reminded": "已记下{day} {stamp} 的提醒：{title}",
        "today": "今天",
        "tomorrow": "明天",
        "no_task": "没有找到对应的日程。",
        "completed": "已完成：{title}",
        "weather_none": "暂时没有天气数据。",
        "weather_line": "{city}现在 {temp}°C，{desc}，最低 {low}°，最高 {high}°。来源 Open-Meteo。",
        "system": "你是 superjoker，一个冷静、简洁、略带幽默的桌面助手。请使用中文回答。不要伪称已经执行了电脑操作、发送消息、打开软件或修改系统。你不能直接操作电脑，只能根据已知信息回答，并提醒用户在应用内管理日程和记忆。",
    },
    "en": {
        "need_input": "Please enter a message first.",
        "cancelled": "Cancelled.",
        "no_key_chat": "No DeepSeek key is saved. You can still use local commands such as time, today's agenda, remember..., or list memories. Add a key in Settings for open conversation.",
        "key_read_fail": "Could not read the local key. Save it again and retry.",
        "timeout": "The request timed out. Try again later.",
        "network": "Network request failed. Check the connection and retry.",
        "redirect": "The API returned a redirect, which was refused.",
        "no_key": "No key is saved.",
        "test_timeout": "The key test timed out. Try again later.",
        "test_fail": "The key test failed. Check the network and retry.",
        "key_ok": "The key works.",
        "http_401": "The key is invalid or unauthorized.",
        "http_402": "The account balance is insufficient.",
        "http_429": "Too many requests. Try again later.",
        "http_5xx": "The service is temporarily unavailable.",
        "http_other": "The service returned an error ({status}).",
        "no_reminder": "No reminder was added.",
        "reminder_format": "Include today or tomorrow, a time and a task. Try “Remind me tomorrow at 8 am to study.”",
        "time_now": "It is {hm} on {date}.",
        "no_agenda": "There is nothing scheduled today.",
        "agenda_head": "Today's agenda:",
        "done": "done",
        "todo": "open",
        "untimed": "untimed",
        "no_memory": "There are no saved memories yet.",
        "memory_head": "Memories:",
        "remembered": "Remembered: {text}",
        "empty_memory": "The memory text is empty.",
        "bad_time": "That time is outside a 24-hour clock.",
        "reminded": "Saved a reminder for {day} at {stamp}: {title}",
        "today": "today",
        "tomorrow": "tomorrow",
        "no_task": "No matching task was found.",
        "completed": "Completed: {title}",
        "weather_none": "Weather data is not available yet.",
        "weather_line": "{city} is {temp}°C, {desc}. Low {low}°, high {high}°. Source: Open-Meteo.",
        "system": "You are superjoker, a calm, concise desktop assistant with a light sense of humor. Reply in English. Never claim to have controlled the computer, sent messages, opened apps, or changed the system. You cannot operate the computer; you may only answer from known context and remind the user to manage tasks and memories in the app.",
    },
}


def lang_of(store) -> str:
    try:
        lang = (store.snapshot().get("settings") or {}).get("lang") or "zh"
    except Exception:
        lang = "zh"
    return "en" if lang == "en" else "zh"


def t(lang: str, key: str, **kwargs) -> str:
    table = STRINGS["en" if lang == "en" else "zh"]
    text = table.get(key) or STRINGS["zh"].get(key) or key
    return text.format(**kwargs) if kwargs else text
