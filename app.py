#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""黑夜君臨遺物種子工具：本機網頁介面。平常只開在 127.0.0.1；開啟「連接手機」後，同一個 Wi-Fi 的手機
可用含密鑰的網址連入。不連外網。"""
import base64, json, math, os, platform, re, secrets, shutil, socket, subprocess, sys, threading, time, urllib.request, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import cli
import ocr

ROOT = Path(__file__).resolve().parent
CORE, BIN, USER, WORK = ROOT / "core", ROOT / "bin", ROOT / "user", ROOT / "work"
OTHERS = ROOT / "users"          # 其他使用者；user/ 是預設使用者「我」
ME = "我"
CTX = threading.local()          # 這個請求（或掃描執行緒）屬於哪個使用者


def user_dir(name=None):
    name = name or getattr(CTX, "user", ME)
    return USER if name == ME else OTHERS / name


class UserPath:
    """依目前使用者指向不同資料夾的路徑。"""

    def __init__(self, name):
        self.name_ = name

    def __truediv__(self, other):
        return user_dir() / self.name_ / other

    def __getattr__(self, attr):
        return getattr(user_dir() / self.name_, attr)


BATCHES, TARGETS, HISTORY, SETTINGS = map(UserPath, ("批次", "目標.txt", "紀錄.json", "設定.json"))
DEEP_TARGETS, DEEP_INPUT = map(UserPath, ("深夜目標.json", "深夜輸入.json"))
WINDOWS, MAC = os.name == "nt", platform.system() == "Darwin"
SPACE = 1 << 32
GPU_SHARE = {"hot": 0.5, "fast": 0.5, "zone": 0.77, "full": 0.77}   # M3 實測：快速模式兩者相近，完整掃描 GPU 約 3.4 倍
SPAN = 100                # 快速模式：起始位置前後各查幾格（起點會隨存檔、裝備小幅變動）
COLORS = ["紅", "藍", "黃", "綠"]
NAMES = [l.strip() for l in (ROOT / "data" / "詞條清單.txt").read_text("utf-8").splitlines() if l.strip()]
NAMES = list(dict.fromkeys(NAMES))
TOKEN = secrets.token_hex(16)
PHONE = USER / "手機.json"
MATCHER = ocr.Matcher(NAMES)
DEEP = {}                                # 深夜詞條：強、弱、負
for _l in (ROOT / "data" / "深夜詞條.txt").read_text("utf-8").splitlines():
    if _l.startswith("# "):
        _k = DEEP.setdefault(_l[2], [])
    elif _l.strip():
        _k.append(_l.strip())
DEEP_MATCHER, CURSE_MATCHER = ocr.Matcher(DEEP["強"] + DEEP["弱"]), ocr.Matcher(DEEP["負"])
NOWINDOW = {"creationflags": 0x08000000} if WINDOWS else {}


# ---------------------------------------------------------------- 編譯
def engines():
    """回傳 {名稱: 執行檔}，需要時編譯。"""
    BIN.mkdir(exist_ok=True)
    if WINDOWS:
        exe = BIN / "solve.exe"
        if not exe.exists():
            raise RuntimeError("找不到 bin/solve.exe，請先照 README 的「啟動」編譯一次")
        return {"CPU": exe}
    newest = max(p.stat().st_mtime for p in CORE.iterdir())
    out = {}
    cpu = BIN / "solve"
    if not cpu.exists() or cpu.stat().st_mtime < newest:
        base = ["cc", "-O3", "-pthread", str(CORE / "solve.c"), "-o", str(cpu)]
        if subprocess.run(base[:1] + ["-mcpu=native"] + base[1:], capture_output=True).returncode:
            r = subprocess.run(base, capture_output=True, text=True)
            if r.returncode:
                raise RuntimeError("編譯失敗：\n" + r.stderr[-1500:])
    out["CPU"] = cpu
    if MAC:
        gpu = BIN / "solve_gpu"
        if not gpu.exists() or gpu.stat().st_mtime < newest:
            r = subprocess.run(["clang", "-O3", "-fobjc-arc", "-framework", "Foundation", "-framework", "Metal",
                                str(CORE / "solve_gpu.m"), "-o", str(gpu)], capture_output=True, text=True)
            if r.returncode:
                print("GPU 版編譯失敗，只用 CPU：\n" + r.stderr[-1500:])
        if gpu.exists():
            out["GPU"] = gpu
    return out


# ---------------------------------------------------------------- 檔案
def safe_name(name):
    name = re.sub(r'[\\/:*?"<>|.\x00-\x1f]', "", str(name)).strip()[:40]
    if not name:
        raise ValueError("請輸入名稱")
    return name


def resolve(a):
    """完整名稱，或只符合一個詞條的簡寫（例如省略「※僅限能使用的武器類別」）。"""
    if a in NAMES:
        return a
    hit = [n for n in NAMES if a and a in n]
    exact = [n for n in hit if n.split(" ※")[0] == a]
    hit = exact or hit
    return hit[0] if len(hit) == 1 else a


def check_affix(a):
    a = resolve(a)
    if a not in NAMES:
        raise ValueError(f"詞條清單裡沒有「{a}」，請從下拉選單選")
    return a


def parse_batch(text):
    pool, relics = "新", []
    for line in text.lstrip("\ufeff").splitlines():
        line = line.strip()
        if line.startswith("池"):
            pool = "舊" if "舊" in line else "新"
        parts = [p.strip() for p in line.split("|")]
        if len(parts) == 4 and parts[0] in COLORS:
            relics.append({"color": parts[0], "affixes": [resolve(a) for a in parts[1:]]})
    return {"pool": pool, "relics": relics}


def batch_text(pool, relics):
    lines = ["池: " + ("舊" if pool == "舊" else "新")]
    for r in relics:
        if r["color"] not in COLORS:
            raise ValueError("有遺物沒有選顏色")
        lines.append(" | ".join([r["color"]] + [check_affix(a) for a in r["affixes"]]))
    return "\n".join(lines) + "\n"


def load_targets():
    if not TARGETS.exists():
        return []
    rows = []
    for line in TARGETS.read_text("utf-8-sig").splitlines():
        parts = [p.strip() for p in line.split("|")]
        if parts[0] == "目標" and len(parts) >= 3:
            rows.append([resolve(a) for a in parts[1:4]])
    return rows


def save_targets(rows):
    out = []
    for r in rows:
        r = [check_affix(a) for a in r if a]
        if len(r) < 2:
            raise ValueError("每個目標至少要 2 個詞條")
        out.append(" | ".join(["目標"] + r))
    TARGETS.write_text("\n".join(out) + "\n", "utf-8")


def users():
    more = sorted(p.name for p in OTHERS.iterdir() if p.is_dir()) if OTHERS.exists() else []
    return [ME] + more


def pick_user(name):
    name = name or ME
    if name not in users():
        raise ValueError(f"找不到使用者「{name}」")
    CTX.user = name


def add_user(name):
    """新增使用者：目標清單先複製目前使用者的，其餘空白。"""
    name = safe_name(name)
    if name in users():
        raise ValueError("已經有這個名字")
    d = OTHERS / name
    (d / "批次").mkdir(parents=True)
    if TARGETS.exists():
        (d / "目標.txt").write_text(TARGETS.read_text("utf-8-sig"), "utf-8")
    return {"name": name}


def setting(name, default):
    try:
        return int(json.loads(SETTINGS.read_text("utf-8"))[name])
    except (OSError, ValueError, KeyError):
        return default


def flip_cost():
    """看板翻一頁（或重新打開看板）前進多少：全部解鎖是 141，沒全解鎖會比較少。"""
    return setting("flip", 141)


def jar_cost():
    """打開一次小壺商品列表前進多少：全部解鎖是 69。"""
    return setting("jar", 69)


def all_seeds():
    """這個使用者的種子；不到 3 個時改用所有人的（假設同機型的種子落在相近區域）。"""
    mine = {int(h["seed"], 16) for h in history()}
    if len(mine) >= 3:
        return mine
    out, me = set(), getattr(CTX, "user", ME)
    try:
        for u in users():
            CTX.user = u
            out |= {int(h["seed"], 16) for h in history()}
    finally:
        CTX.user = me
    return out


def history():
    try:
        return json.loads(HISTORY.read_text("utf-8"))
    except (OSError, ValueError):
        return []


def hot_zone():
    """過去找到的種子若集中在一小段，回傳前後各多 3% 的範圍，優先掃描。"""
    seeds = all_seeds()
    if len(seeds) < 3:
        return None
    lo, hi = min(seeds), max(seeds)
    if hi - lo > SPACE * 0.15:
        return None
    return max(0, lo - SPACE * 3 // 100), min(SPACE, hi + SPACE * 3 // 100), sorted(seeds)[len(seeds) // 2]


def centre_out(lo, hi, mid, step=SPACE // 100):
    """把 [lo, hi] 切成 1% 的小段，從 mid 往兩邊交替排列：種子最常出現在中間，平均能更早找到。"""
    mid = min(max(mid, lo), hi)
    left = [[max(lo, x - step), x] for x in range(mid, lo, -step)]
    right = [[x, min(hi, x + step)] for x in range(mid, hi, step)]
    out = []
    for k in range(max(len(left), len(right))):
        out += left[k:k + 1] + right[k:k + 1]
    return out


def phase_ranges(cfg):
    """各階段要掃的範圍。hot/fast 只看已知起點附近，zone/full 看所有起點；後面的階段跳過掃過的部分。"""
    a, b = cfg["from"], cfg["to"]
    z = hot_zone()
    zone, rest = [], [[a, b]]
    if z and max(a, z[0]) < min(b, z[1]):
        lo, hi = max(a, z[0]), min(b, z[1])
        zone, rest = centre_out(lo, hi, z[2]), [r for r in ([a, lo], [hi, b]) if r[0] < r[1]]
    out = {"zone": zone, "full": rest}
    if cfg["fast"]:
        out.update(hot=zone, fast=rest)
    return {p: out[p] for p in ("hot", "zone", "fast", "full") if out.get(p)}


def work_dir(batch):
    d = WORK / safe_name(batch).encode("utf-8").hex()[:60]
    if getattr(CTX, "user", ME) != ME:
        d = WORK / ("u-" + CTX.user.encode("utf-8").hex()[:40]) / d.name
    d.mkdir(parents=True, exist_ok=True)
    return d


# ---------------------------------------------------------------- 掃描
class Engine:
    def __init__(self, name, exe, folder):
        self.name, self.exe, self.dir = name, exe, folder
        self.proc, self.dead, self.pos, self.end = None, False, 0, 0

    def start(self, rng, extra):
        self.pos, self.end = rng
        self.found, self.last = None, ""
        for f in ("progress.dat", "progress_gpu.dat"):
            (self.dir / f).unlink(missing_ok=True)
        cmd = [str(self.exe), "input.txt", "--from", str(self.pos), "--to", str(self.end)] + extra
        self.proc = subprocess.Popen(cmd, cwd=self.dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **NOWINDOW)
        self.reader = threading.Thread(target=self.read, args=(self.proc,), daemon=True)
        self.reader.start()

    def read(self, proc):
        buf = b""
        while True:
            chunk = proc.stdout.read1(4096)
            if not chunk:
                return
            parts = re.split(rb"[\r\n]", buf + chunk)
            buf = parts.pop()
            for raw in parts + [buf]:          # 進度行結尾沒有換行
                s = raw.decode("utf-8", "replace").strip()
                m = re.search(r"已掃 ([\d.]+)%", s)
                if m:
                    p = int((float(m.group(1)) - 0.01) / 100 * SPACE)
                    self.pos = max(self.pos, min(p, self.end))
                m = re.search(r"找到了！種子 0x([0-9A-Fa-f]{8})，這批第一顆在位置 (\d+)，抽完後在位置 (\d+)", s)
                if m:
                    self.found = ("0x" + m.group(1).upper(), int(m.group(2)), int(m.group(3)))
                if s:
                    self.last = s

    def stop(self):
        if self.proc:
            if self.proc.poll() is None:
                self.proc.terminate()
                try:
                    self.proc.wait(5)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
            self.reader.join(2)
            self.proc = None


class Scan:
    def __init__(self):
        self.lock, self.thread, self.quit = threading.Lock(), None, threading.Event()
        self.state, self.user = {"status": "idle"}, ME

    def running(self):
        return bool(self.thread and self.thread.is_alive())

    def start(self, opt):
        with self.lock:
            if self.running() or DEEP_SCAN.running():
                raise ValueError("已經在掃描中，請先暫停")
            batch = safe_name(opt["batch"])
            data = parse_batch((BATCHES / (batch + ".txt")).read_text("utf-8-sig"))
            if len(data["relics"]) < 3:
                raise ValueError("至少要 3 顆遺物，建議 10 顆")
            a, b = float(opt.get("from", 0)), float(opt.get("to", 100))
            if not 0 <= a < b <= 100:
                raise ValueError("掃描範圍要在 0 到 100 之間")
            self.quit.clear()
            self.user = getattr(CTX, "user", ME)
            self.state = {"status": "building", "batch": batch}
            cfg = {"batch": batch, "from": int(a / 100 * SPACE), "to": int(b / 100 * SPACE),
                   "fast": bool(opt.get("fast", True)), "at": int(opt.get("at", 4672)),
                   "window": int(opt.get("window", 6500)), "gpu": bool(opt.get("gpu", True))}
            self.thread = threading.Thread(target=self.run, args=(cfg, data), daemon=True)
            self.thread.start()

    def stop(self):
        self.quit.set()
        if self.thread:
            self.thread.join(20)

    def run(self, cfg, data):
        es, CTX.user = [], self.user
        try:
            exes = engines()
            if not cfg["gpu"]:
                exes.pop("GPU", None)
            d = work_dir(cfg["batch"])
            text = batch_text(data["pool"], data["relics"])
            (d / "input.txt").write_text(text, "utf-8")
            plan_ = phase_ranges(cfg)
            key = json.dumps([text, plan_, cfg["at"], SPAN, cfg["window"]], ensure_ascii=False)
            state_file = d / "state.json"
            try:
                saved = json.loads(state_file.read_text("utf-8"))
                assert saved["key"] == key
            except (OSError, ValueError, KeyError, AssertionError):
                saved = None
            phases = list(plan_)
            first = phases.index(saved["phase"]) if saved else 0
            if MAC:
                subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
            if WINDOWS:
                import ctypes
                ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
            es = [Engine(n, e, d) for n, e in sorted(exes.items(), reverse=True)]   # GPU 在前
            for phase in phases[first:]:
                extra = ["--at", str(cfg["at"]), "--span", str(SPAN)] if phase in ("hot", "fast") else ["--window", str(cfg["window"])]
                pending = saved["ranges"] if saved and saved["phase"] == phase else plan_[phase]
                found = self.run_phase(phase, es, [list(r) for r in pending], extra, cfg, state_file, key,
                                       sum(y - x for x, y in plan_[phase]))
                if found or self.quit.is_set():
                    break
            if found:
                seed, pos, after = found
                state_file.unlink(missing_ok=True)
                rec = {"time": time.strftime("%Y-%m-%d %H:%M"), "batch": cfg["batch"], "seed": seed,
                       "first": pos, "after": after}
                HISTORY.write_text(json.dumps(history() + [rec], ensure_ascii=False, indent=1), "utf-8")
                self.state = {"status": "found", **rec}
            elif self.quit.is_set():
                self.state = {"status": "paused", "batch": cfg["batch"]}
            else:
                state_file.unlink(missing_ok=True)
                self.state = {"status": "notfound", "batch": cfg["batch"]}
        except Exception as e:                                   # 顯示在畫面上
            self.state = {"status": "error", "message": str(e)}
        finally:
            for e in es:
                e.stop()

    def run_phase(self, phase, es, pending, extra, cfg, state_file, key, total):
        gshare, t0, left0, saved_at = GPU_SHARE[phase], time.time(), None, 0
        if len(pending) == 1 and len([e for e in es if not e.dead]) == 2:
            a, b = pending[0]
            mid = a + int((b - a) * gshare)
            pending = [[a, mid], [mid, b]]
        while True:
            alive = [e for e in es if not e.dead]
            if not alive:
                raise RuntimeError("掃描程式無法執行：" + " / ".join(e.name + " " + e.last for e in es))
            for e in alive:
                if e.proc and e.proc.poll() is not None:
                    code = e.proc.returncode
                    e.reader.join(2)
                    e.proc = None
                    if e.found:
                        return e.found
                    if code != 2:                                # 當掉：剩下的範圍交給別人
                        e.dead = True
                        pending.append([e.pos, e.end])
                if e.proc and e.found:
                    return e.found
            for e in [e for e in es if not e.dead and not e.proc]:
                if not pending:                                  # 做完的一方分擔另一方剩下的
                    busy = [x for x in es if x.proc and x.end - x.pos > SPACE // 25]
                    if not busy:
                        continue
                    x = busy[0]
                    x.stop()
                    a, b = x.pos, x.end
                    share = gshare if x.name == "GPU" else 1 - gshare
                    mid = a + int((b - a) * share)
                    x.start([a, mid], extra)
                    pending.append([mid, b])
                e.start(pending.pop(0), extra)
            running = [e for e in es if e.proc]
            left = sum(e.end - e.pos for e in running) + sum(b - a for a, b in pending)
            if not running and not pending:
                return None
            now = time.time()
            left0 = left if left0 is None else left0
            rate = (left0 - left) / max(now - t0, 1)
            self.state = {"status": "running", "batch": cfg["batch"], "phase": phase,
                          "percent": round(100 * (1 - left / total), 2),
                          "eta": int(left / rate) if rate > 0 and now - t0 > 20 else None,
                          "engines": [{"name": e.name, "line": e.last} for e in running]}
            if now - saved_at > 10 or self.quit.is_set():
                saved_at = now
                ranges = [[e.pos, e.end] for e in running] + pending
                try:
                    state_file.write_text(json.dumps({"key": key, "phase": phase, "ranges": ranges}), "utf-8")
                except OSError:
                    pass                                         # 磁碟滿時仍繼續掃
            if self.quit.wait(1):
                return None


SCAN = Scan()


# ---------------------------------------------------------------- 查詢與路線
def query(args, batch_name=None, text=None, max_dist=20000):
    exe = engines()["CPU"]
    d = work_dir(batch_name or "query")
    targets = TARGETS.read_text("utf-8-sig") if TARGETS.exists() else ""
    (d / "query.txt").write_text((text or "池: 新\n") + targets, "utf-8")
    r = subprocess.run([str(exe), "query.txt", "--max", str(max_dist)] + [str(a) for a in args],
                       cwd=d, capture_output=True, timeout=120, **NOWINDOW)
    out = r.stdout.decode("utf-8", "replace")
    if r.returncode:
        raise ValueError(out.strip()[-500:] or "查詢失敗")
    return [l.split("|") for l in out.splitlines() if "|" in l]


def parse_seed(s):
    v = int(str(s), 16)
    if not 0 <= v < SPACE:
        raise ValueError("種子格式不對")
    return "0x%08X" % v


def relic(row):
    return {"pool": "舊" if row[1] == "1" else "新", "pos": int(row[2]), "color": row[3], "affixes": row[4:7]}


def plan(cur, target):
    """已驗證：R1/L1 每下 141（全解鎖）；每顆大原石 4；買完關掉結果畫面等於再翻一次。
    看板有 4 頁，翻頁數必須是偶數才能回到有原石的同一頁。
    回傳 (翻頁次數, 每批購買顆數)；到不了回傳 None。"""
    dist = target - cur
    if dist < 0:
        return None
    step = flip_cost()
    for m in range(min(dist // 4, 3 * step) + 1):
        if (dist - 4 * m) % step:
            continue
        rest = dist - 4 * m
        if rest < 0:
            break
        batches = math.ceil(m / 10)
        flips = rest // step - batches
        if flips % 2:                                            # 多分一批，湊成偶數
            batches, flips = batches + 1, flips - 1
        if flips >= 0 and batches <= m:
            sizes = [m // batches + (k < m % batches) for k in range(batches)] if batches else []
            return flips, sizes
    return None


MAX_JAR = 30


def options(cur, target):
    """可行走法：開關小壺越多次，通常要買的原石越少。只留下「多開小壺真的比較省」的。"""
    out, best = [], None
    for jar in range(MAX_JAR + 1):
        start = cur + (jar * jar_cost() + flip_cost() if jar else 0)     # 開完小壺要重新打開看板
        p = plan(start, target) if start <= target else None
        if not p:
            continue
        cost = (sum(p[1]) + 1) * 5
        if best is None or cost < best:
            best = cost
            out.append({"jar": jar, "flips": p[0], "relics": cost // 5, "cost": cost})
    return out


def pick(opts):
    """預設走法：開一次小壺的麻煩大約抵 4 王之證。"""
    return min(opts, key=lambda o: o["cost"] + 4 * o["jar"]) if opts else None


def route(seed, cur, target, pool, jar=None):
    opts = options(cur, target)
    if not opts:
        raise ValueError("這個目標太近或已經過了，開小壺也到不了，請選下一個")
    if jar is None:
        jar = pick(opts)["jar"]
    begin, step = cur, flip_cost()
    if jar:
        cur += jar * jar_cost() + step
    p = plan(cur, target)
    if p is None:
        raise ValueError("這種走法到不了，請選別的")
    flips, sizes = p
    # 長路線拆成幾段，中間用購買來核對；最後一次翻頁之後一定留一批核對
    parts = max(1, min(len(sizes), math.ceil(flips / 200)))
    chunk = flips // parts // 4 * 4
    presses = [chunk] * (parts - 1) + [flips - chunk * (parts - 1)]
    pos, steps = cur, [{"type": "jar", "count": jar}] if jar else []
    for k in range(max(len(sizes), parts)):
        if k < parts and presses[k]:
            pos += presses[k] * step
            steps.append({"type": "press", "count": presses[k]})
        if k < len(sizes):
            steps.append({"type": "buy", "count": sizes[k], "at": [pos + 4 * i for i in range(min(sizes[k], 2))]})
            pos += 4 * sizes[k] + step
    assert pos == target
    steps.append({"type": "final", "count": 1, "at": [target]})
    rows = query(["--dump", seed, 1 if pool == "舊" else 0] + [x for s in steps for x in s.get("at", [])])
    shown = {int(r[2]): relic(r) for r in rows}
    for s in steps:
        s["expect"] = [shown[x] for x in s.pop("at", [])]
    n = sum(sizes) + 1
    return {"steps": steps, "pool": pool, "relics": n, "cost": n * 5, "jar": jar, "options": opts,
            "from": begin, "next": target + 4 + step}


# ---------------------------------------------------------------- 深夜（暗淡情景）：全程用暗痕
def cli_call(fn, *args, **kw):
    """cli.py 用 sys.exit 回報錯誤，這裡轉成一般例外。"""
    try:
        return fn(*args, **kw)
    except SystemExit as e:
        raise ValueError(str(e)) from None


def deep_text(relics):
    known, rows = DEEP["強"] + DEEP["弱"], []
    for r in relics:
        a = [x for x in r["affixes"] if x]
        if r["color"] not in COLORS or not a:
            raise ValueError("有遺物沒有選顏色或沒有詞條")
        for x in a:
            if x not in known:
                raise ValueError(f"深夜詞條清單裡沒有「{x}」，請從下拉選單選")
        rows.append(" | ".join([r["color"], r.get("shape") or "-"] + a))
    return "池: 深夜\n" + "\n".join(rows) + "\n"


class DeepScan:
    def __init__(self):
        self.thread, self.quit, self.proc = None, threading.Event(), None
        self.state, self.user, self.draft = {"status": "idle"}, ME, None

    def running(self):
        return bool(self.thread and self.thread.is_alive())

    def start(self, relics):
        if self.running() or SCAN.running():
            raise ValueError("已經在掃描中，請先暫停")
        if len(relics) < 3:
            raise ValueError("至少要 3 顆，建議 5 顆")
        text = deep_text(relics)
        user_dir().mkdir(parents=True, exist_ok=True)
        DEEP_INPUT.write_text(json.dumps(relics, ensure_ascii=False), "utf-8")
        self.user = getattr(CTX, "user", ME)
        self.quit.clear()
        self.state = {"status": "building"}
        self.thread = threading.Thread(target=self.run, args=(text, len(relics)), daemon=True)
        self.thread.start()

    def stop(self):
        self.quit.set()
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
        if self.thread:
            self.thread.join(20)

    def run(self, text, count):
        CTX.user = self.user
        try:
            exe = cli_call(cli.build, "scan_deep")
            d = work_dir("深夜")
            (d / "input.txt").write_text(text, "utf-8")
            hot, rest = cli.chunks()
            todo, mark = hot + rest, d / "progress.json"
            try:
                saved = json.loads(mark.read_text("utf-8"))
                i = saved["done"] if saved["text"] == text else 0
            except (OSError, ValueError, KeyError):
                i = 0
            if MAC:
                subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
            first, t0 = i, time.time()
            while i < len(todo):
                in_hot = i < len(hot)
                done, total = (i, len(hot)) if in_hot else (i - len(hot), len(rest))
                rate = (i - first) / (time.time() - t0) if i > first else 0
                self.state = {"status": "running", "phase": "常見範圍" if in_hot else "其他範圍",
                              "percent": round(100 * done / total, 1), "eta": int((total - done) / rate) if rate else None}
                if self.quit.is_set():
                    break
                a, b = todo[i]
                self.proc = subprocess.Popen([exe, "input.txt", str(a), str(b), *map(str, cli.WINDOW)], cwd=d,
                                             stdout=subprocess.PIPE, **NOWINDOW)
                out = self.proc.communicate()[0].decode("utf-8", "replace")
                if self.quit.is_set():
                    break
                hits = [l.split()[1:] for l in out.splitlines() if l.startswith("FOUND")]
                if hits:
                    seed, pos, after = hits[0]
                    mark.unlink(missing_ok=True)
                    rec = {"time": time.strftime("%Y-%m-%d %H:%M"), "batch": "深夜 %d 顆" % count, "seed": seed, "first": int(pos),
                           "after": int(after), "now": int(after) + jar_cost(), "deep": True}
                    HISTORY.write_text(json.dumps(history() + [rec], ensure_ascii=False, indent=1), "utf-8")
                    self.state = {"status": "found", "many": len(hits) > 1, **rec}
                    return
                if "NONE" not in out:
                    raise RuntimeError(out.strip()[-300:] or "掃描程式沒有回應")
                i += 1
                mark.write_text(json.dumps({"text": text, "done": i}, ensure_ascii=False), "utf-8")
            if self.quit.is_set():
                self.state = {"status": "paused"}
            else:
                mark.unlink(missing_ok=True)
                self.state = {"status": "notfound"}
        except Exception as e:                                   # 顯示在畫面上
            self.state = {"status": "error", "message": str(e)}


DEEP_SCAN = DeepScan()


def read_json(path, default):
    try:
        return json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return default


def with_jar(seed, pos, far, hits):
    """加上小壺普通情景原石（600 暗痕）買得到的目標；和收藏家同一顆時只留小壺的。"""
    rows = [t for t in ([x for x in r if x] for r in load_targets()) if t]
    if not rows:
        return hits
    d = work_dir("小壺目標")
    (d / "targets.txt").write_text("".join("目標 | 任意 | %s\n" % " | ".join(t) for t in rows[:64]), "utf-8")
    code, out = cli.run([cli_call(cli.build, "find"), seed, pos, far, d / "targets.txt"])
    if code:
        raise ValueError(out.strip()[-300:])
    jar = {}
    for r in (l.split("|") for l in out.splitlines()):
        if r[0] == "HIT" and r[2] == "壺":
            jar[int(r[3])] = {"pool": "小壺", "pos": int(r[3]), "color": r[4], "affixes": r[5:]}
    keep = [h for h in hits if not (h["pool"] == "新" and len(jar.get(h["pos"], {}).get("affixes", [])) == 3)]
    return sorted(keep + list(jar.values()), key=lambda h: h["pos"])


def deep_find(seed, pos, far):
    if not 1 <= far <= 5000000:
        raise ValueError("「往後找」要在 1 到 5,000,000 之間")
    rows = read_json(DEEP_TARGETS, [])
    if not rows:
        raise ValueError("還沒有深夜目標，請先新增並儲存")
    lines = []
    for t in rows:
        bad = " | 不要: " + ", ".join(t["bad"]) if t["bad"] else ""
        lines.append("深夜 | %s | %s%s" % ("".join(t["colors"]) or "任意", " | ".join(t["affixes"]), bad))
    d = work_dir("深夜")
    (d / "targets.txt").write_text("\n".join(lines) + "\n", "utf-8")
    code, out = cli.run([cli_call(cli.build, "deep"), "find", seed, pos, far, d / "targets.txt"])
    if code:
        raise ValueError(out.strip()[-300:])
    hits = [r for r in (l.split("|") for l in out.splitlines()) if r[0] == "HIT"]
    return {"total": len(hits), "hits": [{"no": int(r[1]), "shop": "收藏家" if r[2] == "收藏家" else "小壺", "pos": int(r[3]), "size": r[4],
                                          "color": r[5], "shape": r[6], "text": r[7]} for r in hits[:80]]}


def murk_route(seed, cur, kind, target, in_jar):
    r = cli_call(cli.murk_route, seed, cur, kind, target, flip_cost(), jar_cost(), 15, in_jar)
    if not r:
        raise ValueError("這個目標太近或已經過了，請選下一個")
    return r


# ---------------------------------------------------------------- 照片辨識與手機
DEEP_DRAFTS = {}                         # 深夜分頁的，同上
DRAFTS = {}                              # 每個使用者最近一次辨識結果，讓電腦和手機看到同一份


def ocr_tool():
    if not MAC:
        raise RuntimeError("照片辨識目前只支援 Mac")
    exe, src = BIN / "ocr", CORE / "ocr.m"
    if not exe.exists() or exe.stat().st_mtime < src.stat().st_mtime:
        BIN.mkdir(exist_ok=True)
        r = subprocess.run(["clang", "-O2", "-fobjc-arc", "-framework", "Foundation", "-framework", "Vision",
                            str(src), "-o", str(exe)], capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError("照片辨識編譯失敗：\n" + r.stderr[-1500:])
    return exe


OCR_LOCK = threading.Lock()


def read_photo(data, deep=False):
    WORK.mkdir(exist_ok=True)
    pic = WORK / ("photo-%s.jpg" % secrets.token_hex(6))
    try:
        pic.write_bytes(data)
        with OCR_LOCK:
            r = subprocess.run([str(ocr_tool()), str(ROOT / "data" / ("深夜詞條.txt" if deep else "詞條清單.txt")), str(pic)],
                               capture_output=True, timeout=60)
        if r.returncode:
            raise RuntimeError("照片辨識失敗：" + r.stderr.decode("utf-8", "replace")[-300:])
    finally:
        pic.unlink(missing_ok=True)
    lines = []
    for row in r.stdout.decode("utf-8", "replace").splitlines():
        p = row.split("\t")
        if len(p) == 5:
            lines.append((p[0], *map(float, p[1:])))
    return ocr.parse_deep(lines, DEEP_MATCHER, CURSE_MATCHER) if deep else ocr.parse(lines, MATCHER)


def next_name():
    day = time.strftime("%m%d")
    used = {p.stem for p in BATCHES.glob("*.txt")}
    n = 1
    while f"{day}-{n}" in used:
        n += 1
    return f"{day}-{n}"


class Phone:
    """只在使用者開啟後，才對區域網路開放；網址含隨機密鑰。"""
    server = None

    @classmethod
    def config(cls):
        try:
            return json.loads(PHONE.read_text("utf-8"))
        except (OSError, ValueError):
            return {"key": secrets.token_urlsafe(16), "on": False}

    @classmethod
    def start(cls):
        c = cls.config()
        if not cls.server:
            cls.server = ThreadingHTTPServer(("0.0.0.0", 8766), PhoneHandler)
            cls.server.key = c["key"]
            threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        c["on"] = True
        USER.mkdir(exist_ok=True)
        PHONE.write_text(json.dumps(c), "utf-8")
        return cls.info()

    @classmethod
    def stop(cls):
        if cls.server:
            cls.server.shutdown()
            cls.server.server_close()
            cls.server = None
        PHONE.write_text(json.dumps({"key": secrets.token_urlsafe(16), "on": False}), "utf-8")   # 舊網址失效
        return cls.info()

    @classmethod
    def info(cls):
        if not cls.server:
            return {"on": False}
        hosts = []
        if MAC:
            r = subprocess.run(["scutil", "--get", "LocalHostName"], capture_output=True, text=True)
            if r.stdout.strip():
                hosts.append(r.stdout.strip() + ".local")
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("192.0.2.1", 9))              # 不會送出封包，只用來查本機 IP
                hosts.append(s.getsockname()[0])
        except OSError:
            pass
        return {"on": True, "urls": [f"http://{h}:8766/{cls.server.key}/" for h in hosts]}


# ---------------------------------------------------------------- HTTP
def api(path, q):
    pick_user(q.get("user"))
    draft = DRAFTS.setdefault(CTX.user, {"id": 0, "relics": []})
    if path == "init":
        BATCHES.mkdir(parents=True, exist_ok=True)
        return {"names": NAMES, "batches": [p.stem for p in sorted(BATCHES.glob("*.txt"), key=lambda p: p.stat().st_mtime)],
                "targets": load_targets(), "history": history(), "windows": WINDOWS, "next": next_name(), "ocr": MAC,
                "users": users(), "flip": flip_cost(), "jar": jar_cost()}
    if path == "state":
        return {**SCAN.state, "user": SCAN.user, "draft": draft["id"]}
    if path == "batch/load":
        return parse_batch((BATCHES / (safe_name(q["name"]) + ".txt")).read_text("utf-8-sig"))
    if path == "batch/parse":
        return parse_batch(str(q["text"]))
    if path == "batch/save":
        name = safe_name(q["name"])
        BATCHES.mkdir(parents=True, exist_ok=True)
        (BATCHES / (name + ".txt")).write_text(batch_text(q["pool"], q["relics"]), "utf-8")
        return {"name": name}
    if path == "targets/save":
        save_targets(q["rows"])
        return {}
    if path == "scan/start":
        SCAN.start(q)
        return {}
    if path == "scan/stop":
        SCAN.stop()
        return {}
    if path == "hits":
        far = int(q["max"])
        if not 1 <= far <= 1000000:
            raise ValueError("「往後找」要在 1 到 1,000,000 之間")
        rows = query(["--hits", parse_seed(q["seed"]), int(q["pos"])], max_dist=far)
        hits = [relic(r) for r in rows if r[0] == "HIT"]
        hits = with_jar(parse_seed(q["seed"]), int(q["pos"]), far, hits)
        for h in [h for h in hits[:60] if h["pool"] != "小壺"]:
            h["best"] = pick(options(int(q["pos"]), h["pos"]))
        return {"hits": hits}
    if path == "route":
        return route(parse_seed(q["seed"]), int(q["pos"]), int(q["target"]), q["pool"], q.get("jar"))
    if path == "locate":
        text = batch_text("新", q["relics"])
        rows = query(["--locate", parse_seed(q["seed"]), int(q["from"]), 1000000], text=text)
        return {"found": [{"pool": "舊" if r[1] == "1" else "新", "pos": int(r[2]),
                           "next": int(r[2]) + 4 * max(len(q["relics"]), int(q.get("bought") or 0))} for r in rows if r[0] == "AT"][:20]}
    if path == "ocr":
        data = base64.b64decode(q["image"])
        if not data.startswith(b"\xff\xd8"):
            raise ValueError("只接受 JPEG 照片")
        return read_photo(data, bool(q.get("deep")))
    deep_draft = DEEP_DRAFTS.setdefault(CTX.user, {"id": 0, "relics": []})
    if path == "deep/draft":                 # 有 relics 就存，沒有就讀
        if "relics" in q:
            deep_draft.update(id=deep_draft["id"] + 1, relics=q["relics"][:30])
        return deep_draft
    if path == "deep/init":
        return {"names": DEEP["強"] + DEEP["弱"], "strong": DEEP["強"], "curses": DEEP["負"], "targets": read_json(DEEP_TARGETS, []),
                "relics": deep_draft["relics"] or read_json(DEEP_INPUT, []), "draft": deep_draft["id"],
                "old": not deep_draft["relics"], "windows": WINDOWS}
    if path == "deep/targets":
        rows = []
        for t in q["rows"]:
            a = [x for x in t["affixes"] if x]
            for x in a:
                if x not in DEEP["強"] + DEEP["弱"]:
                    raise ValueError(f"深夜詞條清單裡沒有「{x}」，請從下拉選單選")
            if a:
                rows.append({"affixes": a[:3], "colors": [c for c in t["colors"] if c in COLORS], "bad": [b for b in t["bad"] if b in DEEP["負"]]})
        user_dir().mkdir(parents=True, exist_ok=True)
        DEEP_TARGETS.write_text(json.dumps(rows, ensure_ascii=False), "utf-8")
        return {}
    if path == "deep/scan":
        DEEP_SCAN.start(q["relics"])
        DEEP_SCAN.draft = deep_draft["id"]
        return {}
    if path == "deep/stop":
        DEEP_SCAN.stop()
        return {}
    if path == "deep/state":
        return {**DEEP_SCAN.state, "user": DEEP_SCAN.user, "draft": deep_draft["id"], "scanned": DEEP_SCAN.draft}
    if path == "deep/find":
        return deep_find(parse_seed(q["seed"]), int(q["pos"]), int(q["max"]))
    if path == "murk/route":
        if q["kind"] not in cli.KINDS:
            raise ValueError("未知的目標種類")
        return murk_route(parse_seed(q["seed"]), int(q["pos"]), q["kind"], int(q["target"]), bool(q.get("in_jar")))
    if path == "deep/locate":
        d = work_dir("深夜")
        if q.get("kind") == "普通":
            rows = [[r["color"]] + [x for x in r["affixes"] if x] for r in q["relics"]]
            for r in rows:
                if r[0] not in COLORS or len(r) < 2 or any(x not in NAMES for x in r[1:]):
                    raise ValueError("顏色或詞條沒填好，請從下拉選單選")
            if not rows:
                raise ValueError("請至少輸入 1 顆")
            (d / "locate.txt").write_text("\n".join(" | ".join(r) for r in rows) + "\n", "utf-8")
            _, out = cli.run([cli_call(cli.build, "jar"), "locate", parse_seed(q["seed"]), max(0, int(q["from"])), int(q["from"]) + 2000000, d / "locate.txt"])
            return {"found": [{"shop": "小壺", "pos": int(l.split()[2]), "next": int(l.split()[3]) + jar_cost()}
                              for l in out.splitlines() if l.startswith("AT")][:20]}
        (d / "locate.txt").write_text(deep_text(q["relics"]), "utf-8")
        _, out = cli.run([cli_call(cli.build, "scan_deep"), d / "locate.txt", "locate", parse_seed(q["seed"]), max(0, int(q["from"])), int(q["from"]) + 2000000])
        return {"found": [{"shop": "小壺" if w == "jar" else "收藏家", "pos": int(p), "next": int(e) + (jar_cost() if w == "jar" else flip_cost())}
                          for w, p, e in (l.split()[1:] for l in out.splitlines() if l.startswith("AT"))]}
    if path == "draft/set":
        draft.update(id=draft["id"] + 1, relics=q["relics"][:30])
        return {"id": draft["id"]}
    if path == "draft/get":
        return draft
    if path == "user/add":
        return add_user(q["name"])
    if path == "flip/save":
        flip, jar = int(q["flip"]), int(q["jar"])
        if not (3 <= flip <= 300 and 1 <= jar <= 300):
            raise ValueError("數字不合理，全部解鎖時看板是 141、小壺是 69")
        SETTINGS.write_text(json.dumps({"flip": flip, "jar": jar}), "utf-8")
        return {}
    raise ValueError("未知的功能")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, code, body, kind="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def local(self):
        return self.headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost")

    def do_GET(self):
        if self.local() and self.path == "/qrcode.js":
            return self.reply(200, (ROOT / "data" / "qrcode.js").read_bytes(), "text/javascript")
        if not self.local() or self.path != "/":
            return self.reply(404, b"{}")
        self.page()

    def page(self):
        page = (ROOT / "ui.html").read_text("utf-8").replace("__TOKEN__", TOKEN)
        self.reply(200, page.encode("utf-8"), "text/html")

    def do_POST(self):
        if not self.local() or self.headers.get("X-Token") != TOKEN:
            return self.reply(403, b"{}")
        try:
            size = int(self.headers.get("Content-Length", 0))
            if size > 20_000_000:
                raise ValueError("檔案太大")
            q = json.loads(self.rfile.read(size) or b"{}")
            path = self.path.removeprefix("/api/")
            if path in ("quit", "phone/start", "phone/stop", "phone/info") and isinstance(self, PhoneHandler):
                raise ValueError("這個功能只能在電腦上使用")
            if path.startswith("phone/"):
                out = {"phone/start": Phone.start, "phone/stop": Phone.stop, "phone/info": Phone.info}[path]()
                return self.reply(200, json.dumps(out).encode())
            if path == "quit":
                SCAN.stop()
                DEEP_SCAN.stop()
                self.reply(200, b"{}")
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return
            self.reply(200, json.dumps(api(path, q), ensure_ascii=False).encode("utf-8"))
        except Exception as e:
            self.reply(400, json.dumps({"error": str(e)}, ensure_ascii=False).encode("utf-8"))


class PhoneHandler(Handler):
    """手機用：頁面要有正確密鑰，之後的請求靠頁面內的 TOKEN。"""

    def local(self):
        return True

    def do_GET(self):
        base = "/" + self.server.key + "/"
        if self.path == base:
            return self.page()
        if self.path == base + "icon.png":
            return self.reply(200, (ROOT / "data" / "icon.png").read_bytes(), "image/png")
        self.reply(404, b"{}")


def other_copy(url="http://127.0.0.1:8765/"):
    """已經開著一份時：掃描中就回傳 True 沿用那一份；沒在掃描就請它結束，改用這一份。"""
    def ask(path=None, token=""):
        q = urllib.request.Request(url + ("api/" + path if path else ""), data=b"{}" if path else None, headers={"X-Token": token})
        return urllib.request.build_opener(urllib.request.ProxyHandler({})).open(q, timeout=5).read().decode("utf-8")
    try:
        found = re.search(r'TOKEN="([^"]+)"', ask())
        if not found:
            return False
        for path in ("state", "deep/state"):
            if json.loads(ask(path, found[1]))["status"] in ("running", "building"):
                return True
        ask("quit", found[1])
        time.sleep(2)
    except (OSError, ValueError, KeyError):
        pass
    return False


def main():
    if other_copy():
        print("程式已經開著，而且正在掃描，直接打開原本那一份。")
        if "--no-browser" not in sys.argv:
            webbrowser.open("http://127.0.0.1:8765/")
        return
    if Phone.config().get("on"):
        try:
            Phone.start()
        except OSError as e:
            print("手機連線沒有開啟：", e)
    try:
        server = ThreadingHTTPServer(("127.0.0.1", 8765), Handler)
    except OSError:
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    url = "http://127.0.0.1:%d/" % server.server_address[1]
    print("介面網址：", url, "\n關掉這個視窗會停止掃描。")
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        SCAN.stop()


if __name__ == "__main__":
    main()
