/** One headless browser, an independent CDP page for each render worker. */
import { startSceneServer } from "./scene_server.mjs";
import { setTimeout as delay } from "node:timers/promises";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { spawn, execFileSync } from "node:child_process";
import { randomUUID } from "node:crypto";

const cfg = JSON.parse(fs.readFileSync(process.argv[2] ?? 0, "utf-8"));
const {
  htmlPath, outPath, still = false, stillFrame = 0, frames = 1, fps = 30,
  startFrame = 0, endFrame = frames,
  width = 1920, height = 1080, workers = 4, crf = 16, preset = "fast",
  chromePath: chromeBin, ffmpegPath, captureFormat = "jpeg",
  allowMissing = false,
} = cfg;
// Resolve a relative ZK_CHROME_BIN before changing the child's working directory.
const chromePath = fs.existsSync(chromeBin) ? path.resolve(chromeBin) : chromeBin;

if (!["png", "jpeg"].includes(captureFormat)) throw new Error("Invalid capture format");
if (!still && (![startFrame, endFrame, frames].every(Number.isSafeInteger) ||
    startFrame < 0 || startFrame >= endFrame || endFrame > frames)) {
  throw new Error("Expected 0 <= startFrame < endFrame <= frames");
}
const frameCount = still ? 1 : endFrame - startFrame;
const frameExt = captureFormat === "png" ? "png" : "jpg";
const captureOptions = captureFormat === "png" ? { format: "png", fromSurface: true }
  : { format: "jpeg", quality: 96, fromSurface: true };
const server = await startSceneServer(cfg);
const { sceneUrl, missingAssets } = server;
const tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), "zk-web-render-"));
const framesDir = path.join(tmpRoot, "frames");
fs.mkdirSync(framesDir, { recursive: true });

const framePath = f => path.join(framesDir, `f_${String(f).padStart(5, "0")}.${frameExt}`);

function writeAtomic(output, write) {
  const target = path.resolve(output);
  const dir = path.dirname(target);
  fs.mkdirSync(dir, { recursive: true });
  // Stage long writes inside OS tmpRoot so a killed process never leaves .zk-* orphans in work/.
  const staged = path.join(tmpRoot, `stage-${randomUUID()}${path.extname(target)}`);
  const finalTmp = path.join(dir, `.zk-${randomUUID()}${path.extname(target)}`);
  try {
    write(staged);
    try {
      fs.renameSync(staged, target);
    } catch (err) {
      if (err.code !== "EXDEV") throw err;
      fs.copyFileSync(staged, finalTmp);
      fs.renameSync(finalTmp, target);
    }
  } catch (error) {
    fs.rmSync(finalTmp, { force: true });
    throw error;
  } finally {
    fs.rmSync(staged, { force: true });
  }
}

class CdpClient {
  constructor(wsUrl) {
    this.ws = new WebSocket(wsUrl);
    this.id = 0;
    this.pending = new Map();
    this.exceptions = [];
    this.ready = this.wait("open", "Chrome connection");
    this.ws.addEventListener("open", () => this.pending.get("open")?.());
    this.ws.addEventListener("error", () => this.close(new Error("Chrome WebSocket error")));
    this.ws.addEventListener("close", () => this.close());
    this.ws.addEventListener("message", ev => {
      const msg = JSON.parse(ev.data);
      if (msg.method === "Runtime.exceptionThrown") {
        const ex = msg.params?.exceptionDetails;
        this.exceptions.push(ex?.exception?.description || ex?.text || "Uncaught page exception");
      }
      this.pending.get(msg.id ?? msg.method)?.(msg.error && new Error(JSON.stringify(msg.error)), msg.result);
    });
  }
  wait(id, label) {
    if (this.error) return Promise.reject(this.error);
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => this.pending.get(id)?.(new Error(`${label} timeout (20s)`)), 20000);
      this.pending.set(id, (error, value) => {
        clearTimeout(timer);
        this.pending.delete(id);
        error ? reject(error) : resolve(value);
      });
    });
  }
  async send(method, params = {}, label = method) {
    if (this.error) throw this.error;
    const id = ++this.id;
    this.ws.send(JSON.stringify({ id, method, params }));
    return this.wait(id, label);
  }
  async evalChecked(expression, label) {
    const res = await this.send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true }, label);
    if (res?.exceptionDetails) {
      const detail = res.exceptionDetails.exception?.description || res.exceptionDetails.text || "JS error";
      throw new Error(`${label}: ${detail}`);
    }
    return res?.result?.value;
  }
  close(error = new Error("Chrome disconnected")) {
    if (this.error) return;
    this.error = error;
    for (const finish of this.pending.values()) finish(error);
    try { this.ws.close(); } catch {}
  }
}

const warnings = [];
let browser;

function waitForExit(proc, ms) {
  if (!proc.pid || proc.exitCode !== null || proc.signalCode !== null) return true;
  return new Promise(resolve => {
    const exited = () => { clearTimeout(timer); resolve(true); };
    const timer = setTimeout(() => { proc.off("exit", exited); resolve(false); }, ms);
    proc.once("exit", exited);
  });
}

async function closeBrowser({ proc, client, pages }) {
  // Chrome may close the socket before acknowledging Browser.close. Wait for the child itself.
  client?.send("Browser.close").catch(() => {});
  if (!await waitForExit(proc, 2000)) {
    warnings.push(`Chrome process ${proc.pid} did not exit within 2s, forcing shutdown.`);
    try {
      if (process.platform === "win32") {
        execFileSync("taskkill", ["/PID", String(proc.pid), "/T", "/F"], { stdio: "ignore", timeout: 5000 });
      } else {
        proc.kill("SIGKILL");
      }
    } catch {
      try { proc.kill(); } catch {}
    }
    if (!await waitForExit(proc, 1000)) warnings.push(`Chrome process ${proc.pid} may still be running.`);
  }
  for (const page of pages) page.close();
  client?.close();
}

async function startBrowser(attempt) {
  const profile = path.join(tmpRoot, "profile-" + attempt);
  const args = [
    "--headless=new", "--remote-debugging-port=0", "--user-data-dir=" + profile,
    `--window-size=${width},${height}`, "--force-device-scale-factor=1",
    "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
    "--disable-backgrounding-occluded-windows", "--disable-background-networking",
    "--hide-scrollbars", "--no-first-run", "--no-default-browser-check",
    "--log-level=3", "--disable-gpu-shader-disk-cache", "--disable-crash-reporter",
    "--no-crash-upload", "--metrics-recording-only",
    // Use software ANGLE on retries so WebGL scenes can still create a context.
    ...(attempt > 0 ? ["--disable-gpu", "--use-gl=angle", "--use-angle=swiftshader"] : []),
    "about:blank",
  ];
  // Chromium may write debug.log in its cwd even with a separate profile.
  const options = { cwd: tmpRoot, windowsHide: true };
  let proc;
  try {
    proc = spawn(chromePath, args, { ...options, stdio: ["ignore", "pipe", "pipe"] });
  } catch (error) {
    if (error.code !== "EPERM") throw error;
    proc = spawn(chromePath, args, { ...options, stdio: "ignore" });
  }
  const instance = { proc, pages: [] };
  let onData, gpuError;
  let loadingScene = false;
  try {
    const wsUrl = await new Promise((resolve, reject) => {
      let buf = "";
      const done = (error, url) => {
        clearTimeout(timeout);
        clearInterval(poll);
        error ? reject(error) : resolve(url);
      };
      // The GPU process can fail after DevTools connects, during page initialization.
      onData = chunk => {
        buf = (buf + chunk).slice(-8192);
        if (!attempt && /-1073741515|GPU process (?:exited|crashed|launch failed|isn't usable)/i.test(buf)) {
          gpuError = new Error(`Chrome GPU startup failed: ${buf}`);
          for (const page of instance.pages) page.close(gpuError);
          return done(gpuError);
        }
        if (instance.client) return;
        const match = buf.match(/DevTools listening on (ws:\/\/[^\s]+)/);
        if (match) done(null, match[1]);
      };
      const timeout = setTimeout(() => done(new Error("Chrome startup timeout")), 20000);
      // Chrome also publishes its endpoint here when pipes are unavailable.
      const poll = setInterval(() => {
        try {
          const [port, route] = fs.readFileSync(path.join(profile, "DevToolsActivePort"), "utf8").split(/\r?\n/);
          if (port && route) done(null, `ws://127.0.0.1:${port}${route}`);
        } catch {}
      }, 80);
      proc.stderr?.on("data", onData);
      proc.stdout?.on("data", onData);
      proc.once("error", done);
      proc.once("exit", code => {
        const error = new Error(`Chrome exited (${code}): ${buf}`);
        instance.client?.close(error);
        for (const page of instance.pages) page.close(error);
        done(error);
      });
    });
    if (gpuError) throw gpuError;
    instance.client = new CdpClient(wsUrl);
    await instance.client.ready;
    const { product } = await instance.client.send("Browser.getVersion");
    if (!product) throw new Error("Browser.getVersion returned no product");
    instance.renderer = { backend: "chromium", product, launch: attempt ? "swiftshader" : "default" };
    const endpoint = `http://127.0.0.1:${new URL(wsUrl).port}`;
    async function target(resource, method = "GET") {
      const res = await fetch(endpoint + resource, { method, signal: AbortSignal.timeout(10000) });
      if (!res.ok) throw new Error("CDP target creation failed: " + res.status);
      return res.json();
    }
    const first = (await target("/json/list")).find(t => t.type === "page");
    for (let i = 0; i < nWorkers; i++) {
      let pageWsUrl;
      if (i === 0 && first) {
        pageWsUrl = first.webSocketDebuggerUrl;
      } else {
        const created = await instance.client.send("Target.createTarget", {
          url: "about:blank", newWindow: true, width, height,
        }).catch(() => null);
        if (created?.targetId) {
          pageWsUrl = `ws://127.0.0.1:${new URL(wsUrl).port}/devtools/page/${created.targetId}`;
        } else {
          pageWsUrl = (await target("/json/new?about:blank", "PUT")).webSocketDebuggerUrl;
        }
      }
      const client = new CdpClient(pageWsUrl);
      instance.pages.push(client);
      await client.ready;
    }
    if (gpuError) throw gpuError;
    loadingScene = true;
    instance.workers = await Promise.all(instance.pages.map(preparePage));
    return instance;
  } catch (error) {
    // A bad HTML scene must fail once, without relaunching Chrome.
    const sceneError = loadingScene && !gpuError && !instance.client.error && !instance.pages.some(p => p.error);
    await closeBrowser(instance);
    if (sceneError) throw new SceneLoadError(error.message, { cause: error });
    throw gpuError ?? error;
  } finally {
    proc.stderr?.off("data", onData);
    proc.stdout?.off("data", onData);
  }
}

class SceneLoadError extends Error {}

async function launchBrowser() {
  for (let attempt = 0; ; attempt++) {
    try { return await startBrowser(attempt); }
    catch (err) {
      if (attempt >= 2 || err.code === "ENOENT" || err instanceof SceneLoadError) throw err;
      if (!attempt) warnings.push(`Chrome startup failed, retrying with SwiftShader: ${err.message}`);
      await delay(180 * (attempt + 1));
    }
  }
}

async function preparePage(client) {
  await client.send("Page.enable");
  await client.send("Runtime.enable");
  await client.send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false });
  await Promise.all([
    client.wait("Page.loadEventFired", "Page load"),
    client.send("Page.navigate", { url: sceneUrl }),
  ]);
  if (client.exceptions.length) throw new Error(`Page load exception in ${htmlPath}: ${client.exceptions[0]}`);
  const hasFn = await client.evalChecked(
    `document.fonts.ready.then(() => typeof window.renderFrame === "function")`, "document.fonts.ready"
  );
  if (!still && !hasFn) throw new Error(`HTML scene ${htmlPath} must define window.renderFrame(f) for video rendering`);
  return { client, hasFn };
}

function assertNoMissingAssets() {
  if (!allowMissing && missingAssets.size > 0) {
    const list = [...missingAssets].sort().join(", ");
    throw new Error(`Missing local asset(s): ${list}`);
  }
}

async function captureFrame(client, frame, options) {
  const { data } = await client.send("Page.captureScreenshot", options);
  if (client.exceptions.length) {
    throw new Error(`renderFrame(${frame}): ${client.exceptions[0]}`);
  }
  assertNoMissingAssets();
  const bytes = Buffer.from(data, "base64");
  if (!bytes.length) throw new Error(`Empty Chromium screenshot at frame ${frame}`);
  return bytes;
}

async function drawFrame(client, frame, hasFn = true) {
  // Wait for one animation frame after renderFrame() settles, with a short timer
  // safety net in case a headless window throttles rAF (captureScreenshot still flushes layout).
  const draw = hasFn ? `window.renderFrame(${frame})` : "undefined";
  await client.evalChecked(
    `Promise.resolve(${draw}).then(() => new Promise(done => {
       let settled = false;
       const finish = () => { if (!settled) { settled = true; done(true); } };
       if (document.hidden) setTimeout(finish, 0);
       else {
         requestAnimationFrame(finish);
         setTimeout(finish, 120);
       }
     }))`,
    `renderFrame(${frame})`
  );
}

const t0 = performance.now();
const nWorkers = Math.max(1, Math.min(Number(workers) || 4, frameCount));
let encodeSec = 0;
let renderSec = 0;
try {
  try {
    browser = await launchBrowser();
    const workerList = browser.workers;
    assertNoMissingAssets();
    if (still) {
      const { client, hasFn } = workerList[0];
      await drawFrame(client, stillFrame, hasFn);
      assertNoMissingAssets();
      const ext = path.extname(outPath).toLowerCase();
      const captureOpts =
        ext === ".jpg" || ext === ".jpeg" ? { format: "jpeg", quality: 96, fromSurface: true }
        : ext === ".webp" ? { format: "webp", quality: 95, fromSurface: true }
        : { format: "png", fromSurface: true };
      const data = await captureFrame(client, stillFrame, captureOpts);
      writeAtomic(outPath, tmp => fs.writeFileSync(tmp, data));
    } else {
      let nextFrame = startFrame;
      await Promise.all(workerList.map(async ({ client }) => {
        while (true) {
          assertNoMissingAssets();
          const f = nextFrame++;
          if (f >= endFrame) break;
          await drawFrame(client, f);
          const data = await captureFrame(client, f, captureOptions);
          fs.writeFileSync(framePath(f - startFrame), data);
        }
      }));
      assertNoMissingAssets();
    }
  } finally {
    server.close();
    if (browser) await closeBrowser(browser);
  }
  renderSec = (performance.now() - t0) / 1000;

  if (!still) {
    const tEnc = performance.now();
    writeAtomic(outPath, tmp => execFileSync(ffmpegPath, [
      "-v", "error", "-y", "-framerate", String(fps), "-i", path.join(framesDir, "f_%05d." + frameExt),
      "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setsar=1," +
        "setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv",
      "-c:v", "libx264", "-preset", preset, "-crf", String(crf), "-pix_fmt", "yuv420p",
      "-video_track_timescale", "90000",
      "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
      "-an", "-movflags", "+faststart", tmp,
    ], { stdio: ["ignore", "ignore", "inherit"], windowsHide: true }));
    encodeSec = (performance.now() - tEnc) / 1000;
  }
} finally {
  // Windows can keep Chrome profile files locked briefly after the worker exits.
  try { await fs.promises.rm(tmpRoot, { recursive: true, force: true, maxRetries: 6, retryDelay: 120 }); }
  catch (error) { warnings.push(`Could not remove temporary directory ${tmpRoot}: ${error.message}`); }
}
console.log(JSON.stringify({
  renderer: browser.renderer,
  renderSec: Number(renderSec.toFixed(3)),
  encodeSec: Number(encodeSec.toFixed(3)),
  frames: frameCount, startFrame: still ? stillFrame : startFrame, endFrame: still ? stillFrame + 1 : endFrame,
  fpsAchieved: Number((frameCount / Math.max(0.01, renderSec)).toFixed(2)),
  workers: nWorkers,
  ...(!still && { captureFormat }),
  warnings,
  missingAssets: [...missingAssets].sort(),
  accessedFiles: [...server.accessedFiles].sort(),
}));
