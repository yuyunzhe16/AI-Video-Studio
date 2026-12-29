/** Loopback-only scene host shared by interactive preview and headless rendering. */
import fs from "node:fs";
import http from "node:http";
import net from "node:net";
import path from "node:path";
import { once } from "node:events";
import { spawn } from "node:child_process";
import { pipeline } from "node:stream";

const mime = {
  ".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8",
  ".mjs": "application/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
  ".json": "application/json; charset=utf-8", ".svg": "image/svg+xml",
  ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif",
  ".mp4": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime",
  ".ttf": "font/ttf", ".otf": "font/otf", ".woff2": "font/woff2", ".woff": "font/woff",
  ".wav": "audio/wav", ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".aac": "audio/aac",
  ".ogg": "audio/ogg", ".flac": "audio/flac", ".wasm": "application/wasm",
};

function isPrivate(file) {
  return /(^|[\\/])(?:[^\\/]*\.env|voice\.local\.json|\.ai-video-studio)([\\/]|$)/i.test(file);
}

// rel has already been URL-decoded exactly once. Reject traversal even when it
// would normalize back inside the mount. Resolve symlinks/junctions before use.
function safeJoin(root, rel) {
  if (!root || !rel || /^[\\/]/.test(rel) || /[:\0]/.test(rel) ||
      rel.split(/[\\/]/).includes("..") || isPrivate(rel)) return null;
  try {
    const base = fs.realpathSync(root);
    const target = fs.realpathSync(path.resolve(base, rel));
    const diff = path.relative(base, target);
    if (diff === ".." || diff.startsWith(".." + path.sep) || path.isAbsolute(diff) ||
        isPrivate(target) || !fs.statSync(target).isFile()) return null;
    return target;
  } catch {
    return null;
  }
}

function sendFile(req, res, file) {
  const size = fs.statSync(file).size;
  const headers = { "Content-Type": mime[path.extname(file).toLowerCase()] || "application/octet-stream",
                    "Accept-Ranges": "bytes" };
  let start = 0, end = size - 1;
  const range = req.headers.range;
  if (range) {
    const m = /^bytes=(\d*)-(\d*)$/.exec(range);
    if (m?.[1]) start = Number(m[1]);
    if (m?.[2]) {
      if (m[1]) end = Math.min(Number(m[2]), end);
      else start = Math.max(0, size - Number(m[2]));
    }
    if (!m || !(m[1] || m[2]) || start > end) {
      res.writeHead(416, { "Content-Range": "bytes */" + size }).end();
      return;
    }
    headers["Content-Range"] = `bytes ${start}-${end}/${size}`;
  }
  res.writeHead(range ? 206 : 200, { ...headers, "Content-Length": end - start + 1 });
  if (!size || req.method === "HEAD") res.end();
  else pipeline(fs.createReadStream(file, { start, end }), res, () => {});
}

function splitJpegFrames(buf) {
  const frames = [];
  let i = 0;
  const n = buf.length;
  while (i + 1 < n) {
    if (buf[i] !== 0xff || buf[i + 1] !== 0xd8) { i++; continue; }
    const start = i;
    i += 2;
    let ended = false;
    while (i + 1 < n) {
      if (buf[i] !== 0xff) { i++; continue; }
      while (i + 1 < n && buf[i + 1] === 0xff) i++;
      if (i + 1 >= n) break;
      const marker = buf[i + 1];
      if (marker === 0xd9) {
        i += 2;
        frames.push(buf.subarray(start, i));
        ended = true;
        break;
      }
      if (marker === 0xd8 || marker === 0x01 || (marker >= 0xd0 && marker <= 0xd7)) {
        i += 2;
        continue;
      }
      if (i + 3 >= n) break;
      const segLen = buf.readUInt16BE(i + 2);
      i += 2 + segLen;
      if (marker === 0xda) {
        // Entropy-coded scan data: literal 0xFF is byte-stuffed as 0xFF 0x00; restart markers are 0xD0..0xD7.
        while (i + 1 < n) {
          if (buf[i] === 0xff) {
            const next = buf[i + 1];
            if (next === 0x00 || (next >= 0xd0 && next <= 0xd7)) { i += 2; continue; }
            if (next === 0xff) { i++; continue; }
            break;
          }
          i++;
        }
      }
    }
    if (!ended) break;
  }
  return frames;
}

function splitPngFrames(buf) {
  const frames = [];
  let pos = 0;
  const n = buf.length;
  while (pos + 8 <= n) {
    if (buf[pos] !== 0x89 || buf[pos + 1] !== 0x50 || buf[pos + 2] !== 0x4e || buf[pos + 3] !== 0x47 ||
        buf[pos + 4] !== 0x0d || buf[pos + 5] !== 0x0a || buf[pos + 6] !== 0x1a || buf[pos + 7] !== 0x0a) {
      break;
    }
    const start = pos;
    pos += 8;
    let ended = false;
    while (pos + 12 <= n) {
      const len = buf.readUInt32BE(pos);
      const type = buf.toString("ascii", pos + 4, pos + 8);
      pos += 12 + len;
      if (pos > n) { ended = false; break; }
      if (type === "IEND") {
        frames.push(buf.subarray(start, pos));
        ended = true;
        break;
      }
    }
    if (!ended) break;
  }
  return frames;
}

async function decodeFrames(ffmpeg, file, seconds, jpeg, signal, { count = 1, fps = 30 } = {}) {
  // Only self-contained video containers. A playlist/concat manifest could
  // otherwise ask the demuxer to open files outside the validated mount.
  const containers = "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,mpeg,mpegts,flv,asf,ogg,mxf,h264,hevc,gif";
  const input = ["-nostdin", "-v", "error", "-ss", seconds.toFixed(9),
    "-protocol_whitelist", "file", "-format_whitelist", containers];
  const args = ["-i", file, "-map", "0:v:0",
    ...(count > 1 ? ["-vf", `fps=${fps}`, "-frames:v", String(count)] : ["-frames:v", "1"]),
    "-threads", "1", "-f", "image2pipe", "-vcodec", jpeg ? "mjpeg" : "png"];
  if (jpeg) args.push("-q:v", "2");
  // FFmpeg's native VP9 decoder drops alpha. Other WebM codecs need auto-detection.
  if (!jpeg && /\.webm$/i.test(file)) {
    try {
      return await runDecoder(ffmpeg, [...input, "-c:v", "libvpx-vp9", ...args], signal, count, jpeg);
    } catch (error) {
      if (signal.aborted) throw error;
    }
  }
  return runDecoder(ffmpeg, [...input, ...args], signal, count, jpeg);
}

// Some restricted Windows hosts disallow child-process pipes. A single-use
// loopback socket keeps the decoded image entirely in memory on those hosts.
async function runDecoder(ffmpeg, args, signal, count, jpeg) {
  const maxBytes = (count > 1 ? 96 : 64) * 1024 * 1024;
  const opts = { windowsHide: true, signal };
  let proc, listener, stream;
  try {
    try {
      proc = spawn(ffmpeg, [...args, "pipe:1"], { ...opts, stdio: ["ignore", "pipe", "ignore"] });
      stream = proc.stdout;
    } catch (error) {
      if (error.code !== "EPERM") throw error;
      listener = net.createServer();
      listener.listen(0, "127.0.0.1");
      await once(listener, "listening", { signal });
      proc = spawn(ffmpeg, [...args, "tcp://127.0.0.1:" + listener.address().port], { ...opts, stdio: "ignore" });
    }
    const closed = once(proc, "close").then(([code]) => {
      if (code !== 0) throw new Error("Frame decode failed");
    });
    const read = async () => {
      if (listener) {
        [stream] = await once(listener, "connection", { signal });
        listener.close();
      }
      const chunks = [];
      let bytes = 0;
      for await (const chunk of stream) {
        if ((bytes += chunk.length) > maxBytes) throw new Error("Frame too large");
        chunks.push(chunk);
      }
      if (!bytes) throw new Error("No frame at this time");
      return Buffer.concat(chunks, bytes);
    };
    const raw = (await Promise.all([read(), closed]))[0];
    if (count === 1) return [raw];
    const parts = jpeg ? splitJpegFrames(raw) : splitPngFrames(raw);
    if (!parts.length) throw new Error("No frame at this time");
    return parts;
  } finally {
    stream?.destroy();
    listener?.close();
    if (proc?.exitCode === null) proc.kill();
  }
}

function frameReader(cfg, sceneDir, shutdown, accessedFiles) {
  const cache = new Map(), pending = new Map();
  let size = 0;
  const maxEntries = 256;
  const maxBytes = 256 * 1024 * 1024;

  function putCache(k, bytes) {
    const prev = cache.get(k);
    if (prev) {
      size -= prev.length;
      cache.delete(k);
    }
    cache.set(k, bytes);
    size += bytes.length;
    while (cache.size > maxEntries || size > maxBytes) {
      const oldest = cache.keys().next().value;
      size -= cache.get(oldest).length;
      cache.delete(oldest);
    }
  }

  function getCache(k) {
    const data = cache.get(k);
    if (data) {
      cache.delete(k);
      cache.set(k, data);
    }
    return data;
  }

  return async (params, res) => {
    const src = params.get("src") || "";
    const file = src.startsWith("/project/") ? safeJoin(cfg.projectDir, src.slice(9))
      : safeJoin(cfg.projectDir, src) || safeJoin(sceneDir, src);
    if (!file) return 404;
    accessedFiles.add(file);
    const fps = Number(params.get("fps") ?? cfg.fps ?? 30);
    const frame = Number(params.get("f") ?? 0);
    const hasT = params.has("t");
    const time = hasT ? Number(params.get("t")) : frame / fps;
    const defaultFmt = /\.(mov|webm|gif)$/i.test(file) ? "png" : "jpg";
    const fmt = (params.get("fmt") || defaultFmt).toLowerCase();
    if (!Number.isFinite(time) || time < 0 || !Number.isFinite(fps) || fps <= 0 ||
        !Number.isSafeInteger(frame) || frame < 0 || !["png", "jpg", "jpeg"].includes(fmt) ||
        ["t", "fps", "f"].some(k => params.has(k) && !params.get(k).trim())) return 400;
    const jpeg = fmt !== "png";
    const stat = fs.statSync(file);
    // Stills, preview and video must sample the same FFmpeg fps grid, even on a cold cache.
    const canBucket = fps >= 1 && fps <= 120;
    const nearestF = canBucket ? Math.max(0, Math.round(time * fps)) : -1;
    const quantizedSec = canBucket ? nearestF / fps : time;
    const frameKey = f => JSON.stringify([file, stat.mtimeMs, stat.size, canBucket ? fps : 0, f, jpeg]);
    const exactKey = frameKey(canBucket ? nearestF : time);

    let data = getCache(exactKey);
    if (!data && canBucket) {
      // Quantize arbitrary timestamps (including 0.65x/1.15x/speed-ramp playback) onto
      // the frame bucket so parallel workers coalesce into one sequential FFmpeg decode.
      const burstCount = jpeg ? 24 : 12;
      const blockStart = Math.floor(nearestF / burstCount) * burstCount;
      const offset = nearestF - blockStart;
      function bucket(first) {
        const blockKey = "burst:" + frameKey(first);
        if (pending.has(blockKey)) return pending.get(blockKey);
        const signal = AbortSignal.any([shutdown, AbortSignal.timeout(25000)]);
        const job = decodeFrames(cfg.ffmpegPath, file, first / fps, jpeg, signal, { count: burstCount, fps })
          .then(frames => {
            for (let k = 0; k < frames.length; k++) {
              putCache(frameKey(first + k), frames[k]);
            }
            return frames;
          })
          .finally(() => pending.delete(blockKey));
        pending.set(blockKey, job);
        return job;
      }
      try {
        const frames = await bucket(blockStart).catch(error => {
          // Rounding the last half-frame can also land exactly on an empty next bucket.
          if (offset || !blockStart || error.message !== "No frame at this time") throw error;
          return bucket(blockStart - burstCount).then(prev => [prev.at(-1)]);
        });
        // A short final bucket may end just before the rounded request.
        data = frames[Math.min(offset, frames.length - 1)];
        if (frames.length < burstCount) putCache(exactKey, data);
      } catch {}
    }

    if (!data) {
      const singleKey = "single:" + exactKey;
      if (!pending.has(singleKey)) {
        const signal = AbortSignal.any([shutdown, AbortSignal.timeout(20000)]);
        const job = decodeFrames(cfg.ffmpegPath, file, quantizedSec, jpeg, signal).then(([bytes]) => {
          putCache(exactKey, bytes);
          return bytes;
        }).finally(() => pending.delete(singleKey));
        pending.set(singleKey, job);
      }
      try { data = await pending.get(singleKey); } catch { return 422; }
    }
    res.writeHead(200, { "Content-Type": jpeg ? "image/jpeg" : "image/png", "Content-Length": data.length });
    res.end(data);
  };
}

export async function startSceneServer(cfg, studioHtml = null) {
  const sceneDir = path.dirname(path.resolve(cfg.htmlPath));
  const sceneFile = path.basename(cfg.htmlPath);
  const mounts = new Map([
    ["/fonts/", cfg.fontDir], ["/motion-refs/", cfg.motionRefsDir],
    ["/project/", cfg.projectDir], ["/studio-kit/", cfg.studioKitDir],
  ].filter(([, root]) => root && fs.existsSync(root)));
  const missingAssets = new Set();
  const accessedFiles = new Set();
  const shutdown = new AbortController();
  const videoFrame = frameReader(cfg, sceneDir, shutdown.signal, accessedFiles);
  async function route(req, res) {
    if (!/^(127\.0\.0\.1|localhost)(:\d+)?$/i.test(req.headers.host || "")) return 403;
    if (!["GET", "HEAD"].includes(req.method)) return 405;
    const raw = req.url.split("?")[0];
    let url;
    try { url = decodeURIComponent(raw); } catch { return 404; }
    if (url === "/__studio__/" && studioHtml !== null) {
      res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" }).end(studioHtml);
      return;
    }
    if (url === "/video-frame") return videoFrame(new URL(req.url, "http://localhost").searchParams, res);
    let file;
    if (url === "/__audio__") file = cfg.audioPath;
    else if (url === "/" || url === "/" + sceneFile) file = cfg.htmlPath;
    else {
      const mount = [...mounts.keys()].find(prefix => url.startsWith(prefix));
      file = mount ? safeJoin(mounts.get(mount), url.slice(mount.length) || "index.html")
                   : safeJoin(sceneDir, url.slice(1));
    }
    if (!file || isPrivate(file)) return 404;
    accessedFiles.add(fs.realpathSync(file));
    sendFile(req, res, file);
  }
  const server = http.createServer((req, res) => {
    res.setHeader("Cache-Control", "no-store");
    route(req, res).catch(() => 500).then(status => {
      if (!status || res.headersSent) return;
      if (req.url !== "/favicon.ico") missingAssets.add(req.url);
      res.writeHead(status).end();
    });
  });
  server.listen(cfg.port ?? 0, "127.0.0.1");
  await once(server, "listening");
  const port = server.address().port;
  const base = "http://127.0.0.1:" + port;
  return {
    port, url: base + "/__studio__/", sceneUrl: base + "/" + encodeURIComponent(sceneFile), missingAssets, accessedFiles,
    close() {
      shutdown.abort();
      server.close();
      server.closeAllConnections();
    },
  };
}
