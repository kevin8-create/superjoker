/* Nanjing world atlas + rotatable earth. No network, no DOM writes. */
(function (root) {
  "use strict";

  var SHIFT = 138.2;
  var LAT_MAX = 85;
  var LAT_MIN = -56;
  var NANJING = { name: "南京", en: "Nanjing", short: "NKG", lon: 118.7969, lat: 32.0603, tz: "Asia/Shanghai" };
  var CITIES = [
    NANJING,
    { name: "纽约", en: "New York", short: "NYC", lon: -74.006, lat: 40.7128, tz: "America/New_York", arc: true },
    { name: "伦敦", en: "London", short: "LON", lon: -0.1278, lat: 51.5074, tz: "Europe/London", arc: true },
    { name: "东京", en: "Tokyo", short: "TYO", lon: 139.6503, lat: 35.6762, tz: "Asia/Tokyo", arc: true },
    { name: "新加坡", en: "Singapore", short: "SIN", lon: 103.8198, lat: 1.3521, tz: "Asia/Singapore", arc: true },
    { name: "悉尼", en: "Sydney", short: "SYD", lon: 151.2093, lat: -33.8688, tz: "Australia/Sydney", arc: true },
    { name: "迪拜", en: "Dubai", short: "DXB", lon: 55.2708, lat: 25.2048, tz: "Asia/Dubai", arc: true },
    { name: "巴黎", en: "Paris", short: "PAR", lon: 2.3522, lat: 48.8566, tz: "Europe/Paris" },
    { name: "洛杉矶", en: "Los Angeles", short: "LAX", lon: -118.2437, lat: 34.0522, tz: "America/Los_Angeles" },
    { name: "莫斯科", en: "Moscow", short: "MOW", lon: 37.6173, lat: 55.7558, tz: "Europe/Moscow" },
    { name: "开罗", en: "Cairo", short: "CAI", lon: 31.2357, lat: 30.0444, tz: "Africa/Cairo" },
    { name: "圣保罗", en: "Sao Paulo", short: "SAO", lon: -46.6333, lat: -23.5505, tz: "America/Sao_Paulo" },
    { name: "孟买", en: "Mumbai", short: "BOM", lon: 72.8777, lat: 19.076, tz: "Asia/Kolkata" }
  ];

  function cityLabel(city) {
    var lang = ((root.sjData || {}).settings || {}).lang || root.sjLang || "zh";
    return lang === "en" ? city.en || city.name : city.name;
  }

  const mapCaches = new WeakMap();
  var texCache = { day: null, night: null, dayTex: null, nightTex: null };
  var earthGL = typeof WeakMap === "function" ? new WeakMap() : null;
  var earthFallback = typeof WeakMap === "function" ? new WeakMap() : null;

  function clamp(v, a, b) {
    return v < a ? a : v > b ? b : v;
  }

  function parseHex(hex, fallback) {
    var h = String(hex || fallback || "").replace("#", "");
    if (!/^[0-9a-fA-F]{6}$/.test(h)) h = String(fallback || "ffc57a").replace("#", "");
    return {
      r: parseInt(h.slice(0, 2), 16),
      g: parseInt(h.slice(2, 4), 16),
      b: parseInt(h.slice(4, 6), 16)
    };
  }

  function rgba(c, a) {
    return "rgba(" + (c.r | 0) + "," + (c.g | 0) + "," + (c.b | 0) + "," + a + ")";
  }

  function images() {
    var doc = root.document;
    if (!doc) return { day: null, night: null };
    return {
      day: doc.getElementById("day"),
      night: doc.getElementById("night")
    };
  }

  function rasterize(image) {
    if (!image || !image.naturalWidth) return null;
    var c = document.createElement("canvas");
    c.width = image.naturalWidth;
    c.height = image.naturalHeight;
    var g = c.getContext("2d");
    g.drawImage(image, 0, 0);
    return { w: c.width, h: c.height, data: g.getImageData(0, 0, c.width, c.height).data };
  }

  function sample(tex, u, v) {
    var x = (((u % 1) + 1) % 1) * (tex.w - 1);
    var y = clamp(v, 0, 1) * (tex.h - 1);
    var x0 = Math.floor(x);
    var y0 = Math.floor(y);
    var x1 = Math.min(tex.w - 1, x0 + 1);
    var y1 = Math.min(tex.h - 1, y0 + 1);
    var tx = x - x0;
    var ty = y - y0;
    var d = tex.data;
    var i00 = (y0 * tex.w + x0) * 4;
    var i10 = (y0 * tex.w + x1) * 4;
    var i01 = (y1 * tex.w + x0) * 4;
    var i11 = (y1 * tex.w + x1) * 4;
    var out = [0, 0, 0];
    var k;
    for (k = 0; k < 3; k += 1) {
      var a = d[i00 + k] + (d[i10 + k] - d[i00 + k]) * tx;
      var b = d[i01 + k] + (d[i11 + k] - d[i01 + k]) * tx;
      out[k] = a + (b - a) * ty;
    }
    return out;
  }

  function isLand(px) {
    var r = px[0];
    var g = px[1];
    var b = px[2];
    if (b > r + 10 && b >= g - 2 && b > 28) return false;
    return r + g + b > 36;
  }

  function project(lon, lat, w, h) {
    var x = ((((lon - SHIFT + 180) % 360) + 360) % 360) / 360 * w;
    var y = ((LAT_MAX - lat) / (LAT_MAX - LAT_MIN)) * h;
    return { x: x, y: y };
  }

  function ll2xyz(lat, lon) {
    var a = (lat * Math.PI) / 180;
    var o = (lon * Math.PI) / 180;
    var cl = Math.cos(a);
    return { x: cl * Math.sin(o), y: Math.sin(a), z: cl * Math.cos(o) };
  }

  function slerp(a, b, t) {
    var dot = clamp(a.x * b.x + a.y * b.y + a.z * b.z, -1, 1);
    var omega = Math.acos(dot);
    if (omega < 1e-5) return { x: a.x, y: a.y, z: a.z };
    var so = Math.sin(omega);
    var s0 = Math.sin((1 - t) * omega) / so;
    var s1 = Math.sin(t * omega) / so;
    return { x: a.x * s0 + b.x * s1, y: a.y * s0 + b.y * s1, z: a.z * s0 + b.z * s1 };
  }

  function xyz2ll(p) {
    return {
      lat: (Math.asin(clamp(p.y, -1, 1)) * 180) / Math.PI,
      lon: (Math.atan2(p.x, p.z) * 180) / Math.PI
    };
  }

  function clock(tz) {
    try {
      return new Intl.DateTimeFormat("zh-CN", {
        hour: "2-digit",
        minute: "2-digit",
        hour12: false,
        timeZone: tz
      }).format(new Date());
    } catch (err) {
      return "--:--";
    }
  }

  function buildBasemap(dayTex, nightTex, w, h, primary, secondary) {
    var c = document.createElement("canvas");
    c.width = w;
    c.height = h;
    var ctx = c.getContext("2d");
    var img = ctx.createImageData(w, h);
    var data = img.data;
    var x;
    var y;
    for (y = 0; y < h; y += 1) {
      var lat = LAT_MAX - (y / (h - 1)) * (LAT_MAX - LAT_MIN);
      var v = (90 - lat) / 180;
      for (x = 0; x < w; x += 1) {
        var lon = ((x / (w - 1)) * 360 + SHIFT - 180);
        if (lon > 180) lon -= 360;
        var u = (lon + 180) / 360;
        var day = sample(dayTex, u, v);
        var night = nightTex ? sample(nightTex, u, v) : [0, 0, 0];
        var land = isLand(day);
        var idx = (y * w + x) * 4;
        var lum = (night[0] * 0.3 + night[1] * 0.5 + night[2] * 0.2) / 255;
        if (land) {
          var shade = 0.42 + 0.38 * ((day[0] + day[1] + day[2]) / 765);
          data[idx] = 18 + secondary.r * 0.22 * shade;
          data[idx + 1] = 23 + secondary.g * 0.28 * shade;
          data[idx + 2] = 32 + secondary.b * 0.34 * shade;
          data[idx + 3] = 255;
          if (((x + y) & 3) === 0) {
            data[idx] += 10;
            data[idx + 1] += 16;
            data[idx + 2] += 18;
          }
        } else {
          data[idx] = 4;
          data[idx + 1] = 10;
          data[idx + 2] = 18;
          data[idx + 3] = 255;
        }
        if (lum > 0.18) {
          var glow = Math.min(1, (lum - 0.18) / 0.55);
          data[idx] = Math.min(255, data[idx] + primary.r * glow * 0.55);
          data[idx + 1] = Math.min(255, data[idx + 1] + primary.g * glow * 0.42);
          data[idx + 2] = Math.min(255, data[idx + 2] + primary.b * glow * 0.18);
        }
      }
    }
    ctx.putImageData(img, 0, 0);
    ctx.strokeStyle = rgba(secondary, 0.16);
    ctx.lineWidth = w > 1200 ? 1 : 0.6;
    var lon;
    var lat;
    for (lon = -180; lon < 180; lon += 30) {
      ctx.beginPath();
      for (lat = LAT_MIN; lat <= LAT_MAX; lat += 2) {
        var p = project(lon, lat, w, h);
        if (lat === LAT_MIN) ctx.moveTo(p.x, p.y);
        else ctx.lineTo(p.x, p.y);
      }
      ctx.stroke();
    }
    for (lat = -30; lat <= 60; lat += 30) {
      ctx.beginPath();
      for (lon = -180; lon <= 180; lon += 2) {
        p = project(lon, lat, w, h);
        if (lon === -180) ctx.moveTo(p.x, p.y);
        else ctx.lineTo(p.x, p.y);
      }
      ctx.stroke();
    }
    return c;
  }

  function arcPoints(from, to, w, h) {
    var a = ll2xyz(from.lat, from.lon);
    var b = ll2xyz(to.lat, to.lon);
    var pts = [];
    var i;
    for (i = 0; i <= 48; i += 1) {
      var ll = xyz2ll(slerp(a, b, i / 48));
      const p=project(ll.lon,ll.lat,w,h);p.y-=Math.sin(i/48*Math.PI)*h*(to.short==="NYC"?.008:.066);pts.push(p);
    }
    return pts;
  }

  function drawArrow(ctx, pts, color) {
    if (pts.length < 2) return;
    var a = pts[pts.length - 2];
    var b = pts[pts.length - 1];
    var ang = Math.atan2(b.y - a.y, b.x - a.x);
    var s = ctx.canvas.width>1400?20:16;
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.moveTo(b.x, b.y);
    ctx.lineTo(b.x - Math.cos(ang - 0.43) * s, b.y - Math.sin(ang - 0.4) * s);
    ctx.lineTo(b.x - Math.cos(ang + 0.4) * s, b.y - Math.sin(ang + 0.4) * s);
    ctx.closePath();
    ctx.fill();
  }

  function overlaps(a, b) {
    return !(a.x + a.w < b.x || b.x + b.w < a.x || a.y + a.h < b.y || b.y + b.h < a.y);
  }

  function cityAtlas(canvas, primaryHex, secondaryHex, tSeconds) {
    if (!canvas || !canvas.getContext) return;
    var ctx = canvas.getContext("2d");
    if (!ctx) return;
    var w = canvas.width;
    var h = canvas.height;
    var primary = parseHex(primaryHex, "#ffc57a");
    var secondary = parseHex(secondaryHex, "#9de6ff");
    var t = Number(tSeconds) || 0;
    var tex = images();
    if (texCache.day !== tex.day) {
      texCache.day = tex.day;
      texCache.dayTex = rasterize(tex.day);
    }
    if (texCache.night !== tex.night) {
      texCache.night = tex.night;
      texCache.nightTex = rasterize(tex.night);
    }
    var dayTex = texCache.dayTex;
    var nightTex = texCache.nightTex;
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = "#050910";
    ctx.fillRect(0, 0, w, h);
    if (!dayTex) return;

    var mapCache=mapCaches.get(canvas)||{};mapCaches.set(canvas,mapCache);var key = w + "x" + h + primaryHex + secondaryHex;
    if (mapCache.key !== key || !mapCache.canvas) {
      mapCache.canvas = buildBasemap(dayTex, nightTex, w, h, primary, secondary);
      mapCache.key = key;
    }
    ctx.drawImage(mapCache.canvas, 0, 0);

    var large = w >= 1600;
    var i;
    for (i = 0; i < CITIES.length; i += 1) {
      var city = CITIES[i];
      if (!city.arc) continue;
      var pts = arcPoints(NANJING, city, w, h);
      ctx.beginPath();
      pts.forEach(function (p, idx) {
        if (idx === 0) ctx.moveTo(p.x, p.y);
        else ctx.lineTo(p.x, p.y);
      });
      ctx.strokeStyle = rgba(primary, 0.28);
      ctx.lineWidth = large ? 5 : 4.8;
      ctx.stroke();
      ctx.strokeStyle = rgba(primary, 0.9);
      ctx.lineWidth = large ? 2.25 : 2.5;
      ctx.stroke();
      var flow = (t * 0.18 + i * 0.13) % 1;
      var fi = Math.floor(flow * (pts.length - 1));
      var fp = pts[fi];
      ctx.fillStyle = rgba({ r: 255, g: 244, b: 214 }, 0.95);
      ctx.beginPath();
      ctx.arc(fp.x, fp.y, large ? 5.7 : 4.4, 0, Math.PI * 2);
      ctx.fill();
      drawArrow(ctx, pts, rgba(primary, 0.95));
    }

    var placed = [];
    CITIES.forEach(function (city) {
      var p = project(city.lon, city.lat, w, h);
      var home = city === NANJING;
      ctx.fillStyle = home ? rgba(primary, 1) : rgba(secondary, 0.9);
      ctx.beginPath();
      ctx.arc(p.x, p.y, home ? (large ? 10 : 7) : large ? 4.5 : 3.5, 0, Math.PI * 2);
      ctx.fill();
      if (home) {
        ctx.strokeStyle = rgba(primary, 0.55);
        ctx.lineWidth = 1.2;
        ctx.beginPath();
        ctx.arc(p.x, p.y, large ? 19 : 14, 0, Math.PI * 2);
        ctx.stroke();
      }
      if ((!large && !home)|| (large && !city.arc && !home)) return;
      var shown = cityLabel(city);
      var label = large ? shown + "  " + city.short + "  " + clock(city.tz) : shown;
      ctx.font = (large ? "24px" : "32px") + " 'Microsoft Yahei UI', sans-serif";
      var tw = ctx.measureText(label).width;
      var box = { x: Math.min(w-tw-15,p.x+20), y: p.y-(home?45:21), w: tw+12, h: 33 };
      var tries = 0;
      while (tries < 6 && placed.some(function (b) { return overlaps(b, box); })) {
        box.y += 33;
        tries += 1;
      }
      placed.push(box);
      ctx.fillStyle = home ? rgba(primary, 0.96) : "rgba(226,240,248,0.92)";
      ctx.lineWidth=5;ctx.strokeStyle="rgba(2,10,17,.85)";ctx.strokeText(label,box.x,box.y+18);ctx.fillText(label,box.x,box.y+18);
    });
  }

  function compile(gl, type, src) {
    var sh = gl.createShader(type);
    gl.shaderSource(sh, src);
    gl.compileShader(sh);
    if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
      gl.deleteShader(sh);
      return null;
    }
    return sh;
  }

  function makeProgram(gl, vs, fs) {
    var p = gl.createProgram();
    var v = compile(gl, gl.VERTEX_SHADER, vs);
    var f = compile(gl, gl.FRAGMENT_SHADER, fs);
    if (!v || !f) return null;
    gl.attachShader(p, v);
    gl.attachShader(p, f);
    gl.linkProgram(p);
    gl.deleteShader(v);
    gl.deleteShader(f);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) return null;
    return p;
  }

  function uploadTex(gl, image) {
    var tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, 0);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, image);
    return tex;
  }

  var EARTH_VS = [
    "precision mediump float;",
    "attribute vec3 aPos;",
    "uniform mat4 uMVP;",
    "uniform mat3 uRot;",
    "varying vec3 vN;",
    "varying vec3 vW;",
    "void main(){",
    "  vec3 rp = uRot * aPos;",
    "  vN = normalize(rp);",
    "  vW = aPos;",
    "  gl_Position = uMVP * vec4(rp, 1.0);",
    "}"
  ].join("\n");

  var EARTH_FS = [
    "precision mediump float;",
    "uniform sampler2D uDay;",
    "uniform sampler2D uNight;",
    "uniform vec3 uLight;",
    "uniform vec3 uPrimary;",
    "uniform vec3 uSecondary;",
    "varying vec3 vN;",
    "varying vec3 vW;",
    "void main(){",
    "  vec3 n = normalize(vW);",
    "  float lon = atan(n.x, n.z);",
    "  float lat = asin(clamp(n.y, -1.0, 1.0));",
    "  vec2 uv = vec2(lon / 6.2831853 + 0.5, 0.5 - lat / 3.14159265);",
    "  vec3 day = texture2D(uDay, uv).rgb;",
    "  vec3 night = texture2D(uNight, uv).rgb;",
    "  float ndl = dot(normalize(vN), normalize(uLight));",
    "  float lit = smoothstep(-0.08, 0.28, ndl);",
    "  float nightAmt = 1.0 - smoothstep(-0.02, 0.32, ndl);",
    "  float lum = dot(night, vec3(0.3, 0.5, 0.2));",
    "  vec3 col = day * (0.16 + 0.84 * lit);",
    "  col += uPrimary * lum * (0.35 + 0.75 * nightAmt);",
    "  float fres = pow(1.0 - abs(vN.z), 2.2);",
    "  col = mix(col, uSecondary, fres * 0.38);",
    "  gl_FragColor = vec4(col, 1.0);",
    "}"
  ].join("\n");

  var ATM_VS = [
    "precision mediump float;",
    "attribute vec3 aPos;",
    "uniform mat4 uMVP;",
    "uniform mat3 uRot;",
    "varying vec3 vN;",
    "void main(){",
    "  vN = uRot * aPos;",
    "  gl_Position = uMVP * vec4((uRot * aPos) * 1.035, 1.0);",
    "}"
  ].join("\n");

  var ATM_FS = [
    "precision mediump float;",
    "uniform vec3 uSecondary;",
    "varying vec3 vN;",
    "void main(){",
    "  float fres = pow(1.0 - abs(normalize(vN).z), 2.6);",
    "  gl_FragColor = vec4(uSecondary * fres, fres * 0.55);",
    "}"
  ].join("\n");

  function sphereMesh(segU, segV) {
    var verts = [];
    var idx = [];
    var v;
    var u;
    for (v = 0; v <= segV; v += 1) {
      var pv = (v / segV) * Math.PI;
      var sv = Math.sin(pv);
      var cv = Math.cos(pv);
      for (u = 0; u <= segU; u += 1) {
        var pu = (u / segU) * Math.PI * 2;
        verts.push(sv * Math.sin(pu), cv, sv * Math.cos(pu));
      }
    }
    for (v = 0; v < segV; v += 1) {
      for (u = 0; u < segU; u += 1) {
        var a = v * (segU + 1) + u;
        var b = a + segU + 1;
        idx.push(a, b, a + 1, b, b + 1, a + 1);
      }
    }
    return { verts: new Float32Array(verts), idx: new Uint16Array(idx) };
  }

  function mat4Identity() {
    return new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]);
  }

  function ortho(halfW, halfH, near, far) {
    var o = new Float32Array(16);
    o[0] = 1 / halfW;
    o[5] = 1 / halfH;
    o[10] = -2 / (far - near);
    o[14] = -(far + near) / (far - near);
    o[15] = 1;
    return o;
  }

  function lookAt() {
    var o = mat4Identity();
    o[14] = -3.15;
    return o;
  }

  function rotMat(lon, lat) {
    var a = (-lon * Math.PI) / 180;
    var b = (lat * Math.PI) / 180;
    var cy = Math.cos(a);
    var sy = Math.sin(a);
    var cx = Math.cos(b);
    var sx = Math.sin(b);
    return {
      m3: new Float32Array([cy, sx * sy, -cx * sy, 0, cx, sx, sy, -sx * cy, cx * cy]),
      apply: function (p) {
        var x1 = p.x * cy + p.z * sy;
        var z1 = -p.x * sy + p.z * cy;
        return { x: x1, y: p.y * cx - z1 * sx, z: p.y * sx + z1 * cx };
      }
    };
  }

  function initEarthGL(canvas) {
    var gl = canvas.getContext("webgl", { alpha: true, antialias: true, premultipliedAlpha: true });
    if (!gl) return null;
    var earthProg = makeProgram(gl, EARTH_VS, EARTH_FS);
    var atmProg = makeProgram(gl, ATM_VS, ATM_FS);
    if (!earthProg || !atmProg) return null;
    var mesh = sphereMesh(64, 48);
    var buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, mesh.verts, gl.STATIC_DRAW);
    var ib = gl.createBuffer();
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ib);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, mesh.idx, gl.STATIC_DRAW);
    return { gl: gl, earthProg: earthProg, atmProg: atmProg, buf: buf, ib: ib, count: mesh.idx.length, day: null, night: null, daySrc: null, nightSrc: null };
  }

  function drawEarthGL(state, canvas, primary, secondary, lon, lat, zoom, t) {
    var gl = state.gl;
    var tex = images();
    if (!tex.day || !tex.night || !tex.day.naturalWidth) return false;
    if (state.daySrc !== tex.day) {
      state.day = uploadTex(gl, tex.day);
      state.daySrc = tex.day;
    }
    if (state.nightSrc !== tex.night) {
      state.night = uploadTex(gl, tex.night);
      state.nightSrc = tex.night;
    }
    var z = Math.max(0.6, Number(zoom) || 1);
    var radius = (Math.min(canvas.width, canvas.height) * 0.84 * z) / 2;
    var halfW = canvas.width / (2 * radius);
    var halfH = canvas.height / (2 * radius);
    var proj = ortho(halfW, halfH, 0.1, 20);
    var view = lookAt();
    var mvp = new Float32Array(16);
    var i;
    for (i = 0; i < 16; i += 1) mvp[i] = 0;
    for (var c = 0; c < 4; c += 1) {
      for (var r = 0; r < 4; r += 1) {
        mvp[c * 4 + r] = proj[r] * view[c * 4] + proj[4 + r] * view[c * 4 + 1] + proj[8 + r] * view[c * 4 + 2] + proj[12 + r] * view[c * 4 + 3];
      }
    }
    var rot = rotMat(lon, lat);
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.DEPTH_TEST);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);

    function bindSphere(prog) {
      gl.useProgram(prog);
      gl.bindBuffer(gl.ARRAY_BUFFER, state.buf);
      var loc = gl.getAttribLocation(prog, "aPos");
      gl.enableVertexAttribArray(loc);
      gl.vertexAttribPointer(loc, 3, gl.FLOAT, false, 0, 0);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, state.ib);
      gl.uniformMatrix4fv(gl.getUniformLocation(prog, "uMVP"), false, mvp);
    }

    bindSphere(state.earthProg);
    gl.uniformMatrix3fv(gl.getUniformLocation(state.earthProg, "uRot"), false, rot.m3);
    gl.uniform3f(gl.getUniformLocation(state.earthProg, "uLight"), -0.35, 0.28, 0.9);
    gl.uniform3f(gl.getUniformLocation(state.earthProg, "uPrimary"), primary.r / 255, primary.g / 255, primary.b / 255);
    gl.uniform3f(gl.getUniformLocation(state.earthProg, "uSecondary"), secondary.r / 255, secondary.g / 255, secondary.b / 255);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, state.day);
    gl.uniform1i(gl.getUniformLocation(state.earthProg, "uDay"), 0);
    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, state.night);
    gl.uniform1i(gl.getUniformLocation(state.earthProg, "uNight"), 1);
    gl.drawElements(gl.TRIANGLES, state.count, gl.UNSIGNED_SHORT, 0);

    bindSphere(state.atmProg);
    gl.uniformMatrix3fv(gl.getUniformLocation(state.atmProg, "uRot"), false, rot.m3);
    gl.uniform3f(gl.getUniformLocation(state.atmProg, "uSecondary"), secondary.r / 255, secondary.g / 255, secondary.b / 255);
    gl.depthMask(false);
    gl.drawElements(gl.TRIANGLES, state.count, gl.UNSIGNED_SHORT, 0);
    gl.depthMask(true);
    return true;
  }

  function overlayEarth(canvas, primary, secondary, lon, lat, zoom, t) {
    var ctx = canvas.getContext("2d");
    if (!ctx) return;
    var w = canvas.width;
    var h = canvas.height;
    var cx = w / 2;
    var cy = h / 2;
    var R = (Math.min(w, h) * 0.84 * (Number(zoom) || 1)) / 2;
    var rot = rotMat(lon, lat);
    function proj(city, lift) {
      var p = rot.apply(ll2xyz(city.lat, city.lon));
      if (p.z < 0.02 && !lift) return null;
      var s = 1 + (lift || 0);
      return { x: cx + p.x * R * s, y: cy - p.y * R * s, z: p.z };
    }
    ctx.save();
    ctx.beginPath();
    ctx.arc(cx, cy, R * 1.02, 0, Math.PI * 2);
    ctx.clip();
    CITIES.forEach(function (city, idx) {
      if (!city.arc && city !== NANJING) return;
      if (city === NANJING) return;
      var a = ll2xyz(NANJING.lat, NANJING.lon);
      var b = ll2xyz(city.lat, city.lon);
      ctx.beginPath();
      var started = false;
      var last = null;
      var i;
      for (i = 0; i <= 40; i += 1) {
        var sp = slerp(a, b, i / 40);
        var view = rot.apply(sp);
        var lift = 0.06 * Math.sin((i / 40) * Math.PI);
        if (view.z < 0.02) {
          started = false;
          continue;
        }
        var x = cx + view.x * R * (1 + lift);
        var y = cy - view.y * R * (1 + lift);
        if (!started) {
          ctx.moveTo(x, y);
          started = true;
        } else ctx.lineTo(x, y);
        last = { x: x, y: y, px: last ? last.x : x, py: last ? last.y : y };
        last.x = x;
        last.y = y;
      }
      ctx.strokeStyle = rgba(primary, 0.85);
      ctx.lineWidth = 1.4;
      ctx.stroke();
      var flow = (t * 0.2 + idx * 0.11) % 1;
      var fi = Math.floor(flow * 40);
      var fp = slerp(a, b, fi / 40);
      var fv = rot.apply(fp);
      if (fv.z > 0.02) {
        ctx.fillStyle = "#fff6de";
        ctx.beginPath();
        ctx.arc(cx + fv.x * R * 1.04, cy - fv.y * R * 1.04, 3, 0, Math.PI * 2);
        ctx.fill();
      }
    });
    var orbitT = t * 0.35;
    ctx.strokeStyle = rgba(secondary, 0.28);
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.ellipse(cx, cy, R * 1.12, R * 0.34, 0.4 + Math.sin(orbitT) * 0.08, 0, Math.PI * 2);
    ctx.stroke();
    CITIES.forEach(function (city) {
      var p = proj(city, 0);
      if (!p) return;
      ctx.fillStyle = city === NANJING ? rgba(primary, 1) : rgba(secondary, 0.95);
      ctx.beginPath();
      ctx.arc(p.x, p.y, city === NANJING ? 4.5 : 2.4, 0, Math.PI * 2);
      ctx.fill();
      if (city === NANJING || city.arc) {
        ctx.fillStyle = city === NANJING ? rgba(primary, 0.95) : "rgba(230,242,250,0.9)";
        ctx.font = "16px 'Microsoft Yahei UI', sans-serif";
        ctx.fillText(cityLabel(city), p.x + 8, p.y - 6);
      }
    });
    ctx.restore();
  }

  function earthAtlasFallback(canvas, primary, secondary, lon, lat, zoom, t) {
    var ctx = canvas.getContext("2d");
    if (!ctx) return;
    var tex = images();
    if (texCache.day !== tex.day) {
      texCache.day = tex.day;
      texCache.dayTex = rasterize(tex.day);
    }
    if (texCache.night !== tex.night) {
      texCache.night = tex.night;
      texCache.nightTex = rasterize(tex.night);
    }
    var dayTex = texCache.dayTex;
    var nightTex = texCache.nightTex;
    var w = canvas.width;
    var h = canvas.height;
    ctx.clearRect(0, 0, w, h);
    if (!dayTex) return;
    var img = ctx.createImageData(w, h);
    var data = img.data;
    var R = (Math.min(w, h) * 0.84 * (Number(zoom) || 1)) / 2;
    var cx = w / 2;
    var cy = h / 2;
    var rot = rotMat(lon, lat);
    var step = w > 1200 ? 3 : w > 900 ? 2 : 1;
    var x;
    var y;
    for (y = 0; y < h; y += step) {
      for (x = 0; x < w; x += step) {
        var nx = (x + 0.5 - cx) / R;
        var ny = -(y + 0.5 - cy) / R;
        var rr = nx * nx + ny * ny;
        if (rr > 1) continue;
        var nz = Math.sqrt(1 - rr);
        var world = rot.apply({ x: nx, y: ny, z: nz });
        var ll = xyz2ll(world);
        var u = (ll.lon + 180) / 360;
        var v = (90 - ll.lat) / 180;
        var day = sample(dayTex, u, v);
        var night = nightTex ? sample(nightTex, u, v) : [0, 0, 0];
        var ndl = nx * -0.35 + ny * 0.28 + nz * 0.9;
        var lit = clamp((ndl + 0.08) / 0.36, 0, 1);
        var lum = (night[0] * 0.3 + night[1] * 0.5 + night[2] * 0.2) / 255;
        var r = day[0] * (0.16 + 0.84 * lit) + primary.r * lum;
        var g = day[1] * (0.16 + 0.84 * lit) + primary.g * lum * 0.8;
        var b = day[2] * (0.18 + 0.82 * lit) + primary.b * lum * 0.4;
        var dx;
        var dy;
        for (dy = 0; dy < step; dy += 1) {
          for (dx = 0; dx < step; dx += 1) {
            if (x + dx >= w || y + dy >= h) continue;
            var idx = ((y + dy) * w + (x + dx)) * 4;
            data[idx] = r;
            data[idx + 1] = g;
            data[idx + 2] = b;
            data[idx + 3] = 255;
          }
        }
      }
    }
    ctx.putImageData(img, 0, 0);
    var rim = ctx.createRadialGradient(cx, cy, R * 0.86, cx, cy, R * 1.08);
    rim.addColorStop(0, rgba(secondary, 0));
    rim.addColorStop(0.72, rgba(secondary, 0.08));
    rim.addColorStop(0.9, rgba(secondary, 0.34));
    rim.addColorStop(1, rgba(secondary, 0));
    ctx.fillStyle = rim;
    ctx.beginPath();
    ctx.arc(cx, cy, R * 1.08, 0, Math.PI * 2);
    ctx.fill();
  }

  var earthOff = null;
  var earthGlobeKey = "";
  var earthFallbackKey = "";
  var earthFallbackCanvas = null;

  function earthAtlas(canvas, primaryHex, secondaryHex, lon, lat, zoom, tSeconds) {
    if (!canvas) return;
    var primary = parseHex(primaryHex, "#ffc57a");
    var secondary = parseHex(secondaryHex, "#9de6ff");
    var lonV = lon == null ? 118.8 : Number(lon);
    var latV = lat == null ? 32 : Number(lat);
    var z = zoom == null ? 1 : Number(zoom);
    var t = Number(tSeconds) || 0;
    var ctx = canvas.getContext("2d");
    if (!ctx) return;
    if (!earthOff) earthOff = document.createElement("canvas");
    if (earthOff.width !== canvas.width || earthOff.height !== canvas.height) {
      earthOff.width = canvas.width;
      earthOff.height = canvas.height;
      earthGlobeKey = "";
    }
    var globeKey = [canvas.width, canvas.height, lonV.toFixed(3), latV.toFixed(3), z.toFixed(3), primaryHex, secondaryHex].join("|");
    var drew = false;
    if (earthGL) {
      var state = earthGL.get(earthOff);
      if (!state) {
        state = initEarthGL(earthOff);
        if (state) earthGL.set(earthOff, state);
      }
      if (state) {
        if (earthGlobeKey !== globeKey) {
          drew = drawEarthGL(state, earthOff, primary, secondary, lonV, latV, z, t);
          if (drew) earthGlobeKey = globeKey;
        } else {
          drew = true;
        }
      }
    }
    if (drew) {
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(earthOff, 0, 0);
      overlayEarth(canvas, primary, secondary, lonV, latV, z, t);
      return;
    }
    if (earthFallbackKey !== globeKey || !earthFallbackCanvas) {
      if (!earthFallbackCanvas) earthFallbackCanvas = document.createElement("canvas");
      earthFallbackCanvas.width = canvas.width;
      earthFallbackCanvas.height = canvas.height;
      earthAtlasFallback(earthFallbackCanvas, primary, secondary, lonV, latV, z, t);
      earthFallbackKey = globeKey;
    }
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(earthFallbackCanvas, 0, 0);
    overlayEarth(canvas, primary, secondary, lonV, latV, z, t);
  }

  root.cityAtlas = cityAtlas;
  root.earthAtlas = earthAtlas;
})(typeof window !== "undefined" ? window : globalThis);
