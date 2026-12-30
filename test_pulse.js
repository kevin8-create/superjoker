/* Offline pulse regression. Simulated voice data only. */
"use strict";

const assert = require("assert");
const fs = require("fs");
const path = require("path");
const pulse = require("./hud/pulse.js");

const HUD = path.join(__dirname, "hud");

function run(voice, extra, steps, dt) {
  const state = pulse.createPulse();
  const input = Object.assign({ voice: voice, busy: false, partial: "" }, extra || {});
  for (let i = 0; i < (steps || 1); i += 1) pulse.samplePulse(state, input, dt || 0.05);
  return state;
}

function testMapSilenceQuietLoud() {
  assert.strictEqual(pulse.mapMicLevel(0), 0);
  assert.strictEqual(pulse.mapMicLevel(0.003), 0);
  assert.strictEqual(pulse.mapMicLevel(0.008), 0);
  const quiet = pulse.mapMicLevel(0.03);
  const loud = pulse.mapMicLevel(0.2);
  assert.ok(quiet > 0.15, "quiet speech should already be visible");
  assert.ok(loud > 0.95, "loud speech should reach near full scale");
  assert.ok(loud > quiet + 0.4, "loud must be clearly above quiet");
}

function testAttackFasterThanRelease() {
  const up = pulse.createPulse();
  pulse.samplePulse(up, { voice: { enabled: true, state: "waiting", level: 0.2 } }, 0.05);
  const afterAttack = up.level;
  const down = pulse.createPulse();
  down.level = afterAttack;
  pulse.samplePulse(down, { voice: { enabled: true, state: "waiting", level: 0 } }, 0.05);
  const dropped = afterAttack - down.level;
  assert.ok(afterAttack > 0.45, "attack should rise quickly");
  assert.ok(dropped < afterAttack * 0.35, "release should fall slower than attack rose");
  assert.ok(down.level > 0.3, "one silent frame should not snap to zero");
}

function testWaitingListeningSpeakingOff() {
  const waiting = run({ enabled: true, state: "waiting", level: 0.18 }, null, 8);
  const listening = run({ enabled: true, state: "listening", level: 0.18 }, null, 8);
  const speaking = run({ enabled: true, state: "speaking", level: 0.18, outputLevel: 0.7 }, null, 8);
  const silentSpeak = run({ enabled: true, state: "speaking", level: 0.18, outputLevel: 0 }, null, 8);
  const off = run({ enabled: false, state: "waiting", level: 0.18 }, null, 8);
  const quietWait = run({ enabled: true, state: "waiting", level: 0.003 }, null, 8);

  assert.ok(waiting.level > 0.7, "waiting must follow mic level");
  assert.ok(waiting.listen > 0.6, "waiting must leave idle-only pose");
  assert.ok(listening.level > 0.7, "listening must follow mic level");
  assert.ok(speaking.level > 0.55, "speaking must follow outputLevel");
  assert.ok(speaking.speak > 0.6);
  assert.ok(silentSpeak.level < 0.08, "speaking must not invent energy from mic level");
  assert.ok(off.level < 0.05, "mic off must ignore leftover level");
  assert.ok(off.listen < 0.2);
  assert.ok(quietWait.level < 0.05, "noise floor must not animate");
  assert.ok(quietWait.idle > 0.6, "silence keeps a light breath");
}

function testDecayAfterSpeechEnds() {
  const state = pulse.createPulse();
  for (let i = 0; i < 10; i += 1) {
    pulse.samplePulse(state, { voice: { enabled: true, state: "listening", level: 0.2 } }, 0.05);
  }
  const peak = state.level;
  for (let i = 0; i < 4; i += 1) {
    pulse.samplePulse(state, { voice: { enabled: true, state: "listening", level: 0 } }, 0.05);
  }
  assert.ok(peak > 0.8);
  assert.ok(state.level < peak);
  assert.ok(state.level > 0.15, "decay should remain visible for a short tail");
  for (let i = 0; i < 20; i += 1) {
    pulse.samplePulse(state, { voice: { enabled: true, state: "listening", level: 0 } }, 0.05);
  }
  assert.ok(state.level < 0.05, "tail should settle back to silence");
}

function testHudWiring() {
  const live = fs.readFileSync(path.join(HUD, "live.js"), "utf8");
  const ui = fs.readFileSync(path.join(HUD, "ui.js"), "utf8");
  const visual = fs.readFileSync(path.join(HUD, "visual.js"), "utf8");
  const html = fs.readFileSync(path.join(HUD, "index.html"), "utf8");
  assert.ok(html.includes('src="pulse.js"'));
  assert.ok(live.includes('voiceState === "waiting" || voiceState === "listening"'));
  const pulseSrc = fs.readFileSync(path.join(HUD, "pulse.js"), "utf8");
  assert.ok(pulseSrc.includes('state === "waiting" || state === "listening"'));
  assert.ok(ui.includes("v.outputLevel"));
  assert.ok(ui.includes("voice().outputLevel"));
  assert.ok(visual.includes("makeOrbit2d"));
  assert.ok(visual.includes("return makeOrbit2d(canvas)"));
  assert.ok(!live.includes("Math.max(level, 0.26)"));
  assert.ok(!live.includes('state === "listening" && !thinkOn'));
}

const tests = [
  testMapSilenceQuietLoud,
  testAttackFasterThanRelease,
  testWaitingListeningSpeakingOff,
  testDecayAfterSpeechEnds,
  testHudWiring
];

let failed = 0;
for (const test of tests) {
  try {
    test();
    console.log("ok", test.name);
  } catch (err) {
    failed += 1;
    console.error("fail", test.name, err && err.message ? err.message : err);
  }
}
if (failed) {
  console.error(failed + " failed");
  process.exit(1);
}
console.log(tests.length + " passed");
