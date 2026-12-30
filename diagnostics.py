"""Opt-in smoke check for a frozen build. The caller supplies a temporary user profile."""
from __future__ import annotations

import time
import sys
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
        if sys.stdout:
            print("Timed out",expr,window.evaluate_js("[window.mode,window.sjData.widgetMode,innerWidth,innerHeight,devicePixelRatio,document.body.className]"),host._normal_geom,(window.width,window.height),flush=True)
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
        exercise_hud(host, window, result, wait_for)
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
        if sys.stderr:
            import traceback
            print('Failed UI check',result['code'],file=sys.stderr)
            traceback.print_exc()
    finally:
        window.destroy()

def exercise_hud(host, window, result, wait_for):
    """Exercise the application's own UI on a disposable, disconnected host."""
    js = window.evaluate_js
    def click(selector):
        js("document.querySelector(" + repr(selector) + ").click();true")
    def key(k):
        js("window.dispatchEvent(new KeyboardEvent('keydown',{key:" + repr(k) + "}));true")
    def close():
        js("window.sjCloseOverlay();true")

    result['code'] = 31
    click('[data-sj=settings]')
    wait_for("document.querySelector('#sj-settings.open #sj-voice-style').value === 'butler'", 6)
    assert js("document.querySelector('#sj-voice-style').options.length") == 3
    assert js("document.querySelector('[data-sj=get-keyword]').disabled") == host._keyword_ready
    assert js("document.querySelector('[data-sj=get-voice]').disabled") == host._speaker_ready
    for choice in ('natural', 'system', 'butler'):
        js("document.querySelector('#sj-voice-style').value=" + repr(choice))
        click('[data-sj=save-settings]')
        wait_for("window.sjData.settings.voiceStyle === " + repr(choice), 6)
    assert host.store.snapshot()['settings']['city'] == '南京'
    close()
    result['code'] = 32
    for shade in (1, 2, 3, 4, 0):
        key("t")
        wait_for(f"window.skin === {shade} && window.sjData.settings.skin === {shade}", 7)
    for rings in (1, 3):
        key("r")
        wait_for(f"window.ringCount === {rings} && window.sjData.settings.rings === {rings}", 6)
    result['code'] = 33
    click('[data-sj=map]')
    wait_for("document.querySelector('#sj-mapdlg.open') && document.querySelector('#sj-map-big').toDataURL().length > 18000", 6)
    close()
    result['code'] = 34
    click('[data-sj=agenda]')
    wait_for("document.querySelector('#sj-task-title')", 6)
    js("document.querySelector('#sj-task-title').value='Orbit test'; document.querySelector('#sj-task-time').value='23:59';true")
    click('[data-sj=add-task]')
    wait_for("window.sjData.tasks.length === 1 && document.querySelector('#sj-agenda [data-toggle]')", 6)
    click('#sj-agenda [data-toggle]')
    wait_for("window.sjData.tasks[0].done && document.querySelector('#sj-agenda .done')", 6)
    click('#sj-agenda [data-del-task]')
    wait_for("!window.sjData.tasks.length", 6)
    close()
    result['code'] = 35
    click('[data-sj=memory]')
    wait_for("document.querySelector('#sj-mem-text')", 6)
    js("document.querySelector('#sj-mem-text').value='Orbit <span id=probe>test</span>';true")
    click('[data-sj=add-memory]')
    wait_for("window.sjData.memories.length === 1 && document.querySelector('[data-del-mem]')", 6)
    assert js("!document.querySelector('#probe')")
    click('[data-del-mem]')
    wait_for("!window.sjData.memories.length", 6)
    close()

    # Supply synthetic levels directly; never call enable() or a hardware input.
    result['code'] = 36
    eng = host.voice_engine
    with eng._lock:
        eng._enabled, eng._state, eng._level = True, 'waiting', .0
    wait_for("window.sjData.voice.enabled && window.sjData.voice.state === 'waiting' && !document.querySelector('.sj-micbar [data-sj=talk]').hidden", 8)
    assert js("document.querySelector('.sj-micbar [data-sj=talk]').getBoundingClientRect().width") > 15
    # Compare fixed-time pixel output to distinguish signal from idle rotation.
    js("""window.__sjTestLevel = function(input, output, speaking) {
        let v=window.sjData.voice;
        v.state=speaking?'speaking':'waiting'; v.level=input; v.outputLevel=output;
        const canvas=document.createElement('canvas');canvas.width=canvas.height=128;
        const ctx=canvas.getContext('2d',{willReadFrequently:true});
        for(let i=0;i<7;i++) window.draw(3.1 + i*.2);
        ctx.drawImage(document.getElementById(window.mode===3?'artSmall':'art'),0,0,128,128);
        const px=ctx.getImageData(0,0,128,128).data;
        let sum=0, n=0;
        for(let i=0;i<px.length;i+=4) {sum+=px[i]+px[i+1]+px[i+2]; if(px[i+3]>0)n++;}
        return [window.sjReact.level,sum,n];
    };true""")
    def levels(stage):
        result["code"] = stage
        quiet = js("window.__sjTestLevel(0,0,false)")
        loud = js("window.__sjTestLevel(.2,0,false)")
        answer = js("window.__sjTestLevel(0,.84,true)")
        assert quiet[0] < .09 and loud[0] > .8 and answer[0] > .68
        assert quiet[2] > 100 and loud[2] > 100
        assert abs(loud[1]-quiet[1]) > quiet[1] * .045
        if sys.stdout:
            print('signal', stage, 'quiet, mic, speech', quiet, loud, answer, flush=True)
    levels(37)
    # Force the fallback renderer on an isolated canvas.
    result['code'] = 38
    assert js("""(function(){
        var c=document.createElement('canvas');c.width=c.height=460;
        var orb=window.makeOrbit2d(c);
        orb.draw(2,'#ffbc80','#ffffff',0.85,{level:.8,listen:1});
        return c.toDataURL().length > 4000;
    })()""")
    key('2')
    wait_for("window.mode===1 && document.body.classList.contains('focus')", 6)
    levels(39)
    key('1')
    wait_for("window.mode === 0", 6)
    result['code'] = 40
    click('[data-sj=widget-on]')
    wait_for("window.mode===3 && window.sjData.widgetMode && document.querySelector('#artSmall')", 8)
    assert host.widget_mode
    levels(41)
    result['code'] = 42
    click('[data-sj=widget-off]')
    wait_for("window.mode === 0 && !window.sjData.widgetMode", 8)
    assert not host.widget_mode
    result["code"] = 44
    # Hidden WebView2 instances can retain the last composited innerWidth.
    # Always assert WinForms bounds. Check the viewport too on a visible run.
    visible = bool(window.native.Visible)
    for _ in range(3):
        key('4')
        wait_for("window.mode===3 && window.sjData.widgetMode", 7)
        assert 348 <= window.width <= 352 and 548 <= window.height <= 552
        if visible:
            wait_for("innerWidth < 580", 6)
        key('1')
        wait_for("window.mode===0 && !window.sjData.widgetMode", 7)
        assert window.width > 580 and abs(window.width - host._normal_geom[0]) <= 2
        if visible:
            wait_for("innerWidth > 580", 6)
    with eng._lock:
        eng._state, eng._level, eng._output_level = 'waiting', .18, 0.
    wait_for("window.sjData.voice.state === 'waiting' && !document.querySelector('.sj-micbar [data-sj=talk]').hidden", 8)
    click('.sj-micbar [data-sj=talk]')
    wait_for("window.sjData.voice.state === 'listening'", 8)
    assert eng.snapshot()['state'] == 'listening'
    eng.enable(False)
    wait_for("!window.sjData.voice.enabled", 6)
    result['code'] = 43
    click("#sj-lang")
    wait_for("window.sjData.settings.lang==='zh' && document.documentElement.lang.startsWith('zh')", 7)
    click("#sj-lang")
    wait_for("window.sjData.settings.lang==='en' && document.documentElement.lang==='en'", 7)
    if sys.stdout:
        print('WebView2 UI panels and visual response passed', flush=True)
