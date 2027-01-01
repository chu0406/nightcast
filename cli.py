#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Nightcast，黑夜君臨遺物預測工具：命令列版（給 AI 助理或習慣終端機的人）。Linux、Mac 可用，需要 C 編譯器。

  python3 cli.py names 關鍵字
  python3 cli.py scan 遺物.txt [--minutes 1.5]
  python3 cli.py find 種子 目前位置 目標.txt [--max 2000000]
  python3 cli.py route 種子 目前位置 目標 [目標 …] [--sigil] [--in-jar]
  python3 cli.py locate 種子 遺物.txt

route 的「目標」直接抄 find 列出的代號：174615新、147856舊、518725小壺、334740收藏家；後面加「舊」是舊池，例如 518725小壺舊。
預設用暗痕補位置與核對（不花王證）；--sigil 改用舊的王證走法。
"""
import argparse, difflib, hashlib, re, subprocess, sys, time
from pathlib import Path

import murk
import ocr

ROOT = Path(__file__).resolve().parent
CORE, BIN, WORK = ROOT / "core", ROOT / "bin", ROOT / "work"
SPACE = 1 << 32
HOT, NEAR, CENTRE = (74, 85), (70, 88), 77.2   # 過去 PS5 種子集中的區段與中心（%）
WINDOW = (4500, 5000)      # 開遊戲後第一次購買：看過的起點約 4640～4960，直接開小壺會少 72
LOW = (0, 4510)            # 倉庫遺物少的帳號起點很前面（看過 942：中 79、大 206）
WIDE = (0, 6500)           # 都找不到時再放寬


def reach(stock):
    """倉庫有 stock 顆時，起點最遠大約到哪：每顆最多 3 條詞條、每條 1 格，再加固定的部分（看過 170～960）和餘量。"""
    return min(9000, 3 * stock + 1300)


def low(stock):
    return (0, min(LOW[1], reach(stock)))


def wide(stock):
    return WIDE if stock is None else (0, max(WIDE[1], reach(stock)))


FEW = 1300                 # 倉庫遺物少於這個數（粗估）就先找前面的起點；只影響順序
SOURCES = ("小壺普通", "小壺深夜", "收藏家新", "收藏家舊", "收藏家深夜", "小壺普通舊", "小壺深夜舊", "收藏家深夜舊")   # core/scan.c 支援的原石


def stamp(exe):
    """(記錄檔, 目前原始碼的雜湊, 執行檔是不是用它編的)。不比時間：用 ZIP 覆蓋時，新原始碼的時間可能比舊執行檔早。"""
    h = hashlib.sha256()
    for p in sorted(x for x in CORE.iterdir() if x.suffix in (".c", ".h", ".m")):
        h.update(p.name.encode() + b"\0" + p.read_bytes() + b"\0")
    mark, key = exe.with_name(exe.name + ".sha256"), h.hexdigest()
    return mark, key, exe.exists() and mark.exists() and mark.read_text() == key


def apple_chip():
    """這台是不是 Apple 晶片的 Mac。不能問 Python：Intel 版的 Python 會說自己是 x86_64。"""
    return sys.platform == "darwin" and subprocess.run(["sysctl", "-n", "hw.optional.arm64"], capture_output=True, text=True).stdout.strip() == "1"


def build(name):
    """需要時編譯，回傳執行檔路徑。"""
    BIN.mkdir(exist_ok=True)
    exe, src = BIN / ("cli_" + name), CORE / (name + ".c")
    mark, key, fresh = stamp(exe)
    if fresh:
        return str(exe)
    flags = [["-march=native"], ["-mcpu=native"], []]
    if apple_chip():                                     # Python 是 Intel 版時，cc 也會編成 Intel 版，在 M3 上慢一半
        flags.insert(0, ["-arch", "arm64"])
    for native in flags:
        cmd = ["cc", "-O3", "-pthread", *native] + [str(src), "-o", str(exe), "-lm"]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if not r.returncode:
            mark.write_text(key)
            return str(exe)
    sys.exit("編譯失敗：\n" + r.stderr[-1500:])


def run(args, **kw):
    r = subprocess.run([str(a) for a in args], capture_output=True, **kw)
    out = r.stdout.decode("utf-8", "replace")
    return r.returncode, out


def seed_of(s):
    v = int(s, 16)
    if not 0 <= v < SPACE:
        sys.exit("種子格式不對")
    return "0x%08X" % v


def is_deep(text):
    return any(l.strip().startswith("池") and "深夜" in l for l in text.splitlines())


def relic_lines(path):
    file, text = tidy(path)
    return file, text, [l for l in text.splitlines() if l[:1] in tuple("紅藍黃綠")]


# ---------------------------------------------------------------- 詞條寫法
def word_lists():
    """{普通, 深夜強詞條, 深夜弱詞條, 深夜負面效果: [詞條]}"""
    out = {"普通": list(dict.fromkeys(l.strip() for l in (ROOT / "data" / "詞條清單.txt").read_text("utf-8-sig").splitlines() if l.strip()))}
    for l in (ROOT / "data" / "深夜詞條.txt").read_text("utf-8-sig").splitlines():
        if l.startswith("# "):
            now = out.setdefault("深夜" + l[2:].split("（")[0].strip(), [])
        elif l.strip():
            now.append(l.strip())
    return out


def rules():
    """{普通, 深夜: {詞條: [互斥群組, 位置]}}：同群組不會出現在同一顆；位置是位元，代表能當第幾條（普通：新池 1 2 4、舊池 8 16 32；深夜不分）。"""
    text, out = (CORE / "data.h").read_text("utf-8"), {"普通": {}, "深夜": {}}
    names = re.findall(r'^"(.+)",?$', text.split("NAMES[NNAMES]={")[1].split("};")[0], re.M)
    for bit, t in enumerate(("T310", "T210", "T110", "T300", "T200", "T100")):
        for i, group in re.findall(r"\{(\d+),\d+,(-?\d+)\}", text.split("E %s[]=" % t)[1].split(";")[0]):
            out["普通"].setdefault(names[int(i)], [int(group), 0])[1] |= 1 << bit
    text = (CORE / "deep_data.h").read_text("utf-8")
    for t in ("DS", "DW"):
        for group, name in re.findall(r'\{\d+,(\d+),"(.+)"\}', text.split("DE %s[]={" % t)[1].split("};")[0]):
            out["深夜"][name] = [int(group), 7]
    return out


PLAIN = {}


def plain(s):
    """簡繁、全半形、標點和加號都統一，方便比對。"""
    if s not in PLAIN:
        PLAIN[s] = ocr.norm(s).replace("+", "").replace("/", "")
    return PLAIN[s]


def full_name(s, items):
    """使用者的寫法 → 完整詞條名稱。寫到不會混淆即可；有歧義就列出候選。"""
    if s in items:
        return s
    q = plain(s)
    hit = [n for n in items if q and plain(n) == q] or [n for n in items if s in n] or [n for n in items if q and q in plain(n)]
    if len(hit) == 1:
        return hit[0]
    if hit:
        sys.exit("「%s」不只一個符合，請寫完整一點：\n" % s + "\n".join("  " + n for n in hit[:12]))
    near = difflib.get_close_matches(q, [plain(n) for n in items], 4, 0.5)
    sys.exit("查不到「%s」。%s" % (s, "是不是：\n" + "\n".join("  " + n for n in items if plain(n) in near) if near else "用 names 關鍵字 查正確寫法"))


COLOR = str.maketrans("红蓝黄绿", "紅藍黃綠")


def tidy(path):
    """把遺物或目標檔的詞條換成完整名稱，另存一份。回傳 (檔案, 內容)。"""
    lists, out = word_lists(), []
    deep_names = list(dict.fromkeys(n for k, v in lists.items() if k.startswith("深夜") and "負" not in k for n in v))
    curses = [n for k, v in lists.items() if "負" in k for n in v]
    text = Path(path).read_text("utf-8-sig")
    deep = is_deep(text.replace("小壶", "小壺"))
    for line in text.splitlines():
        line = line.strip().replace("｜", "|")
        p = [x.strip() for x in line.split("|")]
        p[0] = p[0].translate(COLOR).replace("目标", "目標")
        if len(p) < 2:
            out.append(line.replace("小壶", "小壺").replace("旧", "舊"))
            continue
        if p[0] in ("目標", "深夜"):
            items, head, rest = deep_names if p[0] == "深夜" else lists["普通"], [p[0], p[1].translate(COLOR)], p[2:]
        elif p[0] in ("紅", "藍", "黃", "綠"):
            rest = [x for x in p[1:] if x not in ("-", "", "水晶", "巢狀", "樹枝") and not x.startswith("負")]
            items, head = (deep_names, [p[0], "-"]) if deep else (lists["普通"], [p[0]])
        else:
            continue
        for x in rest:
            if x.startswith("不要"):
                bad = []
                for b in re.split("[,;；]", re.split("[:：]", x, maxsplit=1)[-1]):
                    q = plain(b)
                    hit = [n for n in curses if q and plain(n) == q] or [n for n in curses if q and q in plain(n)]
                    if q and not hit:
                        sys.exit("沒有這個負面效果：%s\n可用的有：\n%s" % (b.strip(), "\n".join("  " + n for n in curses)))
                    bad += [n for n in hit if n not in bad]
                head.append("不要: " + ", ".join(bad))
            elif x:
                head.append(" 或 ".join(full_name(y.strip(), items) for y in re.split(" 或 | / ", x)))
        out.append(" | ".join(head))
    WORK.mkdir(parents=True, exist_ok=True)
    text = "\n".join(out) + "\n"
    f = WORK / ("整理_%s.txt" % hashlib.sha256(text.encode()).hexdigest()[:12])
    f.write_text(text, "utf-8")
    return f, text


# ---------------------------------------------------------------- 掃種子
def chunks():
    """切成 0.25% 的小段：先掃最常見的 HOT（從中間往兩邊），再掃旁邊的 NEAR，最後掃其他。"""
    step = SPACE // 400
    at = lambda p: int(SPACE * p / 100)
    up = lambda a, b: [(x, min(b, x + step)) for x in range(a, b, step)]
    down = lambda a, b: [(max(b, x - step), x) for x in range(a, b, -step)]
    mix = lambda l, r: [c for i in range(max(len(l), len(r))) for c in l[i:i + 1] + r[i:i + 1]]
    lo, hi, wlo, whi = map(at, HOT + NEAR)
    hot = mix(down(at(CENTRE), lo), up(at(CENTRE), hi)) + down(lo, wlo) + up(hi, whi)
    rest = up(whi, SPACE) + down(wlo, 0)
    return hot, rest


def scan_chunk(source, file, s, e, window):
    """回傳 [(種子, 第一顆位置, 抽完後位置)]。"""
    _, out = run([build("scan"), source, file, s, e, *window])
    return scan_result(out)


def scan_result(out):
    hits = [tuple(l.split()[1:]) for l in out.splitlines() if l.startswith("FOUND")]
    if not hits and "NONE" not in out:
        sys.exit(out.strip() or "掃描程式沒有回應")
    bits = re.search(r"BITS (\d+)", out)
    if bits and int(bits[1]) < 44:
        sys.exit("這幾顆的線索太少，會對到很多個假種子。請重開遊戲，一次買 5 顆再試")
    return hits


def source_of(text):
    pool = next((l.split(":", 1)[-1].split("：", 1)[-1].strip() for l in text.splitlines() if l.strip().startswith("池")), "新")
    old = "舊" if "舊" in pool else ""
    if "深夜" in pool:
        return ("收藏家深夜" if "收藏家" in pool else "小壺深夜") + old
    return "小壺普通" + old if "小壺" in pool else "收藏家舊" if "舊" in pool else "收藏家新"


def scan(a):
    file, text, rows = relic_lines(a.file)
    if len(rows) < 3:
        sys.exit("至少要 3 顆，建議 5 顆")
    source = source_of(text)
    hot, rest = chunks()
    few = a.stock is not None and a.stock < FEW
    LOW, WIDE = low(a.stock) if few else globals()["LOW"], wide(a.stock)      # 有填倉庫數量就照數量決定範圍
    first = [tuple(a.window)] if a.window else [WINDOW, LOW, WIDE]
    if a.window:
        todo = [(c, first[0]) for c in (hot if a.hot_only else hot + rest)]
    elif few:                                   # 倉庫少：先找前面的起點，找不到照樣掃其他範圍
        todo = [(c, LOW) for c in hot] + [(c, WINDOW) for c in hot]
        if not a.hot_only:
            todo += [(c, LOW) for c in rest] + [(c, WINDOW) for c in rest] + [(c, WIDE) for c in hot + rest]
    else:                                       # 常見種子配平常起點 → 常見種子配前面的起點 → 其他種子 → 全部放寬
        todo = [(c, WINDOW) for c in hot] + [(c, LOW) for c in hot]
        if not a.hot_only:
            todo += [(c, WINDOW) for c in rest] + [(c, WIDE) for c in hot + rest]
    a.window = first
    key = hashlib.sha256(repr((text, a.window, HOT, NEAR, CENTRE, "順序4", few)).encode()).hexdigest()[:16]
    WORK.mkdir(parents=True, exist_ok=True)
    save = WORK / ("scan_%s.txt" % key)
    done = int(save.read_text()) if save.exists() else 0
    if done:
        print("接續上次進度：%d／%d 段" % (done, len(todo)), flush=True)
    t0 = time.time()
    for i in range(done, len(todo)):
        if a.minutes and i > done and time.time() - t0 + (time.time() - t0) / (i - done) > a.minutes * 60:
            print("時間到，還沒找到。全部進度 %d%%。再執行一次同樣的指令會接著掃" % (i * 100 // len(todo)))
            sys.exit(3)
        hits = scan_chunk(source, file, *todo[i][0], todo[i][1])
        if hits:
            save.unlink(missing_ok=True)
            for seed, pos, *after in hits:
                now = int(after[0]) + (a.jar if source.startswith("小壺") else a.flip)
                print("種子 %s　第一顆在位置 %s　關掉抽獎結果後的位置 %d" % (seed, pos, now))
            if len(hits) > 1:
                print("超過一個候選：請再多抽幾顆確認")
            return
        save.write_text(str(i + 1))
        if i + 1 < len(todo) and (i + 1 == len(hot) or todo[i][1] != todo[i + 1][1]):
            print("這個範圍沒有，擴大範圍繼續掃…", flush=True)
    save.unlink(missing_ok=True)
    print("沒有找到。請先完全結束遊戲再重開，不要出擊，直接到小壺重買 5 顆，再找一次。\n剛才已經這樣做的話，請核對顏色、詞條、順序、新舊池；不想重買就用 --window 0 15000 再試一次")
    sys.exit(2)


# ---------------------------------------------------------------- 找目標、定位
def find(a):
    (file, text), seed = tidy(a.file), seed_of(a.seed)
    kinds = {l.split("|")[0].strip() for l in text.splitlines() if "|" in l}
    if not kinds & {"目標", "深夜"}:
        sys.exit("沒有目標。每行寫成：目標 | 顏色 | 詞條 | …　或　深夜 | 顏色 | 詞條 | … | 不要: 負面, 負面")
    rows, in_jar = [], set()
    if "目標" in kinds:
        code, out = run([build("find"), seed, a.pos, a.max, file])
        if code:
            sys.exit(out.strip())
        for l in out.splitlines():
            if l.startswith("HIT"):
                r = l.split("|")
                if r[2][0] == "壺":
                    rows.append((int(r[3]), "普通%s" % r[1], r[3] + "小壺普通" + r[2][1:], "600 暗痕", r[4], "%s（%s石）" % ("｜".join(r[5:]), " 小中大"[len(r) - 5])))
                    in_jar.add((r[1], r[3], r[2][1:]) if len(r) == 8 else None)
                else:
                    rows.append((int(r[3]), "普通%s" % r[1], r[3] + ("舊" if r[2] == "舊" else "新"), "5 王證", r[4], "｜".join(r[5:])))
        rows = [x for x in rows if not (x[3] == "5 王證" and (x[1][2:], x[2][:-1], x[2][-1].strip("新")) in in_jar)]      # 小壺也出同一顆，就只列小壺
    if "深夜" in kinds:
        code, out = run([build("deep"), "find", seed, a.pos, a.max, file])
        if code:
            sys.exit(out.strip())
        for l in out.splitlines():
            if l.startswith("HIT"):
                r = l.split("|")
                shop = r[2].replace("皆可", "小壺")
                rows.append((int(r[3]), "深夜%s" % r[1], r[3] + shop, "10 王證" if shop.startswith("收藏家") else "1800 暗痕",
                             r[5], "%s（%s石）" % (r[7], r[4])))
    rows.sort()
    for pos, kind, code, price, color, what in rows[:a.show]:
        print("%s  代號 %s（約 %d 輪，%s）  %s｜%s" % (kind, code, round((pos - a.pos) / (4 * a.flip)), price, color, what))
    print("共 %d 個（往後 %d 個位置內）%s" % (len(rows), a.max, "，只列最近 %d 個" % a.show if len(rows) > a.show else ""))
    if rows:
        print("價格只算目標那 1 顆；中途還要買普通原石推進位置，總花費看 route")


def locate(a):
    file, text, rows = relic_lines(a.file)
    source = source_of(text)
    old = source.endswith("舊")
    if source.startswith("小壺普通"):
        _, out = run([build("jar"), "locate-old" if old else "locate", seed_of(a.seed), 0, a.max, file])
        hits = [(int(p), source, int(q) + a.jar) for _, _, p, q in (l.split() for l in out.splitlines() if l.startswith("AT"))]
    elif is_deep(text):
        _, out = run([build("scan_deep"), file, "locate", seed_of(a.seed), 0, a.max])
        hits = [(int(p), ("小壺" if w.startswith("jar") else "收藏家") + ("舊池" if old else ""), int(q) + (a.jar if w.startswith("jar") else a.flip))
                for w, p, q in (l.split()[1:] for l in out.splitlines() if l.startswith("AT")) if w.endswith("-old") == old]
    else:
        _, out = run([build("solve"), file, "--locate", seed_of(a.seed), 0, a.max])
        hits = [(int(h[2]), "舊池" if h[1] == "1" else "新池", int(h[2]) + 4 * len(rows) + a.flip)
                for h in (l.split("|") for l in out.splitlines() if l.startswith("AT"))]
    if not hits:
        sys.exit("找不到這個位置，請核對詞條與種子\n" + out.strip())
    for pos, where, now in hits:
        print("第一顆在位置 %d（%s）　關掉抽獎結果後的位置 %d" % (pos, where, now))


def names(a):
    words = [plain(w) for w in a.key.split()]
    for title, items in word_lists().items():
        for n in items:
            if all(w in plain(n) for w in words):
                print("%s：%s" % (title, n))


# ---------------------------------------------------------------- 路線
def split(total, parts):
    return [total // parts + (i < total % parts) for i in range(parts)]


def candidates(cur, target, flip, jar_cost, max_jar):
    """位置只會往前：開小壺列表 +jar_cost、開看板或翻頁或關結果 +flip、每顆 +4。
    整輪 = 4 頁，跑完回到第 1 頁。列出剛好落在 target 的 (小壺次數, 顆數, 批數, 輪數)。"""
    for jar in range(max_jar + 1):
        d = target - cur - (jar * jar_cost + flip if jar else 0)
        for m in range(0, 141):
            if d < 4 * m or (d - 4 * m) % flip:
                continue
            pages = (d - 4 * m) // flip
            for k in range((m + 9) // 10, min(m, (m + 9) // 10 + 6) + 1):
                loops, rest = divmod(pages - k, 4)
                if rest or loops < 0 or (k == 0 and loops > 15):
                    continue
                yield jar, m, k, loops


def layout(jar, m, k, loops, tail):
    """回傳 [(先跑幾輪, 買幾顆)]，最後一項的 0 代表直接買目標。前面一次跑完，留 tail 輪手按。"""
    tail = min(tail, loops)
    if not k:
        return [(loops, 0)]
    b = split(m, k)
    if k == 1:
        return [(loops - tail, b[0]), (tail, 0)]
    if k == 2 or not jar:
        seg = [(loops - tail, b[0]), (tail, b[1])] + [(0, x) for x in b[2:]]
    else:
        seg = [(0, b[0]), (loops - tail, b[1]), (tail, b[2])] + [(0, x) for x in b[3:]]
    return seg + [(0, 0)]


def dump(seed, old, positions):
    _, out = run([build("solve"), ROOT / "data" / "空白.txt", "--dump", seed, int(old), *positions])
    rows = [l.split("|") for l in out.splitlines() if "|" in l]
    return {int(r[2]): r[3] + "｜" + "｜".join(r[4:7]) for r in rows}


def deep_at(seed, shop, pos, n=1):
    """從 pos 連續買 n 顆深夜原石的結果：[(文字, 用掉幾個亂數)]。shop：jar／board，舊池加 -old。"""
    _, out = run([build("deep"), "dump", seed, shop, pos, n])
    return [("%s，%s，%s：%s" % (r[3], r[2], r[4], r[5]), int(r[6])) for r in (l.split("|") for l in out.splitlines())]


def jar_at(seed, pos, n=1, old=False):
    """從 pos 連續買 n 顆小壺普通情景原石的結果，格式同 deep_at。"""
    _, out = run([build("jar"), "dump-old" if old else "dump", seed, pos, n])
    return [("%s，%s，%s：%s" % (r[3], r[2], r[4], r[5]), int(r[6])) for r in (l.split("|") for l in out.splitlines())]


USED = {}


def used(seed):
    """回傳 get(位置, 個數)：每個位置在小壺買一顆普通情景原石會用掉幾個亂數。"""
    def get(pos, n):
        k = pos // 20000 * 20000
        out = ""
        while k < pos + n:
            if (seed, k) not in USED:
                USED[seed, k] = run([build("jar"), "used", seed, k, 20000])[1].strip()
            out += USED[seed, k]
            k += 20000
        off = pos % 20000
        return out[off:off + n]
    return get


KINDS = {"小壺普通舊": ("jar", "小壺的普通舊池「情景原石」（600 暗痕，有「至 1.02」小字的）", 0), "小壺舊": ("jar", "小壺的深夜舊池「暗淡情景原石」（1,800 暗痕，有「至 1.02」小字的）", 0),
         "收藏家舊": ("board", "收藏家的深夜舊池「大型暗淡情景原石」（10 王證，有「至 1.02」小字的）", 10),      # 帶「舊」的要排在「舊」前面，target_of 才認得對
         "小壺普通": ("jar", "小壺的普通新池「情景原石」（600 暗痕，沒有「至 1.02」小字的）", 0),
         "小壺": ("jar", "小壺的深夜新池「暗淡情景原石」（1,800 暗痕，沒有「至 1.02」小字的）", 0), "收藏家": ("board", "收藏家的深夜新池「大型暗淡情景原石」（10 王證，沒有「至 1.02」小字的）", 10),
         "舊": ("board", "收藏家的普通舊池「大型情景原石」（5 王證，有「至 1.02」小字的）", 5), "新": ("board", "收藏家的普通新池「大型情景原石」（5 王證，沒有「至 1.02」小字的）", 5)}


def target_of(raw):
    for k in KINDS:
        if raw.endswith(k):
            return k, int(raw[:-len(k)])
    return "新", int(raw)


def murk_route(seed, cur, kind, t, flip=141, jar=69, tail=None, in_jar=False):
    """不花王證補位置的路線。回傳可直接顯示的步驟、花費與下一個位置。"""
    end, what, sigil = KINDS[kind]
    get = used(seed)
    p = murk.plan(get, cur, t, end, flip, jar, tail, in_jar)
    if p is None:
        return None
    assert murk.walk(get, cur, p, flip, jar) == t
    p.pop()                                               # 最後一步是單獨買目標，在下面另外加
    steps, stones, loops, spins, opens, at = [], 0, 0, 0, 0, cur
    for i, s in enumerate(p):
        if s[0] == "board":
            at += flip
            here = i == 0 and not in_jar                      # 上一顆在收藏家買，人還在看板；重新打開也會前進，不能省
            steps.append({"type": "board", "again": here, "do": "離開收藏家看板，再重新打開，停在第 1 頁（這次打開也算數，不能省略）" if here else "離開目前的商店，打開收藏家看板，停在第 1 頁"})
        elif s[0] == "loop":
            loops += s[1]
            at += s[1] * murk.LOOP * flip
            steps.append({"type": "loop", "n": s[1], "do": "在收藏家看板跑 %d 輪：從第 1 頁開始，長按 R1 到第 4 頁再放開，重複 %d 次；最後手動按一下 R1，回到第 1 頁" % (s[1], s[1])})
        elif s[0] == "spin":
            spins += s[1]
            at += s[1] * murk.LOOP * jar
            steps.append({"type": "spin", "n": s[1], "do": "留在小壺，跑 %d 輪：從第 1 頁開始，長按 R1 到第 4 頁再放開，重複 %d 次；最後手動按一下 R1，回到第 1 頁" % (s[1], s[1])})
        elif s[0] == "jar":
            opens += s[1]
            at += s[1] * jar
            here = in_jar if i == 0 else p[i - 1][0] in ("buy", "spin")
            steps.append({"type": "jar", "n": s[1], "again": here, "do": ("離開小壺再重新打開，共 %d 次，最後停在小壺列表" if here else
                                 "離開看板，打開小壺商品列表 %d 次，最後停在小壺列表" if s[1] == 1 else
                                 "離開看板，打開小壺商品列表再離開，總共打開 %d 次，最後一次停在小壺列表") % s[1]})
        elif s[0] == "buy":
            stones += s[1]
            got = jar_at(seed, at, s[1])
            steps.append({"type": "buy", "n": s[1], "source": "小壺普通", "at": at, "do": "在小壺第 1 頁，一次買 %d 顆普通新池「情景原石」（600 暗痕，沒有「至 1.02」小字的），核對後關掉結果" % s[1],
                          "expect": [x for x, _ in got[:3]]})
            at += sum(u for _, u in got) + jar
        steps[-1]["after"] = at
    if kind.startswith("小壺普通"):
        goal, n = jar_at(seed, t, 1, kind.endswith("舊"))[0]
    elif kind in ("新", "舊"):
        goal, n = dump(seed, kind == "舊", [t])[t], 4
    else:
        goal, n = deep_at(seed, end + ("-old" if kind.endswith("舊") else ""), t, 1)[0]
    steps.append({"type": "buy", "n": 1, "source": {"小壺": "小壺深夜", "收藏家": "收藏家深夜", "新": "收藏家新", "舊": "收藏家舊", "小壺舊": "小壺深夜舊", "收藏家舊": "收藏家深夜舊"}.get(kind, kind),
                  "at": t, "do": ("在小壺第 1 頁，" if end == "jar" else "在收藏家看板第 1 頁，") + "買 1 顆%s＝目標" % what.split("的", 1)[1],
                  "expect": [goal], "goal_text": goal, "final": True})
    return {"steps": steps, "goal": goal, "what": what, "pos": t, "loops": loops, "spins": spins, "jar": opens,
            "murk": stones * murk.PRICE + {"小壺普通": 600, "小壺": 1800}.get(kind.rstrip("舊"), 0), "sigil": sigil,
            "next": t + n + (jar if end == "jar" else flip), "in_jar": end == "jar", "kind": kind}


def print_murk(a):
    seed, cur, in_jar, murk_sum, sigil = seed_of(a.seed), a.pos, a.in_jar, 0, 0
    for raw in a.target:
        kind, t = target_of(raw)
        r = murk_route(seed, cur, kind, t, a.flip, a.jar, a.tail, in_jar)
        if not r:
            sys.exit("從 %d 到不了 %s（太近或已經過了）" % (cur, raw))
        print("\n== 目標 %s\n   %s，位置 %d：收藏家 %d 輪、小壺 %d 輪、開小壺 %d 次、%d 暗痕%s" % (
            r["goal"], r["what"], t, r["loops"], r["spins"], r["jar"], r["murk"], "、%d 王證" % r["sigil"] if r["sigil"] else "、不用王證"))
        for i, s in enumerate(r["steps"], 1):
            print("%d. %s%s" % (i, "★ 下一抽就是目標遺物！" if s.get("final") else "", s["do"]))
            for k, x in enumerate(s.get("expect", []), 1):
                print("     %s應該是：%s" % ("" if s["n"] == 1 else "第 %d 顆" % k, x))
            if s.get("final") and s["n"] > 3:
                print("     第 %d 顆應該是：%s" % (s["n"], s["goal_text"]))
        cur, in_jar, murk_sum, sigil = r["next"], r["in_jar"], murk_sum + r["murk"], sigil + r["sigil"]
        print("   關掉結果後的位置 %d" % cur)
    if len(a.target) > 1:
        print("\n合計 %d 暗痕、%d 王證" % (murk_sum, sigil))


def route(a):
    for raw in a.target:                        # 同一個位置，不同原石會抽到不同遺物，只給數字會排錯目標
        if raw.isdigit():
            sys.exit("代號 %s 不完整，要連後面的字一起抄，例如 %s小壺。寫法是 %s：小壺普通、小壺（深夜）、收藏家（深夜）、新、舊；前三種的舊池後面再加「舊」" % (raw, raw, raw + "＋原石種類"))
    if not a.sigil:
        return print_murk(a)
    if any(target_of(r)[0] not in ("新", "舊") for r in a.target):
        sys.exit("小壺和深夜目標請不要加 --sigil")
    seed, cur, total = seed_of(a.seed), a.pos, 0
    for raw in a.target:
        old, t = raw.endswith("舊"), int(raw.rstrip("舊新"))
        opts = list(candidates(cur, t, a.flip, a.jar, 0 if a.no_jar else 30))
        if not opts:
            sys.exit("從 %d 到不了 %d（太近、已經過了，或要改用小壺）" % (cur, t))
        jar, m, k, loops = min(opts, key=lambda o: (o[1] * 5 + o[0] * 2, abs(o[2] - (3 if o[0] else 2))))
        seg = layout(jar, m, k, loops, a.tail or 10)
        pos, steps = cur + (jar * a.jar + a.flip if jar else 0), []
        for n, buy in seg:
            pos += n * 4 * a.flip
            steps.append((n, buy, pos))
            pos += 4 * buy + a.flip if buy else 0
        assert pos == t, (pos, t)
        show = dump(seed, False, [p + 4 * i for _, b, p in steps for i in range(min(b, 2))] or [t])
        goal = dump(seed, old, [t])[t]
        print("\n== 目標 %s（%s池，位置 %d）：%d 輪、%d 顆、%d 王證、開小壺 %d 次" % (
            goal, "舊" if old else "新", t, loops, m + 1, (m + 1) * 5, jar))
        n = 1
        if jar:
            print("%d. 離開看板，開關小壺商品列表 %d 次，再回看板第 1 頁（不要翻頁）" % (n, jar)); n += 1
        for r, buy, p in steps:
            if r:
                print("%d. 跑 %d 輪" % (n, r)); n += 1
            if buy:
                print("%d. 一次買 %d 顆新池大型原石核對，然後關掉結果" % (n, buy)); n += 1
                for i in range(min(buy, 2)):
                    print("     第 %d 顆應該是：%s" % (i + 1, show[p + 4 * i]))
        print("%d. 買 1 顆%s池大型原石＝目標，然後關掉結果" % (n, "舊" if old else "新"))
        cur, total = t + 4 + a.flip, total + (m + 1) * 5
        print("   關掉結果後的位置 %d" % cur)
    if len(a.target) > 1:
        print("\n合計 %d 王證" % total)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--flip", type=int, default=141, help="收藏家看板翻一頁前進多少（全部解鎖 141）")
    p.add_argument("--jar", type=int, default=69, help="打開一次小壺列表前進多少（全部解鎖 69）")
    s = p.add_subparsers(dest="cmd", required=True)
    q = s.add_parser("names"); q.add_argument("key"); q.set_defaults(f=names)
    q = s.add_parser("scan"); q.add_argument("file"); q.add_argument("--hot-only", action="store_true")
    q.add_argument("--minutes", type=float, default=0, help="掃這麼多分鐘就停，再執行一次會接續；0＝不限")
    q.add_argument("--window", type=int, nargs=2, default=None)
    q.add_argument("--stock", type=int, default=None, help="倉庫大約幾顆遺物（選填，決定先找哪一段、找多遠）"); q.set_defaults(f=scan)
    q = s.add_parser("find"); q.add_argument("seed"); q.add_argument("pos", type=int); q.add_argument("file")
    q.add_argument("--max", type=int, default=2000000); q.add_argument("--show", type=int, default=30); q.set_defaults(f=find)
    q = s.add_parser("locate"); q.add_argument("seed"); q.add_argument("file")
    q.add_argument("--max", type=int, default=5000000); q.set_defaults(f=locate)
    q = s.add_parser("route"); q.add_argument("seed"); q.add_argument("pos", type=int); q.add_argument("target", nargs="+")
    q.add_argument("--no-jar", action="store_true", help="只和 --sigil 一起用")
    q.add_argument("--sigil", action="store_true"); q.add_argument("--in-jar", action="store_true", help="現在停在小壺列表"); q.add_argument("--tail", type=int, help="核對後手按的最後幾輪，預設從 5～10 挑最省的"); q.set_defaults(f=route)
    a = p.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
