/* Superjoker orbit still/motion: native WebGL + GLSL, no dependencies. */
(function (root) {
  "use strict";


  var DEFAULT_PRIMARY = "#ffbf65";
  var DEFAULT_SECONDARY = "#c0f8ff";

  var SPHERE_VS = [
    "precision highp float;",
    "attribute vec3 aPos;",
    "attribute float aSeed;",
    "attribute float aKind;",
    "uniform mat4 uProj;",
    "uniform mat4 uView;",
    "uniform float uTime;",
    "uniform float uEnergy;",
    "uniform float uRadius;",
    "uniform float uPointScale;",
    "varying float vBright;",
    "varying float vKind;",
    "varying float vSeed;",
    "void main() {",
    "  float breath = 1.0 + 0.016 * sin(uTime * 1.12)+.025*sin(aPos.x*6.+aPos.y*8.+aPos.z*3.+uTime*.9)+.018*cos(aPos.y*14.-aPos.z*2.+uTime*.73) + (0.012 + 0.055 * uEnergy) * sin(uTime * 2.05);",
    "  float rot = uTime * 0.23;",
    "  float cr = cos(rot);",
    "  float sr = sin(rot);",
    "  vec3 spun = vec3(cr * aPos.x + sr * aPos.z, aPos.y, -sr * aPos.x + cr * aPos.z);",
    "  float tilt = 0.28;",
    "  float ct = cos(tilt);",
    "  float st = sin(tilt);",
    "  vec3 p = vec3(spun.x, ct * spun.y - st * spun.z, st * spun.y + ct * spun.z);",
    "  float n1 = sin(p.x * 7.0 + p.y * 5.0 + uTime * 0.35);",
    "  float n2 = sin(aPos.z * 7.0 - aPos.x * 4.0 + aPos.y*6.5 + aSeed * .7 + uTime*.41);",
    "  float nebula = 0.5 + 0.5 * n1 * n2;",
    "  float ripple = 0.5 + 0.5 * sin((p.y * 10.0 + length(p.xz) * 8.0) - uTime * (1.1 + 0.25 * uEnergy));",
    "  float radial = length(aPos);",
    "  float limb = smoothstep(0.52, 0.98, radial);",
    "  float core = 1.0 - smoothstep(0.0, 0.55, radial);",
    "  vBright = mix(.08,.70,limb) * (.016+1.21*nebula*nebula) * (.28+.88*smoothstep(-.6,.35,p.z));",
    "  vBright *= 0.78 + 0.22 * ripple;",
    "  vBright *= 1.0 - 0.62 * core;",
    "  vBright *= 1.0 + 0.26 * uEnergy;",
    "  if (aKind > 1.5) {",
    "    vBright = 0.55 + 0.45 * fract(aSeed * 17.13 + uTime * 0.07);",
    "    vBright *= (.74 + 0.14*uEnergy)*smoothstep(-.74,.52,p.z);",
    "  }",
    "  vKind = aKind;",
    "  vSeed = aSeed;",
    "  vec3 world = p * uRadius * breath * mix(0.71, 1.0, radial);",
    "  vec4 mv = uView * vec4(world, 1.0);",
    "  gl_Position = uProj * mv;",
    "  float size = mix(1.5, 2.85, limb)*(0.58+aSeed*.80);",
    "  if (aKind > 0.5 && aKind < 1.5) size = 2.2 + 1.6 * nebula;",
    "  if (aKind > 1.5) size = 2.15 + 4.2 * aSeed;",
    "  gl_PointSize = size * (1.0 + 0.18 * uEnergy) * (uPointScale / max(0.35, -mv.z));",
    "}"
  ].join("\n");

  var SPHERE_FS = [
    "precision highp float;",
    "uniform vec3 uPrimary;",
    "uniform vec3 uSecondary;",
    "varying float vBright;",
    "varying float vKind;",
    "varying float vSeed;",
    "void main() {",
    "  vec2 pc = gl_PointCoord - vec2(0.5);",
    "  float d = length(pc);",
    "  float soft = 1.0 - smoothstep(0.12, 0.5, d);",
    "  if (soft <= 0.001) discard;",
    "  vec3 ice = mix(uSecondary, vec3(0.86, 0.95, 1.0), 0.0);",
    "  vec3 col = mix(ice*vec3(.32,.78,1.), uPrimary*vec3(1.,.82,.42), smoothstep(.46,.61,vSeed));",
    "  if (vKind > 1.5) col = mix(vec3(1.,.89,.63),ice,step(.42,vSeed));",
    "  float alpha = soft * vBright * (vKind > 1.5 ? 1.25 : .62);",
    "  vec3 rgb = col * alpha;",
    "  gl_FragColor = vec4(rgb, alpha);",
    "}"
  ].join("\n");
  function parseHex(hex, fallback) {
    var h = String(hex || fallback || "").replace("#", "");
    if (h.length === 3) {
      h = h.charAt(0) + h.charAt(0) + h.charAt(1) + h.charAt(1) + h.charAt(2) + h.charAt(2);
    }
    if (!/^[0-9a-fA-F]{6}$/.test(h)) {
      h = String(fallback).replace("#", "");
    }
    return [
      parseInt(h.slice(0, 2), 16) / 255,
      parseInt(h.slice(2, 4), 16) / 255,
      parseInt(h.slice(4, 6), 16) / 255
    ];
  }

  function mulberry32(seed) {
    var a = seed >>> 0;
    return function () {
      a |= 0;
      a = (a + 0x6d2b79f5) | 0;
      var t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function compile(gl, type, src) {
    var sh = gl.createShader(type);
    gl.shaderSource(sh, src);
    gl.compileShader(sh);
    if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
      var log = gl.getShaderInfoLog(sh) || "shader compile failed";
      gl.deleteShader(sh);
      throw new Error(log);
    }
    return sh;
  }

  function program(gl, vs, fs) {
    var p = gl.createProgram();
    var v = compile(gl, gl.VERTEX_SHADER, vs);
    var f = compile(gl, gl.FRAGMENT_SHADER, fs);
    gl.attachShader(p, v);
    gl.attachShader(p, f);
    gl.linkProgram(p);
    gl.deleteShader(v);
    gl.deleteShader(f);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) {
      var log = gl.getProgramInfoLog(p) || "program link failed";
      gl.deleteProgram(p);
      throw new Error(log);
    }
    return p;
  }

  function mat4Identity() {
    return new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]);
  }

  function mat4Multiply(a, b) {
    var o = new Float32Array(16);
    var i;
    var j;
    var k;
    for (i = 0; i < 4; i += 1) {
      for (j = 0; j < 4; j += 1) {
        var s = 0;
        for (k = 0; k < 4; k += 1) {
          s += a[k * 4 + j] * b[i * 4 + k];
        }
        o[i * 4 + j] = s;
      }
    }
    return o;
  }

  function mat4Perspective(fovy, aspect, near, far) {
    var f = 1 / Math.tan(fovy / 2);
    var nf = 1 / (near - far);
    var o = new Float32Array(16);
    o[0] = f / aspect;
    o[5] = f;
    o[10] = (far + near) * nf;
    o[11] = -1;
    o[14] = 2 * far * near * nf;
    return o;
  }

  function mat4LookAt(eye, target, up) {
    var zx = eye[0] - target[0];
    var zy = eye[1] - target[1];
    var zz = eye[2] - target[2];
    var zl = Math.hypot(zx, zy, zz) || 1;
    zx /= zl;
    zy /= zl;
    zz /= zl;
    var xx = up[1] * zz - up[2] * zy;
    var xy = up[2] * zx - up[0] * zz;
    var xz = up[0] * zy - up[1] * zx;
    var xl = Math.hypot(xx, xy, xz) || 1;
    xx /= xl;
    xy /= xl;
    xz /= xl;
    var yx = zy * xz - zz * xy;
    var yy = zz * xx - zx * xz;
    var yz = zx * xy - zy * xx;
    var o = mat4Identity();
    o[0] = xx;
    o[1] = yx;
    o[2] = zx;
    o[4] = xy;
    o[5] = yy;
    o[6] = zy;
    o[8] = xz;
    o[9] = yz;
    o[10] = zz;
    o[12] = -(xx * eye[0] + xy * eye[1] + xz * eye[2]);
    o[13] = -(yx * eye[0] + yy * eye[1] + yz * eye[2]);
    o[14] = -(zx * eye[0] + zy * eye[1] + zz * eye[2]);
    return o;
  }

  function createSphereParticles(SIZE) {
    var rng = mulberry32(0x51f15e01);
    var n = SIZE<900?19000:SIZE<1300?38500:56500;
    var data = new Float32Array(n * 5);
    var i;
    var golden = Math.PI * (3 - Math.sqrt(5));
    for (i = 0; i < n; i += 1) {
      var y = 1 - (i / (n - 1)) * 2;
      var r = Math.sqrt(Math.max(0, 1 - y * y));
      var th = golden * i;
      var radial = 0.22 + 0.78 * Math.pow(rng(), 0.55);
      if (rng() > 0.18) {
        radial = 0.975 + 0.025 * rng() + (rng()-.5)*.026;
      }
      var kind = 0;
      if (rng() > 0.82) kind = 1;
      if (rng() > 0.965) kind = 2;
      data[i * 5] = Math.cos(th) * r * radial;
      data[i * 5 + 1] = y * radial;
      data[i * 5 + 2] = Math.sin(th) * r * radial;
      data[i * 5 + 3] = rng();
      data[i * 5 + 4] = kind;
    }
    return data;
  }

  var WEAVE_VS = `
precision highp float;
attribute vec4 band;
attribute vec2 seed;
uniform float now;
uniform float energy;
uniform float dpr;
uniform float kind;
uniform float uLevel;
uniform float uListen;
uniform float uThink;
uniform float uSpeak;
uniform float uIdle;
uniform vec3 warm;
uniform vec3 cool;
varying vec3 light;
varying float opacity;

mat2 turn(float x) {
  float c = cos(x);
  float s = sin(x);
  return mat2(c, s, -s, c);
}

void main() {
  float t = now;
  if (kind > 1.5) {
    vec3 pos = band.xyz;
    float r = length(pos);
    pos.xz = turn(0.28 * t) * pos.xz;
    pos.yz = turn(0.56 + 0.12 * sin(t * 0.43)) * pos.yz;
    pos.xy = turn(-0.15 * t) * pos.xy;
    pos *= 1.0 + (0.03 + 0.05 * energy) * sin(t * 1.7 + 5.0 * r + seed.y);
    gl_Position = vec4(pos.xy, -pos.z, 1.0);
    float flick = 0.62 + 0.38 * sin(t * 1.52 + seed.x * 88.0);
    gl_PointSize = max(1.0, (1.0 + seed.y * 2.5) * dpr);
    opacity = (0.1 + 0.7 * pow(seed.y, 4.0)) * flick * (0.6 + energy * 0.30);
    light = mix(warm * vec3(1.0, 0.74, 0.53), cool, step(0.66, seed.x)) * opacity;
    return;
  }

  float i = band.w;
  float mainRing = 1.0 - step(0.5, i);
  float spin = i < 0.5 ? -0.11 : (i < 1.5 ? 0.144 : -0.129);
  float u = band.x + spin * t;
  float radius = i < 0.5 ? 0.866 : (i < 1.5 ? 0.791 : 0.786);
  float tilt = i < 0.5
    ? 1.23 + 0.085 * sin(t * 0.41)
    : (i < 1.5 ? 1.16 + 0.17 * sin(t * 0.4 + 1.28) : 1.19 + 0.14 * cos(t * 0.43 - 0.9));
  float roll = i < 0.5
    ? 0.023 * sin(t * 0.48)
    : (i < 1.5 ? 0.866 + 0.119 * sin(t * 0.33) : -0.866 + 0.119 * cos(t * 0.34 + 1.4));
  float phase = i * 2.094395;
  float idleWave = sin(t * 0.74 + phase);
  float listenWave = sin(t * 2.18 + phase);
  float speakWave = 0.5 + 0.5 * sin(t * 3.08 + phase);
  radius *= 1.0
    + uIdle * 0.016 * idleWave
    + uListen * (0.018 + 0.092 * uLevel) * listenWave
    - uThink * 0.108
    + uSpeak * (0.012 + 0.07 * uLevel) * speakWave;
  radius = clamp(radius, 0.64, 0.93);
  tilt += uIdle * 0.02 * sin(t * 0.52 + phase)
    + uListen * 0.078 * uLevel * sin(t * 1.66 + phase)
    + uThink * 0.04 * sin(t * 2.35 + phase)
    + uSpeak * 0.05 * uLevel * sin(t * 2.55 + phase);
  roll += uListen * 0.046 * uLevel * cos(t * 1.32 + phase)
    + uSpeak * 0.034 * uLevel * sin(t * 2.08 + phase);

  float breathe = 0.74 + 0.26 * sin(u * 3.0 + band.z * 5.0);
  float halfW = (i < 0.5 ? 0.034 : 0.022) * breathe;
  halfW *= 1.0
    + uIdle * 0.07 * idleWave
    + uListen * (0.12 + 0.62 * uLevel)
    - uThink * 0.1
    + uSpeak * (0.06 + 0.42 * uLevel);
  float v = band.y * halfW;
  float tw = u * 0.5;
  float radial = radius + v * cos(tw) + 0.007 * sin(u * 5.0 + t * 0.72 + i);
  vec3 p = vec3(
    radial * cos(u),
    radial * sin(u),
    v * sin(tw) + 0.0055 * sin(u * 4.0 - t * 0.6)
  );
  p.yz = turn(tilt) * p.yz;
  p.xy = turn(roll) * p.xy;

  float near = clamp(0.46 + 0.54 * p.z, 0.42, 1.0);
  float proj = 1.0 / (1.0 - p.z * 0.094);
  vec2 xy = p.xy * proj;
  gl_Position = vec4(xy, -p.z * 0.9, 1.0);

  float behind = step(p.z, 0.02);
  float overOrb = 1.0 - smoothstep(0.34, 0.48, length(xy));
  float vis = mix(1.0, 1.0 - 0.72 * overOrb, behind);
  float edge = abs(sin(tw));
  float facing = mix(0.78, 1.0, edge);
  vec3 color = mix(warm, cool, i < 0.5 ? 0.09 : (i < 1.5 ? 0.96 : 0.33));
  float lane = abs(band.y);
  float falloff = mix(1.0, 0.42, lane * lane);
  float pace = 1.0 + uThink * 1.7 + uSpeak * 0.55;
  float wave = 0.5 + 0.5 * sin(u * 9.0 - t * (i < 0.5 ? 1.65 : 1.25) * pace + band.y * 2.4);
  float lit = pow(
    0.5 + 0.5 * cos(u - t * (i < 0.5 ? 0.61 : (i < 1.5 ? -0.62 : 0.51)) * pace - i * 2.54 - 2.47),
    18.0
  );
  float reactLit = 1.0
    + uIdle * 0.08 * idleWave
    + uListen * (0.14 + 0.72 * uLevel)
    + uThink * 0.16
    + uSpeak * (0.08 + 0.48 * uLevel);

  if (kind < 0.5) {
    gl_PointSize = (5.4 + mainRing * 1.8 + seed.y * 1.8) * dpr * (0.86 + 0.16 * near) * mix(0.84, 1.0, edge);
    gl_PointSize *= 1.0 + uListen * 0.2 * uLevel + uSpeak * 0.16 * uLevel;
    float alpha = vis * near * facing * falloff * (0.38 + 0.28 * wave);
    alpha *= 0.82 + 0.34 * mainRing + 0.16 * energy;
    alpha *= reactLit;
    alpha += lit * 0.22 * vis * (1.0 + uThink * 0.35);
    opacity = min(alpha, 0.92);
    light = color * opacity;
  } else {
    gl_PointSize = (7.2 + mainRing * 3.4) * dpr * (0.75 + 0.25 * near);
    float alpha = vis * facing * band.z * (0.28 + 0.62 * lit);
    alpha *= reactLit;
    opacity = min(alpha, 0.95);
    light = mix(color, vec3(1.0, 0.96, 0.88), 0.42) * opacity;
  }
}
`;

  var WEAVE_FS = `
precision highp float;
uniform float kind;
varying vec3 light;
varying float opacity;

void main() {
  vec2 pc = gl_PointCoord - vec2(0.5);
  float q = length(pc);
  float inner = kind < 0.5 ? 0.08 : (kind < 1.5 ? 0.05 : 0.07);
  float mask = 1.0 - smoothstep(inner, 0.5, q);
  if (mask <= 0.004) discard;
  gl_FragColor = vec4(light * mask, opacity * mask);
}
`;

  function ringBudget(SIZE) {
    if (SIZE < 900) return { rows: 5, along: 420, sideRows: 5, sideAlong: 300 };
    if (SIZE < 1300) return { rows: 7, along: 640, sideRows: 6, sideAlong: 460 };
    return { rows: 8, along: 760, sideRows: 6, sideAlong: 540 };
  }

  function pushDot(list, angle, across, seedA, ring, seedB, seedC) {
    list.push(angle, across, seedA, ring, seedB, seedC);
  }

  function buildMobius(rng, SIZE) {
    var budget = ringBudget(SIZE);
    var tau = Math.PI * 2;
    var bands = [[], [], []];
    var sparks = [[], [], []];
    var ring;
    for (ring = 0; ring < 3; ring += 1) {
      var rows = ring === 0 ? budget.rows : budget.sideRows;
      var along = ring === 0 ? budget.along : budget.sideAlong;
      var row;
      for (row = 0; row < rows; row += 1) {
        var across = rows === 1 ? 0 : (row / (rows - 1)) * 2 - 1;
        var shift = row * 0.41;
        var step;
        for (step = 0; step < along; step += 1) {
          var angle = tau * (step + shift) / along;
          var gate = 0.68 + 0.32 * Math.pow(0.5 + 0.5 * Math.sin(angle * 3.0 + ring * 1.7), 1.15);
          if (rng() > gate) continue;
          var jitterA = (rng() - 0.5) * (tau / along) * 0.65;
          var jitterV = across + (rng() - 0.5) * (ring === 0 ? 0.12 : 0.16);
          pushDot(
            bands[ring],
            angle + jitterA,
            Math.max(-1, Math.min(1, jitterV)),
            rng(),
            ring,
            rng(),
            rng()
          );
        }
      }
      var sparkCount = ring === 0 ? 28 : 16;
      var spark;
      for (spark = 0; spark < sparkCount; spark += 1) {
        pushDot(
          sparks[ring],
          tau * (spark + rng() * 0.2) / sparkCount,
          (rng() - 0.5) * 0.7,
          0.45 + rng() * 0.55,
          ring,
          rng(),
          rng()
        );
      }
    }
    return { bands: bands, sparks: sparks };
  }

  function uploadStrip(gl, buffer, list) {
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(list), gl.STATIC_DRAW);
    return list.length / 6;
  }

  function newWeave(gl, SIZE) {
    var prog = program(gl, WEAVE_VS, WEAVE_FS);
    var bandBuf = gl.createBuffer();
    var sparkBuf = gl.createBuffer();
    var fogBuf = gl.createBuffer();
    var rng = mulberry32(377230);
    var built = buildMobius(rng, SIZE);
    var band = [];
    var spark = [];
    var bandCount = [0, 0, 0];
    var sparkCount = [0, 0, 0];
    var ring;
    for (ring = 0; ring < 3; ring += 1) {
      bandCount[ring] = built.bands[ring].length / 6;
      sparkCount[ring] = built.sparks[ring].length / 6;
      band = band.concat(built.bands[ring]);
      spark = spark.concat(built.sparks[ring]);
    }
    var bandOffsets = [0, bandCount[0], bandCount[0] + bandCount[1]];
    var sparkOffsets = [0, sparkCount[0], sparkCount[0] + sparkCount[1]];
    uploadStrip(gl, bandBuf, band);
    uploadStrip(gl, sparkBuf, spark);

    var cloud = [];
    var fogN = SIZE < 900 ? 9200 : 26900;
    var fogIndex;
    var tau = Math.PI * 2;
    for (fogIndex = 0; fogIndex < fogN; fogIndex += 1) {
      var gauss = rng() + rng() + rng() - 1.5;
      var radius = 0.403 * Math.pow(rng(), 0.62);
      var angle = tau * rng();
      if (fogIndex % 2 === 0) angle = Math.round(angle * 3.0 / tau) * tau / 3.0 + radius * 12.0 + 0.46 * gauss;
      var lat = (rng() + rng() - 1) * 1.2 + Math.sin(4.0 * angle + 0.9) * 0.16;
      cloud.push(
        radius * Math.cos(angle) * Math.cos(lat),
        radius * Math.sin(lat),
        radius * Math.sin(angle) * Math.cos(lat),
        0,
        rng(),
        rng()
      );
    }
    var fogCount = uploadStrip(gl, fogBuf, cloud);
    var loc = function (name) { return gl.getUniformLocation(prog, name); };
    var bandAttr = gl.getAttribLocation(prog, "band");
    var seedAttr = gl.getAttribLocation(prog, "seed");

    function drawStrip(buffer, offset, count, kind) {
      if (!count) return;
      gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
      gl.enableVertexAttribArray(bandAttr);
      gl.vertexAttribPointer(bandAttr, 4, gl.FLOAT, false, 24, 0);
      gl.enableVertexAttribArray(seedAttr);
      gl.vertexAttribPointer(seedAttr, 2, gl.FLOAT, false, 24, 16);
      gl.uniform1f(loc("kind"), kind);
      gl.drawArrays(gl.POINTS, offset, count);
    }

    return {
      counts: bandCount,
      draw: function (t, energy, primary, secondary, react) {
        var pose = react || {};
        gl.useProgram(prog);
        gl.disable(gl.DEPTH_TEST);
        gl.uniform3fv(loc("warm"), primary);
        gl.uniform3fv(loc("cool"), secondary);
        gl.uniform1f(loc("now"), t);
        gl.uniform1f(loc("energy"), energy);
        gl.uniform1f(loc("uLevel"), Math.max(0, Math.min(1, pose.level == null ? 0.12 : pose.level)));
        gl.uniform1f(loc("uListen"), Math.max(0, Math.min(1, pose.listen || 0)));
        gl.uniform1f(loc("uThink"), Math.max(0, Math.min(1, pose.think || 0)));
        gl.uniform1f(loc("uSpeak"), Math.max(0, Math.min(1, pose.speak || 0)));
        gl.uniform1f(loc("uIdle"), Math.max(0, Math.min(1, pose.idle == null ? 1 : pose.idle)));
        gl.uniform1f(loc("dpr"), SIZE < 900 ? Math.max(0.44, SIZE / 1150) : SIZE / 1270);
        var rings = (root.ringCount || (root.sjData && root.sjData.settings && root.sjData.settings.rings) || 3) === 1 ? 1 : 3;
        var index;
        for (index = 0; index < rings; index += 1) {
          drawStrip(bandBuf, bandOffsets[index], bandCount[index], 0);
          drawStrip(sparkBuf, sparkOffsets[index], sparkCount[index], 1);
        }
        drawStrip(fogBuf, 0, fogCount, 2);
      },
      dispose: function () {
        gl.deleteBuffer(bandBuf);
        gl.deleteBuffer(sparkBuf);
        gl.deleteBuffer(fogBuf);
        gl.deleteProgram(prog);
      }
    };
  }
  function makeOrbit(canvas) {
    if (!canvas || typeof canvas.getContext !== "function") {
      throw new Error("canvas is required");
    }
    var SIZE = canvas.width || 1500; canvas.width = SIZE;
    canvas.height = SIZE;
    var gl =
      canvas.getContext("webgl", {
        alpha: true,
        premultipliedAlpha: true,
        antialias: true,
        depth: true,
        stencil: false,
        preserveDrawingBuffer: true
      }) ||
      canvas.getContext("experimental-webgl", {
        alpha: true,
        premultipliedAlpha: true,
        antialias: true,
        depth: true
      });
    if (!gl) {
      return makeOrbit2d(canvas);
    }

    var sphereProg = program(gl, SPHERE_VS, SPHERE_FS);
    const weave = newWeave(gl, SIZE);
    var sphereData = createSphereParticles(SIZE);
    var sphereCount = sphereData.length / 5;
    var sphereBuf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, sphereBuf);
    gl.bufferData(gl.ARRAY_BUFFER, sphereData, gl.STATIC_DRAW);

    var fov = (28 * Math.PI) / 180;
    var visibleH = 2 / 0.423;
    var camZ = visibleH / (2 * Math.tan(fov / 2));
    var proj = mat4Perspective(fov, 1, 0.1, 40);
    var view = mat4LookAt([0, 0, camZ], [0, 0, 0], [0, 1, 0]);
    var pointScale = SIZE * (SIZE<900?.016:SIZE<1300?.0118:.0098);

    function bindAttrib(prog, name, size, stride, offset) {
      var loc = gl.getAttribLocation(prog, name);
      if (loc < 0) return;
      gl.enableVertexAttribArray(loc);
      gl.vertexAttribPointer(loc, size, gl.FLOAT, false, stride, offset);
    }

    function setCommon(prog, primary, secondary) {
      gl.useProgram(prog);
      var uProj = gl.getUniformLocation(prog, "uProj");
      var uView = gl.getUniformLocation(prog, "uView");
      if (uProj) gl.uniformMatrix4fv(uProj, false, proj);
      if (uView) gl.uniformMatrix4fv(uView, false, view);
      var uPrimary = gl.getUniformLocation(prog, "uPrimary");
      var uSecondary = gl.getUniformLocation(prog, "uSecondary");
      if (uPrimary) gl.uniform3fv(uPrimary, primary);
      if (uSecondary) gl.uniform3fv(uSecondary, secondary);
    }

    function draw(time, primary, secondary, energy, react) {
      var t = Number(time) || 0;
      var e = Math.max(0, Math.min(1, energy == null ? 0.35 : Number(energy)));
      var p = parseHex(primary, DEFAULT_PRIMARY);
      var s = parseHex(secondary, DEFAULT_SECONDARY);

      gl.viewport(0, 0, SIZE, SIZE);
      gl.disable(gl.CULL_FACE);
      gl.enable(gl.DEPTH_TEST);
      gl.depthFunc(gl.LEQUAL);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.ONE, gl.ONE);
      gl.clearColor(0, 0, 0, 0);
      gl.clearDepth(1);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);

      gl.disable(gl.DEPTH_TEST);
      setCommon(sphereProg, p, s);
      gl.uniform1f(gl.getUniformLocation(sphereProg, "uTime"), t);
      gl.uniform1f(gl.getUniformLocation(sphereProg, "uEnergy"), e);
      gl.uniform1f(gl.getUniformLocation(sphereProg, "uRadius"), 1.0);
      gl.uniform1f(gl.getUniformLocation(sphereProg, "uPointScale"), pointScale);
      gl.bindBuffer(gl.ARRAY_BUFFER, sphereBuf);
      bindAttrib(sphereProg, "aPos", 3, 20, 0);
      bindAttrib(sphereProg, "aSeed", 1, 20, 12);
      bindAttrib(sphereProg, "aKind", 1, 20, 16);
      gl.depthMask(true);
      gl.drawArrays(gl.POINTS, 0, sphereCount);

      weave.draw(t,e,p,s,react);
    }

    function dispose(){ gl.deleteBuffer(sphereBuf);gl.deleteProgram(sphereProg);weave.dispose();}
    return { draw: draw, dispose: dispose };
  }

  function makeOrbit2d(canvas) {
    var SIZE = canvas.width || 1500;
    canvas.width = SIZE;
    canvas.height = SIZE;
    var ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("Canvas is required");

    function hexRgb(hex, fallback) {
      var rgb = parseHex(hex, fallback);
      return [
        Math.round(rgb[0] * 255),
        Math.round(rgb[1] * 255),
        Math.round(rgb[2] * 255)
      ];
    }

    function draw(time, primary, secondary, energy, react) {
      var t = Number(time) || 0;
      var pose = react || {};
      var e = Math.max(0, Math.min(1, energy == null ? 0.12 : Number(energy)));
      var level = Math.max(0, Math.min(1, pose.level || 0));
      var listen = Math.max(0, Math.min(1, pose.listen || 0));
      var speak = Math.max(0, Math.min(1, pose.speak || 0));
      var warm = hexRgb(primary, DEFAULT_PRIMARY);
      var cool = hexRgb(secondary, DEFAULT_SECONDARY);
      var cx = SIZE / 2;
      var cy = SIZE / 2;
      var rings = (root.ringCount || (root.sjData && root.sjData.settings && root.sjData.settings.rings) || 3) === 1 ? 1 : 3;
      ctx.clearRect(0, 0, SIZE, SIZE);
      ctx.globalCompositeOperation = "lighter";

      var glow = ctx.createRadialGradient(cx, cy, SIZE * 0.02, cx, cy, SIZE * (0.22 + 0.08 * e));
      glow.addColorStop(0, "rgba(255,248,230," + (0.28 + 0.34 * e) + ")");
      glow.addColorStop(0.45, "rgba(" + warm.join(",") + "," + (0.16 + 0.22 * e) + ")");
      glow.addColorStop(1, "rgba(0,0,0,0)");
      ctx.fillStyle = glow;
      ctx.beginPath();
      ctx.arc(cx, cy, SIZE * (0.22 + 0.08 * e), 0, Math.PI * 2);
      ctx.fill();

      var i;
      for (i = 0; i < 90; i += 1) {
        var seed = (i * 17) % 90 / 90;
        var ang = seed * Math.PI * 2 + t * 0.23;
        var rad = SIZE * (0.07 + 0.11 * ((i * 13) % 90) / 90) * (1 + 0.05 * e + 0.04 * level);
        var px = cx + Math.cos(ang) * rad;
        var py = cy + Math.sin(ang * 1.07) * rad * 0.92;
        ctx.fillStyle = i % 3 ? "rgba(" + warm.join(",") + "," + (0.28 + 0.4 * e) + ")" : "rgba(255,250,240," + (0.34 + 0.36 * e) + ")";
        ctx.beginPath();
        ctx.arc(px, py, 1.1 + seed * 1.6 + e, 0, Math.PI * 2);
        ctx.fill();
      }

      for (i = 0; i < rings; i += 1) {
        var pulse = 1 + 0.018 * Math.sin(t * 0.74 + i) + listen * (0.02 + 0.08 * level) * Math.sin(t * 2.18 + i) + speak * 0.05 * level;
        var rx = SIZE * (0.30 + i * 0.018) * pulse;
        var ry = rx * (0.34 + i * 0.03);
        ctx.save();
        ctx.translate(cx, cy);
        ctx.rotate((rings === 1 ? 0 : i - 1) * 0.72 + 0.04 * Math.sin(t * 0.4 + i));
        ctx.strokeStyle = i === 1
          ? "rgba(" + cool.join(",") + "," + (0.42 + 0.4 * level) + ")"
          : "rgba(" + warm.join(",") + "," + (0.46 + 0.38 * level) + ")";
        ctx.lineWidth = 1.4 + 2.2 * level + (i === 0 ? 0.6 : 0);
        ctx.beginPath();
        ctx.lineCap = "round";
        ctx.setLineDash([Math.max(.4, SIZE / 1500), Math.max(4, SIZE / 205)]);
        ctx.lineDashOffset = -t * (10 + i * 4);
        ctx.ellipse(0, 0, rx, ry, 0, 0, Math.PI * 2);
        ctx.stroke();
        ctx.restore();
      }
      ctx.globalCompositeOperation = "source-over";
    }

    return { draw: draw, dispose: function () {} };
  }

  root.makeOrbit = makeOrbit;
  root.makeOrbit2d = makeOrbit2d;
})(typeof window !== "undefined" ? window : globalThis);
