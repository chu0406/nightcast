#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Nightcast，黑夜君臨遺物預測工具：本機網頁介面。平常只開在 127.0.0.1；開啟「連接手機」後，同一個 Wi-Fi 的手機
可用含密鑰的網址連入。不連外網。"""
import base64, json, os, platform, re, secrets, select, socket, subprocess, sys, threading, time, urllib.request, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import cli
import murk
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
DEEP_TARGETS, WISH, SESSION = map(UserPath, ("深夜目標.json", "願望.json", "進度.json"))
WINDOWS, MAC = os.name == "nt", platform.system() == "Darwin"
SPACE = 1 << 32
COLORS = ["紅", "藍", "黃", "綠"]
NAMES = [l.strip() for l in (ROOT / "data" / "詞條清單.txt").read_text("utf-8").splitlines() if l.strip()]
NAMES = list(dict.fromkeys(NAMES))
TOKEN = secrets.token_hex(16)
PHONE = USER / "手機.json"
DEEP = {}                                # 深夜詞條：強、弱、負
for _l in (ROOT / "data" / "深夜詞條.txt").read_text("utf-8").splitlines():
    if _l.startswith("# "):
        _k = DEEP.setdefault(_l[2], [])
    elif _l.strip():
        _k.append(_l.strip())
KNOWN = {"普通": NAMES, "深夜": list(dict.fromkeys(DEEP["強"] + DEEP["弱"]))}
MATCHERS, CURSES, NO_CURSE = {k: ocr.Matcher(v) for k, v in KNOWN.items()}, ocr.Matcher(DEEP["負"]), ocr.Matcher([])
RULES = cli.rules()
NOWINDOW = {"creationflags": 0x08000000} if WINDOWS else {}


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


def kind_of(source):
    if source not in cli.SOURCES:
        raise ValueError("請選這幾顆是在哪裡買的")
    return "深夜" if "深夜" in source else "普通"


def relic_text(source, relics):
    """檢查並轉成 core/scan.c 讀的格式。"""
    kind, rows = kind_of(source), []
    for i, r in enumerate(relics, 1):
        a = [x for x in r["affixes"] if x]
        if r["color"] not in COLORS or not a:
            raise ValueError("第 %d 顆沒有選顏色或沒有詞條" % i)
        a = [resolve(x) if kind == "普通" else x for x in a]
        for x in a:
            if x not in KNOWN[kind]:
                raise ValueError("第 %d 顆的「%s」不在%s詞條清單裡，請從下拉選單選" % (i, x, kind))
        if source.startswith("收藏家") and len(a) != 3:
            raise ValueError("第 %d 顆只有 %d 條詞條，收藏家的一定有 3 條" % (i, len(a)))
        rows.append(" | ".join([r["color"]] + a))
    return "\n".join(rows) + "\n"


def load_batch(name):
    text = (BATCHES / (safe_name(name) + ".txt")).read_text("utf-8-sig")
    relics = []
    for line in text.splitlines():
        p = [x.strip() for x in line.split("|")]
        if len(p) > 1 and p[0] in COLORS:
            relics.append({"color": p[0], "affixes": [resolve(a) for a in p[1:]]})
    return {"source": cli.source_of(text), "relics": relics}


def read_json(path, default):
    try:
        text = path.read_text("utf-8")
        for old, new in ocr.RENAMED.items():
            text = text.replace(old, new)
        return json.loads(text)
    except (OSError, ValueError):
        return default


def write_json(path, data):
    user_dir().mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")


def load_wish():
    """想要的遺物。第一次使用時，把舊版的兩份目標清單（目標.txt、深夜目標.json）轉過來，舊檔保留。"""
    w = read_json(WISH, None)
    if w is not None:
        return w
    goals = []
    if TARGETS.exists():
        for line in TARGETS.read_text("utf-8-sig").splitlines():
            p = [x.strip() for x in line.split("|")]
            if p[0] == "目標" and len(p) > 1:
                goals.append({"kind": "普通", "slots": [[resolve(a)] for a in p[1:4]], "colors": [], "bad": []})
    deep = read_json(DEEP_TARGETS, [])
    common = [b for b in DEEP["負"] if deep and all(b in t["bad"] for t in deep)]       # 每個目標都不要的，變成共用
    for t in deep:
        colors = [] if len(t["colors"]) == 4 else t["colors"]
        goals.append({"kind": "深夜", "slots": [[a] for a in t["affixes"]], "colors": colors, "bad": [b for b in t["bad"] if b not in common]})
    return {"bad": common, "goals": goals} if goals else None      # 第一次使用：畫面會放一個範例


def save_wish(w):
    goals = []
    for i, g in enumerate(w["goals"], 1):
        if g["kind"] not in KNOWN:
            raise ValueError("未知的種類")
        slots = [[a for a in s if a][:8] for s in g["slots"]]
        slots = [s for s in slots if s][:3]
        for a in (a for s in slots for a in s):
            if a not in KNOWN[g["kind"]]:
                raise ValueError("%s詞條清單裡沒有「%s」，請從下拉選單選" % (g["kind"], a))
        if slots:
            goals.append({"kind": g["kind"], "slots": slots, "colors": [c for c in COLORS if c in g["colors"]], "bad": [b for b in DEEP["負"] if b in g["bad"]], **({"off": True} if g.get("off") else {})})
    if len(goals) > 60:
        raise ValueError("最多 60 個目標")
    w = {"bad": [b for b in DEEP["負"] if b in w["bad"]], "goals": goals}
    write_json(WISH, w)
    return w


def users():
    more = sorted(p.name for p in OTHERS.iterdir() if p.is_dir()) if OTHERS.exists() else []
    return [ME] + more


def pick_user(name):
    name = name or ME
    if name not in users():
        raise ValueError(f"找不到使用者「{name}」")
    CTX.user = name


def add_user(name):
    """新增使用者：想要的清單先複製目前使用者的，其餘空白。"""
    name, wish = safe_name(name), load_wish()
    if name in users():
        raise ValueError("已經有這個名字")
    CTX.user = name
    if wish:
        write_json(WISH, wish)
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


def history():
    return read_json(HISTORY, [])


def work_dir(batch):
    d = WORK / safe_name(batch).encode("utf-8").hex()[:60]
    if getattr(CTX, "user", ME) != ME:
        d = WORK / ("u-" + CTX.user.encode("utf-8").hex()[:40]) / d.name
    d.mkdir(parents=True, exist_ok=True)
    return d


def parse_seed(s):
    try:
        v = int(str(s).strip(), 16)
    except ValueError:
        v = -1
    if not 0 <= v < SPACE:
        raise ValueError("種子格式不對，應該像 0x1234ABCD")
    return "0x%08X" % v


def cli_call(fn, *args, **kw):
    """cli.py 用 sys.exit 回報錯誤，這裡轉成一般例外。"""
    try:
        return fn(*args, **kw)
    except SystemExit as e:
        raise ValueError(str(e)) from None


# ---------------------------------------------------------------- 找種子
def last_start():
    """上一次「開遊戲後第一次購買」的起點，換算成收藏家看板的位置。同一份存檔幾乎不變，只在換裝備時小幅變動。"""
    for h in reversed(history()):
        if h.get("odd"):
            continue
        in_jar = h.get("deep") or str(h.get("source", "")).startswith("小壺")
        return h["first"] + (flip_cost() - jar_cost() if in_jar else 0)
    return None


def mac_tool(name, *frameworks):
    """編譯 core/ 裡只有 Mac 能用的工具（.m），回傳執行檔。"""
    exe = BIN / name
    mark, key, fresh = cli.stamp(exe)
    if not fresh:
        BIN.mkdir(exist_ok=True)
        r = subprocess.run(["clang", "-O3", "-fobjc-arc", *(x for f in frameworks for x in ("-framework", f)), str(CORE / (name + ".m")), "-o", str(exe)],
                           capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError("編譯失敗：\n" + r.stderr[-1500:])
        mark.write_text(key)
    return exe


class NoGPU(Exception):
    """顯示卡不能用或比處理器慢，改用處理器。"""


def speed_text(speed):
    return "每秒 %s 萬個" % format(round(speed / 1e4), ",")


class Scan:
    gpu_ok = MAC                     # 這次開程式期間，顯示卡能不能用

    def __init__(self):
        self.thread, self.quit, self.proc = None, threading.Event(), None
        self.state, self.user, self.draft = {"status": "idle"}, ME, None

    def running(self):
        return bool(self.thread and self.thread.is_alive())

    def start(self, source, relics, odd, stock=None):
        """odd：開遊戲後先做過別的事，起點不在平常的位置。"""
        if self.running():
            raise ValueError("已經在掃描中，請先暫停")
        if len(relics) < 3:
            raise ValueError("至少要 3 顆")
        text = relic_text(source, relics)
        full = "池: %s\n%s" % ({"收藏家新": "新", "收藏家舊": "舊"}.get(source, source), text)
        BATCHES.mkdir(parents=True, exist_ok=True)
        name = next((p.stem for p in BATCHES.glob("*.txt") if p.read_text("utf-8-sig") == full), None) or next_name()
        (BATCHES / (name + ".txt")).write_text(full, "utf-8")
        self.user = getattr(CTX, "user", ME)
        self.quit.clear()
        self.state = {"status": "building"}
        self.thread = threading.Thread(target=self.run, args=(source, text, name, last_start(), odd, stock), daemon=True)
        self.thread.start()

    def stop(self):
        self.quit.set()
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
        if self.thread:
            self.thread.join(20)

    @staticmethod
    def cpu_plan(source, near, odd, stock):
        """處理器的掃描順序：[(說明, 起點範圍, 種子範圍, 這一段第幾塊, 這一段共幾塊)]。起點範圍小比較快，所以先掃最常見的起點。"""
        phases = []
        if odd:
            phases = [("更大範圍", (0, 9000))]
        else:
            if near:
                x = near - (flip_cost() - jar_cost() if source.startswith("小壺") else 0)
                phases.append(("上次的起點附近", (max(0, x - 60), x + 60)))
            if not near and stock is not None and stock < cli.FEW:
                phases.append(("前面的起點", cli.low(stock)))              # 倉庫少：先找前面
            phases += [("常見的起點", cli.WINDOW), ("更大範圍", cli.wide(stock))]
        hot, rest = cli.chunks()
        wide = phases[-1]                                    # 先用平常的起點掃完所有種子，最後才放寬起點
        todo = [(p, w, c, k, len(hot)) for p, w in (phases[:-1] or phases) for k, c in enumerate(hot)]
        few = phases[0][0] == "前面的起點"
        if len(phases) > 1 and not few:
            todo += [("前面的起點", cli.LOW, c, k, len(hot)) for k, c in enumerate(hot)]
        for usual in ([phases[0], phases[1]] if few else [(phases[:-1] or phases)[-1]]):
            todo += [("其餘種子", usual[1], c, k, len(rest)) for k, c in enumerate(rest)]
        if len(phases) > 1:
            todo += [(wide[0], wide[1], c, k, len(hot) + len(rest)) for k, c in enumerate(hot + rest)]
        return todo

    @staticmethod
    def gpu_plan(near, odd, stock):
        """顯示卡的掃描順序，格式同 cpu_plan。起點範圍大小幾乎不影響速度，所以一次掃完（和網頁版的 plan 相同）。"""
        hot, rest = cli.chunks()
        reach = 5000 if stock is None else cli.reach(stock)
        if near:
            reach = max(reach, near + 60)
        far = max(cli.WIDE[1], reach)
        parts = [("常見的種子", (0, 9000), hot), ("其他種子", (0, 9000), rest)] if odd else (
            [("常見的種子", (0, reach), hot)] + ([("常見的種子，更後面的起點", (reach - 10, far), hot)] if reach < far else []) + [("其他種子", (0, far), rest)])
        return [(p, w, c, k, len(part)) for p, w, part in parts for k, c in enumerate(part)]

    def open_gpu(self, source, d):
        """開啟顯示卡程式，回傳處理器估計每秒幾個；不能用就丟 NoGPU。"""
        try:
            exe = mac_tool("gpu", "Foundation", "Metal")
        except (OSError, RuntimeError) as e:
            raise NoGPU(str(e)) from None
        self.proc = subprocess.Popen([str(exe), source, "input.txt"], cwd=d, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        out = ""
        for line in self.proc.stdout:
            line = line.decode("utf-8", "replace")
            if line.startswith("READY"):
                return float(line.split()[1])
            out += line
            if line.startswith("BITS"):
                cli_call(cli.scan_result, line + "NONE")         # 線索太少就說明原因
        raise NoGPU(out.strip() or "顯示卡程式沒有回應")

    def gpu_chunk(self, a, b, window):
        """掃一段，回傳和 core/scan.c 相同格式的輸出。"""
        try:
            self.proc.stdin.write(b"%d %d %d %d\n" % (a, b, *window))
            self.proc.stdin.flush()
        except OSError:
            raise NoGPU("顯示卡程式中斷") from None
        out = ""
        for line in self.proc.stdout:
            line = line.decode("utf-8", "replace")
            if line.startswith("END"):
                return out or "NONE"
            out += line
        raise NoGPU(out.strip() or "顯示卡程式中斷")

    def close_proc(self):
        p = self.proc
        if p and p.poll() is None:
            p.terminate()
            p.wait(10)
        for f in (p.stdin, p.stdout) if p else ():
            try:
                f and f.close()
            except OSError:
                pass

    def run(self, source, text, name, near, odd, stock):
        CTX.user = self.user
        try:
            if MAC:
                subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
            if self.gpu_ok:
                try:
                    return self.search(source, text, name, near, odd, stock, True)
                except NoGPU as e:
                    Scan.gpu_ok = False
                    print("不用顯示卡，改用處理器：%s" % e, file=sys.stderr)
            if not self.quit.is_set():
                self.state = {"status": "building"}
            self.search(source, text, name, near, odd, stock, False)
        except Exception as e:                                   # 顯示在畫面上
            self.state = {"status": "error", "message": str(e)}

    def search(self, source, text, name, near, odd, stock, gpu):
        d, how = work_dir("掃描"), "顯示卡" if gpu else "處理器"
        (d / "input.txt").write_text(text, "utf-8")
        todo = self.gpu_plan(near, odd, stock) if gpu else self.cpu_plan(source, near, odd, stock)
        mark, key = d / "progress.json", [source, text, near, odd, stock, how, "順序5"]
        saved = read_json(mark, {})
        i = saved["done"] if saved.get("key") == key else 0
        try:
            cpu = self.open_gpu(source, d) if gpu else 0
            exe = None if gpu else cli_call(cli.build, "scan")
            t0, seeds, speed = time.time(), 0, 0
            while i < len(todo) and not self.quit.is_set():
                phase, window, (a, b), k, total = todo[i]
                left = sum(y - x for p, _, (x, y), _, _ in todo[i:] if p == phase)
                self.state = {"status": "running", "phase": phase + ("（%s%s）" % (how, speed_text(speed)) if speed else ""), "percent": round(100 * k / total, 1),
                              "batch": name, "eta": int(left / speed) if speed else None}
                if gpu:
                    out = self.gpu_chunk(a, b, window)
                else:
                    self.proc = subprocess.Popen([exe, source, "input.txt", str(a), str(b), *map(str, window)], cwd=d, stdout=subprocess.PIPE, **NOWINDOW)
                    out = self.proc.communicate()[0].decode("utf-8", "replace")
                if self.quit.is_set():
                    break
                secs, hits = time.time() - t0, cli_call(cli.scan_result, out)
                if hits:
                    seed, pos, after = hits[0]
                    mark.unlink(missing_ok=True)
                    in_jar = source.startswith("小壺")
                    rec = {"time": time.strftime("%Y-%m-%d %H:%M"), "batch": name, "seed": seed, "first": int(pos), "after": int(after),
                           "now": int(after) + (jar_cost() if in_jar else flip_cost()), "source": source, **({"odd": True} if odd else {}), **({"stock": stock} if stock is not None else {})}
                    write_json(HISTORY, history() + [rec])
                    write_json(SESSION, {"id": secrets.token_hex(4), "seed": seed, "pos": rec["now"], "in_jar": in_jar})
                    took = "%.1f 秒" % secs if secs < 90 else "%d 分鐘" % round(secs / 60)
                    self.state = {"status": "found", "many": len(hits) > 1, "secs": int(secs), **rec,
                                  "note": "（%s%s，%s找到）" % (how, speed_text(speed) if speed else "", took)}
                    return
                i, seeds = i + 1, seeds + b - a
                speed = seeds / secs
                mark.write_text(json.dumps({"key": key, "done": i}, ensure_ascii=False), "utf-8")
                if gpu and secs > 3 and speed < cpu:
                    raise NoGPU("顯示卡%s，處理器估計%s" % (speed_text(speed), speed_text(cpu)))
            if self.quit.is_set():
                self.state = {"status": "paused"}
            else:
                mark.unlink(missing_ok=True)
                self.state = {"status": "notfound"}
        except (NoGPU, ValueError):
            if not self.quit.is_set():
                raise
            self.state = {"status": "paused"}                    # 按暫停會關掉掃描程式，不算失敗
        finally:
            self.close_proc()


SCAN = Scan()


# ---------------------------------------------------------------- 找目標、排路線、找回位置
PRICE = {"新": (0, 5), "舊": (0, 5), "小壺普通": (600, 0), "小壺": (1800, 0), "收藏家": (0, 10), "小壺普通舊": (600, 0), "小壺舊": (1800, 0), "收藏家舊": (0, 10)}      # (暗痕, 王證)


def split_affix(text):
    """「詞條（負面）」拆成 (詞條, 負面)。詞條本身也可能有括號，所以用負面清單比對。"""
    for b in DEEP["負"]:
        if text.endswith("（" + b + "）"):
            return {"name": text[:-len(b) - 2], "bad": b}
    return {"name": text}


def find_all(seed, pos, far):
    if not 1 <= far <= 5000000:
        raise ValueError("「往後找」要在 1 到 5,000,000 之間")
    wish, d, rows = load_wish(), work_dir("找目標"), {}
    wish = {**(wish or {"bad": []}), "goals": [g for g in (wish or {"goals": []})["goals"] if not g.get("off")]}      # 沒勾的這一輪不找
    if not wish["goals"]:
        raise ValueError("還沒有想要的遺物，請先在左邊新增")

    def put(goal, kind, p, color, affixes, size):
        code = "%d%s" % (p, "" if kind == "新" else kind)
        r = rows.setdefault(code, {"code": code, "kind": kind, "deep": kind.rstrip("舊") in ("小壺", "收藏家"), "pos": p, "color": color, "size": size,
                                   "loops": round((p - pos) / (murk.LOOP * flip_cost())), "affixes": affixes,
                                   "murk": PRICE[kind][0], "sigil": PRICE[kind][1], "goals": []})
        if goal not in r["goals"]:
            r["goals"].append(goal)

    for kind, tag, exe in (("普通", "目標", "find"), ("深夜", "深夜", "deep")):
        mine = [i for i, g in enumerate(wish["goals"]) if g["kind"] == kind]
        if not mine:
            continue
        lines = []
        for i in mine:
            g = wish["goals"][i]
            line = [tag, "".join(g["colors"]) or "任意"] + [" 或 ".join(s) for s in g["slots"]]
            bad = [b for b in DEEP["負"] if b in wish["bad"] or b in g["bad"]]
            if kind == "深夜" and bad:
                line.append("不要: " + ", ".join(bad))
            lines.append(" | ".join(line))
        f = d / (exe + ".txt")
        f.write_text("\n".join(lines) + "\n", "utf-8")
        code, out = cli.run([cli_call(cli.build, exe)] + (["find"] if exe == "deep" else []) + [seed, pos, far, f])
        if code:
            raise ValueError(out.strip()[-300:])
        for r in (l.split("|") for l in out.splitlines()):
            if r[0] != "HIT":
                continue
            goal = mine[int(r[1]) - 1]
            if kind == "普通":
                shop = r[2].replace("壺", "小壺普通")
                put(goal, shop, int(r[3]), r[4], [{"name": x} for x in r[5:]], " 小中大"[len(r) - 5])
            else:
                put(goal, r[2].replace("皆可", "小壺"), int(r[3]), r[5], [split_affix(x) for x in r[7].split("／")], r[4])
    out = [r for r in rows.values() if not (r["kind"] in ("新", "舊") and rows.get("%d小壺普通%s" % (r["pos"], r["kind"].strip("新")), {}).get("size") == "大")]   # 小壺也出同一顆，就只列小壺
    out.sort(key=lambda r: r["pos"])
    goals = [{"count": 0, "near": None} for _ in wish["goals"]]
    keep = []
    for r in out:
        new = any(goals[g]["count"] < 5 for g in r["goals"])
        for g in r["goals"]:
            goals[g]["count"] += 1
            if goals[g]["near"] is None:
                goals[g]["near"] = r["loops"]
        if new or len(keep) < 100:                                 # 每個目標至少留最近 5 顆
            keep.append(r)
    return {"rows": keep[:400], "total": len(out), "goals": goals, "far": far}


def route_all(seed, pos, in_jar, codes):
    """依位置由近到遠，一次排好多顆。"""
    items = sorted((cli.target_of(c)[::-1] for c in dict.fromkeys(codes)), key=lambda x: x[0])
    if not items:
        raise ValueError("請先選想拿的遺物")
    steps, cur, murk_sum, sigil, loops, spins, goals = [], pos, 0, 0, 0, 0, []
    for k, (t, kind) in enumerate(items):
        r = cli_call(cli.murk_route, seed, cur, kind, t, flip_cost(), jar_cost(), None, in_jar)
        if not r:
            raise ValueError("第 %d 顆%s到不了，請取消勾選它" % (k + 1, "離目前位置太近，" if k == 0 else "和前一顆太近，"))
        for s in r["steps"]:
            steps.append({**s, "goal": k})
        steps[-1]["next"], steps[-1]["in_jar"] = r["next"], r["in_jar"]
        goals.append({"code": "%d%s" % (t, "" if kind == "新" else kind), "text": r["goal"], "what": r["what"], "pos": t})
        cur, in_jar = r["next"], r["in_jar"]
        murk_sum, sigil, loops, spins = murk_sum + r["murk"], sigil + r["sigil"], loops + r["loops"], spins + r["spins"]
    return {"steps": steps, "goals": goals, "murk": murk_sum, "sigil": sigil, "loops": loops, "spins": spins, "from": pos}


def locate(source, seed, start, stop, relics, bought, expect):
    """用剛抽到的遺物找回位置。回傳候選，最可能的在前：和預期位置剛好差整數頁的優先。"""
    if not relics:
        raise ValueError("請至少輸入 1 顆")
    text, d, flip, jar = relic_text(source, relics), work_dir("找位置"), flip_cost(), jar_cost()
    f = d / "relics.txt"
    start, stop = max(0, start), max(stop, start + 20000)
    old, where = source.endswith("舊"), ("jar" if source.startswith("小壺") else "board") + ("-old" if source.endswith("舊") else "")
    if source.startswith("小壺普通"):
        f.write_text("池: 小壺\n" + text, "utf-8")
        _, out = cli.run([cli_call(cli.build, "jar"), "locate-old" if old else "locate", seed, start, stop, f])
        found = [int(l.split()[2]) for l in out.splitlines() if l.startswith("AT")]
    elif "深夜" in source:
        f.write_text("\n".join(l.replace(" | ", " | - | ", 1) for l in text.splitlines()) + "\n", "utf-8")
        _, out = cli.run([cli_call(cli.build, "scan_deep"), f, "locate", seed, start, stop])
        found = [int(l.split()[2]) for l in out.splitlines() if l.startswith("AT") and l.split()[1] == where]
    else:
        f.write_text("池: 新\n" + text, "utf-8")
        _, out = cli.run([cli_call(cli.build, "solve"), f, "--locate", seed, start, stop - start], cwd=d)
        found = [int(l.split("|")[2]) for l in out.splitlines() if l.startswith("AT") and (l.split("|")[1] == "1") == old]
    n, out = max(bought, len(relics)), []
    for p in found:
        used = sum(u for _, u in cli.jar_at(seed, p, n, old)) if source.startswith("小壺普通") else sum(
            u for _, u in cli.deep_at(seed, where, p, n)) if "深夜" in source else 4 * n
        in_jar = source.startswith("小壺")
        r = {"pos": p, "next": p + used + (jar if in_jar else flip), "in_jar": in_jar}
        if expect is not None:
            r["off"] = expect - p
            r["pages"] = (expect - p) // flip if (expect - p) % flip == 0 else None
            if r["pages"] is None and (expect - p) % jar == 0 and abs(expect - p) <= murk.SHORT * murk.LOOP * jar:
                r["pages"], r["jar"] = (expect - p) // jar, True          # 在小壺少翻或多翻（或少開、多開）
        out.append(r)
    if expect is not None:
        out.sort(key=lambda r: (r["pages"] is None, abs(r["off"])))
    return {"found": out[:8], "total": len(out)}


# ---------------------------------------------------------------- 照片辨識與手機
DRAFTS = {}                              # 每個使用者正在輸入的遺物，讓電腦和手機看到同一份


def ocr_tool():
    if not MAC:
        raise RuntimeError("照片辨識目前只支援 Mac")
    return mac_tool("ocr", "Foundation", "Vision")


OCR_LOCK = threading.Lock()


def read_photo(data, source):
    kind = kind_of(source)
    WORK.mkdir(exist_ok=True)
    pic = WORK / ("photo-%s.jpg" % secrets.token_hex(6))
    try:
        pic.write_bytes(data)
        with OCR_LOCK:
            r = subprocess.run([str(ocr_tool()), str(ROOT / "data" / ("深夜詞條.txt" if kind == "深夜" else "詞條清單.txt")), str(pic)],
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
    return parse_photo(lines, source)


def parse_photo(lines, source):
    kind = kind_of(source)
    seen = "深夜" if any("暗" in l[0] and "景" in l[0] or "暗淡" in l[0] or "暗澹" in l[0] for l in lines) else "普通"
    if kind == "深夜":
        r = ocr.parse_deep(lines, MATCHERS["深夜"], CURSES)
    elif source.startswith("小壺普通"):
        r = ocr.parse_deep(lines, MATCHERS["普通"], NO_CURSE)
    else:
        r = ocr.parse(lines, MATCHERS["普通"])
    if r["color"] and seen != kind:
        r["error"] = "這張看起來是%s遺物，和上面選的不同" % seen
    return r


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
            cls.server.key, cls.server.token = c["key"], secrets.token_hex(16)      # 手機另外用一組，關閉後舊頁面就失效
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


class Pager:
    """跑輪小視窗（pager.py）：只帶入輪數，要在視窗裡按「開始」才會動。"""
    proc, lock = None, threading.Lock()

    @classmethod
    def open(cls, n):
        if not MAC:
            raise ValueError("跑輪小視窗只有 Mac 能用")
        if not 1 <= n <= 99999:
            raise ValueError("輪數不合理")
        with cls.lock:
            if not cls.proc or cls.proc.poll() is not None:
                cls.proc = subprocess.Popen([sys.executable, str(ROOT / "pager.py"), "--app"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                            stderr=subprocess.PIPE, encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"}, start_new_session=True)
            p = cls.proc
            try:
                p.stdin.write("%d\n" % n)
                p.stdin.flush()
            except OSError:
                pass                                         # 剛關掉或開不起來，下面會讀到結束
            if not select.select([p.stdout], [], [], 20)[0]:
                raise ValueError("跑輪小視窗沒有回應，請關掉它再試一次")
            answer = p.stdout.readline().strip()
            if answer == "busy":
                raise ValueError("跑輪小視窗正在跑，等它停下來再帶入")
            if answer != "ok":
                why = p.stderr.read().strip().splitlines()
                raise ValueError("跑輪小視窗開不起來：" + (why[-1] if why else "請再按一次"))
        return {}


# ---------------------------------------------------------------- HTTP
def api(path, q):
    pick_user(q.get("user"))
    draft = DRAFTS.setdefault(CTX.user, {"id": 0, "source": None, "relics": []})
    if path == "init":
        return {"names": NAMES, "fold": {chr(a): chr(b) for a, b in ocr.FOLD.items()}, "alias": ocr.ALIAS, "deep": KNOWN["深夜"], "strong": DEEP["強"], "curses": DEEP["負"], "rules": RULES, "wish": load_wish(), "history": history(),
                "users": users(), "flip": flip_cost(), "jar": jar_cost(), "ocr": MAC, "pager": MAC, "draft": draft, "session": read_json(SESSION, None),
                "start": last_start()}
    if path == "state":
        return {**SCAN.state, "user": SCAN.user, "draft": draft["id"], "scanned": SCAN.draft}
    if path == "draft":                      # 有 relics 就存，沒有就讀
        if "relics" in q:
            draft.update(id=draft["id"] + 1, relics=q["relics"][:20], source=q["source"])
        return draft
    if path == "scan/start":
        stock = q.get("stock")
        SCAN.start(q["source"], q["relics"], bool(q.get("odd")), None if stock in (None, "") else int(stock))
        SCAN.draft = draft["id"]
        return {}
    if path == "scan/stop":
        SCAN.stop()
        return {}
    if path == "batch/load":
        return load_batch(q["name"])
    if path == "wish/save":
        return save_wish(q["wish"])
    if path == "find":
        return find_all(parse_seed(q["seed"]), int(q["pos"]), int(q["far"]))
    if path == "route":
        return route_all(parse_seed(q["seed"]), int(q["pos"]), bool(q["in_jar"]), q["codes"])
    if path == "locate":
        return locate(q["source"], parse_seed(q["seed"]), int(q["start"]), int(q["stop"]), q["relics"], int(q.get("bought") or 0), q.get("expect"))
    if path == "session":                    # 種子、位置、路線與進行到哪一步；重開程式也接得上
        if "session" in q:
            write_json(SESSION, q["session"])
        return read_json(SESSION, None) or {}
    if path == "ocr":
        data = base64.b64decode(q["image"])
        if not data.startswith(b"\xff\xd8"):
            raise ValueError("只接受 JPEG 照片")
        return read_photo(data, q["source"])
    if path == "pager":
        return Pager.open(int(q["n"]))
    if path == "user/add":
        return add_user(q["name"])
    if path == "shop/save":
        flip, jar = int(q["flip"]), int(q["jar"])
        if not (3 <= flip <= 300 and 1 <= jar <= 300):
            raise ValueError("數字不合理，全部解鎖時看板是 141、小壺是 69")
        write_json(SETTINGS, {"flip": flip, "jar": jar})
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

    def token(self):
        return TOKEN

    def do_GET(self):
        if self.local() and self.path == "/qrcode.js":
            return self.reply(200, (ROOT / "data" / "qrcode.js").read_bytes(), "text/javascript")
        if not self.local() or self.path != "/":
            return self.reply(404, b"{}")
        self.page()

    def page(self):
        page = (ROOT / "ui.html").read_text("utf-8").replace("__TOKEN__", self.token())
        self.reply(200, page.encode("utf-8"), "text/html")

    def do_POST(self):
        if not self.local() or self.headers.get("X-Token") != self.token():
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
                self.reply(200, b"{}")
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return
            self.reply(200, json.dumps(api(path, q), ensure_ascii=False).encode("utf-8"))
        except Exception as e:
            self.reply(400, json.dumps({"error": str(e)}, ensure_ascii=False).encode("utf-8"))


class PhoneHandler(Handler):
    """手機用：頁面要有正確密鑰，之後的請求靠頁面內的 token（和電腦的不同）。"""

    def local(self):
        return True

    def token(self):
        return self.server.token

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
        for path in ("state", "deep/state"):               # 後者是舊版才有
            try:
                if json.loads(ask(path, found[1]))["status"] in ("running", "building"):
                    return True
            except OSError:
                pass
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
            print("手機連線開著，同一個 Wi-Fi 的手機可以連入。要關閉請到「設定」。")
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
