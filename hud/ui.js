/* superjoker live HUD. Real data only; no OS control or key echo. */
(function () {
  "use strict";

  var WORLD = [
    { cityZh: "东京", cityEn: "Tokyo", en: "JAPAN", zh: "日本", tz: "Asia/Tokyo" },
    { cityZh: "伦敦", cityEn: "London", en: "UK", zh: "英国", tz: "Europe/London" },
    { cityZh: "纽约", cityEn: "New York", en: "USA", zh: "美国", tz: "America/New_York" }
  ];
  // Match the built-in weather locations, including mixed-case English names.
  var CITIES = [
    { zh: "南京", en: "Nanjing", coords: [32.0603, 118.7969] },
    { zh: "苏州", en: "Suzhou", coords: [31.2989, 120.5853] },
    { zh: "上海", en: "Shanghai", coords: [31.2304, 121.4737] },
    { zh: "北京", en: "Beijing", coords: [39.9042, 116.4074] }
  ];
  var SKIN_EN = ["Stardust gold", "Mist pink", "Jade gold", "Titanium gray", "Aurora green"];

  var state = {
    data: null,
    panel: "",
    pollTimer: 0,
    polling: false,
    composing: false,
    draft: "",
    loadHist: [],
    lastSkin: null,
    lastLang: null,
    mapOpen: false,
    stickChat: true
  };

  function $(sel, root) {
    return (root || document).querySelector(sel);
  }

  function $all(sel, root) {
    return Array.prototype.slice.call((root || document).querySelectorAll(sel));
  }

  function T(key) {
    return window.sjT ? window.sjT(key) : key;
  }

  function lang() {
    return window.sjLangCode ? window.sjLangCode() : "zh";
  }

  function cityInfo(value) {
    var raw = String(value || "").trim().toLowerCase();
    return CITIES.find(function (item) {
      return item.zh === raw || item.en.toLowerCase() === raw;
    });
  }

  function cityName(value) {
    var item = cityInfo(value);
    return item ? item[lang()] : String(value || "");
  }

  function cityCoords(value, current) {
    var item = cityInfo(value);
    if (current && Number.isFinite(current.lat) && Number.isFinite(current.lon) &&
        cityName(current.city).toLowerCase() === cityName(value).toLowerCase()) {
      return [current.lat, current.lon];
    }
    return item ? item.coords : null;
  }

  function formatCoords(pair) {
    if (!pair) return "--";
    var lat = pair[0];
    var lon = pair[1];
    return Math.abs(lat).toFixed(2) + "° " + (lat >= 0 ? "N" : "S") + "  " + Math.abs(lon).toFixed(2) + "° " + (lon >= 0 ? "E" : "W");
  }

  function stateKicker(code) {
    var key = String(code || "standby").toLowerCase();
    if (lang() === "en") return key.toUpperCase();
    return T(key) || T("standby");
  }

  function worldTag(row) {
    return lang() === "en" ? row.en : row.zh || T("localShort");
  }

  function weatherDesc(w) {
    if (!w) return "";
    if (lang() === "en") return w.descEn || w.desc || "";
    return w.descZh || w.desc || "";
  }

  function esc(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function pad(n) {
    return String(n).padStart(2, "0");
  }

  function nowParts(date) {
    var d = date || new Date();
    var weekZh = ["星期日", "星期一", "星期二", "星期三", "星期四", "星期五", "星期六"];
    var weekEn = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
    var dateText =
      lang() === "en"
        ? weekEn[d.getDay()] + ", " + d.toLocaleString("en-US", { month: "short" }) + " " + d.getDate()
        : d.getMonth() + 1 + "月" + d.getDate() + "日 " + weekZh[d.getDay()];
    return {
      hm: pad(d.getHours()) + ":" + pad(d.getMinutes()),
      date: dateText,
      iso: d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()),
      offset: "UTC" + (d.getTimezoneOffset() <= 0 ? "+" : "-") + pad(Math.abs(d.getTimezoneOffset()) / 60)
    };
  }

  function clockIn(tz) {
    try {
      return new Intl.DateTimeFormat(lang() === "en" ? "en-GB" : "zh-CN", {
        hour: "2-digit",
        minute: "2-digit",
        hour12: false,
        timeZone: tz
      }).format(new Date());
    } catch (err) {
      return "--:--";
    }
  }

  function greeting() {
    var h = new Date().getHours();
    if (h < 5) return T("greetingNight");
    if (h < 11) return T("greetingMorning");
    if (h < 14) return T("greetingNoon");
    if (h < 18) return T("greetingAfternoon");
    return T("greetingEvening");
  }

  function voiceLabel(code) {
    return T(code) || T("off");
  }

  function clampLevel(value) {
    var n = Number(value);
    if (!isFinite(n) || n < 0) return 0;
    if (n > 1) return 1;
    return n;
  }

  function isWaitingStatus(message) {
    var text = String(message || "").trim().toLowerCase();
    if (!text) return true;
    return /^(?:等待唤醒|正在等待|waiting for|已结束对话|conversation ended|未收到声音|听到了，请说|请继续说|no signal|sound detected|now say)/.test(text);
  }

  function voiceHint(v) {
    var st = (v && v.state) || "off";
    var msg = v && v.message ? String(v.message) : "";
    if (st === "off") return T("wake");
    if (st === "error") return (msg || T("error")) + " · " + T("retryMic");
    if (st === "waiting") return isWaitingStatus(msg) && msg ? msg : T("wakeOn");
    if (st === "loading") return msg || T("loading");
    return msg || voiceLabel(st);
  }

  function paintMicMeter() {
    var v = voice();
    var st = v.state || "off";
    var live = !!v.enabled && (st === "waiting" || st === "listening");
    var mapped = window.sjPulse ? window.sjPulse.mapMicLevel(v.level) : Math.sqrt(clampLevel(v.level));
    var level = live ? mapped : 0;
    var hint = voiceHint(v);
    var canTalk = live && st === "waiting" && !snap().busy && !(state.draft || "").trim();
    $all(".sj-micbar [data-sj=talk]").forEach(function (el) { el.hidden = !canTalk; });
    $all(".sj-micbar [data-sj=send]").forEach(function (el) { el.hidden = canTalk; });
    $all(".sj-mic").forEach(function (el) {
      el.style.setProperty("--sj-mic-level", String(level));
      el.classList.toggle("sj-mic-wait", live && st === "waiting");
      el.classList.toggle("sj-mic-listen", live && st === "listening");
      el.classList.toggle("sj-mic-error", st === "error");
      el.title = v.enabled ? T("stopMic") : hint;
      el.setAttribute("aria-label", el.title);
      el.setAttribute("aria-pressed", v.enabled ? "true" : "false");
    });
  }

  function widgetStatus(data, v) {
    if (data.busy) return T("thinking");
    if (v.enabled || (v.state && v.state !== "off")) return voiceHint(v);
    var history = data.history || [];
    var last = history.length ? history[history.length - 1] : null;
    if (last && last.role === "assistant" && last.content) {
      var line = String(last.content).replace(/\s+/g, " ").trim();
      return line.length > 36 ? line.slice(0, 36) + "…" : line;
    }
    var p = nowParts();
    return p.hm + " · " + p.date;
  }

  function api() {
    return window.pywebview && window.pywebview.api;
  }

  function snap() {
    return state.data || window.sjData || {};
  }

  function settings() {
    return snap().settings || {};
  }

  function todayTasks() {
    var iso = nowParts().iso;
    return (snap().tasks || []).filter(function (item) {
      return item.date === iso;
    });
  }

  function weather() {
    return snap().weather || null;
  }

  function voice() {
    return snap().voice || { enabled: false, state: "off", message: "", level: 0, outputLevel: 0 };
  }

  function timeBlock() {
    var p = nowParts();
    return (
      '<div><h1 class="heroTime" data-sj="clock">' +
      esc(p.hm) +
      '</h1><div class="date" data-sj="date">' +
      esc(p.date) +
      " <span>" +
      esc(p.offset) +
      "</span></div></div>"
    );
  }

  function headerHtml(n, k) {
    var nav = [
      ["home", T("console")],
      ["wave", T("focus")],
      ["globe", T("earth")]
    ]
      .map(function (item, j) {
        return (
          '<div data-scene="' +
          j +
          '" class="' +
          (n === j ? "on" : "") +
          '">' +
          ic(item[0]) +
          item[1] +
          "</div>"
        );
      })
      .join("");
    var swatches = colors
      .map(function (item, j) {
        var title = lang() === "en" ? SKIN_EN[j] : item[3];
        return (
          '<span data-color="' +
          j +
          '" title="' +
          esc(title) +
          '" style="--dot:' +
          item[0] +
          '" class="' +
          (k === j ? "selected" : "") +
          '"></span>'
        );
      })
      .join("");
    return (
      "<header>" +
      brand +
      '<button class="sj-gear" type="button" data-sj="settings" title="' +
      esc(T("settings")) +
      '">' +
      ic("settings") +
      "</button><nav>" +
      nav +
      '</nav><div class="iconbar"><div class="swatches">' +
      swatches +
      '</div><i></i><span data-sj="widget-on" title="' +
      esc(T("widget")) +
      '">' +
      ic("mini") +
      "</span><span data-full title=\"" +
      esc(T("full")) +
      '">' +
      ic("maximize") +
      "</span></div></header>"
    );
  }

  function micbarHtml(mini) {
    return (
      '<div class="micbar sj-micbar">' +
      ic("wave", mini ? 18 : 25) +
      '<textarea class="sj-input" data-sj="composer" rows="1" placeholder="' +
      esc(mini ? T("sendHintShort") : T("sendHint")) +
      '"></textarea>' +
      '<button class="sj-stop" type="button" data-sj="interrupt" hidden>' +
      esc(T("interrupt")) +
      "</button>" +
      '<button class="sj-send" type="button" data-sj="send" title="' +
      esc(T("send")) +
      '">' +
      esc(T("send")) +
      "</button>" +
      '<button class="sj-talk" type="button" data-sj="talk" hidden>' +
      esc(T("talkNow")) +
      "</button>" +
      '<button class="mic sj-mic" type="button" data-sj="mic" title="' +
      esc(T("voice")) +
      '">' +
      ic("mic", mini ? 19 : 22) +
      "</button></div>"
    );
  }

  function footHtml(k) {
    var skinName = lang() === "en" ? SKIN_EN[k] : colors[k][3];
    return (
      '<div class="foot"><div><span><b>◆</b>　' +
      esc(skinName) +
      "</span><span>superjoker</span></div><div>Open-Meteo</div></div>"
    );
  }

  function sectionHtml(icn, title, en, body, click) {
    return (
      "<section" +
      (click ? ' class="sj-click" data-sj="' + click + '"' : "") +
      ">" +
      head(icn, title, en) +
      body +
      "</section>"
    );
  }

  function mapBlock() {
    return (
      '<div class="map" data-sj="map" title="' +
      esc(T("mapOpen")) +
      '"><canvas id="map" width="945" height="447"></canvas><div class="pin" data-sj="coords">--</div></div><div class="track"><span data-sj="map-city">--</span><small>' +
      esc(lang() === "en" ? T("map") : T("mapShort")) +
      "</small></div>"
    );
  }

  function layoutLive(n, k) {
    var html = "";
    if (n === 3) {
      html =
        '<div class="mini"><div class="row">' +
        brand +
        '<div class="mini-tools"><button class="sj-gear" type="button" data-sj="settings" title="' +
        esc(T("settings")) +
        '">' +
        ic("settings", 16) +
        '</button><span data-sj="widget-off" title="' +
        esc(T("expand")) +
        '">' +
        ic("maximize", 17) +
        "</span></div></div><canvas id=\"artSmall\" width=\"800\" height=\"800\"></canvas><div class=\"say\" data-sj=\"mini-say\">" +
        esc(T("standby")) +
        '</div><div class="fine" data-sj="mini-fine">' +
        esc(T("wake")) +
        "</div>" +
        micbarHtml(true) +
        '<div class="track"><small data-sj="mini-task-time">--:--</small><span data-sj="mini-task">' +
        esc(T("noTask")) +
        "</span>" +
        ic("calendar", 16) +
        '</div><button class="sj-btn sj-add" type="button" data-sj="chat">' +
        esc(T("chat")) +
        "</button></div>";
      return html;
    }
    if (n === 0) {
      html =
        '<aside class="left">' +
        timeBlock() +
        sectionHtml("layers", T("system"), T("systemShort"), '<div data-sj="agents"></div>') +
        sectionHtml("check", T("progress"), T("progressShort"), '<div data-progress></div>', "agenda") +
        sectionHtml(
          "cpu",
          T("device"),
          T("deviceShort"),
          '<div class="row"><small data-sj="cpu">CPU　--</small><small data-sj="ram">RAM　--</small><small data-sj="bat">BAT　--</small></div><canvas id="load" class="chart" width="630" height="114"></canvas>'
        ) +
        '</aside><aside class="right">' +
        sectionHtml(
          "weather",
          T("weather"),
          T("weatherShort"),
          '<div class="weather">' +
            ic("weather", 52) +
            '<span class="big" data-sj="temp">--<sup>°C</sup></span><div class="conditions"><span data-sj="weather-city">--</span><br><span class="fine" data-sj="weather-range">--</span></div></div><canvas id="forecast" class="chart" width="630" height="117"></canvas><div class="times" data-sj="forecast-times"></div><div class="fine" data-sj="weather-source">Open-Meteo</div>',
          "weather"
        ) +
        sectionHtml(
          "calendar",
          T("agenda"),
          T("agendaShort"),
          '<div class="agenda" data-agenda-list></div><button class="sj-btn sj-add" type="button" data-sj="agenda">' +
            esc(T("addTask")) +
            "</button>",
          "agenda"
        ) +
        sectionHtml("map", T("map"), T("mapShort"), mapBlock(), "map") +
        '</aside><div class="bottom"><div class="caption"><small data-sj="caption-kicker">' +
        esc(stateKicker("standby")) +
        '</small><span data-sj="caption">' +
        esc(greeting()) +
        '</span><div class="sj-hint" id="sj-inline-hint" hidden></div></div>' +
        micbarHtml(false) +
        '<div class="subtitle"><span data-scene="2">' +
        ic("globe") +
        esc(T("earth")) +
        '</span><span data-scene="1">' +
        ic("wave") +
        esc(T("focus")) +
        '</span><span data-sj="chat">' +
        esc(T("chat")) +
        "</span></div></div>";
    }
    if (n === 1) {
      html =
        '<div class="control">' +
        ic("wave") +
        '<span data-sj="clock">' +
        esc(nowParts().hm) +
        "</span>　·　" +
        esc(T("voicePage")) +
        '</div><div class="bottom"><div class="caption"><small data-sj="voice-kicker">' +
        esc(T("voicePage")) +
        '</small><span data-sj="voice-caption">' +
        esc(T("waiting")) +
        '</span></div><div class="sj-voice-live" data-sj="voice-live"></div>' +
        micbarHtml(false) +
        '<div class="call"><span class="mono" data-sj="voice-state">' +
        esc(stateKicker("off")) +
        '</span><canvas id="listening" width="350" height="68" style="width:175px"></canvas><button class="mic sj-mic" type="button" data-sj="mic">' +
        ic("phone", 20) +
        "</button></div></div>";
    }
    if (n === 2) {
      html =
        '<aside class="left">' +
        timeBlock() +
        sectionHtml("clock", T("clock"), T("clockShort"), '<div data-sj="world"></div>') +
        sectionHtml("map", T("map"), T("mapShort"), mapBlock(), "map") +
        '</aside><aside class="right">' +
        sectionHtml(
          "pin",
          T("location"),
          T("locationShort"),
          '<div class="row"><span class="large" data-sj="city">--</span><small data-sj="city-en">--</small></div><div class="date" data-sj="coords-line">--</div>'
        ) +
        sectionHtml(
          "weather",
          T("weather"),
          T("weatherShort"),
          '<div class="weather">' +
            ic("weather", 52) +
            '<span class="big" data-sj="temp">--<sup>°C</sup></span><div class="conditions"><span data-sj="weather-city">--</span><br><span class="fine" data-sj="weather-range">--</span></div></div><canvas id="forecast" class="chart" width="630" height="117"></canvas><div class="times" data-sj="forecast-times"></div><div class="fine">Open-Meteo</div>',
          "weather"
        ) +
        sectionHtml(
          "globe",
          T("daylight"),
          T("daylightShort"),
          '<div class="row"><div><small>' +
            esc(T("sunrise")) +
            '</small><p class="num" data-sj="sunrise">--:--</p></div><div><small>' +
            esc(T("sunset")) +
            '</small><p class="num" data-sj="sunset">--:--</p></div></div><canvas id="sun" width="630" height="145" class="chart"></canvas><div class="times"><span>00:00</span><span>06:00</span><span>12:00</span><span>18:00</span><span>24:00</span></div>'
        ) +
        '</aside><div class="bottom"><div class="caption"><small>' +
        esc(T("earthKicker")) +
        '</small><span data-sj="earth-caption">' +
        esc(T("earthCap")) +
        "</span></div>" +
        micbarHtml(false) +
        '<div class="subtitle"><span data-scene="0">' +
        ic("home") +
        esc(T("console")) +
        '</span><span data-sj="chat">' +
        esc(T("chat")) +
        "</span></div></div>";
    }
    return headerHtml(n, k) + html + footHtml(k);
  }

  function ensureChrome() {
    var stage = $("#stage");
    if (!stage) return;
    if (!$("#sj-drag")) {
      var dragBar = document.createElement("div");
      dragBar.id = "sj-drag";
      dragBar.className = "pywebview-drag-region";
      stage.appendChild(dragBar);
    }
    if (!$("#winbar")) {
      var bar = document.createElement("div");
      bar.id = "winbar";
      bar.innerHTML =
        '<button class="sj-win" type="button" data-sj="win-min" title="' +
        esc(T("min")) +
        '">–</button><button class="sj-win" type="button" data-sj="win-full" title="' +
        esc(T("full")) +
        '">□</button><button class="sj-win" type="button" data-sj="win-close" title="' +
        esc(T("close")) +
        '">×</button>';
      stage.appendChild(bar);
    }
    if (!$("#sj-lang")) {
      var langBtn = document.createElement("button");
      langBtn.id = "sj-lang";
      langBtn.type = "button";
      langBtn.setAttribute("data-sj", "lang");
      stage.appendChild(langBtn);
    }
    if (!$("#sj-chrome")) {
      var chrome = document.createElement("div");
      chrome.id = "sj-chrome";
      chrome.innerHTML =
        '<aside class="sj-drawer" id="sj-chat"><div class="sj-head"><div><h2 data-sj="chat-title"></h2><small data-sj="chat-short"></small></div><div class="sj-row"><button class="sj-btn" type="button" data-sj="clear-history"></button><button class="sj-close" type="button" data-sj="close-panel">×</button></div></div><div class="sj-chat" id="sj-chat-list"></div></aside>' +
        '<aside class="sj-panel" id="sj-settings"><div class="sj-head"><div><h2 data-sj="set-title"></h2><small data-sj="set-short"></small></div><button class="sj-close" type="button" data-sj="close-panel">×</button></div><div class="sj-body" id="sj-settings-body"></div></aside>' +
        '<aside class="sj-panel" id="sj-agenda"><div class="sj-head"><div><h2 data-sj="agenda-title"></h2><small data-sj="agenda-short"></small></div><button class="sj-close" type="button" data-sj="close-panel">×</button></div><div class="sj-body" id="sj-agenda-body"></div></aside>' +
        '<aside class="sj-panel" id="sj-memory"><div class="sj-head"><div><h2 data-sj="memory-title"></h2><small data-sj="memory-short"></small></div><button class="sj-close" type="button" data-sj="close-panel">×</button></div><div class="sj-body" id="sj-memory-body"></div></aside>' +
        '<div id="sj-mapdlg"><div class="sj-head"><div><h2 data-sj="map-title"></h2><small data-sj="map-short"></small></div><button class="sj-close" type="button" data-sj="map-close">×</button></div><canvas id="sj-map-big" width="2000" height="1000"></canvas></div>' +
        '<div id="sj-remind"><span data-sj="remind-text"></span><button class="sj-btn" type="button" data-sj="remind-dismiss"></button></div>';
      stage.appendChild(chrome);
    }
    paintChromeText();
  }

  function paintChromeText() {
    var langBtn = $("#sj-lang");
    if (langBtn) {
      langBtn.textContent = T("langBtn");
      langBtn.title = T("langTitle");
    }
    var hint = $("#sj-inline-hint");
    if (hint) {
      hint.innerHTML = "";
      hint.appendChild(document.createTextNode(T("keyHint")));
      var go = document.createElement("button");
      go.type = "button";
      go.setAttribute("data-sj", "settings");
      go.textContent = T("goSettings");
      hint.appendChild(go);
    }
    setText('[data-sj="chat-title"]', T("chat"));
    setText('[data-sj="set-title"]', T("settings"));
    setText('[data-sj="agenda-title"]', T("agenda"));
    setText('[data-sj="memory-title"]', T("memory"));
    setText('[data-sj="map-title"]', T("map"));
    setText('[data-sj="chat-short"]', T("chatShort"));
    setText('[data-sj="set-short"]', T("settingsShort"));
    setText('[data-sj="agenda-short"]', T("agendaShort"));
    setText('[data-sj="memory-short"]', T("memoryShort"));
    setText('[data-sj="map-short"]', T("mapShort"));
    var clearBtn = $('[data-sj="clear-history"]');
    if (clearBtn) clearBtn.textContent = T("clearHistory");
    var dismiss = $('[data-sj="remind-dismiss"]');
    if (dismiss) dismiss.textContent = T("dismiss");
    $all('[data-sj="win-min"]').forEach(function (el) {
      el.title = T("min");
    });
    $all('[data-sj="win-full"]').forEach(function (el) {
      el.title = T("full");
    });
    $all('[data-sj="win-close"]').forEach(function (el) {
      el.title = T("close");
    });
    document.documentElement.lang = lang() === "en" ? "en" : "zh-CN";
    window.sjLang = lang();
  }

  function setText(sel, value) {
    $all(sel).forEach(function (el) {
      el.textContent = value;
    });
  }

  function drawLine(canvas, values, color) {
    if (!canvas) return;
    var c = canvas.getContext("2d");
    var w = canvas.width;
    var h = canvas.height;
    c.clearRect(0, 0, w, h);
    if (!values || !values.length) return;
    var nums = [];
    values.forEach(function (v) {
      if (typeof v === "number" && isFinite(v)) nums.push(v);
    });
    if (!nums.length) return;
    var min = Math.min.apply(null, nums);
    var max = Math.max.apply(null, nums);
    if (min === max) {
      min -= 1;
      max += 1;
    }
    var tone = color || "#ffcc85";
    function point(v, i) {
      return {
        x: values.length === 1 ? w / 2 : (i / (values.length - 1)) * (w - 16) + 8,
        y: h - 16 - ((v - min) / (max - min)) * (h - 34)
      };
    }
    var segments = [];
    var current = [];
    values.forEach(function (v, i) {
      if (typeof v !== "number" || !isFinite(v)) {
        if (current.length) segments.push(current);
        current = [];
        return;
      }
      current.push(point(v, i));
    });
    if (current.length) segments.push(current);

    c.save();
    c.strokeStyle = "rgba(255,255,255,0.08)";
    c.lineWidth = 1;
    var tick;
    for (tick = 0; tick < 5; tick += 1) {
      var tx = 8 + (tick / 4) * (w - 16);
      c.beginPath();
      c.moveTo(tx, h - 12);
      c.lineTo(tx, h - 6);
      c.stroke();
    }

    segments.forEach(function (pts) {
      if (pts.length === 1) {
        c.fillStyle = tone;
        c.beginPath();
        c.arc(pts[0].x, pts[0].y, 3.4, 0, Math.PI * 2);
        c.fill();
        return;
      }
      function trace() {
        c.beginPath();
        c.moveTo(pts[0].x, pts[0].y);
        var i;
        for (i = 0; i < pts.length - 1; i += 1) {
          var p0 = pts[i === 0 ? i : i - 1];
          var p1 = pts[i];
          var p2 = pts[i + 1];
          var p3 = pts[i + 2] || p2;
          var c1x = p1.x + (p2.x - p0.x) / 6;
          var c1y = p1.y + (p2.y - p0.y) / 6;
          var c2x = p2.x - (p3.x - p1.x) / 6;
          var c2y = p2.y - (p3.y - p1.y) / 6;
          c.bezierCurveTo(c1x, c1y, c2x, c2y, p2.x, p2.y);
        }
      }
      var fill = c.createLinearGradient(0, 8, 0, h - 8);
      fill.addColorStop(0, tone);
      fill.addColorStop(1, "rgba(0,0,0,0)");
      c.globalAlpha = 0.34;
      c.fillStyle = fill;
      trace();
      c.lineTo(pts[pts.length - 1].x, h - 14);
      c.lineTo(pts[0].x, h - 14);
      c.closePath();
      c.fill();
      c.globalAlpha = 1;
      c.strokeStyle = tone;
      c.lineWidth = 3.1;
      c.lineJoin = "round";
      c.lineCap = "round";
      trace();
      c.stroke();
      c.fillStyle = tone;
      c.beginPath();
      c.arc(pts[0].x, pts[0].y, 2.6, 0, Math.PI * 2);
      c.arc(pts[pts.length - 1].x, pts[pts.length - 1].y, 3.2, 0, Math.PI * 2);
      c.fill();
    });
    c.restore();
  }

  function drawSun(canvas, sunrise, sunset, color) {
    if (!canvas) return;
    var c = canvas.getContext("2d");
    var w = canvas.width;
    var h = canvas.height;
    c.clearRect(0, 0, w, h);
    function toMin(text) {
      var m = /^(\d{2}):(\d{2})$/.exec(text || "");
      return m ? Number(m[1]) * 60 + Number(m[2]) : null;
    }
    var rise = toMin(sunrise);
    var set = toMin(sunset);
    c.strokeStyle = color || "#ffcc85";
    c.lineWidth = 2.4;
    c.beginPath();
    for (var x = 0; x < w; x += 1) {
      var minute = (x / (w - 1)) * 1440;
      var y = h - 18;
      if (rise != null && set != null && minute >= rise && minute <= set) {
        var t = (minute - rise) / Math.max(1, set - rise);
        y = h - 18 - Math.sin(t * Math.PI) * (h - 36);
      }
      if (x === 0) c.moveTo(x, y);
      else c.lineTo(x, y);
    }
    c.stroke();
  }

  function drawListen(canvas, color) {
    if (!canvas) return;
    var c = canvas.getContext("2d");
    var w = canvas.width;
    var h = canvas.height;
    c.clearRect(0, 0, w, h);
    var pose = window.sjReact || {};
    var level = typeof pose.level === "number" ? pose.level : 0;
    c.strokeStyle = color || "#ffcc85";
    c.lineWidth = 3;
    c.beginPath();
    for (var x = 0; x < w; x += 8) {
      var amp = (0.25 + level) * (8 + 18 * Math.abs(Math.sin(x / 28 + Date.now() / 400)));
      c.moveTo(x, h / 2 - amp);
      c.lineTo(x, h / 2 + amp);
    }
    c.stroke();
  }

  function renderAgents() {
    var box = $('[data-sj="agents"]');
    if (!box) return;
    var model = settings().model || "deepseek-flash";
    var v = voice();
    var mem = (snap().memories || []).length;
    var net = (snap().system || {}).net;
    var rows = [
      ["spark", T("engine"), "DeepSeek", snap().hasKey ? model : T("unbound"), "chat"],
      ["wave", T("voice"), T("voiceShort"), voiceLabel(v.state || "off"), "voice"],
      ["mem", T("memories"), T("memoryShort"), mem + " " + (lang() === "en" && mem === 1 ? T("item") : T("items")), "memory"],
      ["cpu", T("net"), T("netShort"), net == null ? "--" : net + " MB/s", ""]
    ];
    box.innerHTML = rows
      .map(function (row) {
        return (
          '<div class="agent sj-click" data-sj="' +
          esc(row[4]) +
          '"><div class="sign">' +
          ic(row[0]) +
          '</div><div class="name">' +
          esc(row[1]) +
          "<br><small>" +
          esc(row[2]) +
          '</small></div><span class="tail">' +
          esc(row[3]) +
          "</span></div>"
        );
      })
      .join("");
  }

  function renderProgress() {
    var box = $("[data-progress]");
    if (!box) return;
    var tasks = todayTasks();
    var done = tasks.filter(function (item) {
      return item.done;
    }).length;
    var pct = tasks.length ? Math.round((done / tasks.length) * 100) : 0;
    var next = tasks.filter(function (item) {
      return !item.done;
    })[0];
    var meter = "";
    for (var i = 0; i < 40; i += 1) {
      meter += '<i class="' + (i < Math.round((pct / 100) * 40) ? "ok" : "") + '"></i>';
    }
    box.innerHTML =
      '<div class="row"><span class="num">' +
      pct +
      '%</span><span class="fine">' +
      esc(T("finished") + " " + done + " / " + tasks.length) +
      '</span></div><div class="meter">' +
      meter +
      '</div><div class="fine">' +
      esc(T("next") + " " + (next ? next.title : T("noTask"))) +
      "</div>";
  }

  function renderAgenda() {
    var box = $("[data-agenda-list]");
    if (!box) return;
    var tasks = todayTasks();
    if (!tasks.length) {
      box.innerHTML = '<div class="fine">' + esc(T("emptyAgenda")) + "</div>";
      return;
    }
    var now = nowParts().hm;
    box.innerHTML = tasks
      .map(function (item) {
        var cls = item.done ? "past" : item.time && item.time >= now ? "highlight" : "";
        return (
          '<div class="' +
          cls +
          '" data-id="' +
          esc(item.id) +
          '"><i></i><small>' +
          esc(item.time || "--:--") +
          "</small>" +
          esc(item.title) +
          (item.done ? ic("check") : ic("arrow")) +
          "</div>"
        );
      })
      .join("");
  }

  function renderWorld() {
    var box = $('[data-sj="world"]');
    if (!box) return;
    var zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
    var local = zone === "Asia/Shanghai" && cityInfo(settings().city) ? cityName(settings().city) : T("localClock");
    var rows = [{ cityZh: local, cityEn: local, en: "LOCAL", zh: T("localShort"), tz: Intl.DateTimeFormat().resolvedOptions().timeZone }].concat(WORLD);
    box.innerHTML = rows
      .map(function (row) {
        var name = lang() === "en" ? row.cityEn : row.cityZh;
        return (
          '<div class="agent"><div class="sign">' +
          ic("pin") +
          '</div><div class="name">' +
          esc(name) +
          "<br><small>" +
          esc(worldTag(row)) +
          '</small></div><span class="tail">' +
          esc(clockIn(row.tz)) +
          "</span></div>"
        );
      })
      .join("");
  }

  function fillComposer(force) {
    $all('[data-sj="composer"]').forEach(function (el) {
      if (force || document.activeElement !== el) el.value = state.draft;
    });
  }

  function paintLive() {
    var data = snap();
    var p = nowParts();
    var w = weather();
    var sys = data.system || {};
    var v = voice();
    var color = (colors[settings().skin || 0] || colors[0])[0];
    paintChromeText();

    setText('[data-sj="clock"]', p.hm);
    $all('[data-sj="date"]').forEach(function (el) {
      el.innerHTML = "";
      el.appendChild(document.createTextNode(p.date + " "));
      var span = document.createElement("span");
      span.textContent = p.offset;
      el.appendChild(span);
    });

    var weatherCity = cityName((w && w.city) || settings().city || "");
    var setCity = settings().city || (w && w.city) || "南京";
    setText('[data-sj="city"]', cityName(setCity) || "--");
    setText('[data-sj="city-en"]', T("cityTag"));
    setText('[data-sj="map-city"]', (lang() === "en" ? "Nanjing" : "南京") + " → " + (lang() === "en" ? "World cities" : "全球城市"));
    setText(
      '[data-sj="weather-city"]',
      w ? weatherCity + " · " + weatherDesc(w) : data.weatherError || T("noWeather")
    );
    var range = "--";
    if (w && w.low != null && w.high != null) range = w.low + "° – " + w.high + "°";
    setText('[data-sj="weather-range"]', range);
    $all('[data-sj="temp"]').forEach(function (el) {
      el.textContent = "";
      el.appendChild(document.createTextNode(w && w.temp != null ? String(w.temp) : "--"));
      var sup = document.createElement("sup");
      sup.textContent = "°C";
      el.appendChild(sup);
    });
    setText('[data-sj="sunrise"]', (w && w.sunrise) || "--:--");
    setText('[data-sj="sunset"]', (w && w.sunset) || "--:--");

    var coords = formatCoords(cityCoords(setCity, w));
    setText('[data-sj="coords"]', formatCoords(cityInfo('Nanjing').coords));
    setText('[data-sj="coords-line"]', coords);

    setText('[data-sj="cpu"]', "CPU " + (sys.cpu == null ? "--" : sys.cpu + "%"));
    setText('[data-sj="ram"]', "RAM " + (sys.memory == null ? "--" : sys.memory + "%"));
    setText('[data-sj="bat"]', "BAT " + (sys.battery == null ? "--" : sys.battery + "%"));

    var times = $('[data-sj="forecast-times"]');
    if (times) {
      times.innerHTML = "";
      var labels = w && w.hours && w.hours.length ? w.hours : [];
      if (!labels.length) {
        var start = new Date();
        for (var i = 0; i < 5; i += 1) {
          var slot = new Date(start.getTime() + i * 3 * 3600 * 1000);
          labels.push(pad(slot.getHours()) + ":00");
        }
      }
      labels.forEach(function (label) {
        var span = document.createElement("span");
        span.textContent = label;
        times.appendChild(span);
      });
    }

    renderAgents();
    renderProgress();
    renderAgenda();
    renderWorld();

    var caption = greeting();
    var kicker = stateKicker("standby");
    if (data.error) {
      caption = data.error;
      kicker = stateKicker("error");
    } else if (data.busy) {
      caption = T("thinking");
      kicker = stateKicker("thinking");
    } else if (v.state && v.state !== "off") {
      caption = voiceHint(v) || caption;
      kicker = stateKicker(v.state);
    }
    setText('[data-sj="caption"]', caption);
    setText('[data-sj="caption-kicker"]', kicker);
    var voiceState = v.state || "off";
    var voiceCaption = voiceState === "speaking" || voiceState === "thinking" ? voiceLabel(voiceState) : voiceHint(v);
    setText('[data-sj="voice-caption"]', voiceCaption);
    setText('[data-sj="voice-kicker"]', T("voiceShort"));
    setText('[data-sj="voice-state"]', stateKicker(voiceState));
    var hidePreWake = voiceState === "waiting" || voiceState === "off" || voiceState === "error" || voiceState === "loading";
    var live = data.busy ? data.partial || "" : hidePreWake ? "" : v.message || "";
    setText('[data-sj="voice-live"]', live === voiceCaption ? "" : live);
    paintMicMeter();
    setText('[data-sj="mini-say"]', widgetStatus(data, v));
    setText('[data-sj="mini-fine"]', "");
    var next = todayTasks().filter(function (item) {
      return !item.done;
    })[0];
    setText('[data-sj="mini-task-time"]', next && next.time ? next.time : "--:--");
    setText('[data-sj="mini-task"]', next ? next.title : T("noTask"));
    setText('[data-sj="earth-caption"]', T("earthCap"));

    $all('[data-sj="interrupt"]').forEach(function (el) {
      el.hidden = !data.busy;
    });

    var hint = $("#sj-inline-hint");
    if (hint) hint.hidden = !!data.hasKey;

    drawLine($("#forecast"), w && w.hourly ? w.hourly : [], color);
    if (typeof sys.cpu === "number") {
      state.loadHist.push(sys.cpu);
      if (state.loadHist.length > 40) state.loadHist.shift();
    }
    drawLine($("#load"), state.loadHist.length ? state.loadHist : [], color);
    drawSun($("#sun"), w && w.sunrise, w && w.sunset, color);
    drawListen($("#listening"), color);
    if (window.cityAtlas && $("#map")) {
      window.cityAtlas($("#map"), color, (colors[settings().skin || 0] || colors[0])[1], window.t || 0);
    }

    document.body.dataset.rings = String(settings().rings || 3);
    window.ringCount = settings().rings || 3;
    fillComposer(false);
    paintReminder();
    if (data.modelProgress != null) {
      var progressText = (lang() === "en" ? "Voice model download " : "语音模型下载 ") + data.modelProgress + "%";
      ["caption", "mini-say", "voice-caption"].forEach(function (key) {
        setText('[data-sj="' + key + '"]', progressText);
      });
    }
    if (state.panel === "chat") renderChat();
    if (state.panel === "settings") renderSettings(false);
    if (state.panel === "agenda") renderAgendaPanel();
    if (state.panel === "memory") renderMemoryPanel();
  }

  window.sjPaintLive = paintLive;

  function paintReminder() {
    var box = $("#sj-remind");
    if (!box) return;
    var item = snap().reminder;
    if (!item) {
      box.classList.remove("open");
      return;
    }
    box.classList.add("open");
    setText('[data-sj="remind-text"]', T("reminder") + " " + (item.time || "") + " " + (item.title || ""));
    box.dataset.key = item.key || "";
  }

  function pendingAssistant() {
    var history = snap().history || [];
    var partial = snap().partial || "";
    if (!partial) return "";
    var last = history.length ? history[history.length - 1] : null;
    if (last && last.role === "assistant" && last.content === partial) return "";
    return partial;
  }

  function renderChat() {
    var list = $("#sj-chat-list");
    if (!list) return;
    var nearBottom = list.scrollHeight - list.scrollTop - list.clientHeight < 48;
    var history = snap().history || [];
    var extra = pendingAssistant();
    var signature = JSON.stringify([history, extra, lang()]);
    if (list._last === signature) return;
    list._last = signature;
    list.innerHTML = "";
    if (!history.length && !extra) {
      var empty = document.createElement("div");
      empty.className = "sj-empty";
      empty.textContent = T("noHistory");
      list.appendChild(empty);
      return;
    }
    history.concat(extra ? [{ role: "assistant", content: extra }] : []).forEach(function (item) {
      list.appendChild(messageNode(item.role, item.content || ""));
    });
    if (state.stickChat || nearBottom) list.scrollTop = list.scrollHeight;
  }

  function messageNode(role, content) {
    var wrap = document.createElement("div");
    wrap.className = "sj-msg " + (role === "user" ? "user" : "assistant");
    var parts = String(content).split(/```/);
    parts.forEach(function (part, index) {
      if (index % 2 === 1) {
        var pre = document.createElement("pre");
        pre.textContent = part.replace(/^[a-zA-Z0-9_-]*\n/, "");
        wrap.appendChild(pre);
      } else if (part) {
        var span = document.createElement("span");
        span.textContent = part;
        wrap.appendChild(span);
      }
    });
    var copy = document.createElement("button");
    copy.className = "sj-copy";
    copy.type = "button";
    copy.textContent = T("copy");
    copy.addEventListener("click", function () {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(content);
      }
    });
    wrap.appendChild(copy);
    return wrap;
  }

  function keepField(body, selector) {
    var el = body.querySelector(selector);
    return el ? el.value : "";
  }

  function showPackStatus() {
    var button = $('[data-sj="get-voice"]');
    if (!button) return;
    var en = lang() === "en", ready = !!snap().voicePackReady, pct = snap().speakerProgress;
    var kws = $('[data-sj="get-keyword"]'), progress = snap().keywordProgress;
    if (kws) {
      kws.disabled = !!snap().keywordReady || progress != null;
      kws.textContent = snap().keywordReady ? (en ? "Wake assist ready" : "增强唤醒已就绪") :
        progress != null ? (en ? "Installing " : "正在安装 ") + progress + "%" :
        (en ? "Get wake assist · 33 MB" : "下载增强唤醒 · 33 MB");
    }
    button.disabled = ready || pct != null;
    button.textContent = ready ? (en ? "Local voice ready" : "本地男声已就绪") :
      pct != null ? (en ? "Installing " : "正在安装 ") + pct + "%" :
      (en ? "Get local voice · 350 MB" : "下载本地男声 · 350 MB");
    var help = $("#sj-voice-help");
    if (help) help.textContent = ready ? (en ? "Mandarin and British English. Speech stays on this device." : "普通话与英式英语，朗读在本机完成。") :
      (en ? "Windows voices are used until the local pack is installed." : "安装语音包前使用 Windows 系统声音。");
  }

  async function getSpeechPack(kind) {
    var en = lang() === "en", kws = kind === "get-keyword", button = $('[data-sj="' + kind + '"]');
    if (!button || button.disabled) return;
    var details = kws ? (en ? "Download the 33 MB bilingual Zipformer wake model from sherpa-onnx on GitHub? This won't turn on the mic." :
      "从 sherpa-onnx 官方 GitHub 发布页下载约 33 MB 的 Zipformer 中英唤醒模型？不会开启麦克风。") :
      (en ? "Download the Kokoro bilingual voice from sherpa-onnx on GitHub? About 350 MB, Apache 2.0. This won't turn on the mic." :
        "从 sherpa-onnx 官方 GitHub 发布页下载 Kokoro 中英双语包？约 350 MB，Apache 2.0 许可。不会开启麦克风。");
    if (!window.confirm(details)) return;
    button.disabled = true;
    var ok = false;
    try {
      var result = await callApi(kws ? "prepare_keyword" : "prepare_speaker");
      ok = !!(result && result.ok);
    } finally {
      await refresh();
      showPackStatus();
      var note = $("#sj-pack-error");
      if (!ok && note) {
        note.textContent = en ? "Voice download failed. Select the download button to retry." : "语音包下载失败，可点击下载按钮重试。";
      }
    }
  }

  function renderSettings(force) {
    var body = $("#sj-settings-body");
    if (!body) return;
    var cityVal = keepField(body, '[data-field="city"]');
    var keyVal = keepField(body, '[data-field="key"]');
    if (!force && body.dataset.ready === "1" && state.lastLang === lang()) {
      showPackStatus();
      body.querySelectorAll("[data-rings]").forEach(function (btn) {
        btn.classList.toggle("primary", +btn.dataset.rings === settings().rings);
      });
      return;
    }
    var s = settings();
    body.dataset.ready = "1";
    body.innerHTML =
      '<div class="sj-field"><label>' +
      esc(T("city")) +
      '</label><input data-field="city" value="' +
      esc(cityName(cityVal || s.city || "")) +
      '"></div>' +
      '<div class="sj-field"><label>' +
      esc(T("model")) +
      '</label><select data-field="model"><option value="deepseek-flash">deepseek-flash</option><option value="deepseek-v4-pro">deepseek-v4-pro</option></select></div>' +
      '<div class="sj-field"><label>' +
      esc(T("skin")) +
      '</label><select data-field="skin"><option value="0">' +
      esc(lang() === "en" ? SKIN_EN[0] : colors[0][3]) +
      '</option><option value="1">' +
      esc(lang() === "en" ? SKIN_EN[1] : colors[1][3]) +
      '</option><option value="2">' +
      esc(lang() === "en" ? SKIN_EN[2] : colors[2][3]) +
      '</option><option value="3">' +
      esc(lang() === "en" ? SKIN_EN[3] : colors[3][3]) +
      '</option><option value="4">' +
      esc(lang() === "en" ? SKIN_EN[4] : colors[4][3]) +
      "</option></select></div>" +
      '<div class="sj-row"><label><input type="checkbox" data-field="speak"' +
      (s.speak ? " checked" : "") +
      "> " +
      esc(T("speak")) +
      "</label></div>" +
      '<div class="sj-field"><label for="sj-voice-style">' + (lang() === "en" ? "Read-aloud voice" : "朗读声音") +
      '</label><select id="sj-voice-style" data-field="voiceStyle"><option value="butler">' +
      (lang() === "en" ? "Low · subtle electronic tone" : "沉稳男声 · 轻微电子质感") +
      '</option><option value="natural">' + (lang() === "en" ? "Natural male voice" : "自然男声") +
      '</option><option value="system">' + (lang() === "en" ? "Windows system voice" : "Windows 原声") +
      '</option></select></div><div class="sj-row" style="flex-wrap:wrap"><button type="button" class="sj-btn" data-sj="get-voice"></button>' +
      '<button type="button" class="sj-btn" data-sj="get-keyword"></button></div>' +
      '<div class="sj-muted" id="sj-pack-error" role="alert"></div>' +
      '<div class="sj-muted" id="sj-voice-help" role="status"></div>' +
      '<div class="sj-row"><button class="sj-btn" type="button" data-rings="1">' +
      esc(T("rings1")) +
      '</button><button class="sj-btn" type="button" data-rings="3">' +
      esc(T("rings3")) +
      "</button></div>" +
      '<div class="sj-field"><label>' +
      esc(T("key")) +
      '</label><input data-field="key" type="password" autocomplete="off" spellcheck="false" placeholder="' +
      esc(snap().hasKey ? T("keySaved") : T("keyEmpty")) +
      '"></div>' +
      '<div class="sj-row"><button class="sj-btn primary" type="button" data-sj="save-settings">' +
      esc(T("save")) +
      '</button><button class="sj-btn" type="button" data-sj="save-key">' +
      esc(T("saveKey")) +
      '</button><button class="sj-btn" type="button" data-sj="test-key">' +
      esc(T("testKey")) +
      '</button><button class="sj-btn" type="button" data-sj="clear-key">' +
      esc(T("clearKey")) +
      "</button></div>" +
      '<div class="sj-muted" id="sj-settings-msg" role="status"></div>' +
      '<p class="sj-muted sj-notice">' + (lang() === "en" ?
        "Speech is recognized on this PC. General chat sends your question, up to 20 recent messages and 20 memories, today’s tasks, local time, city and weather to DeepSeek. API charges may apply. Local commands stay on this PC. Weather uses Open-Meteo." :
        "语音在本机识别。普通聊天会将问题、最近 20 条对话、最近 20 条记忆、今日日程、时间、城市和天气发送给 DeepSeek，可能产生 API 费用。本地指令在电脑上执行。天气由 Open-Meteo 提供。") + '</p>';
    body.querySelectorAll("[data-rings]").forEach(function (btn) {
      btn.classList.toggle("primary", +btn.dataset.rings === s.rings);
    });
    body.querySelector('[data-field="model"]').value = s.model || "deepseek-flash";
    body.querySelector('[data-field="voiceStyle"]').value = s.voiceStyle || "butler";
    showPackStatus();
    body.querySelector('[data-field="skin"]').value = String(s.skin || 0);
    if (keyVal) body.querySelector('[data-field="key"]').value = keyVal;
  }

  function renderAgendaPanel() {
    var body = $("#sj-agenda-body");
    if (!body) return;
    var titleVal = ($("#sj-task-title") || {}).value || "";
    var timeVal = ($("#sj-task-time") || {}).value || "";
    var dateVal = ($("#sj-task-date") || {}).value || nowParts().iso;
    if (body.contains(document.activeElement) && body.dataset.ready === "1" && state.lastLang === lang()) return;
    var tasks = snap().tasks || [];
    var list = tasks
      .map(function (item) {
        return (
          '<div class="sj-item' +
          (item.done ? " done" : "") +
          '"><button class="sj-btn" type="button" data-toggle="' +
          esc(item.id) +
          '">' +
          esc(item.done ? T("undo") : T("done")) +
          '</button><div class="grow">' +
          esc((item.date || "") + " " + (item.time || "") + "  " + (item.title || "")) +
          '</div><button class="sj-btn" type="button" data-del-task="' +
          esc(item.id) +
          '">' +
          esc(T("del")) +
          "</button></div>"
        );
      })
      .join("");
    body.dataset.ready = "1";
    body.innerHTML =
      '<div class="sj-row"><input id="sj-task-title" placeholder="' +
      esc(T("placeholderTask")) +
      '" value="' +
      esc(titleVal) +
      '"><input id="sj-task-time" placeholder="HH:MM" value="' +
      esc(timeVal) +
      '"><input id="sj-task-date" placeholder="YYYY-MM-DD" value="' +
      esc(dateVal) +
      '"><button class="sj-btn primary" type="button" data-sj="add-task">' +
      esc(T("add")) +
      '</button></div><div class="sj-list">' +
      (list || '<div class="sj-empty">' + esc(T("emptyAgenda")) + "</div>") +
      "</div>";
  }

  function renderMemoryPanel() {
    var body = $("#sj-memory-body");
    if (!body) return;
    var memVal = ($("#sj-mem-text") || {}).value || "";
    if (body.contains(document.activeElement) && body.dataset.ready === "1" && state.lastLang === lang()) return;
    var list = (snap().memories || [])
      .map(function (item) {
        return (
          '<div class="sj-item"><div class="grow">' +
          esc(item.text || "") +
          '</div><button class="sj-btn" type="button" data-del-mem="' +
          esc(item.id) +
          '">' +
          esc(T("del")) +
          "</button></div>"
        );
      })
      .join("");
    body.dataset.ready = "1";
    body.innerHTML =
      '<div class="sj-row"><input id="sj-mem-text" placeholder="' +
      esc(T("placeholderMem")) +
      '" value="' +
      esc(memVal) +
      '"><button class="sj-btn primary" type="button" data-sj="add-memory">' +
      esc(T("add")) +
      '</button></div><div class="sj-list">' +
      (list || '<div class="sj-empty">' + esc(T("emptyMemory")) + "</div>") +
      "</div>";
  }

  function openPanel(name) {
    state.panel = name;
    ["chat", "settings", "agenda", "memory"].forEach(function (item) {
      var el = $("#sj-" + item);
      if (el) el.classList.toggle("open", item === name);
    });
    if (name === "chat") {
      state.stickChat = true;
      renderChat();
    }
    if (name === "settings") {
      var body = $("#sj-settings-body");
      if (body) body.dataset.ready = "0";
      renderSettings(true);
    }
    if (name === "agenda") {
      var agenda = $("#sj-agenda-body");
      if (agenda) agenda.dataset.ready = "0";
      renderAgendaPanel();
    }
    if (name === "memory") {
      var memory = $("#sj-memory-body");
      if (memory) memory.dataset.ready = "0";
      renderMemoryPanel();
    }
  }

  function closePanel() {
    var secret = document.querySelector('[data-field="key"]');
    if (secret) secret.value = "";
    state.panel = "";
    $all(".sj-panel, .sj-drawer").forEach(function (el) {
      el.classList.remove("open");
    });
  }

  function openMap() {
    state.mapOpen = true;
    var dlg = $("#sj-mapdlg");
    if (dlg) dlg.classList.add("open");
    var canvas = $("#sj-map-big");
    var pair = colors[settings().skin || 0] || colors[0];
    if (canvas && window.cityAtlas) window.cityAtlas(canvas, pair[0], pair[1], window.t || 0);
  }

  function closeMap() {
    state.mapOpen = false;
    var dlg = $("#sj-mapdlg");
    if (dlg) dlg.classList.remove("open");
  }

  window.sjCloseOverlay = function () {
    if (state.mapOpen) {
      closeMap();
      return;
    }
    if (state.panel) {
      closePanel();
      return;
    }
    if (snap().fullscreen && api()) {
      callApi("window_action", "full").then(refresh);
      return;
    }
    if (typeof window.sjSwitchView === "function") window.sjSwitchView(0);
    else if (typeof window.goto === "function") window.goto(0);
  };

  window.sjToggleRings = function () {
    var next = (settings().rings || 3) === 3 ? 1 : 3;
    callApi("change", "settings", { rings: next }).then(refresh);
  };

  async function callApi(name, arg, arg2) {
    var bridge = api();
    if (!bridge || typeof bridge[name] !== "function") {
      return { ok: false, error: lang() === "en" ? "Host API is not ready" : "主程序接口尚未就绪" };
    }
    try {
      if (arg2 !== undefined) return await bridge[name](arg, arg2);
      return arg === undefined ? await bridge[name]() : await bridge[name](arg);
    } catch (err) {
      return { ok: false, error: lang() === "en" ? "Call failed" : "调用失败" };
    }
  }

  async function refresh() {
    if (state.polling) return;
    var bridge = api();
    if (!bridge || typeof bridge.snapshot !== "function") { schedulePoll(); return; }
    state.polling = true;
    try {
      var data = await bridge.snapshot();
      state.data = data || {};
      window.sjData = state.data;
      var skinNow = settings().skin;
      var langNow = settings().lang || "zh";
      var langChanged = state.lastLang != null && langNow !== state.lastLang;
      if (langChanged) {
        ["sj-settings-body", "sj-agenda-body", "sj-memory-body"].forEach(function (id) {
          var body = document.getElementById(id);
          if (body) body.dataset.ready = "0";
        });
      }
      if (
        typeof window.render === "function" &&
        ((state.lastSkin != null && skinNow !== state.lastSkin) || langChanged)
      ) {
        state.lastSkin = skinNow;
        state.lastLang = langNow;
        await window.render(window.mode, skinNow, window.t);
      } else {
        state.lastSkin = skinNow;
        state.lastLang = langNow;
        paintLive();
      }
    } catch (err) {
      /* keep last good snapshot */
    } finally {
      state.polling = false;
      schedulePoll();
    }
  }

  function schedulePoll() {
    clearTimeout(state.pollTimer);
    var wait = snap().busy ? 135 : voice().enabled ? 370 : 900;
    state.pollTimer = setTimeout(refresh, wait);
  }

  // Keep the waveform responsive without repopulating the dashboard every 90 ms.
  async function syncVoiceLevel() {
    var bridge = api();
    try {
      if (voice().enabled && !document.hidden && bridge && bridge.voice_level) {
        var v = await bridge.voice_level();
        if (voice().enabled && v && v.enabled) {
          voice().level = v.level;
          voice().state = v.state;
          if (typeof v.outputLevel === "number") voice().outputLevel = v.outputLevel;
          if (typeof v.message === "string") voice().message = v.message;
          paintMicMeter();
        }
      }
    } catch (_) {
      // A regular snapshot restores all fields after window transitions.
    } finally {
      setTimeout(syncVoiceLevel, voice().enabled ? 90 : 420);
    }
  }
  setTimeout(syncVoiceLevel, 400);

  var voiceBusy = false;
  async function toggleMic() {
    if (voiceBusy) return;
    voiceBusy = true;
    try {
      var english = lang() === "en";
      var current = voice();
      var wantOn = current.state === "error" ? true : !current.enabled;
      var result = snap().modelReady === false && !current.enabled
          ? { download: true } : await callApi("voice", wantOn);
      if (result && result.download) {
        var notice = english
          ? "Download the local voice models now? About 238 MB. SenseVoiceSmall uses the FunASR Model License. Silero VAD uses MIT. Files come from Hugging Face or its mirror. The microphone stays off until you click it again."
          : "下载约 238 MB 的本地语音模型？SenseVoiceSmall 遵循 FunASR 模型许可，Silero VAD 遵循 MIT 许可。文件来自 Hugging Face 或其镜像。下载后需再次点击才会开启麦克风。";
        if (!window.confirm(notice)) return;
        var reply = await callApi("prepare_voice");
        window.alert(reply && reply.ok
          ? (english ? "Voice models verified. Click the mic when ready." : "语音模型校验通过。准备好后再点击麦克风。")
          : (english ? "Download failed. Click the mic to retry." : "下载失败，点击麦克风重试。"));
      }
    } finally {
      voiceBusy = false;
      await refresh();
    }
  }

  async function sendDraft() {
    if (snap().busy) return;
    var text = (state.draft || "").trim();
    if (!text) return;
    state.draft = "";
    fillComposer(true);
    openPanel("chat");
    var result = await callApi("send", text);
    if (result && result.ok === false && result.error) {
      state.data = state.data || {};
      state.draft = text;
      fillComposer(true);
      state.data.error = result.error;
      paintLive();
    }
    refresh();
  }

  function typingTarget(el) {
    if (!el) return false;
    var tag = (el.tagName || "").toLowerCase();
    return tag === "input" || tag === "textarea" || tag === "select" || el.isContentEditable;
  }

  var HANDLED_SJ = {
    settings: 1,
    weather: 1,
    agenda: 1,
    memory: 1,
    chat: 1,
    voice: 1,
    mic: 1,
    talk: 1,
    map: 1,
    "map-close": 1,
    "remind-dismiss": 1,
    "close-panel": 1,
    interrupt: 1,
    send: 1,
    "clear-history": 1,
    "save-settings": 1,
    "get-voice": 1,
    "get-keyword": 1,
    "save-key": 1,
    "clear-key": 1,
    "test-key": 1,
    "add-task": 1,
    "add-memory": 1,
    lang: 1,
    "win-min": 1,
    "win-full": 1,
    "win-close": 1,
    "widget-on": 1,
    "widget-off": 1
  };

  function actionNode(start) {
    var node = start;
    while (node && node.nodeType === 1) {
      if (
        node.hasAttribute("data-scene") ||
        node.hasAttribute("data-color") ||
        node.hasAttribute("data-toggle") ||
        node.hasAttribute("data-del-task") ||
        node.hasAttribute("data-del-mem") ||
        node.hasAttribute("data-rings") ||
        node.hasAttribute("data-agenda-list") ||
        node.hasAttribute("data-full")
      ) {
        return node;
      }
      var sj = node.getAttribute("data-sj");
      if (sj && HANDLED_SJ[sj]) return node;
      node = node.parentElement;
    }
    return null;
  }

  function bindEvents() {
    document.addEventListener(
      "click",
      function (event) {
        var el = actionNode(event.target);
        if (!el) return;

        if ((el.hasAttribute("data-scene") && el.getAttribute("data-scene") === "3") ||
            el.dataset.sj === "widget-on" || el.dataset.sj === "widget-off") {
          event.preventDefault();
          event.stopPropagation();
          window.sjSwitchView(el.dataset.sj === "widget-off" ? 0 : 3);
          return;
        }
        if (el.dataset.sj === "lang") {
          event.preventDefault();
          event.stopPropagation();
          var next = lang() === "en" ? "zh" : "en";
          callApi("change", "settings", { lang: next }).then(refresh);
          return;
        }
        if (el.dataset.sj === "win-min") {
          event.preventDefault();
          event.stopPropagation();
          callApi("window_action", "min");
          return;
        }
        if (el.dataset.sj === "win-full") {
          event.preventDefault();
          event.stopPropagation();
          callApi("window_action", "full");
          return;
        }
        if (el.dataset.sj === "win-close") {
          event.preventDefault();
          event.stopPropagation();
          callApi("window_action", "close");
          return;
        }
        if (el.dataset.sj === "settings" || el.dataset.sj === "weather") {
          event.preventDefault();
          event.stopPropagation();
          openPanel("settings");
          return;
        }
        if (el.dataset.sj === "agenda" || el.hasAttribute("data-agenda-list")) {
          event.preventDefault();
          event.stopPropagation();
          openPanel("agenda");
          return;
        }
        if (el.dataset.sj === "memory") {
          event.preventDefault();
          event.stopPropagation();
          openPanel("memory");
          return;
        }
        if (el.dataset.sj === "chat") {
          event.preventDefault();
          event.stopPropagation();
          openPanel("chat");
          return;
        }
        if (el.dataset.sj === "talk") {
          event.preventDefault();
          event.stopPropagation();
          if (voice().enabled && voice().state === "waiting" && !snap().busy) {
            callApi("wake_now").then(refresh);
          }
          return;
        }
        if (el.dataset.sj === "voice" || el.dataset.sj === "mic") {
          event.preventDefault();
          event.stopPropagation();
          toggleMic();
          return;
        }
        if (el.dataset.sj === "map") {
          event.preventDefault();
          event.stopPropagation();
          openMap();
          return;
        }
        if (el.dataset.sj === "map-close") {
          event.preventDefault();
          event.stopPropagation();
          closeMap();
          return;
        }
        if (el.dataset.sj === "remind-dismiss") {
          event.preventDefault();
          event.stopPropagation();
          callApi("dismiss_reminder", ($("#sj-remind") || {}).dataset.key || "").then(refresh);
          return;
        }
        if (el.dataset.sj === "close-panel") {
          event.preventDefault();
          event.stopPropagation();
          closePanel();
          return;
        }
        if (el.dataset.sj === "interrupt") {
          event.preventDefault();
          event.stopPropagation();
          callApi("interrupt").then(refresh);
          return;
        }
        if (el.dataset.sj === "send") {
          event.preventDefault();
          event.stopPropagation();
          sendDraft();
          return;
        }
        if (el.dataset.sj === "clear-history") {
          event.preventDefault();
          event.stopPropagation();
          if (!window.confirm(T("confirmHistory"))) return;
          callApi("change", "clear_history", {}).then(refresh);
          return;
        }
        if (el.dataset.sj === "get-voice" || el.dataset.sj === "get-keyword") {
          event.preventDefault();
          event.stopPropagation();
          setText("#sj-pack-error", "");
          getSpeechPack(el.dataset.sj);
          return;
        }
        if (el.dataset.sj === "save-settings") {
          event.preventDefault();
          event.stopPropagation();
          saveSettings();
          return;
        }
        if (el.dataset.sj === "save-key") {
          event.preventDefault();
          event.stopPropagation();
          saveKey(false);
          return;
        }
        if (el.dataset.sj === "clear-key") {
          event.preventDefault();
          event.stopPropagation();
          saveKey(true);
          return;
        }
        if (el.dataset.sj === "test-key") {
          event.preventDefault();
          event.stopPropagation();
          testKey();
          return;
        }
        if (el.dataset.sj === "add-task") {
          event.preventDefault();
          event.stopPropagation();
          addTask();
          return;
        }
        if (el.dataset.sj === "add-memory") {
          event.preventDefault();
          event.stopPropagation();
          addMemory();
          return;
        }
        if (el.dataset.toggle) {
          event.preventDefault();
          event.stopPropagation();
          callApi("change", "task_toggle", { id: el.dataset.toggle }).then(function () {
            var body = $("#sj-agenda-body");
            if (body) body.dataset.ready = "0";
            refresh();
          });
          return;
        }
        if (el.dataset.delTask) {
          event.preventDefault();
          event.stopPropagation();
          callApi("change", "task_delete", { id: el.dataset.delTask }).then(function () {
            var body = $("#sj-agenda-body");
            if (body) body.dataset.ready = "0";
            refresh();
          });
          return;
        }
        if (el.dataset.delMem) {
          event.preventDefault();
          event.stopPropagation();
          callApi("change", "memory_delete", { id: el.dataset.delMem }).then(function () {
            var body = $("#sj-memory-body");
            if (body) body.dataset.ready = "0";
            refresh();
          });
          return;
        }
        if (el.dataset.rings) {
          event.preventDefault();
          event.stopPropagation();
          callApi("change", "settings", { rings: Number(el.dataset.rings) }).then(refresh);
          return;
        }
        if (el.hasAttribute("data-color")) {
          callApi("change", "settings", { skin: Number(el.dataset.color) });
        }
      },
      true
    );

    document.addEventListener(
      "input",
      function (event) {
        if (event.target && event.target.matches('[data-sj="composer"]')) {
          state.draft = event.target.value;
          paintMicMeter();
        }
      },
      true
    );

    document.addEventListener(
      "scroll",
      function (event) {
        if (event.target && event.target.id === "sj-chat-list") {
          var list = event.target;
          state.stickChat = list.scrollHeight - list.scrollTop - list.clientHeight < 48;
        }
      },
      true
    );

    document.addEventListener(
      "compositionstart",
      function (event) {
        if (event.target && event.target.matches('[data-sj="composer"]')) state.composing = true;
      },
      true
    );
    document.addEventListener(
      "compositionend",
      function (event) {
        if (event.target && event.target.matches('[data-sj="composer"]')) state.composing = false;
      },
      true
    );

    document.addEventListener(
      "keydown",
      function (event) {
        if (typingTarget(event.target)) {
          event.stopPropagation();
          if (
            event.target.matches('[data-sj="composer"]') &&
            event.key === "Enter" &&
            !event.shiftKey &&
            !state.composing &&
            !event.isComposing &&
            event.keyCode !== 229
          ) {
            event.preventDefault();
            sendDraft();
          }
        }
      },
      true
    );
  }

  async function saveSettings() {
    var body = $("#sj-settings-body");
    if (!body) return;
    var entered = body.querySelector('[data-field="city"]').value.trim();
    var payload = {
      city: entered === cityName(settings().city) ? settings().city : entered,
      voiceStyle: body.querySelector('[data-field="voiceStyle"]').value,
      model: body.querySelector('[data-field="model"]').value,
      skin: Number(body.querySelector('[data-field="skin"]').value),
      speak: body.querySelector('[data-field="speak"]').checked
    };
    var result = await callApi("change", "settings", payload);
    var msg = $("#sj-settings-msg");
    if (msg) msg.textContent = result && result.ok === false ? result.error || (lang() === "en" ? "Save failed" : "保存失败") : lang() === "en" ? "Settings saved" : "设置已保存";
    refresh();
  }

  async function saveKey(clear) {
    if (clear && !window.confirm(T("confirmClear"))) return;
    var body = $("#sj-settings-body");
    var input = body && body.querySelector('[data-field="key"]');
    var value = clear ? "" : input ? input.value : "";
    if (!clear && !value.trim()) {
      $("#sj-settings-msg").textContent = lang() === "en" ? "Paste a new key first." : "请先输入新密钥。";
      return;
    }
    var result = await callApi("change", "key", { value: value });
    if (input && result && result.ok) input.placeholder = clear ? T("keyEmpty") : T("keySaved");
    if (input) input.value = "";
    var msg = $("#sj-settings-msg");
    if (msg) {
      msg.textContent =
        result && result.ok === false
          ? result.error || (lang() === "en" ? "Key was not saved" : "密钥未保存")
          : clear
            ? lang() === "en"
              ? "Key deleted"
              : "密钥已删除"
            : lang() === "en"
              ? "Key saved"
              : "密钥已保存";
    }
    refresh();
  }

  async function testKey() {
    if (!window.confirm(T("confirmTest"))) return;
    var result = await callApi("test_key");
    var msg = $("#sj-settings-msg");
    if (msg) msg.textContent = (result && (result.message || result.error)) || (lang() === "en" ? "Test finished" : "测试完成");
  }

  async function addTask() {
    var result = await callApi("change", "task_add", {
      title: ($("#sj-task-title") || {}).value || "",
      time: ($("#sj-task-time") || {}).value || "",
      date: ($("#sj-task-date") || {}).value || nowParts().iso
    });
    if (result && result.ok === false) {
      var field = $("#sj-task-title");
      if (field) {
        field.setCustomValidity(lang() === "en" ? "Please check your entry." : "请检查输入的内容。");
        field.reportValidity();
        field.oninput = function () { field.setCustomValidity(""); };
      }
      return;
    }
    if ($("#sj-task-title")) $("#sj-task-title").value = "";
    var body = $("#sj-agenda-body");
    if (body) body.dataset.ready = "0";
    refresh();
  }

  async function addMemory() {
    var result = await callApi("change", "memory_add", {
      text: ($("#sj-mem-text") || {}).value || ""
    });
    if (result && result.ok === false) {
      var field = $("#sj-mem-text");
      if (field) {
        field.setCustomValidity(lang() === "en" ? "Please check your entry." : "请检查输入的内容。");
        field.reportValidity();
        field.oninput = function () { field.setCustomValidity(""); };
      }
      return;
    }
    if ($("#sj-mem-text")) $("#sj-mem-text").value = "";
    var body = $("#sj-memory-body");
    if (body) body.dataset.ready = "0";
    refresh();
  }

  function wrapRender() {
    var raw = window.render;
    if (typeof raw !== "function" || raw._sjWrapped) return;
    var wrapped = async function (n, k, at) {
      await raw(n, k, at);
      ensureChrome();
      paintLive();
    };
    wrapped._sjWrapped = true;
    window.render = wrapped;
    window.goto = function (n) {
      return wrapped(n, window.skin, window.t);
    };
  }

  async function waitFor(check, limit) {
    var start = Date.now();
    while (!check()) {
      if (limit && Date.now() - start > limit) return false;
      await new Promise(function (resolve) {
        setTimeout(resolve, 50);
      });
    }
    return true;
  }

  async function start() {
    ensureChrome();
    await waitFor(function () {
      return window.ready;
    });
    await waitFor(function () {
      return api() && typeof api().snapshot === 'function';
    });
    window.layout = layoutLive;
    wrapRender();
    ensureChrome();
    bindEvents();
    await refresh();
    var startMode = snap().widgetMode ? 3 : window.mode;
    await window.render(startMode, settings().skin || window.skin, window.t);
  }

  window.layout = layoutLive;
  window.sjPaintLive = paintLive;
  ensureChrome();
  start();
})();
