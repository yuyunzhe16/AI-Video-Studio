import TOKENS from "/studio-kit/tokens.json" with { type: "json" };
export { TOKENS };

export const clamp = (x, lo = 0, hi = 1) => Math.min(hi, Math.max(lo, x));
export const lerp = (a, b, t) => a + (b - a) * t;
export const progress = (f, start, dur) =>
  dur <= 0 ? Number(f >= start) : clamp((f - start) / dur);
export const inv = (f, start, end) => progress(f, start, end - start);
export const stagger = (index, delayFrames, startFrame = 0) =>
  startFrame + index * delayFrames;

export function mapRange(value, inMin, inMax, outMin, outMax, clamped = true) {
  if (inMin === inMax) return outMin;
  const t = (value - inMin) / (inMax - inMin);
  return lerp(outMin, outMax, clamped ? clamp(t) : t);
}

// Invert x(u) before sampling y(u). Keep the bracket for flat tangents.
export function cubicBezier(p1x, p1y, p2x, p2y, t) {
  t = clamp(t);
  if (t === 0 || t === 1) return t;
  const sample = (a, b, u) => 3 * u * (1 - u) * ((1 - u) * a + u * b) + u ** 3;
  let lo = 0, hi = 1, u = t;
  for (let i = 0; i < 8; i++) {
    const error = sample(p1x, p2x, u) - t;
    if (error === 0) return sample(p1y, p2y, u);
    if (error < 0) lo = u;
    else hi = u;
    const v = 1 - u;
    const slope = 3 * (v * v * p1x + 2 * v * u * (p2x - p1x) + u * u * (1 - p2x));
    if (slope < 1e-7) break;
    const next = u - error / slope;
    if (Math.abs(next - u) < 1e-10) return sample(p1y, p2y, u);
    if (next <= lo || next >= hi) break;
    u = next;
  }
  while (hi - lo > 1e-10) {
    u = (lo + hi) / 2;
    if (sample(p1x, p2x, u) < t) lo = u;
    else hi = u;
  }
  return sample(p1y, p2y, (lo + hi) / 2);
}

export function smoothstep(t) {
  t = clamp(t);
  return t * t * (3 - 2 * t);
}

export const easeOutCubic = t => 1 - (1 - clamp(t)) ** 3;
export const easeInCubic = t => clamp(t) ** 3;
export const easeOutExpo = t => {
  const u = clamp(t);
  return u >= 1 ? 1 : u <= 0 ? 0 : 1 - 2 ** (-10 * u);
};

export function easeInOutQuart(t) {
  t = clamp(t);
  return t < 0.5 ? 8 * t ** 4 : 1 - 8 * (1 - t) ** 4;
}

export function easeInOutQuint(t) {
  const u = clamp(t);
  return u < 0.5 ? 16 * u ** 5 : 1 - (-2 * u + 2) ** 5 / 2;
}

export function easeOutBack(t, overshoot = 1.70158) {
  const u = clamp(t) - 1;
  return u === -1 ? 0 : 1 + u * u * ((overshoot + 1) * u + overshoot);
}

// Unit step, initial velocity in units/second. Sample any frame out of order.
export function spring(frame, fps, {
  stiffness = 180, damping = 18, mass = 1, velocity = 0,
} = {}) {
  if (![frame, fps, stiffness, damping, mass, velocity].every(Number.isFinite) ||
      fps <= 0 || stiffness <= 0 || damping < 0 || mass <= 0) {
    throw new RangeError("Expected finite inputs, positive fps/stiffness/mass and nonnegative damping");
  }
  if (frame <= 0) return 0;
  const t = frame / fps;
  const omega = Math.sqrt(stiffness / mass);
  const zeta = damping / (2 * Math.sqrt(stiffness * mass));
  if (Math.abs(zeta - 1) < 1e-7) {
    return 1 - Math.exp(-omega * t) * (1 + (omega - velocity) * t);
  }
  if (zeta < 1) {
    const decay = omega * zeta;
    const w = omega * Math.sqrt(1 - zeta * zeta);
    return 1 - Math.exp(-decay * t) *
      (Math.cos(w * t) + (decay - velocity) * Math.sin(w * t) / w);
  }
  const factor = zeta + Math.sqrt(zeta * zeta - 1);
  const slow = -omega / factor;
  const fast = -omega * factor;
  const weight = (-velocity - fast) / (slow - fast);
  return 1 - weight * Math.exp(slow * t) - (1 - weight) * Math.exp(fast * t);
}

// Convenience offset spring (returns 0 before startFrame).
export function sp(frame, startFrame = 0, opts = {}, fps = 30) {
  return frame < startFrame ? 0 : spring(frame - startFrame, fps, opts);
}

export async function loadVideoFrame(imgEl, src, { frame, t, fps = 30, fmt } = {}) {
  const position = t != null ? `t=${t}` : `f=${frame ?? 0}`;
  const format = fmt == null ? "" : `&fmt=${encodeURIComponent(fmt)}`;
  const url = `/video-frame?src=${encodeURIComponent(src)}&${position}&fps=${fps}${format}`;
  if (imgEl.dataset.zkVideoSrc === url && imgEl.complete && imgEl.naturalWidth > 0) return imgEl;
  delete imgEl.dataset.zkVideoSrc;
  imgEl.src = url;
  try {
    await imgEl.decode();
  } catch (cause) {
    throw new Error(`Failed to decode ${url}`, { cause });
  }
  imgEl.dataset.zkVideoSrc = url;
  return imgEl;
}

const jsonCache = new Map();

function freezeJson(value) {
  if (value && typeof value === "object") {
    for (const child of Object.values(value)) freezeJson(child);
    Object.freeze(value);
  }
  return value;
}

export function loadJson(url) {
  if (!jsonCache.has(url)) {
    const request = fetch(url).then(res => {
      if (!res.ok) throw new Error(`Failed to load ${url} (HTTP ${res.status})`);
      return res.json();
    }).then(freezeJson).catch(error => {
      jsonCache.delete(url);
      throw error;
    });
    jsonCache.set(url, request);
  }
  return jsonCache.get(url);
}

export function renderSpriteSheet(el, frame, {
  cols = 8, rows = 4, frames = cols * rows, step = 3, width = 360, height = 480,
} = {}) {
  const total = Math.max(1, frames);
  const idx = Math.floor(Math.max(0, frame) / Math.max(1, step)) % total;
  const col = idx % cols;
  const row = Math.floor(idx / cols);
  el.style.width = `${width}px`;
  el.style.height = `${height}px`;
  el.style.backgroundSize = `${width * cols}px ${height * rows}px`;
  el.style.backgroundPosition = `-${col * width}px -${row * height}px`;
  return idx;
}

// Mulberry32. Each call returns a new, independent stream of samples in [0, 1).
export function seededRandom(seed = 0) {
  let state = seed | 0;
  return () => {
    state = (state + 0x6d2b79f5) | 0;
    let x = Math.imul(state ^ (state >>> 15), state | 1);
    x ^= x + Math.imul(x ^ (x >>> 7), x | 61);
    return ((x ^ (x >>> 14)) >>> 0) / 4294967296;
  };
}

const grainBuffers = new WeakMap();

// Use a separate transparent canvas. Replacing its pixels makes re-renders idempotent.
export function renderFilmGrain(canvasEl, frame, { opacity = 0.025, scale = 2 } = {}) {
  const { width, height } = canvasEl;
  if (!width || !height) return canvasEl;
  if (!Number.isFinite(scale) || scale <= 0) throw new RangeError("Expected positive grain scale");
  const ctx = canvasEl.getContext("2d");
  let image = grainBuffers.get(canvasEl);
  if (!image || image.width !== width || image.height !== height) {
    image = ctx.createImageData(width, height);
    grainBuffers.set(canvasEl, image);
  }
  const { data } = image;
  const pixels = new DataView(data.buffer, data.byteOffset, data.byteLength);
  const random = seededRandom(frame);
  const strength = clamp(opacity) * 255;
  const block = Math.max(1, Math.round(scale));
  const stride = 4 * width;
  for (let y = 0; y < height; y += block) {
    const row = y * stride;
    for (let x = 0; x < width; x += block) {
      const value = (2 * random() - 1) * strength;
      // Pack black/white and rounded alpha as RGBA in DataView's big-endian order.
      const alpha = (Math.abs(value) + 0.5) | 0;
      const rgba = (value > 0) * 0xffffff00 | alpha;
      const end = row + 4 * Math.min(width, x + block);
      for (let i = row + 4 * x; i < end; i += 4) pixels.setUint32(i, rgba);
    }
    for (let j = y + 1; j < Math.min(height, y + block); j++) {
      data.copyWithin(j * stride, row, row + stride);
    }
  }
  ctx.putImageData(image, 0, 0);
  return canvasEl;
}
