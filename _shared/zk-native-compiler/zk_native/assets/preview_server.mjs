import fs from "node:fs";
import path from "node:path";
import { createInterface } from "node:readline";
import { startSceneServer } from "./scene_server.mjs";

const input = createInterface({ input: process.stdin });
let server;
input.once("close", () => server?.close());
process.once("SIGINT", () => input.close());

try {
  const cfg = JSON.parse((await input[Symbol.asyncIterator]().next()).value);
  const { frames, fps, width, height, audioOffset = 0 } = cfg;
  const view = { frames, fps, width, height, audioOffset, audio: Boolean(cfg.audioPath),
                 scene: "/" + encodeURIComponent(path.basename(cfg.htmlPath)) };
  const html = fs.readFileSync(new URL("./preview.html", import.meta.url), "utf8")
    .replace("__AUDIO__", view.audio ? '<audio id="audio" src="/__audio__" preload="auto"></audio>' : "")
    .replace("__SCENE_CONFIG__", () => JSON.stringify(view));
  server = await startSceneServer(cfg, html);
  if (input.closed) server.close();
  const { port, url, sceneUrl } = server;
  console.log(JSON.stringify({ ok: true, url, sceneUrl, port }));
} catch (err) {
  console.log(JSON.stringify({ ok: false, error: err.message }));
  input.close();
  process.exitCode = 1;
}
