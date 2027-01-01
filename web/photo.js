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
