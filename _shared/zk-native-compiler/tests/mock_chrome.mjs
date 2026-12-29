// Offline CDP fixture for Windows environments that deny Chrome/Node IPC pipes.
// Keep the renderer, scene HTTP server, frame loop, JS execution and FFmpeg real.
import child from "node:child_process";
import { EventEmitter } from "node:events";
import { syncBuiltinESMExports } from "node:module";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";

const spawn = child.spawn;
const workers = new Map();
function record(event, value) {
  if (process.env.ZK_CDP_TEST_LOG) {
    fs.appendFileSync(process.env.ZK_CDP_TEST_LOG, JSON.stringify({ event, value }) + "\n");
  }
}
child.spawn = (file, args, options) => {
  if (!args.includes("--headless=new")) {
    const proc = spawn(file, args, options);
    if (args.includes("image2pipe")) record("decode", args.at(-1).split(":")[0]);
    return proc;
  }
  record("spawn", { file, args, cwd: options.cwd, stdio: options.stdio });
  if (process.env.ZK_CDP_NO_PIPES && options.stdio !== "ignore") {
    throw Object.assign(new Error("IPC pipes unavailable"), { code: "EPERM" });
  }
  const proc = Object.assign(new EventEmitter(), {
    pid: undefined, exitCode: null, signalCode: null,
    stdout: new EventEmitter(), stderr: new EventEmitter(),
  });
  const port = 10000 + workers.size;
  const profile = args.find(a => a.startsWith("--user-data-dir="));
  record("launch", profile);
  proc.targets = 1;
  workers.set(String(port), proc);
  queueMicrotask(() => {
    if (process.env.ZK_CDP_RETRY === "gpu" && workers.size === 1) {
      fs.writeFileSync(path.resolve(options.cwd ?? ".", "debug.log"), "GPU crash");
      proc.exitCode = -1073741515;
      if (options.stdio !== "ignore") {
        proc.stderr.emit("data", "GPU process exited unexpectedly (-1073741515)");
      }
      proc.emit("exit", proc.exitCode);
    } else if (process.env.ZK_CDP_RETRY === "1" && workers.size === 1) {
      proc.exitCode = 1;
      proc.emit("exit", 1);
    } else if (options.stdio === "ignore") {
      const dir = profile.slice("--user-data-dir=".length);
      fs.mkdirSync(dir, { recursive: true });
      fs.writeFileSync(path.join(dir, "DevToolsActivePort"), port + "\n/devtools/browser/mock");
    } else proc.stderr.emit("data", "DevTools listening on ws://127.0.0.1:" + port + "/devtools/browser/mock");
  });
  return proc;
};
syncBuiltinESMExports();

const httpFetch = globalThis.fetch;
globalThis.fetch = (url, options) => {
  const { hostname, port, pathname } = new URL(url);
  if (hostname !== "127.0.0.1") throw Error("Unexpected external request");
  if (workers.has(port) && pathname.startsWith("/json/")) {
    const proc = workers.get(port);
    const page = n => ({ type: "page", webSocketDebuggerUrl: `ws://127.0.0.1:${port}/devtools/page/${n}` });
    if (pathname === "/json/list") return Response.json([page(1)]);
    if (pathname === "/json/new" && options.method === "PUT") return Response.json(page(++proc.targets));
    throw Error("Unexpected target request");
  }
  return httpFetch(url, options);
};

globalThis.WebSocket = class extends EventTarget {
  constructor(url) {
    super();
    this.proc = workers.get(new URL(url).port);
    this.route = new URL(url).pathname;
    queueMicrotask(() => this.dispatchEvent(new Event("open")));
  }
  close() {}
  emit(msg) {
    this.dispatchEvent(new MessageEvent("message", { data: JSON.stringify(msg) }));
  }
  async send(payload) {
    await Promise.resolve();
    const { id, method, params } = JSON.parse(payload);
    let result = {};
    try {
      if (method === "Browser.getVersion") {
        result = { product: "Chrome/test" };
      } else if (method === "Page.navigate") {
        record("page", this.route);
        if (workers.size === 1 && process.env.ZK_CDP_RETRY === "gpu-page") {
          // DevTools is live. Only the GPU process fails, not the browser process.
          this.proc.stderr.emit("data", "GPU process exited unexpectedly");
          return;
        }
        if (workers.size === 1 && process.env.ZK_CDP_RETRY === "exit-page") {
          this.proc.exitCode = -1073741515;
          this.proc.emit("exit", this.proc.exitCode);
          return;
        }
        const html = await (await fetch(params.url)).text();
        const page = {
          fetch: (src, init) => fetch(new URL(src, params.url), init),
          Uint8Array,
          document: { fonts: { ready: Promise.resolve() }, body: { style: {} } },
          requestAnimationFrame: cb => setTimeout(cb, 5),
          setTimeout: (cb, delay) => setTimeout(() => {
            try { cb(); }
            catch (e) {
              this.emit({ method: "Runtime.exceptionThrown", params: {
                exceptionDetails: { exception: { description: String(e) } },
              } });
            }
          }, delay),
        };
        page.window = page;
        this.context = vm.createContext(page);
        for (const [, src] of html.matchAll(/<img src="([^"]+)"/g)) {
          await (await fetch(new URL(src, params.url))).arrayBuffer();
        }
        for (const [, code] of html.matchAll(/<script>([\s\S]*?)<\/script>/g)) {
          vm.runInContext(code, this.context);
        }
        this.emit({ method: "Page.loadEventFired" });
      } else if (method === "Runtime.evaluate") {
        result = { result: { value: await vm.runInContext(params.expression, this.context) } };
      } else if (method === "Page.captureScreenshot") {
        record("capture", params.format);
        const ext = params.format === "png" ? "png" : "jpg";
        result.data = fs.readFileSync(this.context.document.body.style.background + "." + ext, "base64");
      } else if (method === "Target.createTarget") {
        result = { targetId: String(++this.proc.targets) };
      } else if (method === "Browser.close") {
        record("close", this.route);
        this.proc.exitCode = 0;
        this.proc.emit("exit", 0);
      }
      this.emit({ id, result });
    } catch (err) {
      this.emit({ id, error: { message: String(err) } });
    }
  }
};

