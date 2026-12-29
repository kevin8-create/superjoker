"""Opt-in smoke check for a frozen build. The caller supplies a temporary user profile."""
from __future__ import annotations

import time
from pathlib import Path


def check(host, window, result):
    """Exercise WebView2, voice libraries and local commands without capturing sound."""
    def wait_for(expr, seconds=35):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            try:
                if window.evaluate_js("Boolean(" + expr + ")"):
                    return
            except Exception:
                pass
            time.sleep(0.2)
        raise RuntimeError("WebView2 readiness check failed")

    try:
        result["code"] = 11
        wait_for("window.ready && window.sjData && document.querySelector('.heroTime')")
        result["code"] = 12
        assert not host.voice_engine.snapshot()["enabled"]
        host.store.change("key", {"value": "diagnostics-only"})
        assert host.store.get_key() == "diagnostics-only"
        assert "diagnostics-only" not in str(host.snapshot())
        host.store.change("key", {"value": ""})
        result["code"] = 13
        window.evaluate_js("document.querySelector('#sj-lang').click()")
        wait_for("document.documentElement.lang === 'en' && window.sjData.settings.lang === 'en'")
        result["code"] = 14
        window.evaluate_js("window.goto(2)")
        wait_for("window.mode === 2 && document.getElementById('planet').toDataURL().length > 100000")
        window.evaluate_js("window.goto(0)")
        result["code"] = 15
        assert host.send("What time is it?")["ok"]
        host._worker.join(4)
        assert len(host.store.snapshot()["history"]) == 2
        result["code"] = 16
        import pythoncom
        import sounddevice
        import sherpa_onnx
        assert sounddevice.get_portaudio_version()
        folder = host.voice_engine.models_dir
        if (Path(folder) / "model.int8.onnx").is_file():
            from tools.fetch_models import ready
            result["code"] = 17
            assert ready(folder, full=True)
            host.voice_engine._ensure_models()
        result["code"] = 18
        pythoncom.CoInitialize()
        try:
            from win32com.client import Dispatch
            assert Dispatch("SAPI.SpVoice").GetVoices().Count >= 0
        finally:
            pythoncom.CoUninitialize()
        result["code"] = 0
    except Exception:
        pass
    finally:
        window.destroy()
