"""superjoker Windows desktop host. Do not start this module during unit tests."""

from __future__ import annotations

import argparse
import os
import sys
import threading
from pathlib import Path

from brain import reply, test_key
from services import RuntimeServices, StoreView
from store import Store
from voice import Voice
from speaker import Narrator, STYLES

from tools import fetch_models, fetch_speaker, fetch_keyword

APP_DIR = Path(__file__).resolve().parent
HUD_DIR = APP_DIR / "hud"
MODELS_DIR = fetch_models.model_directory()


def user_root() -> Path:
    override = os.environ.get("SJ_TEST_ROOT")
    if override:
        return Path(override)
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "Superjoker" / "UserData"


class JsApi:
    def __init__(self, host: "AppHost"):
        self.__host = host

    def snapshot(self):
        return self.__host.snapshot()

    def change(self, action, data=None):
        return self.__host.change(action, data)

    def send(self, text):
        return self.__host.send(text)

    def test_key(self):
        return self.__host.test_key()

    def interrupt(self):
        return self.__host.interrupt()

    def voice(self, enabled):
        return self.__host.voice(enabled)

    def voice_level(self):
        voice = self.__host.voice_engine.snapshot()
        return {field: voice[field] for field in ("enabled", "level", "outputLevel", "state", "message")}

    def wake_now(self):
        with self.__host._lock:
            return {"ok": not self.__host._busy and self.__host.voice_engine.wake_now()}

    def prepare_voice(self):
        return self.__host.prepare_voice()

    def prepare_speaker(self):
        return self.__host.prepare_speaker()

    def prepare_keyword(self):
        return self.__host.prepare_keyword()

    def widget(self, enabled):
        return self.__host.widget(enabled)

    def show_map(self):
        return {"ok": True}

    def window_action(self, action):
        return self.__host.window_action(action)

    def dismiss_reminder(self, key):
        self.__host.services.dismiss_reminder(str(key or ""))
        return {"ok": True}


class AppHost:
    def __init__(self, widget: bool = False):
        self.store = Store(user_root())
        self.services = RuntimeServices(self.store)
        self.view = StoreView(self.store, self.services)
        self.voice_engine = Voice(MODELS_DIR, self._on_voice_text)
        self.window = None
        self.widget_mode = bool(widget)
        self._lock = threading.RLock()
        self._busy = False
        self._partial = ""
        self._last_reply = ""
        self._error = ""
        self._stop = threading.Event()
        self._worker: threading.Thread | None = None
        self._normal_geom = (1280, 800, 0, 0)
        self._widget_guard = threading.Lock()
        self._fullscreen = False
        self._closing = threading.Event()
        self._model_progress = None
        self._speaker_progress = None
        self._keyword_progress = None
        self._keyword_ready = fetch_keyword.MODEL.ready(fetch_keyword.directory(MODELS_DIR), full=True)
        self._narrator = Narrator()
        self._speaker_ready = fetch_speaker.ready(self._narrator.folder)
        self._models_verified = False
        self._sync_voice(self.store.snapshot()["settings"])

    def _sync_voice(self, settings):
        self.voice_engine.lang = settings.get("lang", "zh")
        self.voice_engine.speak_enabled = bool(settings.get("speak", True))
        choice = settings.get("voiceStyle", "butler")
        self.voice_engine.voice_style = choice if choice in STYLES else "system"
        self.voice_engine.narrator = self._narrator if self._speaker_ready else None

    def start_background(self) -> None:
        self.services.start()

    def snapshot(self):
        base = self.store.snapshot()
        extra = self.services.snapshot_extra()
        voice = self.voice_engine.snapshot()
        lang = (base.get("settings") or {}).get("lang") or "zh"
        self._sync_voice(base["settings"])
        base["modelReady"] = self._models_verified or fetch_models.ready(MODELS_DIR)
        base["modelProgress"] = self._model_progress
        base["speakerProgress"] = self._speaker_progress
        base["voicePackReady"] = self._speaker_ready
        base["keywordProgress"] = self._keyword_progress
        base["keywordReady"] = self._keyword_ready
        base["fullscreen"] = self._fullscreen
        with self._lock:
            busy = self._busy
            partial = self._partial
            last_reply = self._last_reply
            error = self._error
        base.update(extra)
        base["voice"] = voice
        base["busy"] = busy
        base["partial"] = partial
        base["lastReply"] = last_reply
        base["error"] = error
        base["widgetMode"] = self.widget_mode
        return base

    def change(self, action, data=None):
        try:
            if action == "clear_history":
                self.interrupt()
                with self._lock:
                    self._last_reply = self._partial = self._error = ""
            old_city = self.store.snapshot()["settings"].get("city") if action == "settings" else None
            result = self.store.change(str(action), data or {})
            self._sync_voice(result["settings"])
            if action == "settings" and old_city != result["settings"].get("city"):
                threading.Thread(target=self.services.refresh_weather, daemon=True).start()
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def send(self, text):
        message = "" if text is None else str(text).strip()
        if not message:
            return {"ok": False, "error": "empty"}
        with self._lock:
            if self._busy:
                return {"ok": False, "error": "busy"}
            self._busy = True
            self._partial = ""
            self._error = ""
            self._stop = stop = threading.Event()
        worker = threading.Thread(target=self._run_reply, args=(message, stop), daemon=True)
        self._worker = worker
        worker.start()
        return {"ok": True}

    def test_key(self):
        try:
            return {"ok": True, "message": test_key(self.view)}
        except Exception:
            return {"ok": False, "error": "test failed"}

    def interrupt(self):
        with self._lock:
            self._stop.set()
            self._stop = threading.Event()
            self._partial = ""
            self._busy = False
            self.voice_engine.interrupt()
        return {"ok": True}

    def prepare_voice(self):
        # Explicit download request. Completion never activates a microphone.
        lang = self.voice_engine.lang
        with self._lock:
            if self._model_progress is not None:
                return {"ok": False, "error": "busy"}
            self._model_progress = 0
            self._error = ""
        def progress(pct):
            self._model_progress = pct
        try:
            fetch_models.install(MODELS_DIR, progress, self._closing.is_set)
            self._models_verified = True
            return {"ok": True}
        except Exception:
            self._error = "Download failed. Please retry." if lang == "en" else "下载未完成，请重试。"
            return {"ok": False, "error": self._error}
        finally:
            self._model_progress = None

    def prepare_speaker(self):
        """Download only on explicit request. Do not enable capture or play sounds."""
        with self._lock:
            if self._speaker_progress is not None:
                return {"ok": False, "error": "busy"}
            self._speaker_progress = 0
        try:
            fetch_speaker.install(self._narrator.folder,
                                  lambda pct: setattr(self, "_speaker_progress", pct),
                                  self._closing.is_set)
            self._speaker_ready = fetch_speaker.ready(self._narrator.folder, full=True)
            self._sync_voice(self.store.snapshot()["settings"])
            return {"ok": self._speaker_ready}
        except Exception:
            return {"ok": False, "error": "download"}
        finally:
            self._speaker_progress = None

    def prepare_keyword(self):
        with self._lock:
            if self._keyword_progress is not None:
                return {"ok": False, "error": "busy"}
            self._keyword_progress = 0
        folder = fetch_keyword.directory(MODELS_DIR)
        try:
            fetch_keyword.MODEL.install(folder, lambda pct: setattr(self, "_keyword_progress", pct),
                                        self._closing.is_set)
            self._keyword_ready = fetch_keyword.MODEL.ready(folder, full=True)
            if self._keyword_ready:
                self.voice_engine.refresh_keyword()
            return {"ok": self._keyword_ready}
        except Exception:
            return {"ok": False, "error": "download"}
        finally:
            self._keyword_progress = None

    def voice(self, enabled):
        try:
            if enabled and not self._models_verified:
                self._models_verified = fetch_models.ready(MODELS_DIR, full=True)
                if not self._models_verified:
                    return {"ok": False, "download": True}
            self._sync_voice(self.store.snapshot()["settings"])
            self.voice_engine.enable(bool(enabled))
            return {"ok": True}
        except Exception:
            return {"ok": False, "error": "voice failed"}

    def widget(self, enabled):
        enabled = bool(enabled)
        with self._widget_guard:
            if self.widget_mode == enabled:
                return {"ok": True}
            try:
                if self.window:
                    if enabled and self._fullscreen:
                        self.window_action("full")
                    self._change_window_mode(enabled)
                self.widget_mode = enabled
                return {"ok": True}
            except Exception:
                return {"ok": False, "error": "widget failed"}

    def _change_window_mode(self, enabled):
        # JS bridge calls arrive on a worker thread. Changing WinForms.TopMost
        # from that thread can deadlock the WebView while processing a resize.
        form = getattr(self.window, "native", None)
        required = getattr(form, "InvokeRequired", None)
        if not isinstance(required, bool):
            return self._enter_widget() if enabled else self._leave_widget()
        from System import Action
        finished, cancelled = threading.Event(), threading.Event()
        errors = []

        def adjust():
            try:
                if cancelled.is_set() or self._closing.is_set():
                    return
                # WinForms' DeviceDpi can remain at 96 on a scaled monitor.
                # Match WebView2's per-window scale for both bounds and position.
                scale = max(.5, float(form._scale))
                if enabled:
                    self._normal_geom = tuple(round(value / scale) for value in
                                              (form.Width, form.Height, form.Left, form.Top))
                width, height, x, y = _geometry(True) if enabled else self._normal_geom
                # SetBounds avoids activating hidden or minimized windows.
                form.SetBounds(round(x * scale), round(y * scale),
                               round(width * scale), round(height * scale))
                form.PerformLayout()
                surface = getattr(getattr(form, "browser", None), "webview", None)
                if surface is not None and surface.Size != form.ClientSize:
                    surface.Size = form.ClientSize
                self.window.on_top = enabled
            except Exception as exc:
                errors.append(exc)
            finally:
                finished.set()

        if required:
            form.BeginInvoke(Action(adjust))
            if not finished.wait(6):
                cancelled.set()
                raise TimeoutError("Window transition timed out")
        else:
            adjust()
        if errors:
            raise errors[0]

    def window_action(self, action):
        if not self.window:
            return {"ok": False, "error": "no window"}
        name = str(action or "")
        try:
            if name == "min":
                self.window.minimize()
            elif name == "close":
                self.shutdown()
                self.window.destroy()
            elif name == "full":
                self.window.toggle_fullscreen()
                self._fullscreen = not self._fullscreen
            elif name == "drag":
                return {"ok": True}
            else:
                return {"ok": False, "error": "unknown"}
            return {"ok": True}
        except Exception:
            return {"ok": False, "error": "window failed"}

    def shutdown(self):
        if self._closing.is_set():
            return
        self._closing.set()
        self._stop.set()
        self.voice_engine.close()
        self.services.close()

    def _on_voice_text(self, text: str) -> None:
        if not self.send(text)["ok"]:
            self.voice_engine.finish("", False)

    def _run_reply(self, text: str, stop: threading.Event) -> None:
        def on_delta(value: str) -> None:
            with self._lock:
                if self._stop is stop and not stop.is_set():
                    self._partial = value

        timer = threading.Timer(70.0, stop.set)
        timer.daemon = True
        timer.start()
        try:
            answer = reply(self.view, text, on_delta, stop)
            speak = bool(self.store.snapshot()["settings"].get("speak"))
            with self._lock:
                if self._stop is not stop or self._closing.is_set():
                    return
                if stop.is_set():
                    answer = "Request timed out" if self.voice_engine.lang == "en" else "请求超时"
                if self.voice_engine.snapshot().get("enabled"):
                    self.voice_engine.finish(answer, speak)
                self._partial = self._last_reply = answer
        except Exception:
            with self._lock:
                if self._stop is stop:
                    self._error = "Reply failed" if self.voice_engine.lang == "en" else "答复失败"
                    if self.voice_engine.snapshot().get("enabled"):
                        self.voice_engine.finish("", False)
        finally:
            timer.cancel()
            with self._lock:
                if self._stop is stop:
                    self._busy = False

    def _enter_widget(self) -> None:
        try:
            self._normal_geom = (
                getattr(self.window, "width", 1440),
                getattr(self.window, "height", 900),
                getattr(self.window, "x", None),
                getattr(self.window, "y", None),
            )
        except Exception:
            pass
        self.window.resize(350, 550)
        try:
            self.window.on_top = True
        except Exception:
            pass
        try:
            self.window.move(*_geometry(True)[2:])
        except Exception:
            pass

    def _leave_widget(self) -> None:
        width, height, x, y = self._normal_geom
        self.window.resize(int(width or 1440), int(height or 900))
        if x is not None and y is not None:
            try:
                self.window.move(int(x), int(y))
            except Exception:
                pass
        try:
            self.window.on_top = False
        except Exception:
            pass


def _geometry(widget: bool):
    """Logical pixels in the primary Windows work area, including DPI scaling."""
    import ctypes
    from ctypes import wintypes
    user = ctypes.windll.user32
    rect = wintypes.RECT()
    if not user.SystemParametersInfoW(48, 0, ctypes.byref(rect), 0):
        return (350, 550, 50, 50) if widget else (1200, 750, 60, 40)
    scale = (user.GetDpiForSystem() or 96) / 96
    x, y, right, bottom = [round(a/scale) for a in (rect.left,rect.top,rect.right,rect.bottom)]
    if widget:
        return 350, 550, max(x, right-374), max(y, bottom-574)
    factor = min(1.0, (right-x-44)/1440, (bottom-y-44)/900)
    width, height = max(740, round(1440*factor)), max(550, round(900*factor))
    return width, height, x+(right-x-width)//2, y+(bottom-y-height)//2


def _instance(widget: bool):
    """One process owns the local profile. A second shortcut just switches views."""
    import win32event, win32api, winerror
    name = r"Local\superjoker-8F3C2A71-6B14-4E90"
    signals = [win32event.CreateEvent(None, False, False, name + suffix)
               for suffix in ("-main", "-mini")]
    lock = win32event.CreateMutex(None, False, name)
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        win32event.SetEvent(signals[int(widget)])
        return None
    return lock, signals


def _activate(host, signals):
    import win32event
    while not host._closing.is_set():
        state = win32event.WaitForMultipleObjects(signals, False, 800)
        if state not in (0, 1):
            continue
        try:
            host.window.restore()
            host.widget(bool(state))
            host.window.evaluate_js("window.goto(" + ("3" if state else "0") + ")")
            host.window.show()
        except Exception:
            if host._closing.is_set():
                return


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--widget", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--voice-test", action="store_true")
    parser.add_argument("--neural-test", action="store_true")
    args, _unknown = parser.parse_known_args(argv)
    if args.voice_test or args.neural_test:
        from voice_probe import run
        raise SystemExit(run(AppHost, MODELS_DIR, neural=args.neural_test))
    import ctypes
    ctypes.windll.user32.SetProcessDPIAware()
    profile = None
    result = {"code": 10}
    if args.self_test:
        import tempfile
        profile = tempfile.TemporaryDirectory(prefix="superjoker-qa-")
        os.environ["SJ_TEST_ROOT"] = profile.name
        args.widget = False
    instance = None
    if not os.environ.get("SJ_TEST_ROOT"):
        instance = _instance(args.widget)
        if not instance:
            return
    host = AppHost(widget=args.widget)
    host._normal_geom = _geometry(False)
    width, height, x, y = _geometry(args.widget)
    if args.self_test:
        from voice_probe import OfflineVoice
        host.voice_engine = OfflineVoice(MODELS_DIR, host._on_voice_text, 44100)
        host.services.snapshot_extra = lambda: {
            "system": host.services.system_stats(),
            "weather": None,
            "weatherError": "",
            "reminder": host.services.due_reminder(),
        }
    else:
        host.start_background()
    index = HUD_DIR / "index.html"
    import webview

    window = webview.create_window(
        "superjoker",
        index.as_uri(),
        js_api=JsApi(host),
        width=width, height=height, x=x, y=y,
        on_top=args.widget,
        hidden=args.self_test,
        min_size=(350, 550),
        frameless=True,
        easy_drag=False,
        background_color="#05090f",
        text_select=True,
    )
    host.window = window

    def on_closed():
        host.shutdown()

    window.events.closed += on_closed

    def on_loaded():
        try:
            current = str(window.get_current_url() or "")
        except Exception:
            current = ""
        allowed = (HUD_DIR / "index.html").resolve().as_uri()
        if current and current.split("#")[0] != allowed:
            window.destroy()
            return
        if instance:
            threading.Thread(target=_activate, args=(host, instance[1]), daemon=True).start()

    window.events.loaded += on_loaded
    if args.self_test:
        from diagnostics import check
        webview.start(check, (host, window, result), gui="edgechromium")
        profile.cleanup()
        raise SystemExit(result["code"])
    webview.start(gui="edgechromium", icon=str(APP_DIR / "superjoker.ico"))


if __name__ == "__main__":
    main()
