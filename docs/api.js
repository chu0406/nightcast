const OCR_VER = "2dee86af", P2P_VER = "ef833b14";
/* SPDX-License-Identifier: GPL-3.0-only */
/* 把照片辨識出的文字行對應成遺物，是 ocr.py 的 JavaScript 版。 */
const PHOTO = (() => {
const norm = s => { s = s.replace(/※.*/, "").normalize("NFKC").replace(/※.*/, "").replace(/[\s,，。.、:：;；「」『』"'“”‘’〈〉()\[\]【】《》|·・_\-—~]/g, "").toUpperCase(); s = [...s].map(c => ENGINE.fold[c] || c).join("");
  for (const [a, b] of ENGINE.alias) s = s.replace(new RegExp(a, "g"), b); return s.replace(/[十†]([1-4])$/, "+$1") };
const tail = s => s.match(/\+?([1-4])$/)?.[1] || "";
/* 和 Python difflib 的 ratio 一樣：遞迴找最長的共同片段 */
function ratio(a, b) {
  const at = new Map; [...b].forEach((c, i) => at.has(c) ? at.get(c).push(i) : at.set(c, [i])); let m = 0; const todo = [[0, a.length, 0, b.length]];
  while (todo.length) { const [al, ah, bl, bh] = todo.pop(); let bi = al, bj = bl, k = 0, prev = new Map;
    for (let i = al; i < ah; i++) { const now = new Map; for (const j of at.get(a[i]) || []) { if (j < bl) continue; if (j >= bh) break; const n = (prev.get(j - 1) || 0) + 1; now.set(j, n); if (n > k) { bi = i - n + 1; bj = j - n + 1; k = n } } prev = now }
    if (k) { m += k; if (al < bi && bl < bj) todo.push([al, bi, bl, bj]); if (bi + k < ah && bj + k < bh) todo.push([bi + k, ah, bj + k, bh]) } }
  return a.length + b.length ? 2 * m / (a.length + b.length) : 1;
}
function quick(a, b) { const n = {}; for (const c of b) n[c] = (n[c] || 0) + 1; let m = 0; for (const c of a) if (n[c] > 0) { n[c]--; m++ } return 2 * m / (a.length + b.length) }
function matcher(names) {
  const items = names.map(n => [n, norm(n), n.includes("改為「") ? norm(n.replace(/.*改為「(.+?)」.*/, "$1")) : ""]), memo = new Map;
  return text => { const t = norm(text); if (t.length < 2) return [null, 0, 0]; if (memo.has(t)) return memo.get(t); const found = [];
    for (const [name, n, key] of items) { if (Math.min(t.length, n.length) / Math.max(t.length, n.length) < .55 || quick(t, n) < .35) continue; let r = ratio(t, n);
      if (key) r = .6 * r + .4 * ratio(t.slice(-key.length - 1), key); if (tail(t) !== tail(n)) r -= .08; found.push([r, name]) }
    found.sort((a, b) => b[0] - a[0]); const out = found.length ? [found[0][1], found[0][0], found[0][0] - (found[1]?.[0] || 0)] : [null, 0, 0]; memo.set(t, out); return out };
}
const COLOR = {"火燃": "紅", "水滴": "藍", "光耀": "黃", "幽靜": "綠"}, SIZE = {"遼闊": 3, "端正": 2, "細膩": 1}, END = /關閉|登記|移除喜|賣出|关闭|登记|卖出/;
const has = (t, word) => [...norm(word)].some(c => t.includes(c)), sure = p => !!p[0] && p[1] >= .45, shaky = p => !sure(p) || p[1] < .88 || p[2] < .05;
const NONE = {color: "", affixes: ["", "", ""], doubt: [true, true, true], error: "找不到遺物名稱，請重拍"};
const order = lines => [...lines].sort((a, b) => a[2] + a[4] / 2 - b[2] - b[4] / 2);
function title(lines, deep) { let color = "", size = 0, top = null, x0 = 0;
  for (const [text, x, y, w, h] of lines) { const t = norm(text); if (!(t.includes("情景") || t.includes(deep ? "暗淡" : "辽阔"))) continue;
    for (const k in COLOR) if (has(t, k)) { color = COLOR[k]; top = y + h / 2; x0 = x } for (const k in SIZE) if (has(t, k)) size = SIZE[k] }
  return {color, size, top, x0} }
/* 收藏家的大型遺物：固定 3 條，每條 1～2 行 */
function parse(lines, best) {
  lines = order(lines); const {color, top, x0} = title(lines, false); if (top === null) return NONE; let body = [];
  for (const [text, x, y, w, h] of lines) { if (y + h / 2 <= top + 1e-6 || x + w < x0) continue; if (END.test(text)) break; if (norm(text).length >= 2) body.push(text) }
  body = body.slice(0, 7); const n = body.length, score = (i, j) => best(body.slice(i, j).map(b => b.replace(/※.*/, "")).join("")); let top3 = [-1, null];
  for (let a = 1; a <= Math.min(3, n); a++) for (let b = a + 1; b <= Math.min(a + 2, n); b++) for (let c = b + 1; c <= Math.min(b + 2, n); c++) { const p = [score(0, a), score(a, b), score(b, c)], s = p[0][1] + p[1][1] + p[2][1] - .15 * (n - c); if (s > top3[0]) top3 = [s, p] }
  const parts = top3[1] || [0, 1, 2].map(i => i < n ? score(i, i + 1) : [null, 0, 0]);
  return {color, affixes: parts.map(p => sure(p) ? p[0] : ""), doubt: parts.map(shaky), crop: [x0, top, Math.max(top, ...lines.filter(l => body.includes(l[0])).map(l => l[2] + l[4]))]};
}
/* 小壺與深夜：1～3 條，負面效果略過 */
function parseDeep(lines, best, curse) {
  lines = order(lines); const {color, size, top, x0} = title(lines, true); if (top === null) return NONE; let body = [], low = top;
  for (const [text, x, y, w, h] of lines) { if (y + h / 2 <= top + 1e-6 || x + w < x0) continue; if (END.test(text)) break;
    for (const part of text.split(/[|｜│丨]/)) { if (norm(part).length < 3) continue; const c = curse(part); if (c[1] >= .6 && c[1] > best(part)[1]) continue; body.push(part); low = Math.max(low, y + h) } }
  const want = size || 3, n = Math.min(body.length, 7); body = body.slice(0, n); const score = (i, j) => best(body.slice(i, j).join(""));
  const split = (i, left) => { if (!left) return [-.15 * (n - i), []]; let out = [-9, []]; for (const j of [i + 1, i + 2]) if (j <= n) { const r = split(j, left - 1), s = score(i, j); if (s[1] + r[0] > out[0]) out = [s[1] + r[0], [s, ...r[1]]] } return out };
  let top1 = null; for (const k of size ? [size] : [1, 2, 3]) if (k <= n) { const r = split(0, k), v = r[0] / Math.max(r[1].length, 1); if (!top1 || v > top1[0]) top1 = [v, r[1]] }
  const parts = top1 ? top1[1] : [], aff = parts.map(p => sure(p) ? p[0] : ""), doubt = parts.map(shaky); while (aff.length < want) { aff.push(""); doubt.push(true) } while (aff.length < 3) aff.push(""); while (doubt.length < 3) doubt.push(false);
  return {color, affixes: aff, doubt, crop: [x0, top, low]};
}
let N, D, C;
function fromLines(lines, source) {
  // 模型常見的誤讀：「※僅限能使用的武器類別」的 ※ 讀成別的字；最後的「＋3」讀成「＋8」（詞條最高只到 ＋4）
  lines = lines.map(([t, ...at]) => [t.replace(/.{0,3}限能使用的武.*/, "").replace(/([+＋十])\s*[8８]\s*$/, "$13"), ...at]).filter(l => l[0]);
  N ??= matcher(ENGINE.normal); D ??= matcher(ENGINE.deep); C ??= matcher(ENGINE.curses);
  const deep = source.includes("深夜"), seen = lines.some(([t]) => t.includes("暗") && t.includes("景") || t.includes("暗淡") || t.includes("暗澹")), r = {...(deep ? parseDeep(lines, D, C) : source.startsWith("小壺普通") ? parseDeep(lines, N, () => [null, 0, 0]) : parse(lines, N))};
  if (r.color && seen !== deep) r.error = `這張看起來是${seen ? "深夜" : "普通"}遺物，和上面選的不同`; return r;
}
/* 第一次用才開 Worker、下載模型 */
let worker = null, id = 0, tell = () => {}; const wait = new Map;
function start() {
  worker = new Worker("ocr/worker.js?v=" + OCR_VER, {type: "module"});
  worker.onmessage = ({data: m}) => { if (m.load !== undefined) return tell(m.load); const w = wait.get(m.id); wait.delete(m.id); if (w) m.error ? w[1](new Error(/fetch|load|network|下載/i.test(m.error) ? "下載辨識檔失敗，請檢查網路後再選一次照片" : /DecompressionStream|WebAssembly/.test(m.error) ? "這個瀏覽器版本太舊，請更新後再試，或改用手動輸入" : "照片辨識失敗：" + m.error)) : w[0](m.lines) };
  worker.onerror = () => { for (const w of wait.values()) w[1](new Error("照片辨識載入失敗。請檢查網路，或更新瀏覽器後再試")); wait.clear(); worker?.terminate(); worker = null };
}
async function lines(b64, side = 1600) {
  const pic = new Image; pic.src = "data:image/jpeg;base64," + b64; await pic.decode(); const k = Math.min(1, side / Math.max(pic.width, pic.height)), c = document.createElement("canvas"); c.width = Math.round(pic.width * k); c.height = Math.round(pic.height * k);
  const g = c.getContext("2d", {willReadFrequently: true}); g.imageSmoothingQuality = "high"; g.drawImage(pic, 0, 0, c.width, c.height); const d = g.getImageData(0, 0, c.width, c.height).data; if (!worker) start();
  return new Promise((ok, no) => { wait.set(++id, [ok, no]); worker.postMessage({id, width: c.width, height: c.height, data: d.buffer}, [d.buffer]) });
}
return {fromLines, lines, warm: () => { if (!worker) { start(); worker.postMessage({warm: true}) } }, read: async q => fromLines(await lines(q.image), q.source), onload: f => { tell = f }};
})();
/* SPDX-License-Identifier: GPL-3.0-only */
/* 網頁版的後端：和 app.py 的 api() 提供一樣的功能，但全部在瀏覽器裡算。畫面由 build.py 直接取自 ui.html。
   計算用的是 core/ 的 C 程式（編成 WebAssembly），排路線是 murk.py 與 cli.py 的 JavaScript 版。 */
const WEB = (() => {
const COLORS = ["紅", "藍", "黃", "綠"], SOURCES = ["小壺普通", "小壺深夜", "收藏家新", "收藏家舊", "收藏家深夜", "小壺普通舊", "小壺深夜舊", "收藏家深夜舊"], SPACE = 2 ** 32, STEP = 4096;
const num = n => Math.round(n).toLocaleString("zh-TW"), hex = x => "0x" + (x >>> 0).toString(16).toUpperCase().padStart(8, "0");
let slowGPU = false, gpuCut = false, gpuNote = "還沒試過，按「開始找種子」時會測";

/* ---------- 引擎：同一份 WebAssembly，主畫面用來核對，Worker 用來掃描 ---------- */
const LOAD = `async function load(bytes){let out="";const dec=new TextDecoder("utf-8");let X;
const w={fd_write(fd,p,n,r){const v=new DataView(X.memory.buffer);let t=0;for(let i=0;i<n;i++){const a=v.getUint32(p+8*i,true),l=v.getUint32(p+8*i+4,true);out+=dec.decode(new Uint8Array(X.memory.buffer,a,l),{stream:true});t+=l}v.setUint32(r,t,true);return 0},proc_exit(c){throw new Error("exit")}};
const env=new Proxy(w,{get:(o,k)=>o[k]||(()=>0)}),m=await WebAssembly.compile(bytes),imp={};
for(const i of WebAssembly.Module.imports(m)){(imp[i.module]??={})[i.name]=env[i.name]}
X=(await WebAssembly.instantiate(m,imp)).exports;X._initialize?.();
return{X,take(){const t=out;out="";return t},put(t){const b=new TextEncoder().encode(t+"\\0");new Uint8Array(X.memory.buffer).set(b,X.text())}}}`;
const load = new Function(LOAD + ";return load")(), bytes = Uint8Array.from(atob(ENGINE.wasm), c => c.charCodeAt(0));
const main = load(bytes);
const WORKER = LOAD + `;let E;onmessage=async({data:d})=>{try{if(d.bytes){E=await load(d.bytes);E.put(d.text);E.X.prep(d.kind);postMessage({ready:1});return}
E.X.scan(d.a,d.n,d.lo,d.hi);const hits=[...E.take().matchAll(/FOUND (\\S+) (\\d+)/g)].map(m=>[Number(m[1]),+m[2]]);postMessage({a:d.a,n:d.n,hits})}catch(e){postMessage({err:String(e)})}}`;
/* 種類寫錯等問題，C 程式會印原因 */
async function prep(kind, text) {
  let E = await main; E.take(); E.put(text); let bits = 0;
  try { bits = E.X.prep(kind) } catch {}
  if (!bits) throw new Error(E.take().trim() || "這組遺物有問題，請核對詞條");
  const v = new Uint32Array(E.X.memory.buffer, E.X.cons(), 2 + 64 * 8);
  return {bits, nc: v[0], tot: v[1], cons: v.slice(2, 2 + v[0] * 8)};
}
async function verify(seed, pos) { const E = await main; E.take(); const n = E.X.verify(seed, pos); return n ? {n, shape: E.take().trim().split(" ").filter(Boolean)} : null }

/* ---------- 顯示卡：每個種子算出亂數，用 C 程式排好的條件從最嚴格的開始篩 ---------- */
const KEEP = 4096;      // 顯示卡一批最多記幾個候選，超過就切小重算
const WGSL = `
struct Job { seed: u32, lo: u32, hi: u32, nc: u32, lag: u32, blocks: u32, p0: u32, p1: u32 }
struct Con { off: u32, k: u32, lo: array<u32, 3>, w: array<u32, 3> }
@group(0) @binding(0) var<uniform> job: Job;
@group(0) @binding(1) var<storage, read> con: array<Con>;
@group(0) @binding(2) var<storage, read_write> count: atomic<u32>;
@group(0) @binding(3) var<storage, read_write> found: array<vec2u, ${KEEP}>;
var<private> st: array<vec4u, 156>;
fn at(i: u32) -> u32 { return st[(i >> 2u) % 156u][i & 3u]; }
fn inside(i: u32, x: u32) -> bool {
  return (x - con[i].lo[0] < con[i].w[0]) || (x - con[i].lo[1] < con[i].w[1]) || (x - con[i].lo[2] < con[i].w[2]);
}
@compute @workgroup_size(64) fn main(@builtin(global_invocation_id) id: vec3u) {
  let seed = job.seed + id.x;
  var v = vec4u(0u); var z = seed;
  for (var i = 0u; i < 624u; i++) {
    if (i > 0u) { z = 1812433253u * (z ^ (z >> 30u)) + i; }
    v[i & 3u] = z;
    if ((i & 3u) == 3u) { st[i >> 2u] = v; }
  }
  if (((countOneBits(st[0].x & 1u) + countOneBits(st[0].w & 0x13c9e684u)) & 1u) == 0u) { st[0].x ^= 1u; }
  let mask = vec4u(0xdfffffefu, 0xddfecb7fu, 0xbffaffffu, 0xbffffff6u);
  let off = con[0].off; let first = job.lo + off; let last = job.hi + off;
  let l0 = vec4u(con[0].lo[0]); let l1 = vec4u(con[0].lo[1]); let l2 = vec4u(con[0].lo[2]);
  let w0 = vec4u(con[0].w[0]); let w1 = vec4u(con[0].w[1]); let w2 = vec4u(con[0].w[2]);
  var c = st[154]; var d = st[155]; var k = 0u; var m = 122u;
  for (var b = 0u; b < job.blocks; b++) {
    let a = st[k];
    let r = a ^ (a << vec4u(8u)) ^ (vec4u(0u, a.xyz) >> vec4u(24u)) ^ ((st[m] >> vec4u(11u)) & mask)
          ^ (c >> vec4u(8u)) ^ (vec4u(c.yzw, 0u) << vec4u(24u)) ^ (d << vec4u(18u));
    st[k] = r; c = d; d = r;
    k = select(k + 1u, 0u, k == 155u); m = select(m + 1u, 0u, m == 155u);
    if (b < job.lag) { continue; }
    let q = b - job.lag; if (q * 4u + 3u < first) { continue; }
    let x = st[q % 156u];
    let ok = ((x - l0) < w0) | ((x - l1) < w1) | ((x - l2) < w2);
    if (!any(ok)) { continue; }
    for (var l = 0u; l < 4u; l++) {
      let i = q * 4u + l;
      if (!ok[l] || i < first || i > last) { continue; }
      let o = i - off; var good = true;
      for (var n = 1u; n < job.nc; n++) { if (!inside(n, at(o + con[n].off))) { good = false; break; } }
      if (good) { let h = atomicAdd(&count, 1u); if (h < ${KEEP}u) { found[h] = vec2u(seed, o); } }
    }
  }
}`;
/* 快的寫法，結果和上面完全相同。慢的主因是等記憶體：每個種子要 2.5 KB，同時算太多個，顯示卡的快取就放不下。所以
   ① 只開 size 個執行緒，每個輪流算很多個種子  ② 一次讀寫 4 組  ③ 最嚴格的幾個條件直接寫進程式，用位元記錄最近 32 個亂數符不符合，都符合才完整檢查 */
function fastWGSL(P) {
  const C = Array.from({length: P.nc}, (_, i) => { const c = P.cons.subarray(8 * i, 8 * i + 8); return {off: c[0], lo: c.subarray(2, 2 + c[1]), w: c.subarray(5, 5 + c[1]), p: (c[5] + c[6] + c[7]) / SPACE} });
  const M = Math.max(...C.map(c => c.off)), pick = []; let p = 1; for (const c of C) if (M - c.off <= 28 && pick.length < 4 && p > 1e-5) { pick.push(c); p *= c.p }
  const J = [0, 1, 2, 3], all = f => J.map(f).join("\n      "), each = (f, s = " ") => pick.map(f).join(s);
  return `
struct Job { seed: u32, lo: u32, hi: u32, nc: u32, lag: u32, blocks: u32, size: u32, count: u32 }
struct Con { off: u32, k: u32, lo: array<u32, 3>, w: array<u32, 3> }
@group(0) @binding(0) var<uniform> job: Job;
@group(0) @binding(1) var<storage, read> con: array<Con>;
@group(0) @binding(2) var<storage, read_write> count: atomic<u32>;
@group(0) @binding(3) var<storage, read_write> found: array<vec2u, ${KEEP}>;
var<private> st: array<vec4u, 156>;
fn inside(i: u32, x: u32) -> bool {
  return (x - con[i].lo[0] < con[i].w[0]) || (x - con[i].lo[1] < con[i].w[1]) || (x - con[i].lo[2] < con[i].w[2]);
}
fn rec(a: vec4u, b: vec4u, c: vec4u, d: vec4u) -> vec4u {
  return a ^ (a << vec4u(8u)) ^ (vec4u(0u, a.xyz) >> vec4u(24u)) ^ ((b >> vec4u(11u)) & vec4u(0xdfffffefu, 0xddfecb7fu, 0xbffaffffu, 0xbffffff6u))
       ^ (c >> vec4u(8u)) ^ (vec4u(c.yzw, 0u) << vec4u(24u)) ^ (d << vec4u(18u));
}
fn next(z: u32, i: u32) -> u32 { return 1812433253u * (z ^ (z >> 30u)) + i; }
${each((c, i) => `fn ok${i}(x: vec4u) -> u32 { return dot(select(vec4u(0u), vec4u(8u, 4u, 2u, 1u), ${[...c.lo].map((lo, j) => `((x - vec4u(${lo}u)) < vec4u(${c.w[j]}u))`).join(" | ")}), vec4u(1u)); }`, "\n")}
@compute @workgroup_size(64) fn main(@builtin(global_invocation_id) id: vec3u) {
  let blocks = ((job.hi + ${M}u) >> 2u) + 1u;
  for (var n = id.x; n < job.count; n += job.size) {
    let seed = job.seed + n;
    var z = seed; var c = vec4u(0u); var d = vec4u(0u); var k = 0u; ${each((_, i) => `var h${i} = 0u;`)}
    for (var i = 0u; i < 156u; i++) {
      var v: vec4u; let j = i * 4u;
      if (i > 0u) { z = next(z, j); }
      v.x = z; z = next(z, j + 1u); v.y = z; z = next(z, j + 2u); v.z = z; z = next(z, j + 3u); v.w = z;
      if (i == 0u && ((countOneBits(v.x & 1u) + countOneBits(v.w & 0x13c9e684u)) & 1u) == 0u) { v.x ^= 1u; }
      st[i] = v; c = d; d = v;
    }
    for (var b = 0u; b < blocks; b += 4u) {
      ${all(j => `let a${j} = st[k + ${j}u]; let m${j} = st[select(k + ${122 + j}u, k - ${34 - j}u, k >= ${34 - j}u)];`)}
      ${all(j => `let r${j} = rec(a${j}, m${j}, ${["c", "d", "r0", "r1"][j]}, ${["d", "r0", "r1", "r2"][j]});`)}
      ${all(j => `st[k + ${j}u] = r${j};`)}
      c = r2; d = r3; var hit = 0u;
      ${all(j => `${each((_, i) => `h${i} = (h${i} << 4u) | ok${i}(r${j});`)} hit = (hit << 4u) | (${each((c, i) => `(h${i} >> ${M - c.off}u)`, " & ")} & 15u);`)}
      while (hit != 0u) {
        let end = b * 4u + 15u - firstTrailingBit(hit); hit &= hit - 1u;
        if (end < job.lo + ${M}u || end > job.hi + ${M}u) { continue; }
        let o = end - ${M}u; var good = true;
        for (var i = 0u; i < job.nc; i++) { let w = o + con[i].off; if (!inside(i, st[(w >> 2u) % 156u][w & 3u])) { good = false; break; } }
        if (good) { let h = atomicAdd(&count, 1u); if (h < ${KEEP}u) { found[h] = vec2u(seed, o); } }
      }
      k = select(k + 4u, 0u, k == 152u);
    }
  }
}`;
}
/* 同時開幾個執行緒最快，每種顯示卡不一樣，所以邊找邊試（試的時候也是在找，不會浪費）：往上加、往下減，再和原本的寫法（0）比，用最快的；之後每分鐘重試一次 */
const SIZES = [256, 384, 512, 640, 768, 1024, 1280, 1536, 2048, 3072, 4096, 8192, 16384, 32768, 65536];
function* tuner() {
  for (let at = SIZES.indexOf(1536); ;) {
    let top = yield SIZES[at], best = at;
    for (const d of [1, -1]) for (let i = at + d; SIZES[i] && (d > 0 || best <= at); i += d) { const r = yield SIZES[i]; if (r > top) { top = r; best = i } else if (r < top * .9) break }
    const use = (yield 0) > top ? 0 : SIZES[best], end = performance.now() + 60000; while (performance.now() < end) yield use;
    at = best;
  }
}
async function gpu(P) {
  const ad = await navigator.gpu?.requestAdapter({powerPreference: "high-performance"}); if (!ad) return null;
  const D = await ad.requestDevice(), U = GPUBufferUsage, mk = (size, usage) => D.createBuffer({size, usage});
    const u = mk(32, U.UNIFORM | U.COPY_DST), cb = mk(P.cons.byteLength, U.STORAGE | U.COPY_DST), n = mk(4, U.STORAGE | U.COPY_DST | U.COPY_SRC), h = mk(8 * KEEP, U.STORAGE | U.COPY_SRC), rd = mk(4 + 8 * KEEP, U.MAP_READ | U.COPY_DST);
  D.queue.writeBuffer(cb, 0, P.cons);
  const make = async code => { const mod = D.createShaderModule({code}), info = await mod.getCompilationInfo(), bad = info.messages.find(m => m.type === "error"); if (bad) throw new Error(bad.message);
    const pipe = await D.createComputePipelineAsync({layout: "auto", compute: {module: mod, entryPoint: "main"}});
    return [pipe, D.createBindGroup({layout: pipe.getBindGroupLayout(0), entries: [u, cb, n, h].map((buffer, binding) => ({binding, resource: {buffer}}))})] };
  const plain = await make(WGSL), fast = fastOK ? await make(fastWGSL(P)).catch(e => { console.warn(e); return null }) : null;
  const lag = (P.tot >> 2) + 2, api = {dead: false, fast: !!fast, size: 0, close: () => D.destroy()}, gone = D.lost.then(() => { api.dead = true; throw new Error("顯示卡中斷") }); gone.catch(() => {});
  /* size：同時開幾個執行緒，0＝用原本的寫法 */
  api.run = async (seed, count, lo, hi) => {
    const size = fast ? Math.min(api.size, Math.ceil(count / 64) * 64) : 0, [pipe, bind] = size ? fast : plain;
    D.queue.writeBuffer(u, 0, new Uint32Array([seed, lo, hi, P.nc, lag, ((hi + P.tot) >> 2) + lag + 1, size, count])); D.queue.writeBuffer(n, 0, new Uint32Array([0]));
    const e = D.createCommandEncoder(), p = e.beginComputePass(); p.setPipeline(pipe); p.setBindGroup(0, bind); p.dispatchWorkgroups((size || count) / 64); p.end();
    e.copyBufferToBuffer(n, 0, rd, 0, 4); e.copyBufferToBuffer(h, 0, rd, 4, 8 * KEEP); D.queue.submit([e.finish()]);
    await Promise.race([rd.mapAsync(GPUMapMode.READ), gone]); const v = new Uint32Array(rd.getMappedRange().slice(0)); rd.unmap(); if (api.dead) throw new Error("顯示卡中斷");
    if (v[0] > KEEP) {      /* 記不下：丟掉的可能就是正確答案，所以切成兩半重算。先切種子，剩 64 個就切位置 */
      const half = Math.ceil(count / 128) * 64, mid = Math.floor((lo + hi) / 2); if (count <= 64 && lo >= hi) throw new Error("候選太多");
      return count > 64 ? [...await api.run(seed, half, lo, hi), ...await api.run(seed + half, count - half, lo, hi)] : [...await api.run(seed, count, lo, mid), ...await api.run(seed, count, mid + 1, hi)] }
    const o = []; for (let i = 0; i < v[0]; i++) o.push([v[1 + 2 * i], v[2 + 2 * i]]); return o };
  return api;
}
/* 用一組已知答案測顯示卡，算不對就改用處理器，免得漏掉種子 */
const DEMO_SEED = "0xC687D78E", DEMO = [[2, "【學者】減緩技藝進行率的下降幅度"], [0, "強化荊棘的魔法", "不包含自己，提升周圍我方人物的精力恢復速度", "集中力＋２"], [3, "出擊時，武器戰技改為「風暴足」 ※僅限能使用的武器類別"], [0, "對陷入凍傷的敵人，能強化攻擊"], [3, "出擊時，會持有「雷油脂」", "自然累積絕活量表＋３"]].map(([c, ...affixes]) => ({color: COLORS[c], affixes: [0, 1, 2].map(i => affixes[i] || "")}));
let gpuOK = null, fastOK = true;
async function gpuCheck() {
  if (gpuOK !== null) return gpuOK;
  try { const g = await gpu(await prep(0, relicText("小壺普通", DEMO))); if (!g) { gpuNote = navigator.gpu ? "瀏覽器找不到可用的顯示卡" : "這個瀏覽器不支援（WebGPU）"; return gpuOK = false } const right = async size => { g.size = size; return (await g.run(0xC687D700, 256, 0, 5000)).some(x => x[0] === 0xC687D78E && x[1] === 4861) };
    gpuOK = await right(0); fastOK = gpuOK && g.fast && await right(64).catch(() => false); g.close(); gpuNote = gpuOK ? "可以用" : "算出來的答案不對，已停用" } catch (e) { console.warn(e); gpuOK = false; gpuNote = "無法使用：" + (e.message || e) }
  return gpuOK;
}

/* ---------- 掃描順序（和 cli.chunks 相同）：74–85% 從 77.2% 往兩邊 → 70–74%、85–88% → 其他，都是離中心近的先 ---------- */
const pct = p => Math.floor(SPACE * p / 100 / STEP) * STEP, SIZE = Math.floor(SPACE / 400 / STEP) * STEP;
const up = (a, b) => { const o = []; for (let x = a; x < b; x += SIZE) o.push([x, Math.min(b, x + SIZE)]); return o };
const down = (a, b) => { const o = []; for (let x = a; x > b; x -= SIZE) o.push([Math.max(b, x - SIZE), x]); return o };
const mix = (l, r) => Array.from({length: Math.max(l.length, r.length)}, (_, i) => [...l.slice(i, i + 1), ...r.slice(i, i + 1)]).flat();
const HOT = [...mix(down(pct(77.2), pct(74)), up(pct(77.2), pct(85))), ...down(pct(74), pct(70)), ...up(pct(85), pct(88))], REST = [...up(pct(88), SPACE), ...down(pct(70), 0)];
/* few：倉庫遺物少的帳號，起點在很前面。有填倉庫數量時，照數量算起點最遠到哪（和 cli.reach 相同）；沒填就用平常的 5,000。
   far 是最後放寬到的位置，倉庫很滿的帳號會超過 5,000 */
function plan(odd, useGPU, few, stock) {
  const reach = stock == null ? 5000 : Math.min(9000, 3 * stock + 1300), far = Math.max(6500, reach), more = "常見的種子，更後面的起點";
  const seg = (L, w, name) => L.map(([a, b]) => ({a, b, w, name})), a = "常見的種子", b = "其他種子";
  if (odd) return [...seg(HOT, [0, 9000], a), ...seg(REST, [0, 9000], b)];
  if (useGPU) return [...seg(HOT, [0, reach], a), ...(reach < far ? seg(HOT, [reach - 10, far], more) : []), ...seg(REST, [0, far], b)];
  const usual = seg(HOT, [4500, 5000], a), low = few ? Math.min(4510, reach) : 4510, front = seg(HOT, [0, low], a + "，前面的起點");
  return [...(few ? [...front, ...usual] : [...usual, ...front]), ...(low < 4510 ? seg(HOT, [low - 10, 4510], more) : []), ...seg(HOT, [4990, far], more), ...seg(REST, [0, far], b)];
}

/* 顯示卡找過前 done 個之後改用處理器：兩種順序不同，所以從處理器的清單 segs 扣掉顯示卡的清單 G 已經找過的（種子和起點範圍都涵蓋才算），不重找也不漏 */
function cut(segs, G, done) {
  const did = []; for (const q of G) { const n = Math.min(done, q.b - q.a); if (n <= 0) break; did.push({a: q.a, b: q.a + n, w: q.w}); done -= n }
  return segs.flatMap(s => { let left = [s];
    for (const d of did) if (d.w[0] <= s.w[0] && d.w[1] >= s.w[1] && d.a < s.b && d.b > s.a) left = left.flatMap(x => [{...x, b: Math.min(x.b, d.a)}, {...x, a: Math.max(x.a, d.b)}].filter(y => y.b > y.a));
    return left });
}

/* ---------- 存在這個瀏覽器裡的資料 ---------- */
const memory = {}, OWN = ["wish", "history", "draft", "session", "progress", "shop"], FIRST = "我";      // OWN：每個使用者分開存
const raw = (k, d) => { try { const v = localStorage.getItem("nightcast-" + k); return v === null ? memory[k] ?? d : JSON.parse(v) } catch { return memory[k] ?? d } };
const users = () => [FIRST, ...raw("users", [])], me = users().includes(raw("user", FIRST)) ? raw("user", FIRST) : FIRST;
const own = (k, who = me) => OWN.includes(k) && who !== FIRST ? `@${who}/${k}` : k;      // 第一個使用者沿用原本的位置，舊資料不用搬
const get = (k, d) => raw(own(k), d);
/* 遊戲改過名稱的詞條，舊存檔換成新的 */
try { for (const k of Object.keys(localStorage)) if (k.startsWith("nightcast-")) { const v = localStorage.getItem(k); let n = v; for (const [a, b] of Object.entries(ENGINE.renamed)) n = n.replaceAll(a, b); if (n !== v) localStorage.setItem(k, n) } } catch {}
const save = (k, v) => { memory[k] = v; try { localStorage.setItem("nightcast-" + k, JSON.stringify(v)) } catch {} }, put = (k, v) => save(own(k), v);
const flip = () => get("shop", {}).flip || 141, jar = () => get("shop", {}).jar || 69;
const lastStart = () => { const h = get("history", []).filter(x => !x.odd && x.seed !== DEMO_SEED).at(-1); return h ? h.first + (h.source.startsWith("小壺") ? flip() - jar() : 0) : null };

/* ---------- 找種子（對應 app.py 的 Scan） ---------- */
let state = {status: "idle"}, job = null;
const relicText = (source, relics) => {
  const known = new Set(source.includes("深夜") ? ENGINE.deep : ENGINE.normal);
  return relics.map((r, i) => { const a = r.affixes.filter(Boolean), n = `第 ${i + 1} 顆`;
    if (!COLORS.includes(r.color) || !a.length) throw new Error(n + "沒有選顏色或沒有詞條");
    for (const x of a) if (!known.has(x)) throw new Error(`${n}的「${x}」不在這種原石的詞條清單裡。請核對詞條，還有選的「在哪裡買的」`);
    if (source.startsWith("收藏家") && a.length !== 3) throw new Error(`${n}只有 ${a.length} 條詞條，但收藏家的一定有 3 條。請核對詞條，還有選的「在哪裡買的」`);
    return [r.color, ...a].join(" | ") }).join("\n") + "\n" };
/* 範例是別人的遺物：使用者自己的倉庫數量、起點都不套用，不然會先找別的範圍，跑很久 */
const isDemo = (source, relics) => source === "小壺普通" && relicText(source, relics) === relicText(source, DEMO);
async function scanStart(q) {
  if (job) throw new Error("已經在掃描中，請先暫停");
  if (q.relics.length < 3) throw new Error("至少要 3 顆");
  const text = relicText(q.source, q.relics), demo = isDemo(q.source, q.relics), stock = demo || q.stock === "" || q.stock == null ? null : +q.stock, near = demo ? null : lastStart();
  const J = job = {stop: false, n: 0, scanned: get("draft", {id: 0}).id}; state = {status: "building", scanned: J.scanned};
  scan(J, q.source, text, !demo && !!q.odd, near != null ? near < 4500 : stock != null && stock < 1300, stock).catch(e => { state = {status: "error", message: String(e.message || e)} }).finally(() => { const again = J.swap; job = null; if (again) scanStart(q).catch(e => { state = {status: "error", message: e.message} }) });
}
async function scan(J, source, text, odd, few, stock) {
  const kind = SOURCES.indexOf(source), cpuOnly = get("cpu", false), useGPU = !cpuOnly && !slowGPU && await gpuCheck();     /* 要在 prep 之前：它會載入範例 */
  const P = await prep(kind, text); if (P.bits < 44) throw new Error("線索太少，會出現很多個假種子，請再多抽幾顆");
  let g = useGPU ? await gpu(P).catch(() => null) : null; const onGPU = !!g, key = JSON.stringify(["順序4", source, text, odd, few, stock]), saved = get("progress", {}), old = saved.key === key ? saved : {};
  /* 進度分開記：gpu＝顯示卡找到哪，cpu＝扣掉顯示卡找過的之後，處理器找到哪 */
  const all = plan(odd, onGPU, few, stock), segs = onGPU ? all : cut(all, plan(odd, true, few, stock), old.gpu || 0), total = segs.reduce((x, y) => x + y.b - y.a, 0), cutOff = {};
  for (const [L, k] of [[all, 1], [segs, -1]]) for (const q of L) cutOff[q.name] = (cutOff[q.name] || 0) + k * (q.b - q.a);
  let done = (onGPU ? old.gpu : old.cpu) || 0, next = done, hit = null, kept = 0, how = "顯示卡", lock = null, t0 = performance.now(), awayAt = -1e9; const open = new Set;
  const keep = () => put("progress", onGPU ? {key, gpu: done} : {key, gpu: old.gpu || 0, cpu: done});
  /* 切走畫面或鎖螢幕時，瀏覽器會收回螢幕常亮，回來要重新要；手機也可能中斷顯示卡，所以記下時間 */
  const relock = async () => { try { lock = await navigator.wakeLock?.request("screen") } catch {} }, seen = () => { awayAt = performance.now(); if (!document.hidden) relock() };
  document.addEventListener("visibilitychange", seen);
  await relock();
  const at = x => { for (const q of segs) { if (x < q.b - q.a) return {q, a: q.a + x, left: q.b - q.a - x}; x -= q.b - q.a } };
  /* 畫面顯示的是「這一段」的進度：同名的連續幾塊算一段 */
  const stage = () => { const name = at(Math.min(done, total - 1)).q.name; let a = 0, x = 0, b = 0; for (const q of segs) { x += q.b - q.a; if (q.name === name) b = x; else if (!b) a = x } return {phase: `${name}（${how}每秒 ${num(J.sp / 1e4)} 萬個）`, percent: +((done - a + cutOff[name]) / (b - a + cutOff[name]) * 100).toFixed(1), eta: Math.round((b - done) / J.sp)} };
  const take = n => { if (J.stop || hit || next >= total) return null; const {q, a, left} = at(next), c = Math.min(n, left), id = next; next += c; open.add(id); return {id, a, n: c, lo: q.w[0], hi: q.w[1]} };
  const give = async (w, hits) => {
    for (const [seed, pos] of hits) { const v = await verify(seed, pos); if (v && !hit) hit = {seed, first: pos, after: pos + v.n} }
    open.delete(w.id); done = Math.min(next, ...open); J.n += w.n; J.el = (performance.now() - t0) / 1000; J.sp = J.n / J.el;
    if (!hit && !J.stop) state = {status: "running", ...stage(), scanned: J.scanned};
    if (performance.now() - kept > 2000) { kept = performance.now(); keep() } };
  try {
    if (g) {
      /* 有些電腦的顯示卡比處理器還慢：先量處理器一個核心的速度，跑幾秒後比一比 */
      const E = await main, t1 = performance.now(); E.X.scan(0, 8192, 0, 5000); E.take(); const cpu = 8192 / (performance.now() - t1) * 1000 * Math.max(1, (navigator.hardwareConcurrency || 4) * .7);
      let T = tuner(), failedAt = -1e9; if (g.fast) g.size = T.next().value;
      let n = 8192, w; while (w = take(g?.fast && !g.size ? Math.max(4096, n / 4) : n)) {
        const t = performance.now(); let h;
        try { if (!g) { g = await gpu(P); if (!g) throw new Error("找不到顯示卡"); T = tuner(); if (g.fast) g.size = T.next().value } h = await g.run(w.a, w.n, w.lo, w.hi) } catch (e) {
          /* 顯示卡被中斷：這一批退回去重算，重新取得顯示卡再試。剛好切走畫面造成的不算失敗，等回到畫面再試；
             不是的話先改用原本的寫法重試，一分鐘內又失敗才改用處理器，從同一個進度接下去 */
          console.warn(e); open.delete(w.id); next = w.id; n = 8192; try { g?.close() } catch {} g = null; if (J.stop) break;
          const now = performance.now(), away = document.hidden || awayAt > t || now - awayAt < 5000;
          if (!away) { if (now - failedAt < 60000) { slowGPU = gpuCut = J.stop = J.swap = true; gpuNote = "連續中斷，已自動改用處理器。重新整理網頁會再試一次顯示卡"; break } failedAt = now; fastOK = false }
          const s = stage(); state = {status: "running", ...s, phase: at(done).q.name + "（顯示卡被中斷，正在自動重試）", eta: s.eta || 0, scanned: J.scanned};
          do await new Promise(ok => setTimeout(ok, 500)); while (document.hidden && !J.stop); if (!away) failedAt = performance.now(); t0 += performance.now() - t; continue }
        const d = performance.now() - t; if (awayAt > t && d > 2000) { t0 += d; await give(w, h); continue }      /* 切走畫面時停住的時間不算，免得誤判顯示卡太慢 */
        await give(w, h); if (d < 150 && n < 2097152) n *= 2; else if (d > 500 && n > 4096) n /= 2;
        if (g.fast && (d > 60 || n >= 2097152)) g.size = T.next(w.n / d).value;
        if (J.el > 3 && J.sp < cpu && !hit) { slowGPU = J.stop = J.swap = true; gpuNote = `可以用，但比處理器慢（每秒 ${num(J.sp / 1e4)} 萬個，處理器估計 ${num(cpu / 1e4)} 萬個），已自動改用處理器` } } g?.close();
    } else {
      const N = Math.max(1, navigator.hardwareConcurrency || 4); how = (gpuCut ? "顯示卡中斷，改用" : "") + `處理器 ${N} 核心`; const url = URL.createObjectURL(new Blob([WORKER], {type: "text/javascript"}));
      await Promise.all(Array.from({length: N}, () => new Promise((ok, no) => { const w = new Worker(url); let cur;
        const nx = () => { cur = take(65536); if (cur) w.postMessage({a: cur.a, n: cur.n, lo: cur.lo, hi: cur.hi}); else { w.terminate(); ok() } };
        w.onerror = e => { w.terminate(); J.stop = true; no(new Error(e.message || "背景運算無法啟動")) };
        w.onmessage = async ({data: d}) => { if (d.err) { w.terminate(); J.stop = true; return no(new Error(d.err)) } if (!d.ready) await give(cur, d.hits); nx() };
        w.postMessage({bytes, text, kind}) }))); URL.revokeObjectURL(url);
    }
  } finally { lock?.release?.().catch(() => {}); document.removeEventListener("visibilitychange", seen); keep() }
  if (J.swap) return;
  if (hit) {
    const inJar = source.startsWith("小壺"), d = new Date, two = x => String(x).padStart(2, "0"), secs = J.el;
    const rec = {time: `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())} ${two(d.getHours())}:${two(d.getMinutes())}`, seed: hex(hit.seed), first: hit.first, after: hit.after, now: hit.after + (inJar ? jar() : flip()), source, ...(odd ? {odd: true} : {}), ...(stock != null ? {stock} : {})};
    put("history", [...get("history", []), rec].slice(-200)); put("session", {id: Math.random().toString(16).slice(2), seed: rec.seed, pos: rec.now, in_jar: inJar}); put("progress", {});
    state = {status: "found", ...rec, scanned: J.scanned, note: `（${how}每秒 ${num(J.sp / 1e4)} 萬個，${secs < 90 ? secs.toFixed(1) + " 秒" : Math.round(secs / 60) + " 分鐘"}找到）`};
  } else if (J.stop) state = {status: "paused", scanned: J.scanned};
  else { put("progress", {}); state = {status: "notfound"} }
}

/* ---------- 執行 core/ 的命令列工具：在背景執行緒，用法和終端機相同 ---------- */
const TOOL = `let M;onmessage=async({data:d})=>{try{if(d.bytes){M=WebAssembly.compile(d.bytes);return}const W=await M;
const enc=new TextEncoder,input=enc.encode(d.input||""),args=d.args.map(a=>enc.encode(String(a)+"\\0")),out=[];let X,at=0;const V=()=>new DataView(X.memory.buffer),U=(p,n)=>new Uint8Array(X.memory.buffer,p,n);
const w={args_sizes_get(c,s){V().setUint32(c,args.length,true);V().setUint32(s,args.reduce((x,a)=>x+a.length,0),true);return 0},args_get(p,b){args.forEach((a,i)=>{V().setUint32(p+4*i,b,true);U(b,a.length).set(a);b+=a.length});return 0},
fd_write(fd,p,n,r){let t=0;for(let i=0;i<n;i++){const l=V().getUint32(p+8*i+4,true);out.push(U(V().getUint32(p+8*i,true),l).slice());t+=l}V().setUint32(r,t,true);return 0},
fd_read(fd,p,n,r){let t=0;for(let i=0;i<n;i++){const b=V().getUint32(p+8*i,true),l=V().getUint32(p+8*i+4,true),s=input.subarray(at,at+l);U(b,s.length).set(s);at+=s.length;t+=s.length}V().setUint32(r,t,true);return 0},
fd_prestat_get:()=>8,fd_seek:()=>70,proc_exit(c){throw{exit:c}}};
const env=new Proxy(w,{get:(o,k)=>o[k]||(()=>0)}),imp={};for(const i of WebAssembly.Module.imports(W))(imp[i.module]??={})[i.name]=env[i.name];
X=(await WebAssembly.instantiate(W,imp)).exports;let code=0;try{X._start()}catch(e){if(e.exit===undefined)throw e;code=e.exit}
postMessage({id:d.id,code,out:await new Blob(out).text()})}catch(e){postMessage({id:d.id,err:String(e)})}}`;
let tool = null, no = 0; const waiting = {};
function run(args, input) {
  if (!tool) {
    tool = new Worker(URL.createObjectURL(new Blob([TOOL], {type: "text/javascript"})));
    tool.onmessage = ({data: d}) => { const w = waiting[d.id]; delete waiting[d.id]; if (w) d.err ? w[1](new Error(d.err)) : w[0](d) };
    tool.postMessage({bytes: Uint8Array.from(atob(ENGINE.tools), c => c.charCodeAt(0))});
  }
  return new Promise((ok, bad) => { waiting[++no] = [ok, bad]; tool.postMessage({id: no, args: ["web", ...args], input}) });
}
const lines = r => r.out.split("\n").filter(Boolean);
const shown = r => { const x = r.split("|"); return [`${x[3]}，${x[2]}，${x[4]}：${x[5]}`, +x[6]] };
const deepAt = async (seed, shop, pos, n = 1) => lines(await run(["deep", "dump", seed, shop, pos, n])).map(shown);
const jarAt = async (seed, pos, n = 1, old = false) => lines(await run(["jar", old ? "dump-old" : "dump", seed, pos, n])).map(shown);
const bigAt = async (seed, old, pos) => { const r = lines(await run(["solve", "--dump", seed, +old, pos])).find(l => l.includes("|")).split("|"); return r[3] + "｜" + r.slice(4, 7).join("｜") };

/* ---------- 找目標（對應 app.py 的 find_all） ---------- */
const PRICE = {"新": [0, 5], "舊": [0, 5], "小壺普通": [600, 0], "小壺": [1800, 0], "收藏家": [0, 10], "小壺普通舊": [600, 0], "小壺舊": [1800, 0], "收藏家舊": [0, 10]};      // [暗痕, 王證]
const splitAffix = t => { for (const b of ENGINE.curses) if (t.endsWith("（" + b + "）")) return {name: t.slice(0, -b.length - 2), bad: b}; return {name: t} };
async function findAll(seed, pos, far) {
  if (!(far >= 1 && far <= 5e6)) throw new Error("「往後找」要在 1 到 5,000,000 之間");
  const all = get("wish", {bad: [], goals: []}), wish = {...all, goals: all.goals.filter(g => !g.off)}, rows = new Map; if (!wish.goals.length) throw new Error("還沒有想要的遺物，請先在左邊新增");
  const add = (goal, kind, p, color, affixes, size) => { const code = p + (kind === "新" ? "" : kind); let r = rows.get(code);
    if (!r) rows.set(code, r = {code, kind, deep: /^(小壺|收藏家)舊?$/.test(kind), pos: p, color, size, loops: Math.round((p - pos) / (4 * flip())), affixes, murk: PRICE[kind][0], sigil: PRICE[kind][1], goals: []}); if (!r.goals.includes(goal)) r.goals.push(goal) };
  for (const [kind, tag] of [["普通", "目標"], ["深夜", "深夜"]]) {
    const mine = wish.goals.map((g, i) => i).filter(i => wish.goals[i].kind === kind); if (!mine.length) continue;
    const text = mine.map(i => { const g = wish.goals[i], bad = ENGINE.curses.filter(b => wish.bad.includes(b) || g.bad.includes(b)); return [tag, g.colors.join("") || "任意", ...g.slots.map(s => s.join(" 或 ")), ...(kind === "深夜" && bad.length ? ["不要: " + bad.join(", ")] : [])].join(" | ") }).join("\n") + "\n";
    const r = await run([...(kind === "深夜" ? ["deep", "find"] : ["find"]), seed, pos, far, "-"], text); if (r.code) throw new Error(r.out.trim().slice(-300));
    for (const l of lines(r)) { const x = l.split("|"); if (x[0] !== "HIT") continue; const goal = mine[x[1] - 1];
      if (kind === "普通") add(goal, x[2].replace("壺", "小壺普通"), +x[3], x[4], x.slice(5).map(name => ({name})), " 小中大"[x.length - 5]);
      else add(goal, x[2].replace("皆可", "小壺"), +x[3], x[5], x[7].split("／").map(splitAffix), x[4]) }
  }
  const out = [...rows.values()].filter(r => !((r.kind === "新" || r.kind === "舊") && rows.get(r.pos + "小壺普通" + r.kind.replace("新", ""))?.size === "大")).sort((a, b) => a.pos - b.pos);   // 小壺也出同一顆，就只列小壺
  const goals = wish.goals.map(() => ({count: 0, near: null})), keep = [];
  for (const r of out) { const fresh = r.goals.some(g => goals[g].count < 5); for (const g of r.goals) { goals[g].count++; goals[g].near ??= r.loops } if (fresh || keep.length < 100) keep.push(r) }      // 每個目標至少留最近 5 顆
  return {rows: keep.slice(0, 400), total: out.length, goals, far};
}

/* ---------- 排路線（murk.py 與 cli.murk_route） ---------- */
const SHORT = 20, TAILS = [5, 6, 7, 8, 9, 10];
/* 每一步的成本和 murk.py 相同（整數），兩邊才會挑出同一條 */
const MOVE = 10, STONE = 10, costJar = n => MOVE + 2 * (n - 1), costSpin = n => MOVE + 2 * n;
/* 停在小壺列表時，每個位置最省要怎麼走到目標：位置 → [成本, 下一步, 走到哪裡] */
function rest(used, base, goal, jar, most) {
  const out = new Map;
  for (let p = goal; p >= base; p--) {
    let best = p === goal ? [0, null, p] : null, q = p;
    const go = (to, cost, step) => { const o = out.get(to); if (o && (!best || cost + o[0] < best[0])) best = [cost + o[0], step, to] };
    for (let n = 1; n < 8; n++) go(p + n * jar, costJar(n), ["jar", n]);
    for (let n = 1; n <= most; n++) go(p + n * 4 * jar, costSpin(n), ["spin", n]);
    for (let n = 1; n < 11 && q - base < used.length; n++) { q += +used[q - base]; go(q + jar, MOVE + STONE * n, ["buy", n, p]) }
    if (best) out.set(p, best);
  }
  return out;
}
/* 回傳走到目標位置的步驟，之後只買目標 1 顆 */
function planRoute(used, cur, target, end, flip, jar, inJar) {
  const goal = target - (end === "board" ? flip : 0), full = 4 * flip, lap = 4 * jar;
  if (inJar && cur === goal) return [];
  if (goal < cur + jar) return null;
  const tables = {}; let best = null;
  const table = (most, reach) => { if (!tables[most]) { const base = Math.max(cur, goal - reach); tables[most] = rest(used(base, goal - base + 100), base, goal, jar, most) } return tables[most] };
  /* 走到 p 之後照表 t 走完。inside：人已經在小壺列表；不然要先開小壺 */
  const consider = (t, p, inside, steps, cost) => {
    if (inside) { const x = t.get(p); if (x && (!best || cost + x[0] < best[0])) best = [cost + x[0], steps, t, p]; return }
    for (let n = 1; n < 8; n++) consider(t, p + n * jar, true, [...steps, ["jar", n]], cost + costJar(n)) };
  if (goal - cur <= SHORT * lap + 600) consider(table(SHORT, SHORT * lap + 600), cur, inJar, [], 0);      // 近：全程留在小壺
  const loops = Math.floor((goal - cur - flip) / full), near = 5 * full + 600, last = TAILS.at(-1);
  for (let first = loops; first > Math.max(loops - 4, 0); first--)      // 短路線：翻完進小壺，第一批就是核對
    if (first <= SHORT) consider(table(last, near), cur + flip + first * full, false, [["board"], ["loop", first]], 2 * MOVE);
  if (loops > SHORT) for (let first = loops; first > Math.max(loops - last - 5, 0); first--) {      // 長路線：先跑大部分，在小壺核對，再手按最後 5～10 輪
    const s = cur + flip + first * full + jar; if (s + 2 + jar > goal) continue;
    const t = table(last, near), u = used(s, 40); let q = s;
    for (const n of [1, 2, 3]) { q += +u[q - s];
      const head = [["board"], ["loop", first], ["jar", 1], ["buy", n, s]], cost = 2 * MOVE + costJar(1) + MOVE + STONE * n;
      for (const k of TAILS) {
        consider(t, q + jar + k * lap, true, [...head, ["spin", k]], cost + costSpin(k));
        consider(t, q + jar + flip + k * full, false, [...head, ["board"], ["loop", k]], cost + 2 * MOVE + 3 * (k - TAILS[0])) } }
  }
  if (!best) return null;
  const all = [...best[1]], t = best[2]; let p = best[3]; while (t.get(p)[1]) { all.push(t.get(p)[1]); p = t.get(p)[2] }
  const out = []; for (const s of all) if ((s[0] === "jar" || s[0] === "spin") && out.at(-1)?.[0] === s[0]) out[out.length - 1] = [s[0], out.at(-1)[1] + s[1]]; else out.push(s);      // 連續的合成一步
  return end === "board" ? [...out, ["board"]] : out;
}
/* 帶「舊」的要排在「舊」前面，targetOf 才認得對 */
const KINDS = {"小壺普通舊": ["jar", "小壺的普通舊池「情景原石」（600 暗痕，有「至 1.02」小字的）", 0, "小壺普通舊"], "小壺舊": ["jar", "小壺的深夜舊池「暗淡情景原石」（1,800 暗痕，有「至 1.02」小字的）", 0, "小壺深夜舊"], "收藏家舊": ["board", "收藏家的深夜舊池「大型暗淡情景原石」（10 王證，有「至 1.02」小字的）", 10, "收藏家深夜舊"], "小壺普通": ["jar", "小壺的普通新池「情景原石」（600 暗痕，沒有「至 1.02」小字的）", 0, "小壺普通"], "小壺": ["jar", "小壺的深夜新池「暗淡情景原石」（1,800 暗痕，沒有「至 1.02」小字的）", 0, "小壺深夜"], "收藏家": ["board", "收藏家的深夜新池「大型暗淡情景原石」（10 王證，沒有「至 1.02」小字的）", 10, "收藏家深夜"], "舊": ["board", "收藏家的普通舊池「大型情景原石」（5 王證，有「至 1.02」小字的）", 5, "收藏家舊"], "新": ["board", "收藏家的普通新池「大型情景原石」（5 王證，沒有「至 1.02」小字的）", 5, "收藏家新"]};
const targetOf = raw => { for (const k in KINDS) if (raw.endsWith(k)) return [+raw.slice(0, -k.length), k]; return [+raw, "新"] };
async function routeOne(seed, used, cur, kind, t, inJar) {
  const [end, what, sigil, source] = KINDS[kind], F = flip(), J = jar();
  const p = planRoute(used, cur, t, end, F, J, inJar); if (!p) return null;
  const steps = []; let stones = 0, loops = 0, spins = 0, opens = 0, at = cur;
  for (const [i, s] of p.entries()) {
    if (s[0] === "board") { at += F; steps.push({type: "board", again: !i && !inJar}) }
    else if (s[0] === "loop") { loops += s[1]; at += s[1] * 4 * F; steps.push({type: "loop", n: s[1]}) }
    else if (s[0] === "spin") { spins += s[1]; at += s[1] * 4 * J; steps.push({type: "spin", n: s[1]}) }
    else if (s[0] === "jar") { opens += s[1]; at += s[1] * J; steps.push({type: "jar", n: s[1], again: i ? p[i - 1][0] === "buy" || p[i - 1][0] === "spin" : inJar}) }
    else { if (s[2] !== at) throw new Error("路線驗算不符"); stones += s[1]; const got = await jarAt(seed, at, s[1]); steps.push({type: "buy", n: s[1], source: "小壺普通", at, expect: got.slice(0, 3).map(x => x[0])}); at += got.reduce((x, y) => x + y[1], 0) + J }
    steps.at(-1).after = at;
  }
  if (at !== t) throw new Error("路線驗算不符");
  const [[goal, n]] = kind.startsWith("小壺普通") ? await jarAt(seed, at, 1, kind.endsWith("舊")) : kind === "新" || kind === "舊" ? [[await bigAt(seed, kind === "舊", at), 4]] : await deepAt(seed, end + (kind.endsWith("舊") ? "-old" : ""), at, 1);
  steps.push({type: "buy", n: 1, source, at, expect: [goal], goal_text: goal, final: true});
  return {steps, goal, what, loops, spins, jar: opens, murk: stones * 600 + ({"小壺普通": 600, "小壺": 1800}[kind.replace("舊", "")] || 0), sigil, next: t + n + (end === "jar" ? J : F), in_jar: end === "jar"};
}
async function routeAll(seed, pos, inJar, codes) {
  const items = [...new Set(codes)].map(targetOf).sort((a, b) => a[0] - b[0]); if (!items.length) throw new Error("請先選想拿的遺物");
  const len = Math.max(items.at(-1)[0] - pos, 0) + 400, all = (await run(["jar", "used", seed, pos, len])).out.trim(), used = (p, n) => all.slice(p - pos, p - pos + n);
  const steps = [], goals = []; let cur = pos, murk = 0, sigil = 0, loops = 0, spins = 0;
  for (const [k, [t, kind]] of items.entries()) {
    const r = await routeOne(seed, used, cur, kind, t, inJar); if (!r) throw new Error(`第 ${k + 1} 顆${k ? "和前一顆太近，" : "離目前位置太近，"}到不了，請取消勾選它`);
    for (const s of r.steps) steps.push({...s, goal: k}); Object.assign(steps.at(-1), {next: r.next, in_jar: r.in_jar});
    goals.push({code: t + (kind === "新" ? "" : kind), text: r.goal, what: r.what, pos: t}); cur = r.next; inJar = r.in_jar; murk += r.murk; sigil += r.sigil; loops += r.loops; spins += r.spins;
  }
  return {steps, goals, murk, sigil, loops, spins, from: pos};
}

/* ---------- 找回位置（對應 app.py 的 locate） ---------- */
async function locate(q) {
  const {source, seed, relics, expect} = q; if (!relics.length) throw new Error("請至少輸入 1 顆");
  const text = relicText(source, relics), F = flip(), J = jar(), start = Math.max(0, q.start), stop = Math.max(q.stop, start + 20000), inJar = source.startsWith("小壺"), deep = source.includes("深夜"), old = source.endsWith("舊"), where = (inJar ? "jar" : "board") + (old ? "-old" : ""); let found;
  const L = async (a, t) => lines(await run(a, t)).filter(l => l.startsWith("AT"));
  if (source.startsWith("小壺普通")) found = (await L(["jar", old ? "locate-old" : "locate", seed, start, stop, "-"], text)).map(l => +l.split(" ")[2]);
  else if (deep) found = (await L(["scan_deep", "-", "locate", seed, start, stop], text.replace(/^(.) \| /gm, "$1 | - | "))).map(l => l.split(" ")).filter(x => x[1] === where).map(x => +x[2]);
  else found = (await L(["solve", "--locate", seed, start, stop - start], "池: 新\n" + text)).map(l => l.split("|")).filter(x => (x[1] === "1") === old).map(x => +x[2]);
  const n = Math.max(q.bought || 0, relics.length), out = [];
  // 長路線加上詞條少時會有上千個符合的位置，先排好最可能的再往下算
  const off = p => Math.abs(expect - p), pot = p => off(p) % F !== 0 && off(p) % J === 0 && off(p) <= SHORT * 4 * J, odd = p => +(off(p) % F !== 0 && !pot(p));      // pot：在小壺少翻或多翻（或少開、多開）
  if (expect != null) found.sort((a, b) => odd(a) - odd(b) || off(a) - off(b));
  for (const p of found.slice(0, 8)) {
    const used = deep || inJar ? (await (deep ? deepAt(seed, where, p, n) : jarAt(seed, p, n, old))).reduce((x, y) => x + y[1], 0) : 4 * n, r = {pos: p, next: p + used + (inJar ? J : F), in_jar: inJar};
    if (expect != null) { r.off = expect - p; r.pages = r.off % F === 0 ? r.off / F : null; if (pot(p)) { r.pages = r.off / J; r.jar = true } } out.push(r) }
  if (expect != null) out.sort((a, b) => (a.pages === null) - (b.pages === null) || Math.abs(a.off) - Math.abs(b.off));
  return {found: out.slice(0, 8), total: found.length};
}

/* ---------- 和 app.py 的 api() 相同的入口 ---------- */
const API = {
  init: () => ({names: ENGINE.normal, fold: ENGINE.fold, alias: ENGINE.alias, deep: ENGINE.deep, strong: ENGINE.strong, curses: ENGINE.curses, rules: ENGINE.rules, wish: get("wish", null), history: get("history", []), users: users(), flip: flip(), jar: jar(), ocr: true, draft: get("draft", {id: 0, source: null, relics: []}), session: get("session", null), start: lastStart()}),
  state: () => ({...state, user: me, draft: get("draft", {id: 0}).id}),
  draft: q => { const d = get("draft", {id: 0, source: null, relics: []}); if (q.relics) { Object.assign(d, {id: d.id + 1, relics: q.relics.slice(0, 20), source: q.source}); put("draft", d) } return d },
  "scan/start": scanStart, "scan/stop": () => { if (job) job.stop = true; return {} },
  "wish/save": q => { const w = {bad: q.wish.bad, goals: q.wish.goals.map(g => ({...g, slots: g.slots.filter(s => s.length)})).filter(g => g.slots.length).slice(0, 60)}; put("wish", w); return w },
  find: q => findAll(q.seed, q.pos, q.far), route: q => routeAll(q.seed, q.pos, q.in_jar, q.codes), locate,
  ocr: q => PHOTO.read(q),
  session: q => { if ("session" in q) put("session", q.session); return get("session", null) || {} },
  "user/add": q => { const name = String(q.name).replace(/[\\/:*?"<>|.\x00-\x1f]/g, "").trim().slice(0, 40); if (!name) throw new Error("請輸入名稱"); if (users().includes(name)) throw new Error("已經有這個名字");
    save("users", users().slice(1).concat(name)); const w = get("wish", null); if (w) save(own("wish", name), w); return {name} },
  "user/delete": () => { if (me === FIRST) throw new Error("第一個使用者不能刪除"); save("users", users().slice(1).filter(u => u !== me)); for (const k of OWN) { delete memory[own(k)]; try { localStorage.removeItem("nightcast-" + own(k)) } catch {} } save("user", FIRST); return {} },
  "shop/save": q => { if (!(q.flip >= 3 && q.flip <= 300 && q.jar >= 1 && q.jar <= 300)) throw new Error("數字不合理，全部解鎖時看板是 141、小壺是 69"); put("shop", {flip: q.flip, jar: q.jar}); return {} }};
return {api: async (path, q) => { if (!API[path]) throw new Error("網頁版沒有這個功能"); return structuredClone(await API[path](q) ?? {}) }, demo: DEMO, get, put, me, run, relicText, isDemo, gpuNote: () => gpuNote};
})();
