/* Shared voice-energy mapping for rings, sphere, widget and tests. */
(function (root) {
  "use strict";

  var MIC_FLOOR = 0.008;
  var MIC_CEIL = 0.2;

  function clamp01(value) {
    var n = Number(value);
    if (!isFinite(n) || n < 0) return 0;
    if (n > 1) return 1;
    return n;
  }

  function mapMicLevel(raw) {
    var x = Math.max(0, Number(raw) || 0);
    if (x <= MIC_FLOOR) return 0;
    var n = Math.min(1, (x - MIC_FLOOR) / (MIC_CEIL - MIC_FLOOR));
    return Math.pow(n, 0.62);
  }

  function mapSpeakLevel(raw) {
    return clamp01(raw);
  }

  function follow(current, target, dt, rising) {
    var tau = rising ? 0.045 : 0.28;
    var a = 1 - Math.exp(-Math.max(0.008, dt) / tau);
    return current + (target - current) * a;
  }

  function createPulse() {
    return { level: 0, listen: 0, think: 0, speak: 0, idle: 1, energy: 0.12 };
  }

  function samplePulse(pulse, input, dt) {
    var voice = (input && input.voice) || {};
    var state = voice.state || "off";
    var enabled = !!voice.enabled;
    var busy = !!(input && input.busy);
    var partial = !!(input && input.partial && String(input.partial).replace(/\s+/g, "").length);
    var speakOn = state === "speaking" || (busy && partial);
    var thinkOn = !speakOn && (busy || state === "thinking");
    var hearOn = enabled && (state === "waiting" || state === "listening") && !thinkOn && !speakOn;
    var target = 0;
    if (hearOn) target = mapMicLevel(voice.level);
    else if (speakOn) target = mapSpeakLevel(voice.outputLevel);
    var nextLevel = follow(pulse.level, target, dt, target > pulse.level);
    var quiet = nextLevel < 0.05;
    pulse.level = nextLevel;
    pulse.listen = follow(pulse.listen, hearOn ? (quiet ? 0.22 : 1) : 0, dt, hearOn);
    pulse.think = follow(pulse.think, thinkOn ? 1 : 0, dt, thinkOn);
    pulse.speak = follow(pulse.speak, speakOn ? 1 : 0, dt, speakOn);
    pulse.idle = follow(
      pulse.idle,
      (!hearOn && !thinkOn && !speakOn) || (hearOn && quiet) ? 1 : 0,
      dt,
      false
    );
    if (hearOn || speakOn) pulse.energy = 0.12 + 0.88 * pulse.level;
    else if (thinkOn) pulse.energy = 0.28;
    else pulse.energy = 0.12;
    return pulse;
  }

  var api = {
    MIC_FLOOR: MIC_FLOOR,
    MIC_CEIL: MIC_CEIL,
    clamp01: clamp01,
    mapMicLevel: mapMicLevel,
    mapSpeakLevel: mapSpeakLevel,
    follow: follow,
    createPulse: createPulse,
    samplePulse: samplePulse
  };

  if (typeof module !== "undefined" && module.exports) module.exports = api;
  root.sjPulse = api;
})(typeof window !== "undefined" ? window : globalThis);
