/* SPDX-License-Identifier: GPL-3.0-only */
/* 照片文字辨識（Web Worker）。模型是 PaddleOCR PP-OCRv3，用 onnxruntime-web 在瀏覽器裡跑，照片不會上傳。
   傳入 {id, width, height, data(RGBA)}，傳回 [[文字, x, y, 寬, 高]]，座標都是 0～1。 */
import * as ort from "./ort.mjs";
const FILES = {ort: 3.9, det: 2.3, rec: 9.6};      // 約幾 MB，用來算下載進度
let ready = null, got = 0;
async function load(name) {
  const url = new URL(name + ".bin", import.meta.url).href; let cache = null, r = null;
  try { cache = await caches.open("nightcast-ocr-1"); r = await cache.match(url) } catch {}
  if (!r) { r = await fetch(url); if (!r.ok) throw new Error("下載失敗"); if (cache) await cache.put(url, r.clone()).catch(() => {}) }
  const parts = [], reader = r.body.getReader();
  for (;;) { const {done, value} = await reader.read(); if (done) break; parts.push(value); got += value.length; postMessage({load: Math.min(99, Math.round(got / 1e6 / (FILES.ort + FILES.det + FILES.rec) * 100))}) }
  return new Uint8Array(await new Response(new Blob(parts).stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer());
}
async function init() {
  got = 0;
  const [wasm, det, rec, chars] = await Promise.all([load("ort"), load("det"), load("rec"), fetch(new URL("chars.txt", import.meta.url)).then(r => { if (!r.ok) throw new Error("下載失敗"); return r.text() })]);
  ort.env.wasm.numThreads = 1; ort.env.wasm.wasmBinary = wasm.buffer; ort.env.logLevel = "error";
  const open = m => ort.InferenceSession.create(m, {executionProviders: ["wasm"], graphOptimizationLevel: "all"});
  return {det: await open(det), rec: await open(rec), chars: ["", ...chars.split("\n"), " "]};
}
/* 從原圖取一塊（可以是斜的）縮放成 w×h，填進 BGR 的張量。o 是左上角，ux/uy 是每個輸出像素往右、往下走多少 */
function sample(img, o, ux, uy, w, h, out, stride, mean, std) {
  const {width: W, height: H, data: d} = img, n = stride * h, taps = Math.max(1, Math.min(4, Math.round(Math.hypot(...uy)))), T = taps * taps;
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    let b = 0, g = 0, r = 0;
    for (let i = 0; i < taps; i++) for (let j = 0; j < taps; j++) {
      const px = x + (i + .5) / taps, py = y + (j + .5) / taps, sx = Math.min(W - 1.001, Math.max(0, o[0] + px * ux[0] + py * uy[0] - .5)), sy = Math.min(H - 1.001, Math.max(0, o[1] + px * ux[1] + py * uy[1] - .5));
      const x0 = sx | 0, y0 = sy | 0, fx = sx - x0, fy = sy - y0, p = (y0 * W + x0) * 4, q = p + W * 4, a = (1 - fx) * (1 - fy), c = fx * (1 - fy), e = (1 - fx) * fy, f = fx * fy;
      r += d[p] * a + d[p + 4] * c + d[q] * e + d[q + 4] * f; g += d[p + 1] * a + d[p + 5] * c + d[q + 1] * e + d[q + 5] * f; b += d[p + 2] * a + d[p + 6] * c + d[q + 2] * e + d[q + 6] * f }
    const k = y * stride + x; out[k] = (b / T / 255 - mean[0]) / std[0]; out[n + k] = (g / T / 255 - mean[1]) / std[1]; out[2 * n + k] = (r / T / 255 - mean[2]) / std[2] }
}
/* 一堆點的最小外接矩形：[中心x, 中心y, 寬方向, 寬, 高]，寬方向取接近水平的那一邊 */
function minRect(pts) {
  pts.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const half = ps => { const h = []; for (const p of ps) { while (h.length > 1) { const a = h.at(-2), b = h.at(-1); if ((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) <= 0) h.pop(); else break } h.push(p) } h.pop(); return h };
  const hull = [...half(pts), ...half([...pts].reverse())]; let best = null;
  for (let i = 0; i < hull.length; i++) {
    const a = hull[i], b = hull[(i + 1) % hull.length], l = Math.hypot(b[0] - a[0], b[1] - a[1]); if (!l) continue;
    let u = [(b[0] - a[0]) / l, (b[1] - a[1]) / l]; if (Math.abs(u[0]) < Math.abs(u[1])) u = [u[1], -u[0]]; if (u[0] < 0) u = [-u[0], -u[1]];
    let x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9;
    for (const p of hull) { const s = p[0] * u[0] + p[1] * u[1], t = p[1] * u[0] - p[0] * u[1]; x0 = Math.min(x0, s); x1 = Math.max(x1, s); y0 = Math.min(y0, t); y1 = Math.max(y1, t) }
    const area = (x1 - x0) * (y1 - y0); if (!best || area < best.area) { const s = (x0 + x1) / 2, t = (y0 + y1) / 2; best = {area, x: s * u[0] - t * u[1], y: s * u[1] + t * u[0], u, w: x1 - x0, h: y1 - y0} } }
  return best;
}
/* 找出文字在哪裡（DB 後處理：二值化、膨脹、連通區塊、外擴） */
async function detect(M, img) {
  const s = Math.max(1, 736 / Math.min(img.width, img.height)), w = Math.max(32, Math.round(img.width * s / 32) * 32), h = Math.max(32, Math.round(img.height * s / 32) * 32), kx = img.width / w, ky = img.height / h;
  const x = new Float32Array(3 * w * h); sample(img, [0, 0], [kx, 0], [0, ky], w, h, x, w, [.485, .456, .406], [.229, .224, .225]);
  const p = Object.values(await M.det.run({x: new ort.Tensor("float32", x, [1, 3, h, w])}))[0].data, on = new Uint8Array(w * h), boxes = [], stack = [];
  for (let i = 0; i < p.length; i++) if (p[i] > .3) { on[i] = 1; if ((i + 1) % w) on[i + 1] = 1; if (i + w < p.length) { on[i + w] = 1; if ((i + 1) % w) on[i + w + 1] = 1 } }
  for (let i = 0; i < on.length; i++) {
    if (on[i] !== 1) continue;
    const rows = new Map; let sum = 0, n = 0; stack.push(i); on[i] = 2;
    while (stack.length) { const c = stack.pop(), cx = c % w, cy = (c - cx) / w, r = rows.get(cy); sum += p[c]; n++; if (!r) rows.set(cy, [cx, cx]); else { if (cx < r[0]) r[0] = cx; if (cx > r[1]) r[1] = cx }
      for (let dy = -1; dy < 2; dy++) for (let dx = -1; dx < 2; dx++) { const nx = cx + dx, ny = cy + dy, k = ny * w + nx; if (nx >= 0 && ny >= 0 && nx < w && ny < h && on[k] === 1) { on[k] = 2; stack.push(k) } } }
    if (n < 12 || sum / n < .4) continue;
    const pts = []; for (const [y, [a, b]] of rows) pts.push([a, y], [b, y]); const b = minRect(pts); if (!b || Math.min(b.w, b.h) < 2) continue;
    const grow = b.w * b.h * 1.6 / (2 * (b.w + b.h)); boxes.push({x: (b.x + .5) * kx, y: (b.y + .5) * ky, u: b.u, w: (b.w + 2 * grow) * kx, h: (b.h + 2 * grow) * ky}) }
  return boxes;
}
async function read(M, img, b) {
  const H = 48, w = Math.min(1600, Math.max(8, Math.ceil(H * b.w / b.h))), W = Math.max(320, w), x = new Float32Array(3 * H * W), [c, s] = b.u, kx = b.w / w, ky = b.h / H;
  sample(img, [b.x - c * b.w / 2 + s * b.h / 2, b.y - s * b.w / 2 - c * b.h / 2], [c * kx, s * kx], [-s * ky, c * ky], w, H, x, W, [.5, .5, .5], [.5, .5, .5]);
  const o = Object.values(await M.rec.run({x: new ort.Tensor("float32", x, [1, 3, H, W])}))[0], [, T, C] = o.dims, d = o.data; let text = "", last = 0, sum = 0, n = 0;
  for (let t = 0; t < T; t++) { let k = 0, m = -1; for (let i = t * C, j = 0; j < C; j++, i++) if (d[i] > m) { m = d[i]; k = j } if (k && k !== last) { text += M.chars[k]; sum += m; n++ } last = k }
  return n && sum / n >= .5 ? text : "";
}
onmessage = async ({data: q}) => {
  try {
    const M = await (ready ??= init().catch(e => { ready = null; throw e })); if (q.warm) return;      // 只先下載模型
    const img = {width: q.width, height: q.height, data: new Uint8ClampedArray(q.data)}, out = [];
    postMessage({load: 100});
    for (const b of await detect(M, img)) { if (b.w < b.h * .8) continue; const t = await read(M, img, b); if (!t) continue;
      const [c, s] = b.u.map(Math.abs), w = b.w * c + b.h * s, h = b.w * s + b.h * c; out.push([t, (b.x - w / 2) / q.width, (b.y - h / 2) / q.height, w / q.width, h / q.height]) }
    postMessage({id: q.id, lines: out});
  } catch (e) { postMessage({id: q.id, error: String(e?.message || e)}) }
};
