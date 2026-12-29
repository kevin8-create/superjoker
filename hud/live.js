/* Live renderer replacing preview boot.js. Does not call details(). */
(function () {
  "use strict";

  var mode = 0;
  var skin = 0;
  var t = 0;
  var last = 0;
  var playing = true;
  var orb = null;
  var samples = 0;
  var lag = 0;
  var earthLon = 118.8;
  var earthLat = 32;
  var earthZoom = 1;
  var drag = null;
  var stage = document.getElementById("stage");
  var main = document.getElementById("main");
  var art = document.getElementById("art");
  var halo = document.getElementById("halo");
  var planet = document.getElementById("planet");

  function ensureDrag() {
    if (!stage || document.getElementById("sj-drag")) return;
    var dragBar = document.createElement("div");
    dragBar.id = "sj-drag";
    dragBar.className = "pywebview-drag-region";
    stage.appendChild(dragBar);
  }

  function fit() {
    var widget = mode === 3 || document.body.classList.contains("widget");
    var dw = widget ? 350 : 1600;
    var dh = widget ? 550 : 1000;
    var z = Math.min(window.innerWidth / dw, window.innerHeight / dh);
    stage.style.width = dw + "px";
    stage.style.height = dh + "px";
    stage.style.transform = "translate(-50%,-50%) scale(" + z + ")";
  }

  var react = { level: 0.1, listen: 0, think: 0, speak: 0, idle: 1 };
  var reactT = 0;

  function clamp01(value) {
    return Math.max(0, Math.min(1, value));
  }

  function approach(current, target, dt, tau) {
    var a = 1 - Math.exp(-dt / Math.max(0.05, tau));
    return current + (target - current) * a;
  }

  function sampleReact(time) {
    var dt = reactT ? Math.max(0.016, Math.min(0.2, time - reactT)) : 0.05;
    reactT = time;
    var data = window.sjData || {};
    var voice = data.voice || {};
    var state = voice.state || "off";
    var enabled = !!voice.enabled;
    var level = typeof voice.level === "number" ? clamp01(Math.sqrt(Math.max(0, voice.level))) : 0;
    var busy = !!data.busy;
    var partial = !!(data.partial && String(data.partial).replace(/\s+/g, "").length);
    // A completed reply is retained for reading. Only new deltas should drive the orbit.
    var speakOn = state === "speaking" || (busy && partial);
    var thinkOn = !speakOn && (busy || state === "thinking");
    var listenOn = enabled && state === "listening" && !thinkOn && !speakOn;
    var idleOn = !listenOn && !thinkOn && !speakOn;
    react.level = approach(react.level, listenOn ? level : speakOn ? Math.max(level, 0.26) : 0.1, dt, 0.16);
    react.listen = approach(react.listen, listenOn ? 1 : 0, dt, 0.2);
    react.think = approach(react.think, thinkOn ? 1 : 0, dt, 0.18);
    react.speak = approach(react.speak, speakOn ? 1 : 0, dt, 0.18);
    react.idle = approach(react.idle, idleOn ? 1 : 0, dt, 0.22);
    window.sjReact = {
      level: react.level,
      listen: react.listen,
      think: react.think,
      speak: react.speak,
      idle: react.idle
    };
    return react;
  }

  function energy() {
    var data = window.sjData || {};
    var voice = data.voice || {};
    if (data.busy || voice.state === "thinking" || voice.state === "speaking") return 0.86;
    if (typeof voice.level === "number") return Math.max(0.12, Math.min(1, voice.level));
    return mode === 1 ? 0.7 : 0.12;
  }

  function drawMaps(time) {
    var pair = colors[skin] || colors[0];
    var map = document.getElementById("map");
    if (map && window.cityAtlas) window.cityAtlas(map, pair[0], pair[1], time);
    var big = document.getElementById("sj-map-big");
    if (big && window.cityAtlas && big.offsetParent) window.cityAtlas(big, pair[0], pair[1], time);
  }

  function draw(time) {
    var pair = colors[skin] || colors[0];
    drawMaps(time);
    if (mode === 2) {
      if (window.earthAtlas) {
        window.earthAtlas(planet, pair[0], pair[1], earthLon, earthLat, earthZoom, time);
      }
      return;
    }
    if (!orb) return;
    orb.draw(time, pair[0], pair[1], energy(), sampleReact(time));
    var c = halo.getContext("2d");
    c.clearRect(0, 0, 480, 480);
    c.drawImage(art, 0, 0, 480, 480);
    if (mode === 3) {
      var mini = document.getElementById("artSmall");
      if (!mini) return;
      var g = mini.getContext("2d");
      g.clearRect(0, 0, mini.width, mini.height);
      g.drawImage(art, 0, 0, mini.width, mini.height);
    }
  }

  function quality(px) {
    if (orb) orb.dispose();
    art.width = px;
    art.height = px;
    orb = makeOrbit(art);
  }

  function loop(ms) {
    if (playing && mode !== 2 && last && !document.hidden && ms - last > 28 && art.width > 740) {
      var gap = ms - last;
      if (gap > 75) lag += 1;
      samples += 1;
      if (samples >= 10) {
        if (lag > 6) quality(art.width > 1300 ? 1040 : 720);
        lag = 0;
        samples = 0;
      }
    }
    var voiceState = ((window.sjData || {}).voice || {}).state || "off";
    var idle = !((window.sjData && window.sjData.busy) || voiceState === "listening" || voiceState === "thinking" || voiceState === "speaking");
    var step = mode === 2 ? (drag ? 33 : 80) : idle ? 48 : 33;
    if (playing && !document.hidden && ms - last > step) {
      t += Math.min(0.2, (ms - last) / 1000);
      window.t = t;
      draw(t);
      last = ms;
    }
    requestAnimationFrame(loop);
  }

  function paintAfter() {
    if (typeof window.sjPaintLive === "function") window.sjPaintLive();
  }

  async function render(n, k, at) {
    var keepDraft = "";
    var active = document.activeElement;
    if (active && active.matches && active.matches('[data-sj="composer"]')) keepDraft = active.value;
    mode = n == null ? mode : n;
    skin = k == null ? skin : k;
    t = at == null ? t : at;
    window.mode = mode;
    window.skin = skin;
    window.t = t;
    var pair = colors[skin] || colors[0];
    document.body.className = ["base", "focus", "earth", "widget"][mode] || "base";
    document.body.style.setProperty("--a", pair[0]);
    document.body.style.setProperty("--b", pair[1]);
    document.body.style.setProperty("--bg", pair[2]);
    main.innerHTML = layout(mode, skin);
    bg(mode, skin);
    fit();
    draw(t);
    if (keepDraft) {
      var box = document.querySelector('[data-sj="composer"]');
      if (box) {
        box.value = keepDraft;
        box.focus();
      }
    }
    paintAfter();
  }

  function goto(n) {
    var run = window.render || render;
    return run(n, skin, t);
  }

  function bindEarth() {
    planet.addEventListener("pointerdown", function (event) {
      if (mode !== 2) return;
      drag = { x: event.clientX, y: event.clientY, lon: earthLon, lat: earthLat };
      planet.classList.add("sj-earth-drag");
      planet.setPointerCapture(event.pointerId);
    });
    planet.addEventListener("pointermove", function (event) {
      if (!drag) return;
      earthLon = drag.lon - (event.clientX - drag.x) * 0.25;
      earthLat = Math.max(-60, Math.min(60, drag.lat + (event.clientY - drag.y) * 0.2));
    });
    planet.addEventListener("pointerup", function () {
      drag = null;
      planet.classList.remove("sj-earth-drag");
    });
    planet.addEventListener(
      "wheel",
      function (event) {
        if (mode !== 2) return;
        event.preventDefault();
        earthZoom = Math.max(0.7, Math.min(1.8, earthZoom + (event.deltaY > 0 ? -0.08 : 0.08)));
      },
      { passive: false }
    );
  }

  function typing(el) {
    if (!el) return false;
    var tag = (el.tagName || "").toLowerCase();
    return tag === "input" || tag === "textarea" || tag === "select" || el.isContentEditable;
  }

  async function boot() {
    ensureDrag();
    fit();
    window.addEventListener("resize", fit);
    await Promise.all([
      document.fonts.ready,
      document.getElementById("day").decode(),
      document.getElementById("night").decode()
    ]);
    quality(window.innerWidth < 1360 ? 1040 : 1500);
    window.render = render;
    window.draw = draw;
    window.goto = goto;
    await render(0, 0, 0);
    window.sjEarth = {
      get lon() {
        return earthLon;
      },
      get lat() {
        return earthLat;
      }
    };
    bindEarth();
    window.ready = true;
    requestAnimationFrame(loop);
  }

  document.addEventListener("click", function (event) {
    var el = event.target.closest("[data-color],[data-scene],[data-full]");
    if (!el) return;
    if (el.hasAttribute("data-color")) return gotoSkin(+el.dataset.color);
    if (el.hasAttribute("data-scene")) {
      var next = +el.dataset.scene;
      if (next === 3 && window.pywebview && window.pywebview.api) window.pywebview.api.widget(true);
      return goto(next);
    }
    if (el.hasAttribute("data-full")) {
      if (window.pywebview && window.pywebview.api && window.pywebview.api.window_action) {
        window.pywebview.api.window_action("full");
      } else if (document.fullscreenElement) document.exitFullscreen();
      else document.documentElement.requestFullscreen();
    }
  });

  function gotoSkin(next) {
    return (window.render || render)(mode, next, t);
  }

  window.addEventListener("keydown", function (event) {
    if (event.key !== "Escape" && event.key !== "F11" && typing(event.target)) return;
    if (event.key === "4") {
      if (window.pywebview && window.pywebview.api) window.pywebview.api.widget(true);
      goto(3);
      return;
    }
    if ("123".indexOf(event.key) >= 0) {
      if (mode === 3 && window.pywebview && window.pywebview.api) window.pywebview.api.widget(false);
      goto(+event.key - 1);
    }
    if (event.key.toLowerCase() === "t") {
      var nextSkin = (skin + 1) % 5;
      gotoSkin(nextSkin);
      if (window.pywebview && window.pywebview.api) window.pywebview.api.change("settings", { skin: nextSkin });
    }
    if (event.key.toLowerCase() === "r" && window.sjToggleRings) window.sjToggleRings();
    if (event.key === "F11") {
      event.preventDefault();
      if (window.pywebview && window.pywebview.api) window.pywebview.api.window_action("full");
    }
    if (event.key === "Escape") {
      if (window.sjCloseOverlay) window.sjCloseOverlay();
      else {
        if (mode === 3 && window.pywebview && window.pywebview.api) window.pywebview.api.widget(false);
        goto(0);
      }
    }
  });

  window.mode = mode;
  window.skin = skin;
  window.t = t;
  ensureDrag();

  boot().catch(function (err) {
    var box = document.getElementById("err");
    box.hidden = false;
    box.textContent = window.sjLang === "en" ? "Could not load the interface." : "无法加载界面。";
    window.fail = String(err && err.message ? err.message : err);
  });
})();
