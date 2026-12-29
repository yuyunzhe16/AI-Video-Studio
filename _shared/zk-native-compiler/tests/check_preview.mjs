// Run the actual inline controller against a deterministic DOM/media clock.
// No browser binaries, display device, network or external assets required.
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";

const html = fs.readFileSync(0, "utf8");
const source = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const elements = new Map();
const controls = { step: [], guide: [] };
for (const [tag] of html.matchAll(/<[^/!][^>]+>/g)) {
  const el = { dataset: {}, style: {}, hidden: tag.includes(" hidden"),
    setAttribute(k, value) { this[k] = value; } };
  const id = / id="([^"]+)"/.exec(tag)?.[1];
  if (id) elements.set(id, el);
  for (const key in controls) {
    const value = new RegExp(' data-' + key + '="([^"]+)"').exec(tag)?.[1];
    if (value) { el.dataset[key] = value; controls[key].push(el); }
  }
}
const get = id => elements.get(id);
const doc = {
  getElementById: get,
  querySelectorAll: selector => controls[selector.slice(6, -1)],
  addEventListener(type, fn) { this[type] = fn; },
};
const scene = get("scene"), audio = get("audio"), timeline = get("timeline");
Object.assign(get("viewport"), { clientWidth: 960, clientHeight: 560 });
const drawn = [];
scene.contentWindow = { renderFrame: async f => { drawn.push(f); } };
scene.contentDocument = { URL: "/scene.html", addEventListener: doc.addEventListener, fonts: { ready: Promise.resolve() } };
if (audio) Object.assign(audio, { duration: 10, paused: true, pause() { this.paused = true; },
  async play() { this.paused = false; } });
let raf;
const ctx = vm.createContext({
  document: doc, performance: { now: () => 0 }, ResizeObserver: class { observe() {} },
  async fetch(path) {
    assert.equal(path, "/studio-kit/tokens.json");
    return { ok: true, json: async () => ({ safeZones: {
      video16x9: { width: 200, height: 100, marginX: 18, top: 7, subtitleBottom: 23 },
      cover3x4: { width: 100, height: 200, top: 20, right: 13, bottom: 36, left: 5 }
    } }) };
  },
  requestAnimationFrame: fn => { raf = fn; return 1; }, cancelAnimationFrame: () => { raf = null; },
});
vm.runInContext(source, ctx);
const settle = () => new Promise(resolve => setImmediate(resolve));
const key = (code, shiftKey = false) => doc.keydown({ code, shiftKey, preventDefault() {} });
await scene.onload();
await settle();
assert.deepEqual(drawn, [0]);
assert.equal(scene.width, 1920);
assert.equal(scene.height, 1080);
assert.equal(scene.style.transform, "scale(0.5)");
assert.equal(get("safe").style.inset, "7% 9% 23% 9%");
assert.equal(get("coverSafe").style.inset, "10% 13% 18% 5%");
assert.equal(get("portrait").style.width, "270px");
assert.equal(get("portrait").style.height, "540px");
assert.equal(timeline.max, 179);
timeline.value = 42;
timeline.oninput();
assert.equal(get("time").textContent, "f0042 / 00:01.40");
key("ArrowLeft");
key("ArrowRight", true);
assert.equal(timeline.value, 51);
key("ArrowLeft", true);
key("ArrowRight");
assert.equal(timeline.value, 42);
await settle();
assert.equal(drawn.at(-1), 42);
for (const button of controls.guide) {
  const guide = get(button.dataset.guide);
  assert.ok(guide.hidden);
  button.onclick();
  assert.ok(!guide.hidden);
  assert.equal(button["aria-pressed"], "true");
}
key("Space");
if (audio) {
  assert.equal(audio.currentTime, 1.4);
  assert.equal(audio.paused, false);
  audio.currentTime = 2.01;
}
raf(300);
assert.equal(timeline.value, audio ? 60 : 51);
key("Space");
assert.equal(raf, null);
if (audio) assert.equal(audio.paused, true);
const before = timeline.value;
const original = scene.src;
get("reload").onclick();
await scene.onload();
await settle();
assert.equal(scene.src, original);
assert.equal(drawn.at(-1), before);
timeline.value = 179;
timeline.oninput();
key("ArrowRight", true);
assert.equal(timeline.value, 179);
get("play").onclick();
assert.equal(timeline.value, 0);
key("ArrowLeft");
assert.equal(timeline.value, 0);
assert.equal(raf, null);
