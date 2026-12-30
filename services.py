"""Weather, device stats, and reminder helpers. Network only for Open-Meteo."""

from __future__ import annotations

import threading
import time
from datetime import datetime
from typing import Any
from urllib.parse import urlparse

CITY_COORDS = {
    "南京": (32.0603, 118.7969),
    "苏州": (31.2989, 120.5853),
    "上海": (31.2304, 121.4737),
    "北京": (39.9042, 116.4074),
    "nanjing": (32.0603, 118.7969),
    "suzhou": (31.2989, 120.5853),
    "shanghai": (31.2304, 121.4737),
    "beijing": (39.9042, 116.4074),
}
CITY_LABELS = {
    "南京": ("南京", "Nanjing"),
    "苏州": ("苏州", "Suzhou"),
    "上海": ("上海", "Shanghai"),
    "北京": ("北京", "Beijing"),
    "nanjing": ("南京", "Nanjing"),
    "suzhou": ("苏州", "Suzhou"),
    "shanghai": ("上海", "Shanghai"),
    "beijing": ("北京", "Beijing"),
}
WEATHER_CODES = {
    0: ("晴", "Clear"),
    1: ("大致晴朗", "Mainly clear"),
    2: ("多云", "Partly cloudy"),
    3: ("阴", "Overcast"),
    45: ("雾", "Fog"),
    48: ("雾凇", "Rime fog"),
    51: ("小毛毛雨", "Light drizzle"),
    53: ("毛毛雨", "Drizzle"),
    55: ("大毛毛雨", "Dense drizzle"),
    56: ("冻毛毛雨", "Freezing drizzle"),
    57: ("强冻毛毛雨", "Dense freezing drizzle"),
    61: ("小雨", "Slight rain"),
    63: ("中雨", "Rain"),
    65: ("大雨", "Heavy rain"),
    66: ("冻雨", "Freezing rain"),
    67: ("强冻雨", "Heavy freezing rain"),
    71: ("小雪", "Slight snow"),
    73: ("中雪", "Snow"),
    75: ("大雪", "Heavy snow"),
    77: ("雪粒", "Snow grains"),
    80: ("小阵雨", "Slight showers"),
    81: ("阵雨", "Showers"),
    82: ("强阵雨", "Violent showers"),
    85: ("小阵雪", "Slight snow showers"),
    86: ("强阵雪", "Heavy snow showers"),
    95: ("雷雨", "Thunderstorm"),
    96: ("雷雨伴冰雹", "Thunderstorm with hail"),
    99: ("强雷雨伴冰雹", "Heavy thunderstorm with hail"),
}
CACHE_SECONDS = 20 * 60
RETRY_SECONDS = 60
GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"


def localize_city(city: str, lang: str) -> str:
    pair = CITY_LABELS.get(city) or CITY_LABELS.get(str(city).lower())
    if not pair:
        return city
    return pair[1] if lang == "en" else pair[0]


class RuntimeServices:
    def __init__(self, store, lang_getter=None):
        self._store = store
        self._lang_getter = lang_getter
        self._lock = threading.RLock()
        self._weather = None
        self._weather_error = ""
        self._weather_at = 0.0
        self._weather_city = ""
        self._want_city = (store.snapshot().get("settings") or {}).get("city") or "南京"
        self._fetch_id = 0
        self._refreshing = False
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._stats = {}
        self._prev_net = None
        self._prev_net_at = 0.0

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="sj-weather", daemon=True)
        self._thread.start()
        threading.Thread(target=self._stats_loop, name="sj-stats", daemon=True).start()

    def _stats_loop(self):
        # psutil measures between calls on the same thread. JS bridge calls use new threads.
        while not self._stop.is_set():
            self._stats = self.system_stats()
            self._stop.wait(1.25)

    def close(self) -> None:
        self._stop.set()

    def snapshot_extra(self) -> dict[str, Any]:
        city = (self._store.snapshot().get("settings") or {}).get("city") or "南京"
        lang = self._lang()
        with self._lock:
            if city != self._want_city:
                self._want_city = city
                if city != self._weather_city:
                    self._weather = None
                    self._weather_error = ""
                    self._fetch_id += 1
            elif city != self._weather_city:
                self._weather = None
                self._weather_error = ""
            weather = dict(self._weather) if self._weather else None
            error = self._weather_error
            stale = city != self._weather_city or (time.time() - self._weather_at) > CACHE_SECONDS
            failed = bool(self._weather_error) and (time.time() - self._weather_at) > RETRY_SECONDS
        if (stale or failed) and not self._refreshing:
            if self._thread and self._thread.is_alive():
                threading.Thread(target=self.refresh_weather, name="sj-weather-once", daemon=True).start()
            else:
                self.refresh_weather()
                with self._lock:
                    weather = dict(self._weather) if self._weather else None
                    error = self._weather_error
        if weather:
            weather = self._present(weather, lang)
        if error and lang == "en" and error == "天气暂时不可用":
            error = "Weather is unavailable"
        elif error and lang != "en" and error == "Weather is unavailable":
            error = "天气暂时不可用"
        return {
            "system": self._stats or self.system_stats(),
            "weather": weather,
            "weatherError": error,
            "reminder": self.due_reminder(),
        }

    def refresh_weather(self) -> None:
        city = (self._store.snapshot().get("settings") or {}).get("city") or "南京"
        with self._lock:
            if self._refreshing:
                return
            self._refreshing = True
            self._fetch_id += 1
            fetch_id = self._fetch_id
        try:
            lat, lon = self._coords(city)
            data = self._forecast(lat, lon)
            data["city"] = city
            data["lat"] = lat
            data["lon"] = lon
            data["source"] = "Open-Meteo"
            with self._lock:
                current = (self._store.snapshot().get("settings") or {}).get("city") or "南京"
                if fetch_id != self._fetch_id or current != city:
                    return
                self._weather = data
                self._weather_error = ""
                self._weather_at = time.time()
                self._weather_city = city
        except Exception:
            with self._lock:
                current = (self._store.snapshot().get("settings") or {}).get("city") or "南京"
                if fetch_id != self._fetch_id or current != city:
                    return
                self._weather = None
                self._weather_error = "天气暂时不可用" if self._lang() == "zh" else "Weather is unavailable"
                self._weather_at = time.time()
                self._weather_city = city
        finally:
            with self._lock:
                self._refreshing = False

    def system_stats(self) -> dict[str, Any]:
        cpu = memory = battery = None
        net = 0.0
        try:
            import psutil

            cpu = float(psutil.cpu_percent(interval=None))
            memory = float(psutil.virtual_memory().percent)
            batt = psutil.sensors_battery()
            battery = None if batt is None else float(batt.percent)
            counters = psutil.net_io_counters()
            now = time.time()
            total = float(counters.bytes_sent + counters.bytes_recv)
            if self._prev_net is not None and now > self._prev_net_at:
                net = max(0.0, (total - self._prev_net) / (now - self._prev_net_at) / (1024 * 1024))
            self._prev_net = total
            self._prev_net_at = now
        except Exception:
            pass
        return {"cpu": cpu, "memory": memory, "battery": battery, "net": round(net, 3)}

    def due_reminder(self) -> dict[str, Any] | None:
        now = datetime.now()
        stamp = now.strftime("%H:%M")
        today = now.strftime("%Y-%m-%d")
        due: list[tuple[str, dict[str, Any], str]] = []
        for item in self._store.snapshot().get("tasks") or []:
            time_text = str(item.get("time") or "")
            if item.get("done") or item.get("dismissed") or item.get("date") != today or not time_text:
                continue
            # Fire at the scheduled minute and keep showing if that minute was missed.
            if time_text > stamp:
                continue
            key = f"{item.get('id')}:{today}:{time_text}"
            due.append((time_text, item, key))
        if not due:
            return None
        due.sort(key=lambda row: row[0])
        time_text, item, key = due[0]
        return {"id": item.get("id"), "title": item.get("title"), "time": time_text, "key": key}

    def dismiss_reminder(self, key: str) -> None:
        if not key:
            return
        for task in self._store.snapshot().get("tasks") or []:
            if f"{task.get('id')}:{task.get('date')}:{task.get('time')}" == key:
                self._store.change("task_dismiss", {"id": task["id"], "key": key})
                return

    def _coords(self, city: str) -> tuple[float, float]:
        known = CITY_COORDS.get(city) or CITY_COORDS.get(city.lower())
        if known:
            return known
        payload = self._get_json(
            GEOCODE_URL,
            {"name": city, "count": 1, "language": "en" if self._lang() == "en" else "zh"},
        )
        results = payload.get("results") or []
        if not results:
            raise RuntimeError("city not found")
        return float(results[0]["latitude"]), float(results[0]["longitude"])

    def _forecast(self, lat: float, lon: float) -> dict[str, Any]:
        params = {
            "latitude": lat,
            "longitude": lon,
            "current": "temperature_2m,weather_code",
            "daily": "temperature_2m_max,temperature_2m_min,sunrise,sunset",
            "hourly": "temperature_2m",
            "timezone": "auto",
            "forecast_days": 2,
        }
        raw = self._get_json(FORECAST_URL, params)
        current = raw.get("current") or {}
        daily = raw.get("daily") or {}
        hourly = raw.get("hourly") or {}
        code = int(current.get("weather_code") or 0)
        desc_zh, desc_en = WEATHER_CODES.get(code, ("未知", "Unknown"))
        hours = list(hourly.get("time") or [])
        temps = list(hourly.get("temperature_2m") or [])
        current_time = str(current.get("time") or "")
        start = 0
        if current_time:
            hour_key = current_time[:13] + ":00" if len(current_time) >= 13 else current_time
            for index, stamp in enumerate(hours):
                if str(stamp) >= hour_key:
                    start = index
                    break
        picked: list[float] = []
        labels: list[str] = []
        for offset in range(5):
            idx = start + offset * 3
            if idx < len(temps) and temps[idx] is not None:
                picked.append(float(temps[idx]))
                stamp = str(hours[idx]) if idx < len(hours) else ""
                labels.append((stamp[-5:] if len(stamp) >= 5 else stamp) or "")
        sunrise_raw = (daily.get("sunrise") or [None])[0]
        sunset_raw = (daily.get("sunset") or [None])[0]
        low = (daily.get("temperature_2m_min") or [None])[0]
        high = (daily.get("temperature_2m_max") or [None])[0]
        return {
            "temp": current.get("temperature_2m"),
            "low": low,
            "high": high,
            "code": code,
            "descZh": desc_zh,
            "descEn": desc_en,
            "desc": desc_zh,
            "sunrise": str(sunrise_raw)[-5:] if sunrise_raw else None,
            "sunset": str(sunset_raw)[-5:] if sunset_raw else None,
            "hourly": picked,
            "hours": labels,
        }

    def _present(self, weather: dict[str, Any], lang: str) -> dict[str, Any]:
        shown = dict(weather)
        shown["city"] = localize_city(str(weather.get("city") or ""), lang)
        shown["desc"] = weather.get("descEn") if lang == "en" else weather.get("descZh") or weather.get("desc")
        return shown

    def _get_json(self, url: str, params: dict[str, Any]) -> dict[str, Any]:
        host = urlparse(url).hostname or ""
        if host not in ("api.open-meteo.com", "geocoding-api.open-meteo.com"):
            raise RuntimeError("blocked host")
        import requests

        response = requests.get(url, params=params, timeout=(8, 20), allow_redirects=False)
        try:
            if 300 <= response.status_code < 400:
                raise RuntimeError("redirect")
            response.raise_for_status()
            return response.json()
        finally:
            response.close()

    def _loop(self) -> None:
        while not self._stop.is_set():
            self.refresh_weather()
            wait = RETRY_SECONDS if self._weather_error else CACHE_SECONDS
            self._stop.wait(wait)

    def _lang(self) -> str:
        if self._lang_getter:
            return self._lang_getter()
        return (self._store.snapshot().get("settings") or {}).get("lang") or "zh"


class StoreView:
    """Expose weather on snapshots for brain local weather queries."""

    def __init__(self, store, services: RuntimeServices):
        self._store = store
        self._services = services

    def snapshot(self):
        data = self._store.snapshot()
        extra = self._services.snapshot_extra()
        data["weather"] = extra.get("weather")
        return data

    def get_key(self):
        return self._store.get_key()

    def change(self, action, data=None):
        return self._store.change(action, data)

    def append(self, role, content):
        return self._store.append(role, content)

    def append_turn(self, question, answer):
        return self._store.append_turn(question, answer)
